"""
Django settings for config project.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Local overrides (optional, not committed)
load_dotenv(BASE_DIR / '.env.local', override=True)
SECRET_KEY = os.getenv('SECRET_KEY', 'test-secret-key-for-testing-only')

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.getenv('DEBUG', 'False').lower() == 'true'
ALLOWED_HOSTS = [h for h in (os.getenv('ALLOWED_HOSTS') or '*').split(',') if h]
CSRF_TRUSTED_ORIGINS = [o for o in (os.getenv('CSRF_TRUSTED_ORIGINS') or '').split(',') if o]
if not CSRF_TRUSTED_ORIGINS:
    CSRF_TRUSTED_ORIGINS = [f"https://{h}" for h in ALLOWED_HOSTS if h and h != '*']
    if DEBUG:
        CSRF_TRUSTED_ORIGINS += ['http://127.0.0.1:8000', 'http://localhost:8000']

CSRF_COOKIE_NAME = 'csrftoken_screener'
SESSION_COOKIE_NAME = 'sessionid_screener'

# ==========================================
# AUTH & SECURITY
# ==========================================
LOGIN_URL = '/landing/'
LOGIN_REDIRECT_URL = 'index'
LOGOUT_REDIRECT_URL = 'landing'

# HTTPS/Proxy settings (Amvera terminates TLS)
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True

# Application definition
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'screener.apps.ScreenerConfig',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',  # <-- ОБЯЗАТЕЛЬНО здесь (2-я строка)
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'screener.middleware.OnlineCacheMiddleware',
    'screener.middleware.RateLimitMiddleware',
]

ROOT_URLCONF = 'config.urls'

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

WSGI_APPLICATION = 'config.wsgi.application'
ASGI_APPLICATION = 'config.asgi.application'

# Database
# Use PostgreSQL in production (Amvera), SQLite locally
if os.getenv('POSTGRES_HOST'):
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.getenv('POSTGRES_DB', 'screener'),
            'USER': os.getenv('POSTGRES_USER', 'postgres'),
            'PASSWORD': os.getenv('POSTGRES_PASSWORD', ''),
            'HOST': os.getenv('POSTGRES_HOST', 'localhost'),
            'PORT': os.getenv('POSTGRES_PORT', '5432'),
            'CONN_MAX_AGE': 600,
            'CONN_HEALTH_CHECKS': True,
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# ==========================================
# EMAIL (Email verification)
# ==========================================
def _env_bool(name, default='True'):
    value = os.getenv(name)
    if value is None:
        value = default
    return str(value).strip().lower() in ('1', 'true', 'yes', 'on')

EMAIL_BACKEND = 'screener.smtp_backend.DiagnosticEmailBackend'
EMAIL_HOST = (os.getenv('EMAIL_HOST') or 'smtp.gmail.com').strip()
EMAIL_PORT = int((os.getenv('EMAIL_PORT') or '587').strip())
EMAIL_USE_TLS = _env_bool('EMAIL_USE_TLS', 'True')
EMAIL_USE_SSL = _env_bool('EMAIL_USE_SSL', 'False')
# Gmail standard ports: 465 = implicit SSL, 587 = STARTTLS
if EMAIL_PORT == 465:
    EMAIL_USE_SSL = True
    EMAIL_USE_TLS = False
elif EMAIL_PORT == 587:
    EMAIL_USE_TLS = True
    EMAIL_USE_SSL = False
EMAIL_HOST_USER = (os.getenv('EMAIL_HOST_USER') or '').strip() or None
EMAIL_HOST_PASSWORD = ((os.getenv('EMAIL_HOST_PASSWORD') or '').replace(' ', '').strip()) or None
DEFAULT_FROM_EMAIL = (os.getenv('DEFAULT_FROM_EMAIL') or EMAIL_HOST_USER or 'noreply@localhost').strip()
EMAIL_TIMEOUT = int((os.getenv('EMAIL_TIMEOUT') or '30').strip())

# Internationalization
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

# ==========================================
# STATIC FILES & WHITENOISE (Настроено для Amvera)
# ==========================================
STATIC_URL = '/static/'

# Откуда Django берет исходные файлы
STATICFILES_DIRS = [
    BASE_DIR / 'screener' / 'static',
]

# Куда Django собирает все файлы при команде collectstatic
STATIC_ROOT = BASE_DIR / 'staticfiles'

# WhiteNoise: CompressedStaticFilesStorage надежнее для Amvera, чем Manifest
STORAGES = {
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

# WhiteNoise для локальной разработки (Windows + Daphne/ASGI)
if DEBUG:
    WHITENOISE_AUTOREFRESH = True
    WHITENOISE_USE_FINDERS = True

# ==========================================
# REDIS & CACHING
# ==========================================
REDIS_URL = os.getenv('REDIS_URL')

# ==========================================
# RATE LIMITING (по IP)
# ==========================================
RATELIMIT_ENABLE = os.getenv('RATELIMIT_ENABLE', '1') == '1'
# Формат: 'путь:лимит:окно_секунд' через запятую
RATELIMIT_RULES = os.getenv(
    'RATELIMIT_RULES',
    '/api/data/:60:60,/accounts/login/:5:60,/accounts/register/:5:60',
)

# ==========================================
# SCALP EXCLUDE (бот-стены, зеркальные плотности)
# ==========================================
ENABLE_SCALP_EXCLUDE = os.getenv('ENABLE_SCALP_EXCLUDE', '1') == '1'
SCALP_EXCLUDE_SHADOW = os.getenv('SCALP_EXCLUDE_SHADOW', '0') != '0'
SCALP_EXCLUDE_DIRTY = float(os.getenv('SCALP_EXCLUDE_DIRTY', '0.5'))
SCALP_EXCLUDE_CLEAN = float(os.getenv('SCALP_EXCLUDE_CLEAN', '0.4'))
SCALP_EXCLUDE_K = max(1, int(os.getenv('SCALP_EXCLUDE_K', '3')))
SCALP_EXCLUDE_M = max(1, int(os.getenv('SCALP_EXCLUDE_M', '3')))
SCALP_EXCLUDE_INTERVAL = max(15, int(os.getenv('SCALP_EXCLUDE_INTERVAL', '120')))
SCALP_EXCLUDE_SCORE_TTL = int(os.getenv('SCALP_EXCLUDE_SCORE_TTL', '600'))

# ==========================================
# TELEGRAM NOTIFIER (импульсы в бота, прокси для РФ)
# ==========================================
TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN', '')
TELEGRAM_CHAT_ID = os.getenv('TELEGRAM_CHAT_ID', '')
TELEGRAM_PROXY_URL = os.getenv('TELEGRAM_PROXY_URL', '')  # socks5://user:pass@host:port или http://host:port
TELEGRAM_ENABLED = os.getenv('TELEGRAM_ENABLED', '1') == '1'
TELEGRAM_MIN_INTERVAL = int(os.getenv('TELEGRAM_MIN_INTERVAL', '60'))

# ==========================================
# MERGED CACHE (pre-aggregated densities)
# ==========================================
ENABLE_MERGED_CACHE = os.getenv('ENABLE_MERGED_CACHE', '1') == '1'
MERGED_CACHE_TTL = int(os.getenv('MERGED_CACHE_TTL', '30'))  # seconds
MERGED_MIN_VOLUME = int(os.getenv('MERGED_MIN_VOLUME', '1000'))  # min volume for merged cache

# Try Redis if URL provided, otherwise file cache
if REDIS_URL:
    try:
        import redis
        r = redis.from_url(REDIS_URL, socket_connect_timeout=1)
        r.ping()
        CACHES = {
            'default': {
                'BACKEND': 'django_redis.cache.RedisCache',
                'LOCATION': REDIS_URL,
                'OPTIONS': {
                    'CLIENT_CLASS': 'django_redis.client.DefaultClient',
                }
            }
        }
        SESSION_ENGINE = 'django.contrib.sessions.backends.cache'
        SESSION_CACHE_ALIAS = 'default'
        CHANNEL_LAYERS = {
            "default": {
                "BACKEND": "channels_redis.core.RedisChannelLayer",
                "CONFIG": {"hosts": [REDIS_URL]},
            },
        }
        print(f"Redis configured: {REDIS_URL}")
    except Exception:
        REDIS_URL = None

if not REDIS_URL:
    # Local file cache (works without Redis)
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.filebased.FileBasedCache',
            'LOCATION': BASE_DIR / 'django_cache',
        }
    }
    # Sessions in DB (simple, no Redis needed)
    SESSION_ENGINE = 'django.contrib.sessions.backends.db'
    # Channels in-memory (for local dev only)
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        },
    }
    print("Redis not available, using file cache + DB sessions + in-memory channels")
# SMTP diagnostics deliberately exclude recipients, credentials and server replies.
LOGGING = {
    'version': 1, 'disable_existing_loggers': False,
    'handlers': {'smtp_console': {'class': 'logging.StreamHandler'}},
    'loggers': {'screener.mail': {'handlers': ['smtp_console'], 'level': 'INFO', 'propagate': False}},
}
