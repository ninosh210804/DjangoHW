"""Run the ORM queries of Homework 3 and show how many SQL queries they make.

python manage.py queries                   # all, except 40-44
python manage.py queries --number 31       # one query (also 40-44)
python manage.py queries --number 6 --sql  # also print the SQL
"""

from collections.abc import Callable
from datetime import date, timedelta
from textwrap import shorten
from typing import Any

from django.core.exceptions import ObjectDoesNotExist
from django.core.management.base import (
    BaseCommand,
    CommandError,
    CommandParser,
)
from django.db import connection
from django.db.models import Count, Model, QuerySet
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from django.utils.text import slugify

from apps.auths.models import User
from apps.blog.constants import (
    CATEGORY_NAMES,
    MISSING_DATA_ERROR,
    MUTATING_QUERY_NUMBERS,
    QUERIES_PREVIEW_ROWS,
    QUERIES_ROW_WIDTH,
    SAMPLE_CATEGORIES,
    SAMPLE_DAYS,
    SAMPLE_LAST_NAME_LETTERS,
    SAMPLE_MIN_POSTS,
    SAMPLE_MISSING,
    SAMPLE_OLD_DRAFT_DAYS,
    SAMPLE_PAGE,
    SAMPLE_PERIOD_DAYS,
    SAMPLE_TAG_NAME,
    SEED_EMAIL_DOMAIN,
    TAG_NAMES,
    TRANSACTION_STATEMENTS,
    UNKNOWN_QUERY_ERROR,
)
from apps.blog.models import Post
from apps.blog.queries import QUERIES


def author_email() -> str:
    """The email of a user who has published posts."""
    email = (
        User.objects.filter(posts__status=Post.Status.PUBLISHED)
        .values_list('email', flat=True)
        .first()
    )
    return email or SAMPLE_MISSING


def tag_slug_pair() -> list[str]:
    """The slugs of two tags that one post has, so a post is found."""
    post = (
        Post.objects.annotate(tag_count=Count('tags'))
        .filter(tag_count__gte=2)
        .first()
    )
    if post is None:
        return [slugify(name) for name in TAG_NAMES[:2]]
    return list(post.tags.values_list('slug', flat=True)[:2])


def full_name_part(user: User | None) -> str:
    """The first name and the start of the last name: "john smi"."""
    if user is None:
        return SAMPLE_MISSING
    return f'{user.first_name} {user.last_name[:SAMPLE_LAST_NAME_LETTERS]}'


def sample_arguments() -> dict[int, dict[str, Any]]:
    """Values the command passes to the queries that take arguments.

    The form is ``{number: {argument: value}}``. The values are chosen to
    give a result that is not empty. Slugs come from the seed lists and the
    rest is taken from the database.
    """
    newest = Post.objects.order_by('-created_at').first()
    user = User.objects.order_by('email').first()
    title_words = newest.title.split() if newest else []
    today = timezone.localdate()
    first_tag, second_tag = tag_slug_pair()
    return {
        4: {'slug': newest.slug if newest else SAMPLE_MISSING},
        7: {'page': SAMPLE_PAGE},
        8: {'word': title_words[0] if title_words else SAMPLE_MISSING},
        9: {'domain': SEED_EMAIL_DOMAIN},
        11: {
            'slugs': [
                slugify(name) for name in CATEGORY_NAMES[:SAMPLE_CATEGORIES]
            ]
        },
        # The month of the newest post, so the result is not empty.
        12: {
            'year': newest.created_at.year if newest else today.year,
            'month': newest.created_at.month if newest else today.month,
        },
        13: {'days': SAMPLE_DAYS},
        14: {
            'start': today - timedelta(days=SAMPLE_PERIOD_DAYS),
            'end': today,
        },
        15: {'email': author_email()},
        16: {'tag_slug': slugify(TAG_NAMES[0])},
        17: {'category_slug': slugify(CATEGORY_NAMES[0])},
        21: {'first_slug': first_tag, 'second_slug': second_tag},
        22: {'text': title_words[0] if title_words else SAMPLE_MISSING},
        34: {'min_posts': SAMPLE_MIN_POSTS},
        # Part of a full name, like "john smi" for John Smith.
        37: {'text': full_name_part(user)},
        # Queries 40-44 change the data: run them with --number.
        40: {'name': SAMPLE_TAG_NAME},
        41: {'days': SAMPLE_OLD_DRAFT_DAYS},
        42: {
            'category_slug': slugify(CATEGORY_NAMES[0]),
            'tag_slug': slugify(TAG_NAMES[0]),
        },
        43: {
            'source_slug': slugify(CATEGORY_NAMES[-1]),
            'target_slug': slugify(CATEGORY_NAMES[-2]),
        },
    }


def format_value(value: object, annotations: list[str] | None = None) -> str:
    """Text of one value; model objects also show their annotations."""
    if isinstance(value, Model):
        text = str(value)
        extra = {name: getattr(value, name) for name in annotations or []}
        return f'{text} {extra}' if extra else text
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        # A date reads better as 2026-01-01T00:00:00+00:00 than as
        # datetime.datetime(2026, 1, 1, 0, 0, tzinfo=...).
        return repr(
            {
                key: item.isoformat() if isinstance(item, date) else item
                for key, item in value.items()
            }
        )
    if isinstance(value, tuple):
        return f'({", ".join(format_value(item) for item in value)})'
    return repr(value)


def count_label(number: int, singular: str, plural: str) -> str:
    return f'{number} {singular if number == 1 else plural}'


class Command(BaseCommand):
    help = 'Run the ORM queries and show the result and the SQL count.'

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            '--number',
            type=int,
            help='Run only this query (this also works for 40-44)',
        )
        parser.add_argument(
            '--sql',
            action='store_true',
            help='Also print the SQL sent to the database',
        )

    def handle(self, *args: Any, **options: Any) -> None:
        number: int | None = options['number']
        show_sql: bool = options['sql']

        if number is None:
            numbers = [
                query_number
                for query_number in sorted(QUERIES)
                if query_number not in MUTATING_QUERY_NUMBERS
            ]
        elif number in QUERIES:
            numbers = [number]
        else:
            raise CommandError(
                UNKNOWN_QUERY_ERROR.format(
                    number=number,
                    numbers=f'{min(QUERIES)} to {max(QUERIES)}',
                )
            )

        arguments = sample_arguments()
        for query_number in numbers:
            self._run(
                query_number,
                QUERIES[query_number],
                arguments.get(query_number, {}),
                show_sql,
            )

    def _run(
        self,
        number: int,
        function: Callable[..., object],
        arguments: dict[str, Any],
        show_sql: bool,
    ) -> None:
        annotations: list[str] = []
        try:
            with CaptureQueriesContext(connection) as context:
                result = function(**arguments)
                if isinstance(result, QuerySet):
                    # A QuerySet is lazy: it runs here, inside the block.
                    annotations = list(result.query.annotations)
                    result = list(result)
        except ObjectDoesNotExist as error:
            raise CommandError(
                MISSING_DATA_ERROR.format(number=number, error=error)
            ) from error

        sql_statements = [
            query['sql']
            for query in context.captured_queries
            if not query['sql'].upper().startswith(TRANSACTION_STATEMENTS)
        ]
        label = count_label(len(sql_statements), 'SQL query', 'SQL queries')
        self.stdout.write(
            self.style.MIGRATE_HEADING(f'#{number} {function.__name__}')
            + f' — {label}'
        )
        if show_sql:
            for statement in sql_statements:
                self.stdout.write(statement)
        self._write_result(result, annotations)

    def _write_result(self, result: object, annotations: list[str]) -> None:
        """Print a value, or the first rows and the number of rows."""
        if isinstance(result, dict):
            rows = [f'{key}: {value}' for key, value in result.items()]
            unit = ('key', 'keys')
        elif isinstance(result, list):
            rows = [format_value(row, annotations) for row in result]
            unit = ('row', 'rows')
        else:
            self._write_row(format_value(result, annotations))
            return
        for row in rows[:QUERIES_PREVIEW_ROWS]:
            self._write_row(row)
        self._write_row(f'({count_label(len(rows), *unit)})')

    def _write_row(self, text: str) -> None:
        self.stdout.write(f'  {shorten(text, QUERIES_ROW_WIDTH)}')
