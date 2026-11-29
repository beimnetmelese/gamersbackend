import time
import requests
import json
from decimal import Decimal
from typing import Optional, Dict, Any, List, Tuple
from django.core.management.base import BaseCommand
from django.conf import settings
from django.db import transaction
from api.models import (
    UserProfile, Wallet, PaymentSubmission, WithdrawalRequest, Game, GameParticipant, GameResult,
    PlatformSetting
)
from api.services import WalletService, PaymentService, WithdrawalService, NotificationService, AuthService
from api.telegram_auth import get_or_create_telegram_user


def sanitize_web_app_url(url: str) -> str:
    """
    Telegram Bot API strictly mandates valid public HTTPS URLs for WebApp buttons.
    Converts http:// to https:// and defaults localhost to a valid Vercel domain.
    """
    clean_url = (url or "").strip()
    if not clean_url or "localhost" in clean_url or "127.0.0.1" in clean_url:
        return "https://addisgigs-game.vercel.app"
    if clean_url.startswith("http://"):
        clean_url = "https://" + clean_url[7:]
    return clean_url


class Command(BaseCommand):
    help = 'Runs the official AddisGigs Telegram Bot daemon with instant auto-registration, HTTPS WebApp launcher, and clean single-message responses.'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.admin_states: Dict[str, Dict[str, Any]] = {}

    def handle(self, *args, **options):
        bot_token = getattr(settings, 'TELEGRAM_BOT_TOKEN', '').strip()
        if not bot_token:
            self.stdout.write(self.style.ERROR("❌ TELEGRAM_BOT_TOKEN is missing in environment or settings.py"))
            return

        raw_app_url = getattr(settings, 'TELEGRAM_WEB_APP_URL', 'http://localhost:5173')
        web_app_url = sanitize_web_app_url(raw_app_url)
        api_url = f"https://api.telegram.org/bot{bot_token}"
        admin_ids = [str(aid).strip() for aid in getattr(settings, 'TELEGRAM_ADMIN_IDS', [])]

        self.stdout.write(self.style.SUCCESS("=================================================="))
        self.stdout.write(self.style.SUCCESS("🤖 ADDISGIGS TELEGRAM BOT DAEMON ACTIVE"))
        self.stdout.write(self.style.SUCCESS(f"🔗 Configured WebApp URL: {web_app_url}"))
        self.stdout.write(self.style.SUCCESS(f"👑 Whitelisted Admin Telegram IDs: {admin_ids}"))
        self.stdout.write(self.style.SUCCESS("=================================================="))

        offset = 0

        while True:
            try:
                response = requests.get(
                    f"{api_url}/getUpdates",
                    params={"offset": offset, "timeout": 20},
                    timeout=25
                )

                if response.status_code != 200:
                    self.stdout.write(self.style.WARNING(f"⚠️ getUpdates returned HTTP {response.status_code}. Retrying in 3s..."))
                    time.sleep(3)
                    continue

                data = response.json()
                if not data.get("ok"):
                    time.sleep(3)
                    continue

                for update in data.get("result", []):
                    offset = max(offset, update["update_id"] + 1)
                    self.route_update(api_url, web_app_url, admin_ids, update)

            except requests.RequestException as req_err:
                self.stdout.write(self.style.WARNING(f"🌐 Reconnecting bot loop: {req_err}..."))
                time.sleep(4)
            except Exception as e:
                self.stdout.write(self.style.ERROR(f"❌ Error in processing loop: {e}"))
                time.sleep(2)

    # =========================================================================
    # UPDATE ROUTER & DISPATCHER
    # =========================================================================
    def route_update(self, api_url: str, web_app_url: str, admin_ids: list, update: dict):
        if "message" in update:
            self.handle_message(api_url, web_app_url, admin_ids, update["message"])
        elif "callback_query" in update:
            self.handle_callback_query(api_url, web_app_url, admin_ids, update["callback_query"])

    def handle_message(self, api_url: str, web_app_url: str, admin_ids: list, message: dict):
        chat_id = message.get("chat", {}).get("id")
        from_user = message.get("from", {})
        raw_text = (message.get("text") or message.get("caption") or "").strip()
        has_media = bool(message.get("photo") or message.get("video") or message.get("document"))

        if not chat_id or not from_user or (not raw_text and not has_media):
            return

        tg_id = str(from_user.get("id"))
        username = from_user.get("username", "")
        first_name = from_user.get("first_name", "")
        last_name = from_user.get("last_name", "")

        # Auto-register user on-the-fly on ANY interaction so commands never fail
        user, profile, _ = get_or_create_telegram_user(
            telegram_id=tg_id,
            username=username,
            first_name=first_name,
            last_name=last_name
        )

        is_admin = tg_id in admin_ids or profile.role == 'ADMIN' or user.is_staff
        lower_text = raw_text.lower()

        self.stdout.write(self.style.SUCCESS(f"📩 [{tg_id}] {first_name}: {raw_text or '[Media Message]'}"))

        # 0. Check if Admin is currently in an active Broadcast Announcement Flow
        if is_admin and tg_id in self.admin_states:
            self.handle_admin_broadcast_flow(api_url, web_app_url, chat_id, tg_id, message)
            return

        # 1. Admin Broadcast Button Triggers via Reply Keyboard or Slash Command
        if is_admin and (
            "send announcement with button" in lower_text or
            lower_text.startswith("/broadcast_button") or
            lower_text.startswith("/announcement_button")
        ):
            self.start_broadcast_flow(api_url, chat_id, tg_id, mode="with_button")
            return

        if is_admin and (
            "send announcement" in lower_text or
            lower_text.startswith("/broadcast") or
            lower_text.startswith("/announcement")
        ):
            self.start_broadcast_flow(api_url, chat_id, tg_id, mode="simple")
            return

        # 2. LAUNCH MINI APP / START COMMAND
        if lower_text.startswith("/start") or "launch" in lower_text or "mini app" in lower_text or "open app" in lower_text or "play" in lower_text:
            self.cmd_start(api_url, web_app_url, chat_id, tg_id, username, first_name, user, profile, is_admin)

        # 3. USER PROFILE & STATS
        elif lower_text.startswith("/profile") or "profile" in lower_text or "account" in lower_text:
            self.cmd_profile(api_url, web_app_url, chat_id, user, profile, is_admin)

        # 4. WALLET & BALANCE DETAILS
        elif lower_text.startswith("/wallet") or lower_text.startswith("/balance") or "wallet" in lower_text or "balance" in lower_text or "funds" in lower_text:
            self.cmd_wallet(api_url, web_app_url, chat_id, user)

        # 5. HELP & SUPPORT
        elif lower_text.startswith("/help") or lower_text.startswith("/support") or "help" in lower_text or "support" in lower_text or "faq" in lower_text:
            self.cmd_help(api_url, web_app_url, chat_id, is_admin)

        # 6. USER REGISTRATION
        elif lower_text.startswith("/register") or "register" in lower_text:
            self.do_register(api_url, web_app_url, chat_id, tg_id, username, first_name, last_name, admin_ids)

        # 7. RESTRICTED ADMIN COMMANDS
        elif lower_text.startswith("/admin") or "admin" in lower_text:
            if is_admin:
                self.cmd_admin_panel(api_url, chat_id)
            else:
                self.send_message(api_url, chat_id, "⛔ Restricted Access: This command is reserved for platform administrators.")

        elif lower_text.startswith("/pending_deposits") or lower_text.startswith("/deposits") or "pending deposits" in lower_text:
            if is_admin:
                self.cmd_list_deposits(api_url, chat_id)
            else:
                self.send_message(api_url, chat_id, "⛔ Restricted Access: This command is reserved for platform administrators.")

        elif lower_text.startswith("/pending_withdrawals") or lower_text.startswith("/withdrawals") or "pending withdrawals" in lower_text:
            if is_admin:
                self.cmd_list_withdrawals(api_url, chat_id)
            else:
                self.send_message(api_url, chat_id, "⛔ Restricted Access: This command is reserved for platform administrators.")

        elif lower_text.startswith("/approve_deposit"):
            if is_admin:
                parts = raw_text.split()
                dep_id = parts[1] if len(parts) > 1 else None
                self.cmd_approve_deposit(api_url, chat_id, user, dep_id)
            else:
                self.send_message(api_url, chat_id, "⛔ Restricted Access: Admin authorization required.")

        elif lower_text.startswith("/reject_deposit"):
            if is_admin:
                parts = raw_text.split()
                dep_id = parts[1] if len(parts) > 1 else None
                self.cmd_reject_deposit(api_url, chat_id, user, dep_id)
            else:
                self.send_message(api_url, chat_id, "⛔ Restricted Access: Admin authorization required.")

        elif lower_text.startswith("/approve_withdrawal"):
            if is_admin:
                parts = raw_text.split()
                wd_id = parts[1] if len(parts) > 1 else None
                self.cmd_approve_withdrawal(api_url, chat_id, user, wd_id)
            else:
                self.send_message(api_url, chat_id, "⛔ Restricted Access: Admin authorization required.")

        elif lower_text.startswith("/reject_withdrawal"):
            if is_admin:
                parts = raw_text.split()
                wd_id = parts[1] if len(parts) > 1 else None
                self.cmd_reject_withdrawal(api_url, chat_id, user, wd_id)
            else:
                self.send_message(api_url, chat_id, "⛔ Restricted Access: Admin authorization required.")

        else:
            # Fallback for unrecognized messages
            self.cmd_start(api_url, web_app_url, chat_id, tg_id, username, first_name, user, profile, is_admin)

    # =========================================================================
    # ADMIN ANNOUNCEMENT BROADCASTING ENGINE
    # =========================================================================
    def start_broadcast_flow(self, api_url: str, chat_id: int, tg_id: str, mode: str):
        cancel_keyboard = [[{"text": "❌ Cancel Broadcast"}]]

        if mode == "with_button":
            self.admin_states[tg_id] = {
                "mode": "with_button",
                "step": "awaiting_button"
            }
            msg = (
                "🔗 <b>BROADCAST ANNOUNCEMENT WITH BUTTON</b>\n\n"
                "<b>Step 1/2:</b> Send the button label and URL separated by <code>|</code>\n\n"
                "<b>Format:</b>\n"
                "<code>Button Text | https://yourlink.com</code>\n\n"
                "<b>Examples:</b>\n"
                "• <code>🎮 Play and Win | webapp</code>\n"
                "• <code>📢 Join Channel | https://t.me/bingo0testchannel</code>\n\n"
                "<i>Type /cancel or tap Cancel to abort.</i>"
            )
        else:
            self.admin_states[tg_id] = {
                "mode": "simple",
                "step": "awaiting_content"
            }
            msg = (
                "📢 <b>BROADCAST ANNOUNCEMENT TO ALL USERS</b>\n\n"
                "Please send the announcement message now:\n"
                "• ✍️ <b>Plain text message</b>\n"
                "• 🖼️ <b>Photo (with or without text caption)</b>\n"
                "• 🎥 <b>Video (with or without text caption)</b>\n"
                "• 📁 <b>Document / File (with or without caption)</b>\n\n"
                "<i>Type /cancel or tap Cancel to abort.</i>"
            )

        self.send_payload(api_url, {
            "chat_id": chat_id,
            "text": msg,
            "parse_mode": "HTML",
            "reply_markup": {
                "keyboard": cancel_keyboard,
                "resize_keyboard": True
            }
        })

    def handle_admin_broadcast_flow(self, api_url: str, web_app_url: str, chat_id: int, tg_id: str, message: dict):
        state = self.admin_states.get(tg_id, {})
        step = state.get("step")
        mode = state.get("mode")
        raw_text = (message.get("text") or message.get("caption") or "").strip()

        # Cancellation check
        if raw_text.lower() in ("/cancel", "cancel", "❌ cancel broadcast", "❌ cancel"):
            if tg_id in self.admin_states:
                del self.admin_states[tg_id]
            admin_keyboard = [
                [{"text": "📢 Send Announcement"}],
                [{"text": "🔗 Send Announcement with Button"}]
            ]
            self.send_payload(api_url, {
                "chat_id": chat_id,
                "text": "❌ <b>Broadcast cancelled.</b>",
                "parse_mode": "HTML",
                "reply_markup": {
                    "keyboard": admin_keyboard,
                    "resize_keyboard": True
                }
            })
            return

        # STEP 1: Awaiting button definition
        if step == "awaiting_button":
            if not raw_text:
                self.send_message(api_url, chat_id, "⚠️ Please provide button text and link, e.g.:\n<code>Play and Win | webapp</code>")
                return

            if "|" in raw_text:
                parts = [p.strip() for p in raw_text.split("|", 1)]
            elif "\n" in raw_text:
                parts = [p.strip() for p in raw_text.split("\n", 1)]
            elif "," in raw_text:
                parts = [p.strip() for p in raw_text.split(",", 1)]
            else:
                parts = [raw_text.strip(), web_app_url]

            btn_text = parts[0]
            btn_url = parts[1] if len(parts) > 1 and parts[1] else web_app_url

            if btn_url.lower() in ("webapp", "app", "play", "game"):
                btn_url = web_app_url
            elif not (btn_url.startswith("http://") or btn_url.startswith("https://") or btn_url.startswith("tg://")):
                btn_url = "https://" + btn_url

            self.admin_states[tg_id] = {
                "step": "awaiting_content",
                "mode": "with_button",
                "btn_text": btn_text,
                "btn_url": btn_url
            }

            cancel_keyboard = [[{"text": "❌ Cancel Broadcast"}]]
            msg = (
                f"✅ <b>Inline Button Configured:</b>\n"
                f"• Label: <b>[{btn_text}]</b>\n"
                f"• URL: <code>{btn_url}</code>\n\n"
                f"<b>Step 2/2:</b> Now send the message or media to broadcast:\n"
                f"• ✍️ <b>Plain text</b>\n"
                f"• 🖼️ <b>Photo (with/without caption)</b>\n"
                f"• 🎥 <b>Video (with/without caption)</b>\n"
                f"• 📁 <b>Document/File (with/without caption)</b>\n\n"
                f"<i>Type /cancel or tap Cancel to abort.</i>"
            )
            self.send_payload(api_url, {
                "chat_id": chat_id,
                "text": msg,
                "parse_mode": "HTML",
                "reply_markup": {
                    "keyboard": cancel_keyboard,
                    "resize_keyboard": True
                }
            })
            return

        # STEP 2: Awaiting content and execute broadcast
        if step == "awaiting_content":
            media_type = "text"
            file_id = None
            caption = (message.get("caption") or message.get("text") or "").strip()

            if message.get("photo"):
                media_type = "photo"
                file_id = message["photo"][-1]["file_id"]
            elif message.get("video"):
                media_type = "video"
                file_id = message["video"]["file_id"]
            elif message.get("document"):
                media_type = "document"
                file_id = message["document"]["file_id"]
            elif message.get("text"):
                media_type = "text"
            else:
                self.send_message(api_url, chat_id, "⚠️ Unsupported format. Please send text, photo, video, or a document file.")
                return

            inline_keyboard = None
            if mode == "with_button":
                btn_text = state.get("btn_text", "Play and Win")
                btn_url = state.get("btn_url", web_app_url)
                if btn_url == web_app_url or "web_app" in btn_url.lower():
                    inline_keyboard = [[{"text": btn_text, "web_app": {"url": web_app_url}}]]
                else:
                    inline_keyboard = [[{"text": btn_text, "url": btn_url}]]

            self.execute_broadcast(api_url, chat_id, tg_id, media_type, file_id, caption, inline_keyboard, state)

    def execute_broadcast(self, api_url: str, chat_id: int, tg_id: str, media_type: str, file_id: Optional[str], text_content: str, inline_keyboard: Optional[list], state: dict):
        self.send_message(api_url, chat_id, "⏳ <i>Broadcasting message to all users... Please wait.</i>")

        users_qs = UserProfile.objects.exclude(telegram_id__isnull=True).exclude(telegram_id='')
        recipient_ids = list(users_qs.values_list('telegram_id', flat=True).distinct())

        success_count = 0
        fail_count = 0

        for uid in recipient_ids:
            try:
                clean_uid = str(uid).strip()
                if not clean_uid:
                    continue

                payload = {"chat_id": clean_uid}
                if inline_keyboard:
                    payload["reply_markup"] = {"inline_keyboard": inline_keyboard}

                endpoint = f"{api_url}/sendMessage"
                if media_type == "photo":
                    endpoint = f"{api_url}/sendPhoto"
                    payload["photo"] = file_id
                    if text_content:
                        payload["caption"] = text_content
                        payload["parse_mode"] = "HTML"
                elif media_type == "video":
                    endpoint = f"{api_url}/sendVideo"
                    payload["video"] = file_id
                    if text_content:
                        payload["caption"] = text_content
                        payload["parse_mode"] = "HTML"
                elif media_type == "document":
                    endpoint = f"{api_url}/sendDocument"
                    payload["document"] = file_id
                    if text_content:
                        payload["caption"] = text_content
                        payload["parse_mode"] = "HTML"
                else:
                    endpoint = f"{api_url}/sendMessage"
                    payload["text"] = text_content
                    payload["parse_mode"] = "HTML"

                res = requests.post(endpoint, json=payload, timeout=6)
                if res.status_code == 200:
                    success_count += 1
                elif res.status_code == 400 and ("can't parse entities" in res.text or "entity" in res.text.lower()):
                    # Retry without HTML parse mode if admin included unescaped HTML characters
                    payload.pop("parse_mode", None)
                    res2 = requests.post(endpoint, json=payload, timeout=6)
                    if res2.status_code == 200:
                        success_count += 1
                    else:
                        fail_count += 1
                else:
                    fail_count += 1

                time.sleep(0.04)

            except Exception:
                fail_count += 1

        if tg_id in self.admin_states:
            del self.admin_states[tg_id]

        admin_keyboard = [
            [{"text": "📢 Send Announcement"}],
            [{"text": "🔗 Send Announcement with Button"}]
        ]

        report = f"🎉 <b>BROADCAST COMPLETED!</b>\n\n"
        report += f"• <b>Total Targets:</b> {len(recipient_ids)}\n"
        report += f"• <b>Successfully Delivered:</b> {success_count} ✅\n"
        report += f"• <b>Failed / Blocked:</b> {fail_count} ❌\n"
        if inline_keyboard:
            report += f"• <b>Attached Button:</b> [{state.get('btn_text')}] ➔ {state.get('btn_url')}\n"

        self.send_payload(api_url, {
            "chat_id": chat_id,
            "text": report,
            "parse_mode": "HTML",
            "reply_markup": {
                "keyboard": admin_keyboard,
                "resize_keyboard": True
            }
        })

    def remove_user_keyboard(self, api_url: str, chat_id: int):
        """
        Cleanly removes persistent reply keyboard for normal users without clutter.
        """
        try:
            res = requests.post(f"{api_url}/sendMessage", json={
                "chat_id": chat_id,
                "text": "...",
                "reply_markup": {"remove_keyboard": True}
            }, timeout=3)
            if res.ok:
                mid = res.json().get("result", {}).get("message_id")
                if mid:
                    requests.post(f"{api_url}/deleteMessage", json={"chat_id": chat_id, "message_id": mid}, timeout=3)
        except Exception:
            pass

    def handle_callback_query(self, api_url: str, web_app_url: str, admin_ids: list, cb: dict):
        cb_id = cb.get("id")
        cb_data = cb.get("data", "")
        from_user = cb.get("from", {})
        tg_id = str(from_user.get("id"))
        username = from_user.get("username", "")
        first_name = from_user.get("first_name", "")
        last_name = from_user.get("last_name", "")
        chat_id = cb.get("message", {}).get("chat", {}).get("id")

        # Answer callback query immediately to stop Telegram loading spinner
        try:
            requests.post(f"{api_url}/answerCallbackQuery", json={"callback_query_id": cb_id}, timeout=4)
        except Exception:
            pass

        user, profile, _ = get_or_create_telegram_user(
            telegram_id=tg_id,
            username=username,
            first_name=first_name,
            last_name=last_name
        )
        is_admin = tg_id in admin_ids or profile.role == 'ADMIN' or user.is_staff

        if cb_data == "register_account":
            self.do_register(api_url, web_app_url, chat_id, tg_id, username, first_name, last_name, admin_ids)
        elif cb_data == "show_profile":
            self.cmd_profile(api_url, web_app_url, chat_id, user, profile, is_admin)
        elif cb_data == "show_wallet":
            self.cmd_wallet(api_url, web_app_url, chat_id, user)
        elif cb_data == "show_help":
            self.cmd_help(api_url, web_app_url, chat_id, is_admin)
        elif cb_data.startswith("app_dep_"):
            dep_id = cb_data.replace("app_dep_", "")
            if is_admin:
                self.cmd_approve_deposit(api_url, chat_id, user, dep_id)
            else:
                self.send_message(api_url, chat_id, "⛔ Restricted Access: Admin authorization required.")
        elif cb_data.startswith("rej_dep_"):
            dep_id = cb_data.replace("rej_dep_", "")
            if is_admin:
                self.cmd_reject_deposit(api_url, chat_id, user, dep_id)
            else:
                self.send_message(api_url, chat_id, "⛔ Restricted Access: Admin authorization required.")
        elif cb_data.startswith("app_wd_"):
            wd_id = cb_data.replace("app_wd_", "")
            if is_admin:
                self.cmd_approve_withdrawal(api_url, chat_id, user, wd_id)
            else:
                self.send_message(api_url, chat_id, "⛔ Restricted Access: Admin authorization required.")
        elif cb_data.startswith("rej_wd_"):
            wd_id = cb_data.replace("rej_wd_", "")
            if is_admin:
                self.cmd_reject_withdrawal(api_url, chat_id, user, wd_id)
            else:
                self.send_message(api_url, chat_id, "⛔ Restricted Access: Admin authorization required.")

    # =========================================================================
    # SMART COMMAND HANDLERS
    # =========================================================================
    def cmd_start(self, api_url: str, web_app_url: str, chat_id: int, tg_id: str, username: str, first_name: str, user, profile: UserProfile, is_admin: bool):
        channel_url = PlatformSetting.get_setting('TELEGRAM_CHANNEL_URL', getattr(settings, 'TELEGRAM_CHANNEL_URL', 'https://t.me/bingo0testchannel'))
        display_name = first_name or profile.telegram_first_name or username or user.username

        msg = (
            f"👋 <b>Welcome to AddisGigs Games, {display_name}!</b> 🎮\n\n"
            "Play real-time exciting games, compete with other players, and win real cash rewards & physical prizes!\n\n"
            "Tap <b>Play and Win</b> below to start playing right now, or join our official channel for announcements, winners, and giveaways!"
        )

        inline_keyboard = [
            [
                {
                    "text": "🎮 Play and Win",
                    "web_app": {"url": web_app_url}
                }
            ],
            [
                {
                    "text": "📢 Join Our Telegram Channel",
                    "url": channel_url
                }
            ]
        ]

        if is_admin:
            # 1. Send start message with inline buttons
            self.send_payload(api_url, {
                "chat_id": chat_id,
                "text": msg,
                "parse_mode": "HTML",
                "reply_markup": {"inline_keyboard": inline_keyboard}
            })
            # 2. Present admin broadcast keyboard
            admin_keyboard = [
                [{"text": "📢 Send Announcement"}],
                [{"text": "🔗 Send Announcement with Button"}]
            ]
            self.send_payload(api_url, {
                "chat_id": chat_id,
                "text": "👑 <b>Admin Controls Active:</b> Use the buttons below to broadcast announcements to all users.",
                "parse_mode": "HTML",
                "reply_markup": {
                    "keyboard": admin_keyboard,
                    "resize_keyboard": True
                }
            })
        else:
            # Normal user: remove any persistent keyboard, send only the 2 inline buttons
            self.remove_user_keyboard(api_url, chat_id)
            self.send_payload(api_url, {
                "chat_id": chat_id,
                "text": msg,
                "parse_mode": "HTML",
                "reply_markup": {"inline_keyboard": inline_keyboard}
            })

    def do_register(self, api_url: str, web_app_url: str, chat_id: int, tg_id: str, username: str, first_name: str, last_name: str, admin_ids: list):
        try:
            user, profile, _ = get_or_create_telegram_user(
                telegram_id=tg_id,
                username=username,
                first_name=first_name,
                last_name=last_name
            )
            is_admin = tg_id in admin_ids or profile.role == 'ADMIN'
            display_name = first_name or profile.telegram_first_name or username or user.username
            channel_url = PlatformSetting.get_setting('TELEGRAM_CHANNEL_URL', getattr(settings, 'TELEGRAM_CHANNEL_URL', 'https://t.me/bingo0testchannel'))

            msg = (
                f"🎉 <b>ACCOUNT REGISTERED SUCCESSFULLY!</b>\n\n"
                f"Welcome to AddisGigs Games, <b>{display_name}</b>!\n"
                f"Your account and ETB wallet are ready.\n\n"
                f"Tap <b>Play and Win</b> below to start playing right now, or join our official channel for announcements:"
            )

            inline_keyboard = [
                [
                    {
                        "text": "🎮 Play and Win",
                        "web_app": {"url": web_app_url}
                    }
                ],
                [
                    {
                        "text": "📢 Join Our Telegram Channel",
                        "url": channel_url
                    }
                ]
            ]

            if is_admin:
                self.send_payload(api_url, {
                    "chat_id": chat_id,
                    "text": msg,
                    "parse_mode": "HTML",
                    "reply_markup": {"inline_keyboard": inline_keyboard}
                })
                admin_keyboard = [
                    [{"text": "📢 Send Announcement"}],
                    [{"text": "🔗 Send Announcement with Button"}]
                ]
                self.send_payload(api_url, {
                    "chat_id": chat_id,
                    "text": "👑 <b>Admin Controls Active:</b>",
                    "parse_mode": "HTML",
                    "reply_markup": {"keyboard": admin_keyboard, "resize_keyboard": True}
                })
            else:
                self.remove_user_keyboard(api_url, chat_id)
                self.send_payload(api_url, {
                    "chat_id": chat_id,
                    "text": msg,
                    "parse_mode": "HTML",
                    "reply_markup": {"inline_keyboard": inline_keyboard}
                })

        except Exception as e:
            self.send_message(api_url, chat_id, f"❌ Registration error: {str(e)}")

    def cmd_profile(self, api_url: str, web_app_url: str, chat_id: int, user, profile: UserProfile, is_admin: bool):
        stats = AuthService.get_user_stats(user)
        wallet = WalletService.get_or_create_wallet(user)

        msg = f"👤 <b>ADDISGIGS PLAYER PROFILE</b>\n\n"
        msg += f"• <b>Name:</b> {user.first_name or profile.telegram_first_name or 'Player'}\n"
        msg += f"• <b>Username:</b> @{profile.telegram_username or user.username}\n"
        msg += f"• <b>Telegram ID:</b> <code>{profile.telegram_id or chat_id}</code>\n"
        msg += f"• <b>Account Status:</b> {profile.account_status} ✅\n"
        msg += f"• <b>Role:</b> {profile.role}\n"
        msg += f"• <b>Available Balance:</b> {wallet.available_balance} ETB\n"
        msg += f"• <b>Reserved Balance:</b> {wallet.reserved_balance} ETB\n"
        msg += f"• <b>Games Joined:</b> {stats.get('games_played', 0)}\n"
        msg += f"• <b>Total Wins:</b> {stats.get('games_won', 0)}\n"
        msg += f"• <b>Win Rate:</b> {stats.get('win_rate', 0)}%\n"

        inline_keyboard = [
            [
                {
                    "text": "🎮 Launch AddisGigs Mini App",
                    "web_app": {"url": web_app_url}
                }
            ],
            [
                {"text": "💰 Wallet & Balance", "callback_data": "show_wallet"}
            ]
        ]
        self.send_clean_message(api_url, chat_id, msg, inline_keyboard)

    def cmd_wallet(self, api_url: str, web_app_url: str, chat_id: int, user):
        wallet = WalletService.get_or_create_wallet(user)
        telebirr_acc = PlatformSetting.get_setting('PAYMENT_TELEBIRR_ACCOUNT', getattr(settings, 'PAYMENT_TELEBIRR_ACCOUNT', '+251963659350'))
        telebirr_name = PlatformSetting.get_setting('PAYMENT_TELEBIRR_ACCOUNT_NAME', getattr(settings, 'PAYMENT_TELEBIRR_ACCOUNT_NAME', getattr(settings, 'PAYMENT_ACCOUNT_NAME', 'Beiment Melese')))
        cbe_acc = PlatformSetting.get_setting('PAYMENT_CBE_ACCOUNT', getattr(settings, 'PAYMENT_CBE_ACCOUNT', '1000723053718'))
        cbe_name = PlatformSetting.get_setting('PAYMENT_CBE_ACCOUNT_NAME', getattr(settings, 'PAYMENT_CBE_ACCOUNT_NAME', getattr(settings, 'PAYMENT_ACCOUNT_NAME', 'Beiment Melese')))

        msg = f"💰 <b>ADDISGIGS WALLET & FUNDS</b>\n\n"
        msg += f"• <b>Available Balance:</b> {wallet.available_balance} ETB\n"
        msg += f"• <b>Reserved Balance:</b> {wallet.reserved_balance} ETB\n"
        msg += f"• <b>Total Balance:</b> {wallet.balance} ETB\n\n"
        msg += f"💳 <b>Deposit Payment Accounts:</b>\n"
        msg += f"• <b>Telebirr:</b> <code>{telebirr_acc}</code> ({telebirr_name})\n"
        msg += f"• <b>CBE Bank:</b> <code>{cbe_acc}</code> ({cbe_name})\n\n"
        msg += "Open the Mini App to submit instant deposit receipts or request withdrawals."

        inline_keyboard = [
            [
                {
                    "text": "🎮 Open Wallet in Mini App",
                    "web_app": {"url": web_app_url}
                }
            ]
        ]
        self.send_clean_message(api_url, chat_id, msg, inline_keyboard)

    def cmd_help(self, api_url: str, web_app_url: str, chat_id: int, is_admin: bool):
        msg = "ℹ️ <b>ADDISGIGS GAMES HELP & SUPPORT</b>\n\n"
        msg += "<b>Standard Commands:</b>\n"
        msg += "• /start - Welcome & Mini App Launcher\n"
        msg += "• /profile - Profile details & Win/Loss statistics\n"
        msg += "• /wallet - Check available ETB balance & payment accounts\n"
        msg += "• /register - Register Telegram ID account\n"
        msg += "• /help - Support and command list\n\n"

        if is_admin:
            msg += "<b>👑 Admin Commands (Restricted):</b>\n"
            msg += "• /admin - View Admin Control Dashboard\n"
            msg += "• /pending_deposits - List pending deposit requests\n"
            msg += "• /pending_withdrawals - List pending withdrawal requests\n"
            msg += "• /approve_deposit &lt;id&gt; - Approve deposit\n"
            msg += "• /reject_deposit &lt;id&gt; - Reject deposit\n"
            msg += "• /approve_withdrawal &lt;id&gt; - Approve withdrawal\n"
            msg += "• /reject_withdrawal &lt;id&gt; - Reject withdrawal\n"

        inline_keyboard = [
            [
                {
                    "text": "🎮 Launch AddisGigs Mini App",
                    "web_app": {"url": web_app_url}
                }
            ]
        ]
        self.send_clean_message(api_url, chat_id, msg, inline_keyboard)

    def cmd_admin_panel(self, api_url: str, chat_id: int):
        pending_deps = PaymentSubmission.objects.filter(status='PENDING').count()
        pending_wds = WithdrawalRequest.objects.filter(status='PENDING').count()
        total_games = Game.objects.count()

        msg = "⚡ <b>AddisGigs Admin Control Dashboard</b> 👑\n\n"
        msg += f"• <b>Pending Deposit Receipts:</b> {pending_deps}\n"
        msg += f"• <b>Pending Withdrawals:</b> {pending_wds}\n"
        msg += f"• <b>Total Competitions:</b> {total_games}\n\n"
        msg += "Use /pending_deposits or /pending_withdrawals to review requests."

        self.send_message(api_url, chat_id, msg)

    def cmd_list_deposits(self, api_url: str, chat_id: int):
        pending = PaymentSubmission.objects.filter(status='PENDING').order_by('-submitted_at')[:10]
        if not pending.exists():
            self.send_message(api_url, chat_id, "✅ No pending deposits at this time.")
            return

        for dep in pending:
            msg = f"📥 <b>Deposit Request #{dep.id}</b>\n"
            msg += f"• User: {dep.user.username}\n"
            msg += f"• Amount: {dep.amount} ETB\n"
            msg += f"• Method: {dep.payment_method} ({dep.bank.upper()})\n"
            msg += f"• Tx ID: <code>{dep.transaction_id}</code>\n\n"
            msg += f"Actions: /approve_deposit {dep.id} | /reject_deposit {dep.id}"

            inline_kb = [
                [
                    {"text": "✅ Approve", "callback_data": f"app_dep_{dep.id}"},
                    {"text": "❌ Reject", "callback_data": f"rej_dep_{dep.id}"}
                ]
            ]
            payload = {
                "chat_id": chat_id,
                "text": msg,
                "parse_mode": "HTML",
                "reply_markup": {"inline_keyboard": inline_kb}
            }
            self.send_payload(api_url, payload)

    def cmd_list_withdrawals(self, api_url: str, chat_id: int):
        pending = WithdrawalRequest.objects.filter(status='PENDING').order_by('-submitted_at')[:10]
        if not pending.exists():
            self.send_message(api_url, chat_id, "✅ No pending withdrawals at this time.")
            return

        for wd in pending:
            msg = f"💸 <b>Withdrawal Request #{wd.id}</b>\n"
            msg += f"• User: {wd.user.username}\n"
            msg += f"• Amount: {wd.amount} ETB\n"
            msg += f"• Method: {wd.withdrawal_method}\n"
            msg += f"• Account: {wd.account_number} ({wd.account_name})\n\n"
            msg += f"Actions: /approve_withdrawal {wd.id} | /reject_withdrawal {wd.id}"

            inline_kb = [
                [
                    {"text": "✅ Approve", "callback_data": f"app_wd_{wd.id}"},
                    {"text": "❌ Reject", "callback_data": f"rej_wd_{wd.id}"}
                ]
            ]
            payload = {
                "chat_id": chat_id,
                "text": msg,
                "parse_mode": "HTML",
                "reply_markup": {"inline_keyboard": inline_kb}
            }
            self.send_payload(api_url, payload)

    def cmd_approve_deposit(self, api_url: str, chat_id: int, admin_user, dep_id: Optional[str]):
        if not dep_id or not dep_id.isdigit():
            self.send_message(api_url, chat_id, "⚠️ Usage: /approve_deposit <id>")
            return
        ok, msg, _ = PaymentService.approve_deposit(int(dep_id), admin_user, "Approved via Telegram Bot")
        prefix = "✅" if ok else "❌"
        self.send_message(api_url, chat_id, f"{prefix} {msg}")

    def cmd_reject_deposit(self, api_url: str, chat_id: int, admin_user, dep_id: Optional[str]):
        if not dep_id or not dep_id.isdigit():
            self.send_message(api_url, chat_id, "⚠️ Usage: /reject_deposit <id>")
            return
        ok, msg, _ = PaymentService.reject_deposit(int(dep_id), admin_user, "Rejected via Telegram Bot")
        prefix = "✅" if ok else "❌"
        self.send_message(api_url, chat_id, f"{prefix} {msg}")

    def cmd_approve_withdrawal(self, api_url: str, chat_id: int, admin_user, wd_id: Optional[str]):
        if not wd_id or not wd_id.isdigit():
            self.send_message(api_url, chat_id, "⚠️ Usage: /approve_withdrawal <id>")
            return
        ok, msg, _ = WithdrawalService.approve_withdrawal(int(wd_id), admin_user, "Approved via Telegram Bot")
        prefix = "✅" if ok else "❌"
        self.send_message(api_url, chat_id, f"{prefix} {msg}")

    def cmd_reject_withdrawal(self, api_url: str, chat_id: int, admin_user, wd_id: Optional[str]):
        if not wd_id or not wd_id.isdigit():
            self.send_message(api_url, chat_id, "⚠️ Usage: /reject_withdrawal <id>")
            return
        ok, msg, _ = WithdrawalService.reject_withdrawal(int(wd_id), admin_user, "Rejected via Telegram Bot")
        prefix = "✅" if ok else "❌"
        self.send_message(api_url, chat_id, f"{prefix} {msg}")

    # =========================================================================
    # TELEGRAM BOT MESSAGING UTILITIES
    # =========================================================================
    def send_message(self, api_url: str, chat_id: int, text: str):
        payload = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML"
        }
        self.send_payload(api_url, payload)

    def send_clean_message(self, api_url: str, chat_id: int, text: str, inline_keyboard: Optional[list] = None, persistent_keyboard: Optional[list] = None):
        """
        Sends a response message containing inline keyboard buttons (e.g. WebApp launch)
        and updates persistent reply keyboard if provided without violating Telegram API markup constraints.
        """
        if inline_keyboard:
            payload = {
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "HTML",
                "reply_markup": {
                    "inline_keyboard": inline_keyboard
                }
            }
            self.send_payload(api_url, payload)

            if persistent_keyboard:
                formatted_keyboard = []
                for row in persistent_keyboard:
                    formatted_row = []
                    for item in row:
                        if isinstance(item, dict):
                            formatted_row.append(item)
                        else:
                            formatted_row.append({"text": str(item)})
                    formatted_keyboard.append(formatted_row)

                menu_payload = {
                    "chat_id": chat_id,
                    "text": "📱 <i>Quick menu updated below:</i>",
                    "parse_mode": "HTML",
                    "reply_markup": {
                        "keyboard": formatted_keyboard,
                        "resize_keyboard": True
                    }
                }
                self.send_payload(api_url, menu_payload)

        elif persistent_keyboard:
            formatted_keyboard = []
            for row in persistent_keyboard:
                formatted_row = []
                for item in row:
                    if isinstance(item, dict):
                        formatted_row.append(item)
                    else:
                        formatted_row.append({"text": str(item)})
                formatted_keyboard.append(formatted_row)

            payload = {
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "HTML",
                "reply_markup": {
                    "keyboard": formatted_keyboard,
                    "resize_keyboard": True
                }
            }
            self.send_payload(api_url, payload)

        else:
            self.send_message(api_url, chat_id, text)

    def send_payload(self, api_url: str, payload: dict):
        try:
            res = requests.post(f"{api_url}/sendMessage", json=payload, timeout=8)
            if res.status_code != 200:
                self.stdout.write(self.style.ERROR(f"❌ Telegram API Error ({res.status_code}): {res.text}"))
                
                # Auto-fallback if web_app URL was rejected by Telegram API (e.g. invalid localhost domain)
                if res.status_code == 400 and ("BUTTON_URL_INVALID" in res.text or "WEB_APP" in res.text or "url" in res.text.lower()):
                    self.stdout.write(self.style.WARNING("🔄 Retrying payload with fallback URL button..."))
                    fallback_payload = json.loads(json.dumps(payload))
                    if "reply_markup" in fallback_payload and "inline_keyboard" in fallback_payload["reply_markup"]:
                        for row in fallback_payload["reply_markup"]["inline_keyboard"]:
                            for btn in row:
                                if "web_app" in btn:
                                    wa_url = btn["web_app"].get("url", "https://addisgigs-game.vercel.app")
                                    del btn["web_app"]
                                    btn["url"] = wa_url
                    res2 = requests.post(f"{api_url}/sendMessage", json=fallback_payload, timeout=8)
                    if res2.status_code == 200:
                        self.stdout.write(self.style.SUCCESS("✅ Payload sent successfully with fallback URL button."))
        except Exception as err:
            self.stdout.write(self.style.ERROR(f"❌ Failed to send Telegram payload: {err}"))
