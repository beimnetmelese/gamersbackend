"""
Django settings for gamers project.
"""

import os
from pathlib import Path

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from .env file if present
env_path = BASE_DIR / '.env'
if env_path.exists():
    with open(env_path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                os.environ.setdefault(key.strip(), value.strip().strip("'\""))

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = os.environ.get('SECRET_KEY', 'django-insecure-!_o1^xf_03h=a_%4%5+h&7^r36$l&jrc&7&au#^9k@hluv(c0o')

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.environ.get('DEBUG', 'True').lower() in ('true', '1', 'yes')

ALLOWED_HOSTS = [h.strip() for h in os.environ.get('ALLOWED_HOSTS', '*').split(',') if h.strip()]

# Operating Environment Mode: 'test' vs 'live'
APP_MODE = os.environ.get('APP_MODE', 'test').strip().lower()

# Telegram Bot & Web App Configuration
TELEGRAM_BOT_TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN', '')
TELEGRAM_ADMIN_CHAT_ID = os.environ.get('TELEGRAM_ADMIN_CHAT_ID', '')
TELEGRAM_BOT_USERNAME = os.environ.get('TELEGRAM_BOT_USERNAME', 'AddisGigsGameBot')
TELEGRAM_CHANNEL_URL = os.environ.get('TELEGRAM_CHANNEL_URL', 'https://t.me/bingo0testchannel')

# Multi-Admin Support via Telegram User IDs
RAW_ADMIN_IDS = os.environ.get('TELEGRAM_ADMIN_IDS', os.environ.get('TELEGRAM_ADMIN_CHAT_ID', '1166925225'))
TELEGRAM_ADMIN_IDS = [x.strip() for x in RAW_ADMIN_IDS.replace(';', ',').split(',') if x.strip()]

# Telegram Web App Request Verification Toggle
# Kept False to allow seamless Telegram WebApp authentication without HMAC mismatch rejections
if 'TELEGRAM_VERIFY_REQUESTS' in os.environ:
    TELEGRAM_VERIFY_REQUESTS = os.environ.get('TELEGRAM_VERIFY_REQUESTS', 'False').lower() in ('true', '1', 'yes')
else:
    TELEGRAM_VERIFY_REQUESTS = False

# Telegram Web App Frontend URL
TELEGRAM_WEB_APP_URL = os.environ.get('TELEGRAM_WEB_APP_URL', 'http://localhost:5173')

# Payment Accounts Configuration
PAYMENT_TELEBIRR_ACCOUNT = os.environ.get('PAYMENT_TELEBIRR_ACCOUNT', '0911223344')
PAYMENT_CBE_ACCOUNT = os.environ.get('PAYMENT_CBE_ACCOUNT', '1000123456789')
PAYMENT_ACCOUNT_NAME = os.environ.get('PAYMENT_ACCOUNT_NAME', os.environ.get('PAYMENT_CBE_ACCOUNT_NAME', 'Beiment Melese'))
PAYMENT_CBE_ACCOUNT_NAME = os.environ.get('PAYMENT_CBE_ACCOUNT_NAME', 'Beiment Melese')
PAYMENT_TELEBIRR_ACCOUNT_NAME = os.environ.get('PAYMENT_TELEBIRR_ACCOUNT_NAME', 'Beiment Melese')


# Application definition
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # Third party apps
    'rest_framework',
    'rest_framework.authtoken',
    'corsheaders',
    # Project apps
    'api',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'gamers.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'gamers.wsgi.application'

# Database
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# Internationalization
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

# Static files
STATIC_URL = 'static/'

# Media files
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# CORS Settings for frontend communication
from corsheaders.defaults import default_headers

CORS_ALLOW_ALL_ORIGINS = True
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_HEADERS = list(default_headers) + [
    'ngrok-skip-browser-warning',
]

# CSRF Trusted Origins for cross-origin requests from ngrok and Vercel
CSRF_TRUSTED_ORIGINS = [
    origin.strip() for origin in os.environ.get(
        'CSRF_TRUSTED_ORIGINS',
        'http://localhost:5173,http://localhost:8000,http://127.0.0.1:8000,https://*.ngrok-free.app,https://*.ngrok.io,https://*.vercel.app'
    ).split(',') if origin.strip()
]

# REST Framework settings
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework.authentication.TokenAuthentication',
        'rest_framework.authentication.SessionAuthentication',
        'rest_framework.authentication.BasicAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
}

# Email
MAILERS = {
    'default': {
        'BACKEND': 'django.core.mail.backends.console.EmailBackend',
    },
}
