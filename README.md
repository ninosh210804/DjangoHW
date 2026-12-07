# Blog API

REST API for a blog built with Django and Django REST framework.
Authentication uses JWT and users log in with their email address.

## Entity-relationship diagram

![ERD of the blog API models](docs/erd.svg)

The editable Mermaid description of the same diagram is in
[`docs/erd.mmd`](docs/erd.mmd).

- `apps.auths` — custom `User` model (email login) and JWT authentication.
- `apps.blog` — `Category`, `Tag`, `Post` and `Comment`.

Deleting a `User` cascades to their posts and comments, deleting a `Post`
cascades to its comments, and deleting a `Category` sets `Post.category` to
`NULL`.

## Project structure

```
manage.py
requirements/        base.txt, dev.txt, prod.txt
logs/                log files (ignored by git)
apps/
    auths/           custom user model, JWT authentication
    blog/            posts, comments, categories, tags
settings/            Django project package and configuration root
    .env             secrets (never committed, see .env.example)
    conf.py          reads .env via python-decouple
    base.py          shared settings
    urls.py  wsgi.py  asgi.py
    env/
        local.py     DEBUG=True, SQLite
        prod.py      DEBUG=False, PostgreSQL
docs/                ERD (erd.svg, erd.mmd)
```

Load order: `manage.py` → `settings/env/local.py` → `settings/base.py` →
`settings/conf.py` → `settings/.env`. `manage.py` reads `BLOG_ENV_ID` to pick
`settings.env.local` or `settings.env.prod`.

## Getting started

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements/dev.txt      # prod: requirements/prod.txt
cp settings/.env.example settings/.env   # then set BLOG_SECRET_KEY
python manage.py migrate
python manage.py createsuperuser         # asks for email, names, password
python manage.py runserver
```

### Environment variables

All variables are prefixed with `BLOG_`. Real environment variables take
precedence over `settings/.env`.

| Variable | Default | Description |
| --- | --- | --- |
| `BLOG_ENV_ID` | `local` | `local` or `prod` |
| `BLOG_SECRET_KEY` | — (required) | Django secret key |
| `BLOG_ALLOWED_HOSTS` | empty | comma-separated hosts |
| `BLOG_LOG_LEVEL` | `INFO` | log level for `logs/django.log` and console |
| `BLOG_JWT_ACCESS_LIFETIME_MINUTES` | `15` | access token lifetime |
| `BLOG_JWT_REFRESH_LIFETIME_DAYS` | `7` | refresh token lifetime |
| `BLOG_DB_NAME`, `BLOG_DB_USER`, `BLOG_DB_PASSWORD`, `BLOG_DB_HOST`, `BLOG_DB_PORT` | `blog`, `blog`, empty, `localhost`, `5432` | PostgreSQL (prod only) |

## Authentication

| Method | Endpoint | Body |
| --- | --- | --- |
| POST | `/api/auth/token/` | `{"email": "...", "password": "..."}` → `access` + `refresh` |
| POST | `/api/auth/token/refresh/` | `{"refresh": "..."}` → new `access` |
| POST | `/api/auth/token/verify/` | `{"token": "..."}` |

Send the access token as `Authorization: Bearer <access>`.

## Development

```bash
ruff check .          # lint (PEP 8, naming, type hints, import order)
ruff format .         # format
python manage.py test # run the tests
```

Import order: standard library and third-party packages, then Django REST
framework, then Django, then local code.

## Git workflow

Each homework lives on its own branch (`hw1`, `hw2`, …) and is merged into
`main`. Branches are never deleted.
