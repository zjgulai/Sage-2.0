"""No production defaults for secrets, database credentials or commercial gates."""
import os
import secrets
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parents[1]
ENVIRONMENT = os.environ.get('SAGE_ENV', 'production')
if ENVIRONMENT not in ('production', 'development', 'test'):
    raise ImproperlyConfigured('Invalid SAGE_ENV')
LOCAL = ENVIRONMENT != 'production'
SECRET_KEY = os.environ.get('SAGE_SECRET_KEY', '')
if not SECRET_KEY:
    if not LOCAL:
        raise ImproperlyConfigured('SAGE_SECRET_KEY is required')
    SECRET_KEY = secrets.token_urlsafe(64)
if len(SECRET_KEY) < 50:
    raise ImproperlyConfigured('SAGE_SECRET_KEY must contain at least 50 characters')
DEBUG = False
ALLOWED_HOSTS = [host.strip() for host in os.environ.get(
    'SAGE_ALLOWED_HOSTS', 'localhost,127.0.0.1,testserver' if LOCAL else '').split(',') if host.strip()]
if not ALLOWED_HOSTS or '*' in ALLOWED_HOSTS:
    raise ImproperlyConfigured('Explicit SAGE_ALLOWED_HOSTS are required')

INSTALLED_APPS = ['django.contrib.auth', 'django.contrib.contenttypes',
                  'django.contrib.sessions', 'django.contrib.messages', 'django.contrib.staticfiles',
                  'django.contrib.admin', 'backend.apps.BackendConfig',
                  'backend.commerce.apps.CommerceConfig',
                  'backend.desktop_governance.apps.DesktopGovernanceConfig']
MIDDLEWARE = ['django.middleware.security.SecurityMiddleware',
              'backend.http.RequestContextMiddleware',
              'django.contrib.sessions.middleware.SessionMiddleware',
              'django.middleware.common.CommonMiddleware',
              'django.middleware.csrf.CsrfViewMiddleware',
              'django.contrib.auth.middleware.AuthenticationMiddleware',
              'django.contrib.messages.middleware.MessageMiddleware']
TEMPLATES = [{'BACKEND': 'django.template.backends.django.DjangoTemplates', 'APP_DIRS': True,
              'OPTIONS': {'context_processors': [
                  'django.template.context_processors.request',
                  'django.contrib.auth.context_processors.auth',
                  'django.contrib.messages.context_processors.messages']}}]
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'tmp' / 'admin-static'
MEDIA_ROOT = Path(os.environ.get('SAGE_MEDIA_ROOT', str(BASE_DIR / 'tmp' / 'avatars')))
AVATAR_LOCAL_FLOCK_VERIFIED = os.environ.get('SAGE_AVATAR_LOCAL_FLOCK_VERIFIED') == '1'
ROOT_URLCONF = 'backend.urls'
WSGI_APPLICATION = 'backend.wsgi.application'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
USE_TZ = True
TIME_ZONE = 'Asia/Shanghai'
LANGUAGE_CODE = 'zh-hans'
APPEND_SLASH = False
DATABASES = {'default': {}}
if os.environ.get('SAGE_DB_NAME'):
    DATABASES['default'] = {
        'ENGINE': 'django.db.backends.postgresql', 'NAME': os.environ['SAGE_DB_NAME'],
        'USER': os.environ.get('SAGE_DB_USER', ''), 'PASSWORD': os.environ.get('SAGE_DB_PASSWORD', ''),
        'HOST': os.environ.get('SAGE_DB_HOST', '127.0.0.1'),
        'PORT': os.environ.get('SAGE_DB_PORT', '5432'), 'CONN_MAX_AGE': 0,
        'OPTIONS': {'connect_timeout': 5},
    }
elif LOCAL:
    DATABASES['default'] = {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'tmp' / 'sage-local.sqlite3',
        'OPTIONS': {
            'timeout': 30,
            'transaction_mode': 'IMMEDIATE',
            'init_command': 'PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL',
        },
        # A file-backed test database keeps LiveServerTestCase request threads
        # on independent connections. An in-memory shared-cache database makes
        # Django reuse one connection across threads and races inside sqlite3
        # (InterfaceError / corrupted result rows on concurrent browser calls).
        'TEST': {'NAME': BASE_DIR / 'tmp' / 'sage-local-test.sqlite3'},
    }
else:
    raise ImproperlyConfigured('Production requires PostgreSQL configuration')

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = not LOCAL
SESSION_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_AGE = 60 * 60 * 24 * 7
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SECURE = not LOCAL
CSRF_COOKIE_SAMESITE = 'Lax'
CSRF_FAILURE_VIEW = 'backend.http.csrf_failure'
SECURE_SSL_REDIRECT = not LOCAL
SECURE_HSTS_SECONDS = 31536000 if not LOCAL else 0
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'DENY'
DATA_UPLOAD_MAX_MEMORY_SIZE = 8192
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 15}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# Explicit dependency declaration: all backend FKs use settings.AUTH_USER_MODEL.
AUTH_USER_MODEL = 'auth.User'

# A missing delivery configuration must never fall back to a displayed/logged OTP.
AUTH_EMAIL_ENABLED = os.environ.get('SAGE_AUTH_EMAIL_ENABLED') == '1'
ACCOUNT_DELETION_ENABLED = os.environ.get('SAGE_ACCOUNT_DELETION_ENABLED') == '1'
ACCOUNT_DELETION_POLICY_VERSION = os.environ.get('SAGE_ACCOUNT_DELETION_POLICY_VERSION', '')
ACCOUNT_DELETION_POLICY_REVIEWED_AT = os.environ.get('SAGE_ACCOUNT_DELETION_POLICY_REVIEWED_AT', '')
ACCOUNT_DELETION_RETENTION_DAYS = int(os.environ.get('SAGE_ACCOUNT_DELETION_RETENTION_DAYS', '365'))
ACCOUNT_DELETION_MARKER_RETENTION_DAYS = int(os.environ.get('SAGE_ACCOUNT_DELETION_MARKER_RETENTION_DAYS', '365'))
# Approved retention is one calendar year; legacy day settings only remain readiness stops.
ACCOUNT_DELETION_RETENTION_MONTHS = 12
ACCOUNT_DELETION_MARKER_KEY = os.environ.get('SAGE_ACCOUNT_DELETION_MARKER_KEY', '')
ACCOUNT_DELETION_SES_TEMPLATE_ID = os.environ.get('SAGE_ACCOUNT_DELETION_SES_TEMPLATE_ID', '')
AUTH_PASSWORD_SES_TEMPLATE_ID = os.environ.get('SAGE_AUTH_PASSWORD_SES_TEMPLATE_ID', '')
AUTH_REGISTRATION_SES_TEMPLATE_ID = os.environ.get('SAGE_AUTH_REGISTRATION_SES_TEMPLATE_ID', '')
AUTH_PASSWORD_CHANGED_SES_TEMPLATE_ID = os.environ.get('SAGE_AUTH_PASSWORD_CHANGED_SES_TEMPLATE_ID', '')
AUTH_GOOGLE_BIND_SES_TEMPLATE_ID = os.environ.get('SAGE_AUTH_GOOGLE_BIND_SES_TEMPLATE_ID', '')
AUTH_GOOGLE_ENABLED = os.environ.get('SAGE_AUTH_GOOGLE_ENABLED') == '1'
GOOGLE_CLIENT_ID = os.environ.get('SAGE_GOOGLE_CLIENT_ID', '')
GOOGLE_CLIENT_SECRET = os.environ.get('SAGE_GOOGLE_CLIENT_SECRET', '')
GOOGLE_REDIRECT_URI = os.environ.get('SAGE_GOOGLE_REDIRECT_URI', '')
GOOGLE_BRAND_READY = os.environ.get('SAGE_GOOGLE_BRAND_READY') == '1'
# Website OIDC RP (Logto). Default closed; production values arrive in G6.
AUTH_OIDC_ENABLED = os.environ.get('SAGE_AUTH_OIDC_ENABLED') == '1'
OIDC_ISSUER = os.environ.get('SAGE_OIDC_ISSUER', '')
OIDC_CLIENT_ID = os.environ.get('SAGE_OIDC_CLIENT_ID', '')
OIDC_CLIENT_SECRET = os.environ.get('SAGE_OIDC_CLIENT_SECRET', '')
OIDC_REDIRECT_URI = os.environ.get('SAGE_OIDC_REDIRECT_URI', '')
OIDC_POST_LOGOUT_REDIRECT_URI = os.environ.get('SAGE_OIDC_POST_LOGOUT_REDIRECT_URI', '')
OIDC_SCOPE = os.environ.get('SAGE_OIDC_SCOPE', 'openid profile email phone')
# Legacy email/phone/Google entries stay until G7; G6 flips this off after OIDC is verified.
AUTH_LEGACY_LOGIN_ENABLED = os.environ.get('SAGE_AUTH_LEGACY_LOGIN_ENABLED', '0') == '1'
AUTH_REGISTRATION_ENABLED = os.environ.get('SAGE_AUTH_REGISTRATION_ENABLED') == '1'
AUTH_REGISTRATION_TERMS_VERSION = os.environ.get('SAGE_AUTH_REGISTRATION_TERMS_VERSION', '')
AUTH_REGISTRATION_TERMS_URL = os.environ.get('SAGE_AUTH_REGISTRATION_TERMS_URL', '')
AUTH_REGISTRATION_PRIVACY_URL = os.environ.get('SAGE_AUTH_REGISTRATION_PRIVACY_URL', '')
AUTH_REGISTRATION_TERMS_READY = os.environ.get('SAGE_AUTH_REGISTRATION_TERMS_READY') == '1'
AUTH_CAPTCHA_ENABLED = os.environ.get('SAGE_AUTH_CAPTCHA_ENABLED') == '1'
CAPTCHA_SECRET_ID = os.environ.get('SAGE_CAPTCHA_SECRET_ID', '')
CAPTCHA_SECRET_KEY = os.environ.get('SAGE_CAPTCHA_SECRET_KEY', '')
CAPTCHA_APP_ID = os.environ.get('SAGE_CAPTCHA_APP_ID', '')
CAPTCHA_APP_SECRET_KEY = os.environ.get('SAGE_CAPTCHA_APP_SECRET_KEY', '')
AUTH_EMAIL_TRANSPORT = os.environ.get('SAGE_AUTH_EMAIL_TRANSPORT', 'smtp')
SES_SECRET_ID = os.environ.get('SAGE_SES_SECRET_ID', '')
SES_SECRET_KEY = os.environ.get('SAGE_SES_SECRET_KEY', '')
SES_REGION = os.environ.get('SAGE_SES_REGION', '')
SES_TEMPLATE_ID = os.environ.get('SAGE_SES_TEMPLATE_ID', '')
AUTH_PHONE_ENABLED = os.environ.get('SAGE_AUTH_PHONE_ENABLED') == '1'
SMS_TEMPLATE_APPROVED = os.environ.get('SAGE_SMS_TEMPLATE_APPROVED') == '1'
SMS_ALLOWED_COUNTRY_CODES = tuple(filter(None, os.environ.get('SAGE_SMS_ALLOWED_COUNTRY_CODES', '').split(',')))
SMS_SECRET_ID = os.environ.get('SAGE_SMS_SECRET_ID', '')
SMS_SECRET_KEY = os.environ.get('SAGE_SMS_SECRET_KEY', '')
SMS_REGION = os.environ.get('SAGE_SMS_REGION', '')
SMS_SDK_APP_ID = os.environ.get('SAGE_SMS_SDK_APP_ID', '')
SMS_SIGN = os.environ.get('SAGE_SMS_SIGN', '')
SMS_TEMPLATE_ID = os.environ.get('SAGE_SMS_TEMPLATE_ID', '')
SMS_REGISTRATION_TEMPLATE_ID = os.environ.get('SAGE_SMS_REGISTRATION_TEMPLATE_ID', '')
SMS_REGISTRATION_TEMPLATE_APPROVED = os.environ.get('SAGE_SMS_REGISTRATION_TEMPLATE_APPROVED') == '1'
SMS_PASSWORD_TEMPLATE_ID = os.environ.get('SAGE_SMS_PASSWORD_TEMPLATE_ID', '')
SMS_PASSWORD_TEMPLATE_APPROVED = os.environ.get('SAGE_SMS_PASSWORD_TEMPLATE_APPROVED') == '1'
SMS_PASSWORD_CHANGED_TEMPLATE_ID = os.environ.get('SAGE_SMS_PASSWORD_CHANGED_TEMPLATE_ID', '')
SMS_PASSWORD_CHANGED_TEMPLATE_APPROVED = os.environ.get('SAGE_SMS_PASSWORD_CHANGED_TEMPLATE_APPROVED') == '1'
SMS_DELETION_TEMPLATE_ID = os.environ.get('SAGE_SMS_DELETION_TEMPLATE_ID', '')
SMS_DELETION_TEMPLATE_APPROVED = os.environ.get('SAGE_SMS_DELETION_TEMPLATE_APPROVED') == '1'
SMS_BUSINESS_TEMPLATE_ID = os.environ.get('SAGE_SMS_BUSINESS_TEMPLATE_ID', '')
SMS_BUSINESS_TEMPLATE_APPROVED = os.environ.get('SAGE_SMS_BUSINESS_TEMPLATE_APPROVED') == '1'
SMS_BINDING_TEMPLATE_ID = os.environ.get('SAGE_SMS_BINDING_TEMPLATE_ID', '')
SMS_BINDING_TEMPLATE_APPROVED = os.environ.get('SAGE_SMS_BINDING_TEMPLATE_APPROVED') == '1'
# A production delivery acceptance must be recorded before enabling the five-purpose phone surface.
SMS_REAL_DELIVERY_VERIFIED = os.environ.get('SAGE_SMS_REAL_DELIVERY_VERIFIED') == '1'
PASSKEY_RP_ID = os.environ.get('SAGE_PASSKEY_RP_ID', '')
PASSKEY_ORIGIN = os.environ.get('SAGE_PASSKEY_ORIGIN', '')
INVOICE_REQUEST_ENABLED = False
INVOICE_FULFILLMENT_APPROVED = False
INVOICE_SES_TEMPLATE_ID = ''
# Only exact configured proxy peers may supply a single, overwritten client-IP header.
TRUSTED_PROXY_IPS = tuple(filter(None, os.environ.get('SAGE_TRUSTED_PROXY_IPS', '').split(',')))
EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST = os.environ.get('SAGE_EMAIL_HOST', '')
EMAIL_PORT = int(os.environ.get('SAGE_EMAIL_PORT', '587'))
EMAIL_HOST_USER = os.environ.get('SAGE_EMAIL_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('SAGE_EMAIL_PASSWORD', '')
EMAIL_USE_TLS = True
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = os.environ.get('SAGE_EMAIL_FROM', '')
AUTH_CODE_TTL_SECONDS = 300
AUTH_CODE_MAX_ATTEMPTS = 5
AUTH_RESEND_SECONDS = 60
AUTH_IDENTIFIER_LIMIT = 5
AUTH_IP_LIMIT = 20
AUTH_WINDOW_SECONDS = 900
INVITATION_CODES_READY = os.environ.get('SAGE_INVITATION_CODES_READY') == '1'

# The shipping process must separately approve real channel adapters and products.
BILLING_SALES_ENABLED = False
# Independent stop for new renewal dispatches; never gates recorded money or delivery.
BILLING_RENEWAL_CHARGING_ENABLED = False
BILLING_APPROVED_CHANNELS = {}
# Isolated wallet-sheet exercises only; never read from browser input or env.
BILLING_WALLET_TESTS = {}
# Local SDK URL signing only; all sandbox identity/key/expiry fields are explicit.
BILLING_ALIPAY_SANDBOX = {}
# A future production configuration requires independent explicit enablement.
BILLING_ALIPAY_LIVE_ENABLED = False
BILLING_ALIPAY_LIVE_REFUND_ENABLED = False
BILLING_ALIPAY_EGRESS_PROXY = ''
BILLING_ALIPAY_LIVE = {}
if ENVIRONMENT == 'production' and os.environ.get('SAGE_ALIPAY_CREDENTIALS_ENABLED') == '1':
    from backend.alipay_credentials import load_alipay_credentials
    BILLING_ALIPAY_LIVE = load_alipay_credentials('/run/secrets/alipay_live.json')
BILLING_WECHAT_NATIVE = {}
if ENVIRONMENT == 'production' and os.environ.get('SAGE_WECHAT_CREDENTIALS_ENABLED') == '1':
    from backend.wechat_credentials import load_wechat_credentials
    BILLING_WECHAT_NATIVE = load_wechat_credentials('/run/secrets/wechat_native.json')
# Only the reviewed internal egress service may be selected; disabled by default.
BILLING_WECHAT_EGRESS_PROXY = ''
# A separate gate for a future reviewed production configuration; default closed.
BILLING_WECHAT_LIVE_ENABLED = False
BILLING_WECHAT_LIVE_REFUND_ENABLED = False
# Approved on 2026-10-16; clients cannot choose their own expiry.
BILLING_QUOTE_TTL_SECONDS = 600
BILLING_TOPUP_PRESETS = {}
NOTIFICATION_DELIVERY_ENABLED = os.environ.get('SAGE_NOTIFICATION_DELIVERY_ENABLED') == '1'
NOTIFICATION_EMAIL_TEMPLATE_ID = os.environ.get('SAGE_NOTIFICATION_EMAIL_TEMPLATE_ID', '')
NOTIFICATION_EMAIL_TEMPLATE_APPROVED = os.environ.get('SAGE_NOTIFICATION_EMAIL_TEMPLATE_APPROVED') == '1'
NOTIFICATION_SMS_TEMPLATE_ID = os.environ.get('SAGE_NOTIFICATION_SMS_TEMPLATE_ID', '')
NOTIFICATION_SMS_TEMPLATE_APPROVED = os.environ.get('SAGE_NOTIFICATION_SMS_TEMPLATE_APPROVED') == '1'
NOTIFICATION_SITE_ORIGIN = os.environ.get('SAGE_NOTIFICATION_SITE_ORIGIN', '')
OPERATIONS_ALERTS_ENABLED = os.environ.get('SAGE_OPERATIONS_ALERTS_ENABLED') == '1'
OPERATIONS_EMAIL_TEMPLATE_ID = os.environ.get('SAGE_OPERATIONS_EMAIL_TEMPLATE_ID', '')
OPERATIONS_EMAIL_TEMPLATE_APPROVED = os.environ.get('SAGE_OPERATIONS_EMAIL_TEMPLATE_APPROVED') == '1'
OPERATIONS_EMAIL_RECIPIENT = os.environ.get('SAGE_OPERATIONS_EMAIL_RECIPIENT', '')
OPERATIONS_SMS_TEMPLATE_ID = os.environ.get('SAGE_OPERATIONS_SMS_TEMPLATE_ID', '')
OPERATIONS_SMS_TEMPLATE_APPROVED = os.environ.get('SAGE_OPERATIONS_SMS_TEMPLATE_APPROVED') == '1'
OPERATIONS_SMS_RECIPIENT = os.environ.get('SAGE_OPERATIONS_SMS_RECIPIENT', '')
# Sage Store launch notices stay closed until each template is filed and approved.
SITE_URL = os.environ.get('SAGE_SITE_URL', 'https://sagegogo.com/')
# What AI tools call (remote MCP, device grant, install guide). Account pages stay on SITE_URL.
STORE_PUBLIC_URL = os.environ.get('SAGE_STORE_PUBLIC_URL', 'https://store.sagegogo.com')
# Decoupled Store workflow live RMB charging & supply activation guards (D-87.3 / W4-01):
# SaaS plan/credits-pack live sales must not deadlock 3-staff 5-gate sandbox supply activation.
STORE_SUPPLY_ACTIVATION_ENABLED = os.environ.get('SAGE_STORE_SUPPLY_ACTIVATION_ENABLED') == '1'
# Wave-4 hard lock: workflow-level live RMB charging stays False in code and is
# never opened by environment variables or compose overlays until financial and
# write-penetration gates are separately approved.
STORE_WORKFLOW_LIVE_CHARGE_ENABLED = False
STORE_LAUNCH_SMS_TEMPLATE_ID = os.environ.get('SAGE_STORE_LAUNCH_SMS_TEMPLATE_ID', '')
STORE_LAUNCH_SMS_TEMPLATE_APPROVED = os.environ.get('SAGE_STORE_LAUNCH_SMS_TEMPLATE_APPROVED') == '1'
STORE_LAUNCH_SES_TEMPLATE_ID = os.environ.get('SAGE_STORE_LAUNCH_SES_TEMPLATE_ID', '')
# Sage Store runs. Uploaded inputs, appeal images and copied report images live here,
# outside the avatar directory, and are deleted by `store_cleanup` after 30 days.
STORE_FILE_ROOT = Path(os.environ.get('SAGE_STORE_FILE_ROOT', str(BASE_DIR / 'tmp' / 'store')))
# Content-review workbench (MCP, Streamable HTTP). The service key is `key_id.secret`
# and is injected by the operator; with either value empty, runs fail and are refunded.
STORE_REVIEW_MCP_URL = os.environ.get('SAGE_STORE_REVIEW_MCP_URL', '')
STORE_REVIEW_KEY = os.environ.get('SAGE_STORE_REVIEW_KEY', '')
STORE_REVIEW_TIMEOUT = 20
STORE_REVIEW_CONCURRENT_JOBS = 5
STORE_REVIEW_DAILY_IMAGES = 200
STORE_REVIEW_DAILY_SITE_IMAGES = 500
# User-sentiment-analysis execution engine (internal; the seller never sees it).
STORE_SENTIMENT_ENGINE_URL = os.environ.get('SAGE_STORE_SENTIMENT_ENGINE_URL', '')
STORE_SENTIMENT_ENGINE_KEY = os.environ.get('SAGE_STORE_SENTIMENT_ENGINE_KEY', '')
STORE_SENTIMENT_LLM_API_KEY = (
    os.environ.get('SAGE_STORE_SENTIMENT_LLM_API_KEY', '')
    or os.environ.get('STORE_SENTIMENT_LLM_API_KEY', '')
)
STORE_SENTIMENT_LLM_BASE_URL = (
    os.environ.get('SAGE_STORE_SENTIMENT_LLM_BASE_URL', '')
    or os.environ.get('STORE_SENTIMENT_LLM_BASE_URL', 'https://api.deepseek.com')
)
STORE_SENTIMENT_LLM_MODEL = (
    os.environ.get('SAGE_STORE_SENTIMENT_LLM_MODEL', '')
    or os.environ.get('STORE_SENTIMENT_LLM_MODEL', 'deepseek-chat')
)
STORE_SENTIMENT_REVIEWS_JSONL = (
    os.environ.get('SAGE_STORE_SENTIMENT_REVIEWS_JSONL', '')
    or os.environ.get('STORE_SENTIMENT_REVIEWS_JSONL', '')
)
STORE_V13_AD_REPORTS_JSONL = (
    os.environ.get('SAGE_STORE_V13_AD_REPORTS_JSONL', '')
    or os.environ.get('STORE_V13_AD_REPORTS_JSONL', '')
)
STORE_V13_DATA_COLLECT_JSONL = (
    os.environ.get('SAGE_STORE_V13_DATA_COLLECT_JSONL', '')
    or os.environ.get('STORE_V13_DATA_COLLECT_JSONL', '')
)
STORE_DATA_SUBSTRATE_MODE = os.environ.get('STORE_DATA_SUBSTRATE_MODE', 'fixture_fallback').strip() or 'fixture_fallback'
SAGE_BRIDGE_BASE_URL = os.environ.get('SAGE_BRIDGE_BASE_URL', '').strip()
SAGE_BRIDGE_API_KEY = os.environ.get('SAGE_BRIDGE_API_KEY', '').strip()
SAGE_BRIDGE_HMAC_SECRET = os.environ.get('SAGE_BRIDGE_HMAC_SECRET', '').strip()
SAGE_BRIDGE_TIMEOUT_SECONDS = float(os.environ.get('SAGE_BRIDGE_TIMEOUT_SECONDS', '15.0') or '15.0')
SAGE_BRIDGE_DEFAULT_PROVIDER_ROUTE = os.environ.get('SAGE_BRIDGE_DEFAULT_PROVIDER_ROUTE', 'lake_cache_only').strip() or 'lake_cache_only'
SAGE_BRIDGE_DEFAULT_MAX_STALENESS_HOURS = os.environ.get('SAGE_BRIDGE_DEFAULT_MAX_STALENESS_HOURS', '').strip()
SAGE_BRIDGE_ALLOW_LAKE_MISS_DR_FALLBACK = os.environ.get('SAGE_BRIDGE_ALLOW_LAKE_MISS_DR_FALLBACK', '1').strip().lower() not in ('0', 'false', 'no')
STORE_SDP01_MULTISLICE_BUNDLE_ENABLED = os.environ.get('STORE_SDP01_MULTISLICE_BUNDLE_ENABLED', '').strip().lower() in ('1', 'true', 'yes')
STORE_WF_PACK_SDP01_HYBRID_ENABLED = os.environ.get('STORE_WF_PACK_SDP01_HYBRID_ENABLED', '0').strip().lower() in ('1', 'true', 'yes', 'on')
STORE_WF_PACK_SDP01_TIMEOUT_SECONDS = float(os.environ.get('STORE_WF_PACK_SDP01_TIMEOUT_SECONDS', '3.5') or '3.5')
STORE_SENTIMENT_ENGINE_TIMEOUT = 30
STORE_SENTIMENT_LLM_TIMEOUT = 20
STORE_SENTIMENT_CONCURRENT_JOBS = 3
DESKTOP_PROVISIONING_IP_HOURLY_LIMIT = int(os.environ.get('SAGE_DESKTOP_PROVISIONING_IP_HOURLY_LIMIT', '3'))
DESKTOP_PROVISIONING_IP_DAILY_LIMIT = int(os.environ.get('SAGE_DESKTOP_PROVISIONING_IP_DAILY_LIMIT', '10'))
DESKTOP_PROVISIONING_DEVICE_DAILY_LIMIT = int(os.environ.get('SAGE_DESKTOP_PROVISIONING_DEVICE_DAILY_LIMIT', '2'))
# Legacy limits may tighten the D-69 windows, but cannot relax their configured ceilings.
DESKTOP_PROVISIONING_IP_LIMIT = int(os.environ.get('SAGE_DESKTOP_PROVISIONING_IP_LIMIT', '120'))
DESKTOP_PROVISIONING_DEVICE_LIMIT = int(os.environ.get('SAGE_DESKTOP_PROVISIONING_DEVICE_LIMIT', '60'))
DESKTOP_SUPPLY_RATE_LIMIT = int(os.environ.get('SAGE_DESKTOP_SUPPLY_RATE_LIMIT', '120'))
# STORE-35 / STORE-36: transitional strictness switch for desktop governance writes.
# Env var `SAGE_DESKTOP_GOVERNANCE_WRITE_SCOPE_STRICT` defaults to False; the
# `desktop.commerce.read` write fallback retires at the 2027-03-21 sunset.
DESKTOP_GOVERNANCE_WRITE_SCOPE_STRICT = (
    os.environ.get('SAGE_DESKTOP_GOVERNANCE_WRITE_SCOPE_STRICT', '').strip().lower()
    in ('1', 'true', 'yes', 'on')
)
# Alias mirroring the environment variable name for explicit settings introspection.
SAGE_DESKTOP_GOVERNANCE_WRITE_SCOPE_STRICT = DESKTOP_GOVERNANCE_WRITE_SCOPE_STRICT
STORE_APPEAL_SMS_TEMPLATE_ID = os.environ.get('SAGE_STORE_APPEAL_SMS_TEMPLATE_ID', '')
STORE_APPEAL_SMS_TEMPLATE_APPROVED = os.environ.get('SAGE_STORE_APPEAL_SMS_TEMPLATE_APPROVED') == '1'
STORE_APPEAL_SES_TEMPLATE_ID = os.environ.get('SAGE_STORE_APPEAL_SES_TEMPLATE_ID', '')
# Versioned, reviewed plain-text documents supplied before sales approval.
# Each version: {'approved': True, 'zh': {'title': ..., 'paragraphs': [...]}, 'en': ...}.
BILLING_TERMS_DOCUMENTS = {}
# D10 eligibility must be confirmed before exposing paid Credits purchases.
BILLING_CREDITS_PURCHASE_ENABLED = False
# The reviewed commercial switches are read last so nothing above can reopen them.
if ENVIRONMENT == 'production' and os.environ.get('SAGE_BILLING_SALES_CONFIG_ENABLED') == '1':
    from backend.billing_sales_config import load_billing_sales
    globals().update(load_billing_sales('/run/secrets/billing_sales.json'))


def _env_flag_enabled(name):
    return os.environ.get(name, '').strip().lower() in ('1', 'true', 'yes', 'on')


# Refund & invoice switches default strictly False / '' above (fail-closed).
# Outside production they stay closed unless explicitly overridden in tests;
# in production each gate opens only when explicitly enabled AND its required
# credentials and restricted egress proxy ('http://egress:3128') are in place.
if ENVIRONMENT == 'production':
    _alipay_refund_egress_ready = (
        bool(BILLING_ALIPAY_LIVE)
        and BILLING_ALIPAY_EGRESS_PROXY == 'http://egress:3128'
    )
    _wechat_refund_egress_ready = (
        bool(BILLING_WECHAT_NATIVE)
        and BILLING_WECHAT_EGRESS_PROXY == 'http://egress:3128'
    )
    if _env_flag_enabled('SAGE_BILLING_ALIPAY_LIVE_REFUND_ENABLED') and _alipay_refund_egress_ready:
        BILLING_ALIPAY_LIVE_REFUND_ENABLED = True
    if _env_flag_enabled('SAGE_BILLING_WECHAT_LIVE_REFUND_ENABLED') and _wechat_refund_egress_ready:
        BILLING_WECHAT_LIVE_REFUND_ENABLED = True

    _invoice_ses_template = os.environ.get('SAGE_INVOICE_SES_TEMPLATE_ID', '').strip()
    if _invoice_ses_template.isdigit():
        INVOICE_SES_TEMPLATE_ID = _invoice_ses_template
    if _env_flag_enabled('SAGE_INVOICE_REQUEST_ENABLED'):
        INVOICE_REQUEST_ENABLED = True
    _invoice_fulfillment_ses_ready = (
        AUTH_EMAIL_ENABLED
        and AUTH_EMAIL_TRANSPORT == 'ses'
        and bool(DEFAULT_FROM_EMAIL)
        and bool(SES_SECRET_ID)
        and bool(SES_SECRET_KEY)
        and bool(SES_REGION)
        and bool(INVOICE_SES_TEMPLATE_ID)
    )
    if _env_flag_enabled('SAGE_INVOICE_FULFILLMENT_APPROVED') and _invoice_fulfillment_ses_ready:
        INVOICE_FULFILLMENT_APPROVED = True
# Explicit master gate for public self-serve checkout (/api/billing/catalog).
# Production default is False (0); only flips to True after Wave Billing-1 live sign-off.
SAGE_BILLING_PUBLIC_CHECKOUT_ENABLED = (
    os.environ.get('SAGE_BILLING_PUBLIC_CHECKOUT_ENABLED', '0').strip().lower()
    in ('1', 'true', 'yes', 'on')
)
BILLING_PUBLIC_CHECKOUT_ENABLED = SAGE_BILLING_PUBLIC_CHECKOUT_ENABLED
# Calendar for new subscription periods and Credits pack expiry: one calendar
# month (or year) after payment, carried to the next Beijing midnight.
BILLING_TERM_CALENDAR = {'timezone': 'Asia/Shanghai', 'rule_version': 'next-midnight-v1'}
# Extra-seat public sales still require approved products and payment-channel verification.
BILLING_SEAT_PURCHASE_ENABLED = False
LOGGING = {'version': 1, 'disable_existing_loggers': False,
           'filters': {'oauth_query': {'()': 'backend.http.OAuthQueryFilter'}},
           'handlers': {'console': {'class': 'logging.StreamHandler'}},
           'loggers': {'sage': {'handlers': ['console'], 'level': 'INFO', 'propagate': False},
               'django.server': {'filters': ['oauth_query']},
               'django.request': {'filters': ['oauth_query']},
               'gunicorn.access': {'filters': ['oauth_query']}}}
