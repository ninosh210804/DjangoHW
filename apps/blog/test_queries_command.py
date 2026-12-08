from datetime import UTC, datetime
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import transaction
from django.test import TestCase

from apps.blog.constants import QUERIES_PREVIEW_ROWS
from apps.blog.factories import create_category, create_post
from apps.blog.management.commands import queries as command_module
from apps.blog.models import Category, Post


def run_command(**options: object) -> str:
    """Run the queries command and return what it printed."""
    out = StringIO()
    call_command('queries', stdout=out, **options)
    return out.getvalue()


def fake_queries() -> dict[int, object]:
    """A few small functions that stand for the real queries."""

    def list_of_categories() -> object:
        return Category.objects.order_by('name')

    def count_posts() -> int:
        return Post.objects.count()

    def changes_data() -> int:
        return Post.objects.filter(status=Post.Status.DRAFT).update(
            status=Post.Status.PUBLISHED
        )

    return {1: list_of_categories, 2: count_posts, 40: changes_data}


def use_fake_queries(test: TestCase) -> None:
    """Make the command run the fake queries without sample arguments."""
    for name, value in (
        ('QUERIES', fake_queries()),
        ('sample_arguments', dict),
    ):
        patcher = mock.patch.object(command_module, name, value)
        patcher.start()
        test.addCleanup(patcher.stop)


class OutputFormatTests(TestCase):
    def setUp(self) -> None:
        use_fake_queries(self)

    def test_header_has_number_name_and_sql_count(self) -> None:
        output = run_command(number=2)

        self.assertIn('#2 count_posts — 1 SQL query\n', output)

    def test_plural_form_for_zero_queries(self) -> None:
        def no_database() -> int:
            return 7

        with mock.patch.object(command_module, 'QUERIES', {1: no_database}):
            output = run_command(number=1)

        self.assertIn('#1 no_database — 0 SQL queries', output)
        self.assertIn('  7', output)

    def test_scalar_result_is_printed_on_one_line(self) -> None:
        create_post()
        create_post()

        output = run_command(number=2)

        self.assertEqual(output.splitlines()[1], '  2')

    def test_queryset_is_run_inside_the_counted_block(self) -> None:
        create_category('Python')

        output = run_command(number=1)

        self.assertIn('#1 list_of_categories — 1 SQL query', output)
        self.assertIn('  Python', output)
        self.assertIn('  (1 row)', output)

    def test_only_the_first_rows_are_shown_but_all_are_counted(self) -> None:
        total = QUERIES_PREVIEW_ROWS + 3
        for number in range(total):
            create_category(f'Category {number:02d}')

        lines = run_command(number=1).splitlines()

        shown = [line for line in lines if line.startswith('  Category')]
        self.assertEqual(len(shown), QUERIES_PREVIEW_ROWS)
        self.assertEqual(lines[-1], f'  ({total} rows)')

    def test_dict_result_is_printed_one_key_per_line(self) -> None:
        def stats() -> dict[str, int]:
            return {'total': 3, 'published': 2}

        with mock.patch.object(command_module, 'QUERIES', {1: stats}):
            lines = run_command(number=1).splitlines()

        self.assertEqual(
            lines[1:], ['  total: 3', '  published: 2', '  (2 keys)']
        )

    def test_list_of_dicts_is_printed_one_dict_per_row(self) -> None:
        def per_status() -> list[dict[str, object]]:
            return [{'status': 'draft', 'count': 3}]

        with mock.patch.object(command_module, 'QUERIES', {1: per_status}):
            lines = run_command(number=1).splitlines()

        self.assertEqual(
            lines[1:], ["  {'status': 'draft', 'count': 3}", '  (1 row)']
        )

    def test_dates_in_dict_rows_are_printed_as_iso_text(self) -> None:
        def per_month() -> list[dict[str, object]]:
            return [{'month': datetime(2026, 1, 1, tzinfo=UTC), 'count': 2}]

        with mock.patch.object(command_module, 'QUERIES', {1: per_month}):
            lines = run_command(number=1).splitlines()

        self.assertEqual(
            lines[1], "  {'month': '2026-01-01T00:00:00+00:00', 'count': 2}"
        )

    def test_empty_queryset(self) -> None:
        output = run_command(number=1)

        self.assertIn('  (0 rows)', output)

    def test_sql_is_printed_only_with_the_sql_option(self) -> None:
        self.assertNotIn('SELECT', run_command(number=2))
        self.assertIn('SELECT COUNT(*)', run_command(number=2, sql=True))

    def test_sql_comes_between_the_header_and_the_result(self) -> None:
        create_post()

        lines = run_command(number=2, sql=True).splitlines()

        self.assertTrue(lines[0].startswith('#2 count_posts'))
        self.assertTrue(lines[1].startswith('SELECT'))
        self.assertEqual(lines[2], '  1')


class SelectionTests(TestCase):
    def setUp(self) -> None:
        use_fake_queries(self)

    def test_all_queries_run_except_the_ones_that_change_data(self) -> None:
        output = run_command()

        self.assertIn('#1 list_of_categories', output)
        self.assertIn('#2 count_posts', output)
        self.assertNotIn('#40', output)

    def test_a_query_that_changes_data_runs_with_number(self) -> None:
        create_post(status=Post.Status.DRAFT)

        output = run_command(number=40)

        self.assertIn('#40 changes_data', output)
        self.assertFalse(
            Post.objects.filter(status=Post.Status.DRAFT).exists()
        )

    def test_queries_that_change_data_do_not_run_by_default(self) -> None:
        create_post(status=Post.Status.DRAFT)

        run_command()

        self.assertTrue(Post.objects.filter(status=Post.Status.DRAFT).exists())

    def test_unknown_number_is_a_command_error(self) -> None:
        with self.assertRaisesMessage(CommandError, 'no query #3'):
            run_command(number=3)

    def test_number_zero_and_negative_numbers_are_unknown(self) -> None:
        for number in (0, -1):
            with self.assertRaises(CommandError):
                run_command(number=number)


class TransactionStatementTests(TestCase):
    def test_begin_and_savepoint_are_not_counted(self) -> None:
        def atomic_work() -> int:
            with transaction.atomic():
                return Post.objects.count()

        with mock.patch.object(command_module, 'QUERIES', {1: atomic_work}):
            output = run_command(number=1, sql=True)

        self.assertIn('#1 atomic_work — 1 SQL query', output)
        self.assertNotIn('SAVEPOINT', output)
