from ipaddress import IPv4Network, IPv6Network
from pathlib import Path

from config import environment as env
from config.telemetry import LOGGING as LOGGING

BASE_DIR = Path(__file__).resolve().parents[2]
DEBUG = False
ROOT_URLCONF = "config.urls"
ASGI_APPLICATION = "config.asgi.application"
WSGI_APPLICATION = "config.wsgi.application"

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "allauth.socialaccount.providers.apple",
    "allauth.headless",
    "corsheaders",
    "rest_framework",
    "drf_spectacular",
    "domains.identity.apps.IdentityConfig",
    "domains.events",
    "domains.content",
    "domains.football",
    "domains.media",
    "domains.creators",
    "domains.commerce",
    "domains.billing",
    "domains.playback",
    "domains.library",
    "domains.transcripts",
    "domains.processing",  # State only. Worker activation requires a qualified processing port.
]
MIDDLEWARE = [
    "config.http.RequestContext",
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "domains.identity.browser.AccountBoundary",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]
DATABASES = env.database(secure=False)
TRUSTED_PROXY_NETWORKS: tuple[IPv4Network | IPv6Network, ...] = ()
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CORS_URLS_REGEX = r"^/api/"
CORS_ALLOW_CREDENTIALS = False
CORS_EXPOSE_HEADERS = ["X-Request-ID"]
EMAIL_TIMEOUT = 5
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
AUTHENTICATION_BACKENDS = [
    "allauth.account.auth_backends.AuthenticationBackend",
    "django.contrib.auth.backends.ModelBackend",
]
ACCOUNT_USER_MODEL_USERNAME_FIELD = None
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]
ACCOUNT_EMAIL_VERIFICATION = "mandatory"
ACCOUNT_PREVENT_ENUMERATION = True
ACCOUNT_CHANGE_EMAIL = True
ACCOUNT_EMAIL_NOTIFICATIONS = True
ACCOUNT_EMAIL_VERIFICATION_BY_CODE_ENABLED = True
ACCOUNT_EMAIL_VERIFICATION_BY_CODE_TIMEOUT = 600
ACCOUNT_EMAIL_VERIFICATION_BY_CODE_MAX_ATTEMPTS = 5
ACCOUNT_LOGIN_BY_CODE_ENABLED = True
ACCOUNT_LOGIN_BY_CODE_TIMEOUT = 300
ACCOUNT_LOGIN_BY_CODE_MAX_ATTEMPTS = 5
ACCOUNT_PASSWORD_RESET_BY_CODE_ENABLED = True
ACCOUNT_PASSWORD_RESET_BY_CODE_TIMEOUT = 600
ACCOUNT_PASSWORD_RESET_BY_CODE_MAX_ATTEMPTS = 5
ACCOUNT_LOGIN_ON_PASSWORD_RESET = False
ACCOUNT_REAUTHENTICATION_METHODS = {"password"}
ACCOUNT_REAUTHENTICATION_REQUIRED = True
ACCOUNT_REAUTHENTICATION_TIMEOUT = 300
HEADLESS_CLIENTS = ("browser",)
SOCIAL_REGISTRATIONS: dict = {}
SOCIALACCOUNT_ADAPTER = "domains.identity.social.SocialAdapter"
SOCIALACCOUNT_EMAIL_AUTHENTICATION = False
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = False
SOCIALACCOUNT_STORE_TOKENS = False
SOCIALACCOUNT_LOGIN_ON_GET = False
SOCIALACCOUNT_REQUESTS_TIMEOUT = 5
SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "provider_class": "domains.identity.providers.Google",
        "SCOPE": ["openid", "email"],
        "OAUTH_PKCE_ENABLED": True,
    },
    "apple": {"provider_class": "domains.identity.providers.Apple", "SCOPE": ["email"]},
}
LOGIN_REDIRECT_URL = "account_email"
LOGOUT_REDIRECT_URL = "account_login"
ACCOUNT_FORMS = {
    "login": "domains.identity.account_forms.LoginForm",
    "signup": "domains.identity.account_forms.SignupForm",
    "add_email": "domains.identity.account_forms.AddEmailForm",
    "request_login_code": "domains.identity.account_forms.LoginCodeForm",
    "reset_password": "domains.identity.account_forms.ResetForm",  # pragma: allowlist secret (form class)
}
ACCOUNT_RATE_LIMITS = {
    "login": "30/m/ip",
    "social_start": "30/m/ip",
    "social_callback": "60/m/ip",
    "account_deletion": "5/m/user",
    "social_unlink": "5/m/user",
    "login_failed": "5/5m/key,10/m/ip",
    "reset_password": "5/m/key,20/m/ip",  # pragma: allowlist secret (rate limit)
}
ACCOUNT_ADAPTER = "domains.identity.account_adapter.AccountAdapter"
IDP_OIDC_ADAPTER = "config.issuer.IssuerAdapter"
AUTH_ISSUER = "http://localhost:8010"
ENFORCE_DB_ROLE = False
AUTH_USER_MODEL = "identity.User"
SESSION_ENGINE = "domains.identity.session_backend"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{name}"}
    for name in (
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    )
]
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_TZ = True
STATIC_URL = "/static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
TEST_RUNNER = "config.testing.GreenfieldRunner"
REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
}
SPECTACULAR_SETTINGS = {
    "TITLE": "90nutmegs Greenfield API",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

# Snapshot actual recipients at request time. Operators configure scoped database roles before receipt ingestion.
IDENTITY_ERASURE_RECIPIENTS = ("listener-bff", "studio-bff", "admin-bff")
