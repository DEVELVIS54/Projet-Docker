import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# --- Configuration pilotable par variables d'environnement ---
# En local, sans rien définir, ces valeurs par défaut reproduisent
# exactement le comportement actuel du projet.
# Plus tard (exercice Docker), il suffira de définir ces variables
# dans le fichier .env / docker-compose.yml pour les surcharger.
DEBUG = os.environ.get('DJANGO_DEBUG', 'True') == 'True'

# SÉCURITÉ: la clé secrète doit venir de l'environnement.
# En local (DEBUG), une clé de secours est tolérée ; en production, une
# vraie clé DJANGO_SECRET_KEY est OBLIGATOIRE (sinon l'app refuse de démarrer).
_DEV_SECRET = 'dev-only-insecure-key-ne-pas-utiliser-en-production'
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', _DEV_SECRET)
if not DEBUG and SECRET_KEY in (_DEV_SECRET, 'change-moi-en-production', ''):
    raise RuntimeError(
        "DJANGO_SECRET_KEY manquante ou trop faible : définissez une vraie "
        "clé secrète dans le fichier .env avant de passer en production."
    )
ALLOWED_HOSTS = os.environ.get(
    'DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1,0.0.0.0'
).split(',')

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'SE',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'gif.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'gif.wsgi.application'

# Base de données PostgreSQL.
# Valeurs par défaut = config locale actuelle. Lors de l'exercice Docker,
# DB_HOST sera surchargé par le nom du service (ex: "database") via .env.
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.environ.get('POSTGRES_DB', 'immo_db'),
        'USER': os.environ.get('POSTGRES_USER', 'immo_user'),
        'PASSWORD': os.environ.get('POSTGRES_PASSWORD', ''),
        'HOST': os.environ.get('DB_HOST', 'localhost'),
        'PORT': os.environ.get('DB_PORT', '5432'),
    }
}
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.redis.RedisCache',
        'LOCATION': 'redis://{}:{}/1'.format(
            os.environ.get('CACHE_HOST', 'localhost'),
            os.environ.get('CACHE_PORT', '6379'),
        ),
    }
}

# Hashage — PBKDF2 SHA256 par défaut (Django), bcrypt en premier si installé
PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.PBKDF2PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher',
]

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 8}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'fr-fr'
TIME_ZONE     = 'Africa/Ouagadougou'
USE_I18N      = True
USE_TZ        = True

# Fichiers statiques — servis directement par Django en DEBUG
STATIC_URL  = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [BASE_DIR / 'static'] if (BASE_DIR / 'static').exists() else []

# Uploads (images propriétés)
MEDIA_URL  = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Helper: lecture d'un booléen depuis l'environnement
def _env_bool(name, default=False):
    return os.environ.get(name, str(default)).lower() in ('1', 'true', 'yes', 'on')

# Sessions
SESSION_ENGINE         = 'django.contrib.sessions.backends.db'
SESSION_COOKIE_AGE     = 86400       # 1 jour
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY   = False       # doit rester False pour les forms JS si besoin

# Sécurité des cookies / HTTPS — pilotée par l'environnement.
# En local (HTTP) ces valeurs restent False ; en production derrière HTTPS,
# il suffit de définir COOKIE_SECURE=True et SSL_REDIRECT=True dans le .env.
SESSION_COOKIE_SECURE           = _env_bool('COOKIE_SECURE', False)
CSRF_COOKIE_SECURE              = _env_bool('COOKIE_SECURE', False)
SECURE_SSL_REDIRECT             = _env_bool('SSL_REDIRECT', False)
SECURE_BROWSER_XSS_FILTER       = True
SECURE_CONTENT_TYPE_NOSNIFF     = True
X_FRAME_OPTIONS                 = 'DENY'
# nginx termine le TLS et transmet X-Forwarded-Proto → Django sait qu'on est en HTTPS
SECURE_PROXY_SSL_HEADER         = ('HTTP_X_FORWARDED_PROTO', 'https')

# Journalisation : les erreurs applicatives vont dans les logs (docker logs),
# jamais exposées à l'utilisateur.
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'simple': {'format': '[{levelname}] {asctime} {name}: {message}', 'style': '{'},
    },
    'handlers': {
        'console': {'class': 'logging.StreamHandler', 'formatter': 'simple'},
    },
    'loggers': {
        'SE':      {'handlers': ['console'], 'level': 'INFO', 'propagate': False},
        'django.security': {'handlers': ['console'], 'level': 'WARNING', 'propagate': False},
    },
}

# Auth
from django.urls import reverse_lazy
LOGIN_URL             = reverse_lazy('connexion')
LOGIN_REDIRECT_URL    = reverse_lazy('accueil')
LOGOUT_REDIRECT_URL   = reverse_lazy('connexion')

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Messages Django → tags CSS cohérents avec les templates
from django.contrib.messages import constants as messages
MESSAGE_TAGS = {
    messages.DEBUG:   'info',
    messages.INFO:    'info',
    messages.SUCCESS: 'success',
    messages.WARNING: 'warning',
    messages.ERROR:   'error',
}