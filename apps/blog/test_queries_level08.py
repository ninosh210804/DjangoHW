from datetime import UTC, datetime

from django.test import TestCase

from apps.blog import queries
from apps.blog.constants import (
    POPULARITY_HOT,
    POPULARITY_HOT_COMMENTS,
    POPULARITY_NORMAL,
    POPULARITY_NORMAL_COMMENTS,
    POPULARITY_QUIET,
)
from apps.blog.factories import create_comment, create_post, create_user
from apps.blog.models import Post

DRAFT = Post.Status.DRAFT


def moment(year: int, month: int, day: int) -> datetime:
    return datetime(year, month, day, 12, tzinfo=UTC)


class SearchUsersByFullNameTests(TestCase):
    def setUp(self) -> None:
        self.john = create_user('js@example.com')
        self.john.first_name, self.john.last_name = 'John', 'Smith'
        self.john.save()
        self.jane = create_user('jd@example.com')
        self.jane.first_name, self.jane.last_name = 'Jane', 'Doe'
        self.jane.save()

    def test_a_search_across_the_first_and_the_last_name(self) -> None:
        with self.assertNumQueries(1):
            result = list(queries.search_users_by_full_name('john smi'))

        self.assertEqual(result, [self.john])

    def test_letter_case_does_not_matter(self) -> None:
        result = queries.search_users_by_full_name('JOHN SMITH')

        self.assertEqual(list(result), [self.john])

    def test_a_part_of_one_name_is_enough(self) -> None:
        self.assertEqual(
            list(queries.search_users_by_full_name('doe')), [self.jane]
        )

    def test_the_space_between_the_names_matters(self) -> None:
        self.assertEqual(
            list(queries.search_users_by_full_name('johnsmith')), []
        )

    def test_every_user_has_full_name(self) -> None:
        user = queries.search_users_by_full_name('jane').get()

        self.assertEqual(user.full_name, 'Jane Doe')


class PublishedPostsPerMonthTests(TestCase):
    def test_posts_are_counted_per_month_oldest_first(self) -> None:
        create_post(created_at=moment(2026, 3, 5))
        create_post(created_at=moment(2026, 1, 20))
        create_post(created_at=moment(2026, 1, 2))
        create_post(created_at=moment(2025, 12, 31))

        with self.assertNumQueries(1):
            result = queries.published_posts_per_month()

        self.assertEqual(
            result,
            [
                {'month': moment(2025, 12, 1).replace(hour=0), 'count': 1},
                {'month': moment(2026, 1, 1).replace(hour=0), 'count': 2},
                {'month': moment(2026, 3, 1).replace(hour=0), 'count': 1},
            ],
        )

    def test_drafts_are_not_counted(self) -> None:
        create_post(created_at=moment(2026, 1, 5), status=DRAFT)

        self.assertEqual(queries.published_posts_per_month(), [])

    def test_months_without_posts_are_not_in_the_result(self) -> None:
        create_post(created_at=moment(2026, 1, 5))
        create_post(created_at=moment(2026, 4, 5))

        months = [
            row['month'].month for row in queries.published_posts_per_month()
        ]

        self.assertEqual(months, [1, 4])

    def test_the_same_month_of_another_year_is_a_different_row(self) -> None:
        create_post(created_at=moment(2025, 6, 5))
        create_post(created_at=moment(2026, 6, 5))

        self.assertEqual(len(queries.published_posts_per_month()), 2)


class PostsWithPopularityTests(TestCase):
    def post_with_comments(self, count: int, **kwargs: object) -> Post:
        post = create_post(**kwargs)
        for _ in range(count):
            create_comment(post=post)
        return post

    def test_hot_normal_and_quiet_with_the_limits(self) -> None:
        cases = {
            0: POPULARITY_QUIET,
            POPULARITY_NORMAL_COMMENTS - 1: POPULARITY_QUIET,
            POPULARITY_NORMAL_COMMENTS: POPULARITY_NORMAL,
            POPULARITY_HOT_COMMENTS - 1: POPULARITY_NORMAL,
            POPULARITY_HOT_COMMENTS: POPULARITY_HOT,
            POPULARITY_HOT_COMMENTS + 5: POPULARITY_HOT,
        }
        posts = {count: self.post_with_comments(count) for count in cases}

        with self.assertNumQueries(1):
            result = {
                post.pk: post for post in queries.posts_with_popularity()
            }

        for count, expected in cases.items():
            post = result[posts[count].pk]
            self.assertEqual(post.comment_count, count, count)
            self.assertEqual(post.popularity, expected, count)

    def test_drafts_are_included(self) -> None:
        draft = self.post_with_comments(0, status=DRAFT)

        result = list(queries.posts_with_popularity())

        self.assertEqual(result, [draft])
        self.assertEqual(result[0].popularity, POPULARITY_QUIET)
