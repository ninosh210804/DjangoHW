"""All 50 queries together: the registry, real seeded data, empty database."""

import inspect
from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.db.models import QuerySet
from django.test import SimpleTestCase, TestCase, override_settings
from django.test.utils import CaptureQueriesContext

from apps.blog.constants import MUTATING_QUERY_NUMBERS
from apps.blog.management.commands.queries import sample_arguments
from apps.blog.models import Post
from apps.blog.queries import QUERIES

FAST_HASHER = ['django.contrib.auth.hashers.MD5PasswordHasher']
FIRST, LAST = 1, 50
EMPTY_ALLOWED = {20, 26}  # every seeded user commented; 26 must be empty
EDITED_SHARE = 0.3

# The function names from the assignment.
EXPECTED_NAMES = {
    1: 'categories_by_name',
    2: 'published_posts',
    3: 'newest_published_posts',
    4: 'post_by_slug',
    5: 'active_users_count',
    6: 'has_drafts',
    7: 'published_posts_page',
    8: 'posts_with_word_in_title',
    9: 'users_with_email_domain',
    10: 'posts_without_category',
    11: 'categories_by_slugs',
    12: 'posts_in_month',
    13: 'posts_last_days',
    14: 'posts_between',
    15: 'author_published_posts',
    16: 'posts_with_tag',
    17: 'comments_in_category',
    18: 'users_with_published_posts',
    19: 'posts_without_tags',
    20: 'users_without_comments',
    21: 'posts_with_both_tags',
    22: 'search_posts',
    23: 'published_posts_missing_info',
    24: 'edited_posts',
    25: 'comments_by_post_author',
    26: 'comments_before_post',
    27: 'published_authors_emails',
    28: 'published_posts_overview',
    29: 'posts_stats',
    30: 'average_comments_per_post',
    31: 'categories_with_post_count',
    32: 'categories_with_published_count',
    33: 'top_authors',
    34: 'popular_tags',
    35: 'posts_per_status',
    36: 'users_activity',
    37: 'search_users_by_full_name',
    38: 'published_posts_per_month',
    39: 'posts_with_popularity',
    40: 'get_or_create_tag',
    41: 'publish_old_drafts',
    42: 'tag_category_posts',
    43: 'merge_categories',
    44: 'delete_inactive_users_comments',
    45: 'published_feed',
    46: 'newest_posts_with_tags',
    47: 'categories_with_published_posts',
    48: 'posts_with_last_comment',
    49: 'posts_with_staff_comments',
    50: 'users_with_draft_as_latest_post',
}
READ_QUERIES = [
    number for number in EXPECTED_NAMES if number not in MUTATING_QUERY_NUMBERS
]
# Level 10 has its own limits; every other read query is one SQL query.
MAX_SQL = {46: 2, 47: 2}


def run_command(**options: object) -> str:
    out = StringIO()
    call_command('queries', stdout=out, **options)
    return out.getvalue()


class RegistryTests(SimpleTestCase):
    def test_there_are_fifty_queries_numbered_from_one(self) -> None:
        self.assertEqual(sorted(QUERIES), list(range(FIRST, LAST + 1)))

    def test_function_names_are_the_ones_from_the_assignment(self) -> None:
        names = {number: func.__name__ for number, func in QUERIES.items()}

        self.assertEqual(names, EXPECTED_NAMES)

    def test_every_function_has_a_docstring(self) -> None:
        for number, function in QUERIES.items():
            self.assertTrue(inspect.getdoc(function), f'#{number}')

    def test_every_function_has_type_hints(self) -> None:
        for number, function in QUERIES.items():
            signature = inspect.signature(function)
            self.assertIsNot(
                signature.return_annotation, inspect.Signature.empty, number
            )
            for name, parameter in signature.parameters.items():
                self.assertIsNot(
                    parameter.annotation,
                    inspect.Parameter.empty,
                    f'#{number} {name}',
                )

    def test_data_changing_queries_are_40_to_44(self) -> None:
        self.assertEqual(MUTATING_QUERY_NUMBERS, {40, 41, 42, 43, 44})


@override_settings(PASSWORD_HASHERS=FAST_HASHER)
class SeededDataTests(TestCase):
    @classmethod
    def setUpTestData(cls) -> None:
        call_command('seed', stdout=StringIO())

    def call(self, number: int) -> tuple[object, int]:
        """Run a query like the command does: (result, number of SQL)."""
        arguments = sample_arguments().get(number, {})
        with CaptureQueriesContext(connection) as context:
            result = QUERIES[number](**arguments)
            if isinstance(result, QuerySet):
                result = list(result)
        return result, len(context.captured_queries)

    def test_read_queries_make_one_sql_query(self) -> None:
        for number in READ_QUERIES:
            _, sql_count = self.call(number)
            self.assertLessEqual(sql_count, MAX_SQL.get(number, 1), number)

    def test_published_feed_is_exactly_one_query(self) -> None:
        self.assertEqual(self.call(45)[1], 1)

    def test_sample_arguments_give_a_result_that_is_not_empty(self) -> None:
        for number in READ_QUERIES:
            if number in EMPTY_ALLOWED:
                continue
            result, _ = self.call(number)
            if isinstance(result, list | dict):
                self.assertTrue(result, f'#{number} is empty')
            else:
                self.assertTrue(result or result == 0, f'#{number}')
            self.assertIsNotNone(result, number)

    def test_query_26_comments_before_post_is_empty(self) -> None:
        result, _ = self.call(26)

        self.assertEqual(result, [])

    def test_query_24_returns_about_thirty_percent_of_the_posts(self) -> None:
        result, _ = self.call(24)

        total = Post.objects.count()
        self.assertEqual(len(result), round(total * EDITED_SHARE))

    def test_all_queries_but_40_to_44_run_without_arguments(self) -> None:
        output = run_command()

        for number in READ_QUERIES:
            self.assertIn(f'#{number} {EXPECTED_NAMES[number]} — ', output)
        for number in MUTATING_QUERY_NUMBERS:
            self.assertNotIn(f'#{number} {EXPECTED_NAMES[number]}', output)

    def test_each_data_changing_query_runs_with_number(self) -> None:
        for number in sorted(MUTATING_QUERY_NUMBERS):
            output = run_command(number=number)

            self.assertIn(f'#{number} {EXPECTED_NAMES[number]} — ', output)

    def test_data_changing_queries_can_be_run_twice(self) -> None:
        for number in sorted(MUTATING_QUERY_NUMBERS):
            run_command(number=number)
            run_command(number=number)

    def test_publishing_old_drafts_is_one_sql_query(self) -> None:
        self.assertIn(
            '#41 publish_old_drafts — 1 SQL query', run_command(number=41)
        )

    def test_sql_option_prints_the_sql_of_a_real_query(self) -> None:
        output = run_command(number=6, sql=True)

        self.assertIn('#6 has_drafts — 1 SQL query', output)
        self.assertIn('FROM "blog_post"', output)
        self.assertIn('LIMIT 1', output)
        self.assertTrue(output.rstrip().endswith('True'))


class EmptyDatabaseTests(TestCase):
    def test_read_queries_do_not_crash(self) -> None:
        output = run_command()

        for number in READ_QUERIES:
            self.assertIn(f'#{number} {EXPECTED_NAMES[number]} — ', output)

    def test_changing_queries_that_need_no_data_do_not_crash(self) -> None:
        for number in (40, 41, 44):
            run_command(number=number)

    def test_queries_that_need_seed_data_give_a_clear_error(self) -> None:
        for number in (42, 43):
            with self.assertRaisesMessage(CommandError, 'seed'):
                run_command(number=number)
