from datetime import UTC, date, datetime, timedelta

from django.test import TestCase
from django.utils import timezone

from apps.blog import queries
from apps.blog.factories import (
    create_category,
    create_post,
    create_user,
)


def moment(year: int, month: int, day: int, *time: int) -> datetime:
    """An aware UTC datetime: moment(2026, 3, 31, 23, 59, 59)."""
    return datetime(year, month, day, *time, tzinfo=UTC)


class PostsWithWordInTitleTests(TestCase):
    def test_finds_the_word_ignoring_letter_case(self) -> None:
        match = create_post(title='Learning DJANGO fast')
        other = create_post(title='Learning Flask')
        part = create_post(title='Djangonauts meet')

        with self.assertNumQueries(1):
            result = list(queries.posts_with_word_in_title('django'))

        self.assertIn(match, result)
        self.assertIn(part, result)  # "contains", not "equals"
        self.assertNotIn(other, result)

    def test_does_not_search_the_body(self) -> None:
        create_post(title='Something else', body='A text about django')

        self.assertEqual(list(queries.posts_with_word_in_title('django')), [])


class UsersWithEmailDomainTests(TestCase):
    def test_finds_users_of_the_domain(self) -> None:
        mine = create_user('ann@example.com')
        create_user('bob@other.org')

        with self.assertNumQueries(1):
            result = list(queries.users_with_email_domain('example.com'))

        self.assertEqual(result, [mine])

    def test_letter_case_does_not_matter(self) -> None:
        user = create_user('ann@example.com')

        self.assertEqual(
            list(queries.users_with_email_domain('EXAMPLE.com')), [user]
        )

    def test_the_domain_must_match_after_the_at_sign(self) -> None:
        create_user('bob@notexample.com')
        create_user('eve@mail.example.com')

        self.assertEqual(
            list(queries.users_with_email_domain('example.com')), []
        )


class PostsWithoutCategoryTests(TestCase):
    def test_only_posts_without_a_category(self) -> None:
        lonely = create_post(category=None)
        create_post(category=create_category())

        with self.assertNumQueries(1):
            result = list(queries.posts_without_category())

        self.assertEqual(result, [lonely])


class CategoriesBySlugsTests(TestCase):
    def test_finds_the_categories_from_the_list(self) -> None:
        first = create_category('First')
        second = create_category('Second')
        create_category('Third')

        with self.assertNumQueries(1):
            result = list(
                queries.categories_by_slugs([first.slug, second.slug])
            )

        self.assertCountEqual(result, [first, second])

    def test_unknown_slugs_are_ignored(self) -> None:
        first = create_category('First')

        result = list(queries.categories_by_slugs([first.slug, 'unknown']))

        self.assertEqual(result, [first])

    def test_empty_list_finds_nothing(self) -> None:
        create_category('First')

        self.assertEqual(list(queries.categories_by_slugs([])), [])


class PostsInMonthTests(TestCase):
    def test_posts_of_this_month_of_this_year_only(self) -> None:
        inside = create_post(created_at=moment(2026, 3, 15, 12))
        first_moment = create_post(created_at=moment(2026, 3, 1, 0, 0, 0))
        last_moment = create_post(created_at=moment(2026, 3, 31, 23, 59, 59))
        create_post(created_at=moment(2026, 2, 28, 23, 59, 59))
        create_post(created_at=moment(2026, 4, 1, 0, 0, 0))
        create_post(
            created_at=moment(2025, 3, 15, 12)
        )  # same month, last year

        with self.assertNumQueries(1):
            result = list(queries.posts_in_month(2026, 3))

        self.assertCountEqual(result, [inside, first_moment, last_moment])

    def test_month_without_posts(self) -> None:
        create_post(created_at=moment(2026, 3, 15, 12))

        self.assertEqual(list(queries.posts_in_month(2026, 5)), [])


class PostsLastDaysTests(TestCase):
    def test_only_posts_from_the_last_days(self) -> None:
        now = timezone.now()
        recent = create_post(created_at=now - timedelta(days=5))
        today = create_post(created_at=now - timedelta(minutes=1))
        create_post(created_at=now - timedelta(days=31))

        with self.assertNumQueries(1):
            result = list(queries.posts_last_days(30))

        self.assertCountEqual(result, [recent, today])

    def test_the_number_of_days_changes_the_result(self) -> None:
        now = timezone.now()
        create_post(created_at=now - timedelta(days=5))
        create_post(created_at=now - timedelta(days=20))

        self.assertEqual(len(list(queries.posts_last_days(7))), 1)
        self.assertEqual(len(list(queries.posts_last_days(30))), 2)


class PostsBetweenTests(TestCase):
    def test_both_boundary_days_are_included(self) -> None:
        start_morning = create_post(created_at=moment(2026, 3, 10, 0, 0, 1))
        end_evening = create_post(created_at=moment(2026, 3, 20, 23, 59, 59))
        inside = create_post(created_at=moment(2026, 3, 15, 12))
        create_post(created_at=moment(2026, 3, 9, 23, 59, 59))
        create_post(created_at=moment(2026, 3, 21, 0, 0, 0))

        with self.assertNumQueries(1):
            result = list(
                queries.posts_between(date(2026, 3, 10), date(2026, 3, 20))
            )

        self.assertCountEqual(result, [start_morning, end_evening, inside])

    def test_one_day_range_returns_the_whole_day(self) -> None:
        morning = create_post(created_at=moment(2026, 3, 10, 6))
        evening = create_post(created_at=moment(2026, 3, 10, 22))

        result = queries.posts_between(date(2026, 3, 10), date(2026, 3, 10))

        self.assertCountEqual(result, [morning, evening])
