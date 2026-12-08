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
    blog/            posts, comments, categories, tags, admin,
                     seed command, 50 ORM queries (queries.py)
settings/            Django project package and configuration root
    .env             secrets (never committed, see .env.example)
    conf.py          reads .env via python-decouple
    base.py          shared settings
    urls.py  wsgi.py  asgi.py
    env/
        local.py     DEBUG=True, SQLite
        prod.py      DEBUG=False, PostgreSQL
templates/           admin/index.html (dashboard page)
docs/                ERD (erd.svg, erd.mmd), screenshots/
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
python manage.py seed                    # optional: fake data, see Seeding
python manage.py queries                 # optional: the ORM queries, see Queries
python manage.py createsuperuser         # asks for email, names, password
python manage.py runserver               # admin: http://127.0.0.1:8000/admin/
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
| `BLOG_REDIS_URL` | `redis://localhost:6379/0` | Redis for the cache and the Celery queue |
| `BLOG_DB_NAME`, `BLOG_DB_USER`, `BLOG_DB_PASSWORD`, `BLOG_DB_HOST`, `BLOG_DB_PORT` | `blog`, `blog`, empty, `localhost`, `5432` | PostgreSQL (prod only) |

## Seeding

`python manage.py seed` fills an empty (or non-empty) database with fake
data: users, categories, tags, posts and comments. It is meant for
development, so it needs Faker, which lives in `requirements/dev.txt` (not in
`prod.txt`).

| Argument | Default | Description |
| --- | --- | --- |
| `--users N` | `20` | number of users to create |
| `--posts N` | `100` | number of posts to create |
| `--comments N` | `500` | number of comments to create |
| `--clear` | off | delete existing data first (superusers are kept) |

```bash
python manage.py seed                                     # defaults
python manage.py seed --users 50 --posts 300 --comments 1500
python manage.py seed --clear --users 5 --posts 20 --comments 50
```

```
$ python manage.py seed --clear --users 5 --posts 20 --comments 50
Existing data deleted (superusers were kept).
Users:       5 created
Categories:  8 created
Tags:       20 created
Posts:      20 created
Comments:   50 created
Done in 0.16 seconds
```

What the command creates:

- Users with unique emails. All of them share one password,
  `SEED_PASSWORD` in [`apps/blog/constants.py`](apps/blog/constants.py)
  (`seed-password-123`); it is hashed once, not once per user.
- 8 categories and 20 tags (created if missing, so a rerun does not fail).
- Posts with unique slugs: 70% published and 30% drafts, 10% without a
  category and 0 to 5 tags each.
- Comments, only on published posts.
- Realistic dates: every post is created at a random moment of the last
  365 days. About 30% of the posts were edited 1 to 30 days later (never
  after now), the other posts have `updated_at` equal to `created_at`. A
  comment is written at a random moment between its post and now. The
  numbers are constants in [`apps/blog/constants.py`](apps/blog/constants.py).
- Everything is inserted with `bulk_create` in one transaction, so a failed
  run changes nothing (this includes `--clear`).

The command stops with a clear error (and changes nothing) for a negative
number, when posts or comments are requested but there are no users, and when
comments are requested but there are no published posts.

## Admin

The admin uses [Django Unfold](https://github.com/unfoldadmin/django-unfold)
and lives at `/admin/`. Log in with the superuser from `createsuperuser`.
The settings are in the `UNFOLD` dictionary in
[`settings/base.py`](settings/base.py); the callbacks they use (environment
badge, drafts counter, dashboard data) are in
[`apps/blog/callbacks.py`](apps/blog/callbacks.py).

- Sidebar: Overview (Dashboard), Content (Posts with a drafts counter,
  Comments, Categories, Tags) and Users & Access (Users, Groups), which only
  superusers see.
- A **Local** (orange) or **Production** (red) badge in the header, taken from
  `BLOG_ENV_ID`.
- Search through all models with `Cmd/Ctrl + K`, and a site switcher with
  links to the repository and the Unfold docs.

### Dashboard

![Dashboard](docs/screenshots/dashboard.png)

Cards (users, published posts, drafts, comments) that link to the filtered
lists, a bar chart of posts per category (posts without a category get their
own bar), a table of the five authors with the most posts and progress bars
for published versus draft posts. The numbers are calculated by the database
with a fixed number of queries.

### Posts

![Post list with filters open](docs/screenshots/post-list.png)

The list has All / Published / Drafts tabs, colored status labels, a tags
dropdown, comment counts and a row of actions. Filters (status, category,
tags, author, created date range) stay open next to the list on wide
screens. Rows expand to show their latest comments. Bulk actions publish
posts or move them to drafts; **Publish all drafts** is in the page header.

![Post edit page](docs/screenshots/post-edit.png)

The edit page is split into the Content, Classification and Meta tabs, has a
rich text editor for the body, comments as an inline tab, a **Save & publish**
button and a warning when the form has unsaved changes.

### Users

![User list](docs/screenshots/user-list.png)

Users show an avatar with initials, name and email, active and staff labels
and the number of posts. They can be filtered, and **Activate** and
**Deactivate** actions work on several users at once (you cannot deactivate
yourself).

Categories and tags show how many posts use them and can be searched by name;
comments can be searched and filtered by post, author and date.

## Queries

Homework 3 is 50 Django ORM queries on the seeded data. Run `seed` first,
because the queries need posts, comments, tags and users to work on.

- [`apps/blog/queries.py`](apps/blog/queries.py): one function per query and
  the `QUERIES` dict `{number: function}` at the bottom.
- [`apps/blog/management/commands/queries.py`](apps/blog/management/commands/queries.py):
  the command that runs them.

| Command | What it does |
| --- | --- |
| `python manage.py queries` | runs all queries except 40-44 (they change the data) |
| `python manage.py queries --number 31` | runs only query 31; this also works for 40-44 |
| `python manage.py queries --number 6 --sql` | also prints the SQL sent to the database |

```
$ python manage.py queries --number 31
#31 categories_with_post_count — 1 SQL query
  Career {'post_count': 15}
  Python {'post_count': 15}
  Web Development {'post_count': 15}
  DevOps {'post_count': 13}
  Testing {'post_count': 10}
  (8 rows)

$ python manage.py queries --number 6 --sql
#6 has_drafts — 1 SQL query
SELECT 1 AS "a" FROM "blog_post" WHERE "blog_post"."status" = 'draft' LIMIT 1
  True
```

For every query the command prints the number and the function name, how
many SQL queries it made and the result. A list or QuerySet shows its first 5
rows and the total number of rows; model objects also show the values added
by `annotate()` (`{'post_count': 15}`). Statements that only control a
transaction (`BEGIN`, `SAVEPOINT`, ...) are not counted. A number that does not
exist is a `CommandError`.

Queries with arguments get sample values from `sample_arguments()` in the
command: a dict `{number: {argument: value}}`. Slugs and the email domain come
from the seed lists, and the rest (the email of an author, a title word, a
month that has posts) is read from the database, so the results are not empty.
Queries 20 (every seeded user has commented) and 26 (it must be empty) may
return no rows.

**Queries 40-44 change the data** (they create a tag, publish old drafts, tag and
merge categories and delete comments). They run only with `--number`. They can
be run again safely; `python manage.py seed --clear` brings back fresh data.

| Level | Queries | What they show |
| --- | --- | --- |
| 1 First queries | 1-7 | `order_by`, slicing, `first()`, `count()`, `exists()` |
| 2 Field lookups | 8-14 | `icontains`, `iendswith`, `isnull`, `in`, `year`/`month`, `date__range` |
| 3 Relations | 15-21 | `author__email`, `distinct()`, two chained `filter()` calls for "both tags" |
| 4 Q and F | 22-26 | `Q` objects joined with OR, `F` across fields and relations |
| 5 values | 27-28 | `values_list(flat=True)`, `values()` with `F` and `Coalesce` |
| 6 aggregate | 29-30 | `Count(filter=...)`, `Min`, `Max`, `Avg` over an annotation |
| 7 annotate | 31-36 | `Count`, `HAVING`, `values().annotate()`, `distinct=True` |
| 8 Functions | 37-39 | `Concat`, `TruncMonth`, `Case`/`When` |
| 9 Changing data | 40-44 | `get_or_create`, `update()`, `add()`, `delete()`, a transaction |
| 10 N+1 | 45-47 | `select_related`, `prefetch_related` with `Prefetch` |
| 11 Subquery | 48-50 | `Subquery`, `OuterRef`, `Exists` |

Every read query makes exactly 1 SQL query. Queries 46 and 47 make 2 and
query 45 makes 1 however many rows there are. The tests in
`apps/blog/test_queries_*.py` check the results and the number of queries.

## Authentication

| Method | Endpoint | Body |
| --- | --- | --- |
| POST | `/api/auths/v1/users/register` | `{"email": "...", "password": "...", "first_name": "...", "last_name": "..."}` |
| POST | `/api/auths/v1/users/login` | `{"email": "...", "password": "..."}` |
| POST | `/api/auths/v1/token/refresh` | `{"refresh": "..."}` |
| GET, PATCH | `/api/auths/v1/users/me` | PATCH: `{"first_name": "...", "last_name": "..."}` |

Login answers with the user in the body and the tokens in the response
headers `X-Access-Token` and `X-Refresh-Token`. Send the access token in every
request as `Authorization: Bearer <access>`. It lives 15 minutes; `token/refresh`
takes the refresh token (1 day) and answers with a new access token in the
`X-Access-Token` header.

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
