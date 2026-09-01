import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# --- Configuration pilotable par variables d'environnement ---
# En local, sans rien définir, ces valeurs par défaut reproduisent
# exactement le comportement actuel du projet.
# Plus tard (exercice Docker), il suffira de définir ces variables
# dans le fichier .env / docker-compose.yml pour les surcharger.
SECRET_KEY = os.environ.get(
    'DJANGO_SECRET_KEY',
    'd$irgqs^op+=5okx1@ov@r11_q+t*86dbu^8j@o=2u8_q0@(+o',
)
DEBUG = os.environ.get('DJANGO_DEBUG', 'True') == 'True'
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
        'PASSWORD': os.environ.get('POSTGRES_PASSWORD', '5472'),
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

# Sessions
SESSION_ENGINE         = 'django.contrib.sessions.backends.db'
SESSION_COOKIE_AGE     = 86400       # 1 jour
SESSION_COOKIE_SECURE  = False       # True en prod (HTTPS)
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY   = False       # doit rester False pour les forms JS si besoin

# Sécurité désactivée en local (activer en prod)
SECURE_SSL_REDIRECT             = False
SECURE_BROWSER_XSS_FILTER       = True
SECURE_CONTENT_TYPE_NOSNIFF     = True
X_FRAME_OPTIONS                 = 'DENY'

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