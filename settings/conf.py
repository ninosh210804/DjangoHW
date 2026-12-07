"""Configuration values read from ``settings/.env`` via python-decouple.

Real environment variables take precedence over ``.env`` so production can
be configured without a file. Every variable is prefixed with ``BLOG_`` to
avoid clashes with other projects.
"""

from pathlib import Path

from decouple import Config, Csv, RepositoryEmpty, RepositoryEnv

SETTINGS_DIR = Path(__file__).resolve().parent
ENV_FILE = SETTINGS_DIR / '.env'

ENV_LOCAL = 'local'
ENV_PROD = 'prod'

DEFAULT_ENV_ID = ENV_LOCAL
DEFAULT_LOG_LEVEL = 'INFO'
DEFAULT_DB_NAME = 'blog'
DEFAULT_DB_USER = 'blog'
DEFAULT_DB_HOST = 'localhost'
DEFAULT_DB_PORT = 5432
DEFAULT_JWT_ACCESS_LIFETIME_MINUTES = 15
DEFAULT_JWT_REFRESH_LIFETIME_DAYS = 7

# Only look at settings/.env: decouple's AutoConfig would also search parent
# directories and could silently pick up a foreign .env file.
config = Config(
    RepositoryEnv(ENV_FILE) if ENV_FILE.is_file() else RepositoryEmpty()
)

# Environment selection: ``local`` or ``prod``.
ENV_ID: str = config('BLOG_ENV_ID', default=DEFAULT_ENV_ID)

# Core.
SECRET_KEY: str = config('BLOG_SECRET_KEY')
ALLOWED_HOSTS: list[str] = config('BLOG_ALLOWED_HOSTS', default='', cast=Csv())
LOG_LEVEL: str = config('BLOG_LOG_LEVEL', default=DEFAULT_LOG_LEVEL)

# PostgreSQL (used by settings.env.prod only).
DB_NAME: str = config('BLOG_DB_NAME', default=DEFAULT_DB_NAME)
DB_USER: str = config('BLOG_DB_USER', default=DEFAULT_DB_USER)
DB_PASSWORD: str = config('BLOG_DB_PASSWORD', default='')
DB_HOST: str = config('BLOG_DB_HOST', default=DEFAULT_DB_HOST)
DB_PORT: int = config('BLOG_DB_PORT', default=DEFAULT_DB_PORT, cast=int)

# JWT (simplejwt) token lifetimes.
JWT_ACCESS_LIFETIME_MINUTES: int = config(
    'BLOG_JWT_ACCESS_LIFETIME_MINUTES',
    default=DEFAULT_JWT_ACCESS_LIFETIME_MINUTES,
    cast=int,
)
JWT_REFRESH_LIFETIME_DAYS: int = config(
    'BLOG_JWT_REFRESH_LIFETIME_DAYS',
    default=DEFAULT_JWT_REFRESH_LIFETIME_DAYS,
    cast=int,
)
