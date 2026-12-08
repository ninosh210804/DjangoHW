"""Settings shared by every environment.

Environment-specific modules live in ``settings/env/`` and start with
``from settings.base import *``. Values that come from ``.env`` are
imported from ``settings.conf``.
"""

from pathlib import Path

from django.urls import reverse_lazy

from apps.auths.constants import (
    ACCESS_TOKEN_LIFETIME,
    REFRESH_TOKEN_LIFETIME,
)
from apps.blog.callbacks import (
    posts_all_link,
    posts_drafts_link,
    posts_published_link,
)
from settings import conf

BASE_DIR = Path(__file__).resolve().parent.parent
LOGS_DIR = BASE_DIR / 'logs'

LOG_FILE_NAME = 'django.log'
LOG_FILE_MAX_BYTES = 5 * 1024 * 1024
LOG_FILE_BACKUP_COUNT = 3

SECRET_KEY = conf.SECRET_KEY
ALLOWED_HOSTS = conf.ALLOWED_HOSTS
DEBUG = False  # overridden in settings.env.local

# Unfold must be listed above django.contrib.admin, otherwise its templates
# and styles are not applied.
UNFOLD_APPS = [
    'unfold',
    'unfold.contrib.filters',
    'unfold.contrib.forms',
]

DJANGO_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
]

THIRD_PARTY_APPS = [
    'rest_framework',
]

LOCAL_APPS = [
    'apps.auths',
    'apps.blog',
]

INSTALLED_APPS = UNFOLD_APPS + DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'settings.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],  # overrides admin/index.html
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

WSGI_APPLICATION = 'settings.wsgi.application'
ASGI_APPLICATION = 'settings.asgi.application'

# Must be set before the first migration. The label is the app label
# (last segment of the app name), not the dotted path.
AUTH_USER_MODEL = 'auths.User'

# DATABASES is defined per environment (settings.env.local / .prod).

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.'
        'UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.'
        'MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.'
        'CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.'
        'NumericPasswordValidator',
    },
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Redis is the cache of the project (Django's own backend, no extra
# package besides ``redis``). Django adds a prefix to every key: the key
# "categories" is stored as ":1:categories".
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.redis.RedisCache',
        'LOCATION': conf.REDIS_URL,
    },
}

# --- Celery: background tasks, Redis is the queue ------------------------
# Celery reads every setting with the CELERY_ prefix (settings/celery.py).
CELERY_BROKER_URL = conf.REDIS_URL
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
# The project has its own queue: a worker of another project that uses the
# same Redis (the default queue is called "celery") does not take our tasks.
CELERY_TASK_DEFAULT_QUEUE = 'blog'
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True

# --- Email ---------------------------------------------------------------
# A fake sender: the project never sends a real email (see EMAIL_BACKEND in
# settings/env/local.py, the emails are printed to the console).
DEFAULT_FROM_EMAIL = 'noreply@blog.local'

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ],
    # Closed by default: an endpoint that is meant for everyone must say so
    # with its own permission_classes.
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    # 2026-05-14T09:31:00Z (the time zone of the project is UTC).
    'DATETIME_FORMAT': '%Y-%m-%dT%H:%M:%SZ',
}

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': ACCESS_TOKEN_LIFETIME,
    'REFRESH_TOKEN_LIFETIME': REFRESH_TOKEN_LIFETIME,
    'AUTH_HEADER_TYPES': ('Bearer',),
}

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{asctime} {levelname} {name} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
        'file': {
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': LOGS_DIR / LOG_FILE_NAME,
            'maxBytes': LOG_FILE_MAX_BYTES,
            'backupCount': LOG_FILE_BACKUP_COUNT,
            'formatter': 'verbose',
        },
    },
    'root': {
        'handlers': ['console', 'file'],
        'level': conf.LOG_LEVEL,
    },
}


# --- Django Unfold admin -------------------------------------------------

GITHUB_REPOSITORY_URL = 'https://github.com/ninosh210804/DjangoHW'
UNFOLD_DOCS_URL = 'https://unfoldadmin.com/docs/'

# Tailwind "teal" shades (https://tailwindcss.com/docs/colors).
UNFOLD_PRIMARY_COLORS = {
    '50': '#f0fdfa',
    '100': '#ccfbf1',
    '200': '#99f6e4',
    '300': '#5eead4',
    '400': '#2dd4bf',
    '500': '#14b8a6',
    '600': '#0d9488',
    '700': '#0f766e',
    '800': '#115e59',
    '900': '#134e4a',
    '950': '#042f2e',
}

# Callbacks are given as dotted paths: they are imported lazily, after the
# app registry is ready (see apps/blog/callbacks.py).
UNFOLD = {
    'SITE_TITLE': 'Blog API',
    'SITE_HEADER': 'Blog API',
    'SITE_SUBHEADER': 'Content administration',
    'SITE_SYMBOL': 'edit_note',  # Material Symbols icon name
    'COLORS': {'primary': UNFOLD_PRIMARY_COLORS},
    'ENVIRONMENT': 'apps.blog.callbacks.environment_callback',
    'DASHBOARD_CALLBACK': 'apps.blog.callbacks.dashboard_callback',
    'SITE_DROPDOWN': [
        {
            'icon': 'code',
            'title': 'GitHub repository',
            'link': GITHUB_REPOSITORY_URL,
        },
        {
            'icon': 'menu_book',
            'title': 'Unfold documentation',
            'link': UNFOLD_DOCS_URL,
        },
    ],
    # Cmd+K / Ctrl+K: search over pages and over the objects of all models.
    'COMMAND': {
        'search_models': True,
        'show_history': True,
    },
    # Tabs above the post list: All / Published / Drafts.
    'TABS': [
        {
            'models': ['blog.post'],
            'items': [
                {'title': 'All', 'link': posts_all_link},
                {'title': 'Published', 'link': posts_published_link},
                {'title': 'Drafts', 'link': posts_drafts_link},
            ],
        },
    ],
    'SIDEBAR': {
        'show_search': False,
        'show_all_applications': False,
        'navigation': [
            {
                'title': 'Overview',
                'items': [
                    {
                        'title': 'Dashboard',
                        'icon': 'dashboard',
                        'link': reverse_lazy('admin:index'),
                    },
                ],
            },
            {
                'title': 'Content',
                'separator': True,
                'items': [
                    {
                        'title': 'Posts',
                        'icon': 'article',
                        'link': reverse_lazy('admin:blog_post_changelist'),
                        'badge': 'apps.blog.callbacks.drafts_badge',
                        'badge_variant': 'warning',
                    },
                    {
                        'title': 'Comments',
                        'icon': 'forum',
                        'link': reverse_lazy('admin:blog_comment_changelist'),
                    },
                    {
                        'title': 'Categories',
                        'icon': 'category',
                        'link': reverse_lazy('admin:blog_category_changelist'),
                    },
                    {
                        'title': 'Tags',
                        'icon': 'sell',
                        'link': reverse_lazy('admin:blog_tag_changelist'),
                    },
                ],
            },
            {
                'title': 'Users & Access',
                'separator': True,
                'items': [
                    {
                        'title': 'Users',
                        'icon': 'person',
                        'link': reverse_lazy('admin:auths_user_changelist'),
                        'permission': 'apps.blog.callbacks.superuser_only',
                    },
                    {
                        'title': 'Groups',
                        'icon': 'group',
                        'link': reverse_lazy('admin:auth_group_changelist'),
                        'permission': 'apps.blog.callbacks.superuser_only',
                    },
                ],
            },
        ],
    },
}
