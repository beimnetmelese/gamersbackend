from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from decimal import Decimal

class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True)
    icon = models.CharField(max_length=50, default='package')
    description = models.TextField(blank=True, default='')

    def __str__(self):
        return self.name


class UserProfile(models.Model):
    ROLE_CHOICES = [
        ('USER', 'User'),
        ('SELLER', 'Seller'),
        ('ADMIN', 'Admin'),
    ]
    STATUS_CHOICES = [
        ('ACTIVE', 'Active'),
        ('SUSPENDED', 'Suspended'),
        ('BANNED', 'Banned'),
    ]
    
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='USER')
    account_status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='ACTIVE')
    phone_number = models.CharField(max_length=30, blank=True, default='')
    bio = models.TextField(blank=True, default='')
    avatar_url = models.URLField(blank=True, default='')
    
    # Telegram Integration & Authentication Fields
    telegram_id = models.CharField(max_length=100, unique=True, null=True, blank=True, db_index=True, help_text="Unique Telegram User ID")
    telegram_username = models.CharField(max_length=150, blank=True, default='', help_text="Telegram @username")
    telegram_first_name = models.CharField(max_length=150, blank=True, default='', help_text="Telegram user first name")
    telegram_chat_id = models.CharField(max_length=100, blank=True, default='', help_text="Optional Telegram Chat ID for notification mirroring")
    
    # Preferences & Settings
    notification_preferences = models.JSONField(default=dict, blank=True, help_text="Email and In-App notification preferences")
    privacy_settings = models.JSONField(default=dict, blank=True, help_text="Profile visibility and activity settings")
    language = models.CharField(max_length=10, default='en')
    ban_reason = models.TextField(blank=True, default='', help_text="Reason for suspension or ban")
    banned_at = models.DateTimeField(null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} ({self.role})"


class SellerProfile(models.Model):
    STATUS_CHOICES = [
        ('PENDING', 'Pending Verification'),
        ('VERIFIED', 'Verified'),
        ('SUSPENDED', 'Suspended'),
        ('REJECTED', 'Rejected'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='seller_profile')
    business_name = models.CharField(max_length=150)
    description = models.TextField(blank=True, default='')
    phone_number = models.CharField(max_length=30)
    address = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    created_at = models.DateTimeField(auto_now_add=True)
    verified_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.business_name} [{self.status}]"


class Product(models.Model):
    APPROVAL_CHOICES = [
        ('PENDING', 'Pending'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
    ]
    CONDITION_CHOICES = [
        ('NEW', 'Brand New'),
        ('REFURBISHED', 'Refurbished'),
        ('USED', 'Used - Excellent'),
    ]

    seller = models.ForeignKey(SellerProfile, on_delete=models.CASCADE, related_name='products')
    title = models.CharField(max_length=200)
    category = models.CharField(max_length=100, default='Electronics')
    description = models.TextField()
    image_url = models.TextField(blank=True, default='')
    condition = models.CharField(max_length=30, choices=CONDITION_CHOICES, default='NEW')
    estimated_value = models.DecimalField(max_digits=12, decimal_places=2)
    location = models.CharField(max_length=100, default='Addis Ababa')
    approval_status = models.CharField(max_length=20, choices=APPROVAL_CHOICES, default='PENDING')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title


class Game(models.Model):
    GAME_TYPES = [
        ('TREASURE_BOX', 'Treasure Box'),
        ('LOWEST_UNIQUE', 'Lowest Unique Number'),
        ('HIGHEST_CARD', 'Highest Unique Card'),
        ('SECRET_NUMBER', 'Secret Number'),
        ('PREDICTION', 'Prediction Challenge'),
        ('PRECISION_TIMER', 'Precision Timer'),
        ('HEAD_TO_HEAD', 'Head-to-Head'),
        ('TOURNAMENT', 'Tournament'),
    ]
    STATUS_CHOICES = [
        ('DRAFT', 'Draft'),
        ('PENDING_APPROVAL', 'Pending Approval'),
        ('APPROVED', 'Approved'),
        ('ACTIVE', 'Active'),
        ('COMPLETED', 'Completed'),
        ('CANCELLED', 'Cancelled'),
        ('REFUNDED', 'Refunded'),
        ('REJECTED', 'Rejected'),
    ]

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='games')
    seller = models.ForeignKey(SellerProfile, on_delete=models.CASCADE, related_name='games')
    title = models.CharField(max_length=200)
    game_type = models.CharField(max_length=30, choices=GAME_TYPES)
    entry_fee = models.DecimalField(max_digits=10, decimal_places=2)
    max_participants = models.IntegerField(default=100)
    total_boxes = models.IntegerField(default=100, help_text="Total available boxes for Treasure Box")
    duration_minutes = models.IntegerField(default=120)
    
    # Discovery & Popularity metadata
    views_count = models.IntegerField(default=0)
    is_featured = models.BooleanField(default=False)
    is_recommended = models.BooleanField(default=False)
    question_prompt = models.CharField(max_length=255, blank=True, null=True, help_text="Prompt for prediction or trivia games")
    bracket_data = models.JSONField(blank=True, null=True, help_text="Tournament or Head-to-Head bracket data")
    target_time_sec = models.DecimalField(max_digits=6, decimal_places=3, default=Decimal('10.000'), help_text="Custom target time in seconds for Precision Timer challenge")

    # Target answer/secret value (stored securely on backend)
    secret_target = models.CharField(max_length=255, blank=True, null=True, help_text="Secret target number, prediction answer, or target time in ms")
    
    rules_description = models.TextField()
    rejection_reason = models.TextField(blank=True, default='')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='DRAFT')
    
    created_at = models.DateTimeField(auto_now_add=True)
    start_time = models.DateTimeField(null=True, blank=True)
    end_time = models.DateTimeField(null=True, blank=True)

    def is_bidding_ended(self):
        from datetime import timedelta
        now = timezone.now()
        if self.end_time and now >= self.end_time:
            return True
        if self.created_at and self.duration_minutes:
            timer_end = self.created_at + timedelta(minutes=self.duration_minutes)
            if now >= timer_end:
                return True
        if self.max_participants > 0 and self.participants.count() >= self.max_participants:
            return True
        return False

    def __str__(self):
        return f"{self.title} ({self.get_game_type_display()}) - {self.status}"


class GameParticipant(models.Model):
    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name='participants')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='game_entries')
    
    # Participant selections depending on game type
    selected_box = models.IntegerField(null=True, blank=True)
    selected_number = models.IntegerField(null=True, blank=True)
    selected_card = models.CharField(max_length=20, null=True, blank=True)
    prediction_answer = models.FloatField(null=True, blank=True)
    timer_delta_ms = models.IntegerField(null=True, blank=True)
    h2h_choice = models.CharField(max_length=100, null=True, blank=True)
    tournament_slot = models.IntegerField(null=True, blank=True)
    
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [('game', 'selected_box')]

    def __str__(self):
        return f"{self.user.username} in {self.game.title}"


class GameResult(models.Model):
    game = models.OneToOneField(Game, on_delete=models.CASCADE, related_name='result')
    winner = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='wins')
    winning_value = models.CharField(max_length=255, blank=True, default='')
    total_participants = models.IntegerField(default=0)
    calculated_at = models.DateTimeField(auto_now_add=True)
    resolution_notes = models.TextField(blank=True, default='')

    def __str__(self):
        return f"Result for {self.game.title}: Winner is {self.winner.username if self.winner else 'None'}"


class Favorite(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='favorites')
    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name='favorited_by')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [('user', 'game')]

    def __str__(self):
        return f"{self.user.username} favorited {self.game.title}"


class Wallet(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='wallet')
    balance = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    reserved_balance = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'), help_text="Funds reserved for pending withdrawals")
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def available_balance(self) -> Decimal:
        return max(Decimal('0.00'), self.balance - self.reserved_balance)

    def __str__(self):
        return f"{self.user.username}'s Wallet: Balance {self.balance} ETB (Avail: {self.available_balance} ETB)"


class PaymentSubmission(models.Model):
    STATUS_CHOICES = [
        ('PENDING', 'Pending Verification'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
        ('REFUNDED', 'Refunded'),
    ]
    BANK_CHOICES = [
        ('cbe', 'Commercial Bank of Ethiopia'),
        ('telebirr', 'Telebirr'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='payment_submissions')
    payment_method = models.CharField(max_length=50) # Commercial Bank of Ethiopia (CBE) or Telebirr
    bank = models.CharField(max_length=20, choices=BANK_CHOICES, default='cbe')
    transaction_id = models.CharField(max_length=100, unique=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    proof_image = models.ImageField(upload_to='payment_proofs/', null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    admin_note = models.TextField(blank=True, default='')
    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Deposit Tx {self.transaction_id} ({self.amount} ETB) - {self.status}"


class PaymentVerificationLog(models.Model):
    BANK_CHOICES = [
        ('cbe', 'Commercial Bank of Ethiopia'),
        ('telebirr', 'Telebirr'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='verification_logs', null=True, blank=True)
    submission = models.ForeignKey(PaymentSubmission, on_delete=models.SET_NULL, null=True, blank=True, related_name='verification_logs')
    bank = models.CharField(max_length=20, choices=BANK_CHOICES, default='cbe', db_index=True)
    reference_id = models.CharField(max_length=100, db_index=True)
    requested_amount = models.DecimalField(max_digits=12, decimal_places=2)
    verified_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=10, default='ETB')
    reference_verified = models.BooleanField(default=False)
    amount_verified = models.BooleanField(default=False)
    receiver_verified = models.BooleanField(default=False)
    is_verified = models.BooleanField(default=False)
    status = models.CharField(max_length=50, null=True, blank=True)
    error_message = models.TextField(blank=True, default='')
    receipt_data = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Payment Verification Log'
        verbose_name_plural = 'Payment Verification Logs'

    def __str__(self):
        return f"[{self.bank.upper()}] {self.reference_id} - Verified: {self.is_verified}"


class WithdrawalRequest(models.Model):
    STATUS_CHOICES = [
        ('PENDING', 'Pending Verification'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
        ('CANCELLED', 'Cancelled'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='withdrawal_requests')
    wallet = models.ForeignKey(Wallet, on_delete=models.CASCADE, related_name='withdrawal_requests')
    withdrawal_method = models.CharField(max_length=50) # Telebirr, CBE Birr, Bank Transfer, Awash Birr
    account_number = models.CharField(max_length=100)
    account_name = models.CharField(max_length=150, blank=True, default='')
    phone_number = models.CharField(max_length=30, blank=True, default='')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    transaction_id = models.CharField(max_length=100, unique=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    admin_note = models.TextField(blank=True, default='')
    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Withdrawal {self.transaction_id} ({self.amount} ETB) - {self.status}"


class WalletTransaction(models.Model):
    TYPE_CHOICES = [
        ('DEPOSIT', 'Deposit'),
        ('GAME_ENTRY', 'Game Entry Fee'),
        ('REFUND', 'Refund'),
        ('WITHDRAWAL', 'Withdrawal'),
        ('REWARD', 'Reward / Prize'),
    ]
    DIRECTION_CHOICES = [
        ('CREDIT', 'Credit'),
        ('DEBIT', 'Debit'),
    ]
    STATUS_CHOICES = [
        ('COMPLETED', 'Completed'),
        ('PENDING', 'Pending'),
        ('REJECTED', 'Rejected'),
        ('CANCELLED', 'Cancelled'),
    ]
    
    wallet = models.ForeignKey(Wallet, on_delete=models.CASCADE, related_name='transactions')
    transaction_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    direction = models.CharField(max_length=10, choices=DIRECTION_CHOICES, default='CREDIT')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='COMPLETED')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reference_id = models.CharField(max_length=100, blank=True, default='')
    note = models.CharField(max_length=255, blank=True, default='')
    
    # Relationships for full financial traceability
    related_deposit = models.ForeignKey(PaymentSubmission, on_delete=models.SET_NULL, null=True, blank=True, related_name='wallet_transactions')
    related_withdrawal = models.ForeignKey(WithdrawalRequest, on_delete=models.SET_NULL, null=True, blank=True, related_name='wallet_transactions')
    related_game = models.ForeignKey(Game, on_delete=models.SET_NULL, null=True, blank=True, related_name='wallet_transactions')

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.transaction_type} ({self.direction}) {self.amount} ETB for {self.wallet.user.username}"


class ProductDelivery(models.Model):
    STATUS_CHOICES = [
        ('PREPARING', 'Preparing Package'),
        ('SHIPPED', 'Shipped'),
        ('OUT_FOR_DELIVERY', 'Out for Delivery'),
        ('DELIVERED', 'Delivered'),
        ('CONFIRMED', 'Confirmed Received'),
    ]

    game_result = models.OneToOneField(GameResult, on_delete=models.CASCADE, related_name='delivery')
    winner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='deliveries')
    seller = models.ForeignKey(SellerProfile, on_delete=models.CASCADE, related_name='deliveries')
    delivery_address = models.TextField()
    phone_number = models.CharField(max_length=30)
    tracking_code = models.CharField(max_length=100, blank=True, default='')
    status = models.CharField(max_length=25, choices=STATUS_CHOICES, default='PREPARING')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Delivery for {self.game_result.game.title} [{self.status}]"


class Notification(models.Model):
    EVENT_CHOICES = [
        ('DEPOSIT', 'Deposit'),
        ('WITHDRAWAL', 'Withdrawal'),
        ('GAME_EVENT', 'Game Event'),
        ('GAME_WIN', 'Game Win'),
        ('GAME_LOSS', 'Game Loss'),
        ('REFUND', 'Refund'),
        ('SYSTEM', 'System Announcement'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=150)
    message = models.TextField()
    event_type = models.CharField(max_length=50, choices=EVENT_CHOICES, default='SYSTEM')
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Notification to {self.user.username}: {self.title}"


class AuditLog(models.Model):
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='audit_actions')
    action = models.CharField(max_length=100)
    target_model = models.CharField(max_length=100)
    details = models.TextField()
    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Audit: {self.action} by {self.actor.username if self.actor else 'System'}"


class SellerRating(models.Model):
    seller = models.ForeignKey(SellerProfile, on_delete=models.CASCADE, related_name='ratings')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='seller_ratings')
    game = models.ForeignKey(Game, on_delete=models.SET_NULL, null=True, blank=True, related_name='seller_ratings')
    rating = models.PositiveSmallIntegerField(default=5)
    review = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        unique_together = [('seller', 'user', 'game')]

    def __str__(self):
        return f"{self.user.username} rated {self.seller.business_name}: {self.rating}★"


class Report(models.Model):
    TARGET_TYPE_CHOICES = [
        ('USER', 'User'),
        ('SELLER', 'Seller'),
        ('GAME', 'Game'),
        ('PRODUCT', 'Product'),
    ]
    CATEGORY_CHOICES = [
        ('SCAM', 'Fraud or Scam'),
        ('MISLEADING', 'Misleading Details'),
        ('INAPPROPRIATE', 'Inappropriate Content'),
        ('NON_DELIVERY', 'Non-Delivery of Product'),
        ('OTHER', 'Other'),
    ]
    STATUS_CHOICES = [
        ('PENDING', 'Pending Review'),
        ('INVESTIGATING', 'Under Investigation'),
        ('RESOLVED', 'Resolved'),
        ('DISMISSED', 'Dismissed'),
    ]

    reporter = models.ForeignKey(User, on_delete=models.CASCADE, related_name='filed_reports')
    target_type = models.CharField(max_length=30, choices=TARGET_TYPE_CHOICES)
    target_id = models.PositiveIntegerField()
    target_label = models.CharField(max_length=200, blank=True, default='')
    category = models.CharField(max_length=50, choices=CATEGORY_CHOICES, default='OTHER')
    reason = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    moderator = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='resolved_reports')
    resolution_note = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Report #{self.id} [{self.target_type}] by {self.reporter.username} - {self.status}"


class PlatformSetting(models.Model):
    key = models.CharField(max_length=100, unique=True)
    value = models.TextField()
    description = models.CharField(max_length=255, blank=True, default='')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['key']

    def __str__(self):
        return f"{self.key} = {self.value}"

    @classmethod
    def get_setting(cls, key: str, default: str = "") -> str:
        # Direct match
        obj = cls.objects.filter(key=key).first()
        if obj and obj.value is not None:
            return obj.value
        # Case-insensitive match
        obj = cls.objects.filter(key__iexact=key).first()
        if obj and obj.value is not None:
            return obj.value
        # Common aliases mapping between frontend form fields and DB keys
        aliases = {
            'platform_commission_percent': 'PLATFORM_COMMISSION_PERCENT',
            'PLATFORM_COMMISSION_PERCENT': 'platform_commission_percent',
            'minimum_deposit_etb': 'MIN_DEPOSIT_ETB',
            'MIN_DEPOSIT_ETB': 'minimum_deposit_etb',
            'minimum_withdrawal_etb': 'MIN_WITHDRAWAL_ETB',
            'MIN_WITHDRAWAL_ETB': 'minimum_withdrawal_etb',
            'maximum_withdrawal_etb': 'MAX_WITHDRAWAL_ETB',
            'MAX_WITHDRAWAL_ETB': 'maximum_withdrawal_etb',
            'auto_approve_products': 'AUTO_APPROVE_VERIFIED_SELLERS_PRODUCTS',
            'AUTO_APPROVE_VERIFIED_SELLERS_PRODUCTS': 'auto_approve_products',
            'support_email': 'SUPPORT_EMAIL',
            'SUPPORT_EMAIL': 'support_email',
            'support_phone': 'SUPPORT_PHONE',
            'SUPPORT_PHONE': 'support_phone',
        }
        alt_key = aliases.get(key)
        if alt_key:
            alt_obj = cls.objects.filter(key__iexact=alt_key).first()
            if alt_obj and alt_obj.value is not None:
                return alt_obj.value
        return default


class PlatformExpense(models.Model):
    CATEGORY_CHOICES = [
        ('SERVER', 'Server & Hosting'),
        ('MARKETING', 'Marketing & Ads'),
        ('PRIZE', 'Prizes & Product Sourcing'),
        ('PAYMENT_FEES', 'Payment Gateway & Bank Fees'),
        ('SALARY', 'Operations & Salaries'),
        ('LEGAL', 'Legal & Compliance'),
        ('OTHER', 'Other Expenses'),
    ]

    title = models.CharField(max_length=200)
    category = models.CharField(max_length=50, choices=CATEGORY_CHOICES, default='OTHER')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    expense_date = models.DateField(default=timezone.now)
    notes = models.TextField(blank=True, default='')
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='recorded_expenses')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-expense_date', '-created_at']

    def __str__(self):
        return f"{self.title} - {self.amount} ETB ({self.expense_date})"


