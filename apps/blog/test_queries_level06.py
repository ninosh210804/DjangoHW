from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.blog import queries
from apps.blog.factories import create_comment, create_post
from apps.blog.models import Post

DRAFT = Post.Status.DRAFT


class PostsStatsTests(TestCase):
    def test_counts_and_dates_in_one_query(self) -> None:
        now = timezone.now()
        oldest = now - timedelta(days=30)
        newest = now - timedelta(days=1)
        create_post(created_at=oldest)
        create_post(created_at=now - timedelta(days=10))
        create_post(status=DRAFT, created_at=newest)

        with self.assertNumQueries(1):
            stats = queries.posts_stats()

        self.assertEqual(
            stats,
            {
                'total': 3,
                'published': 2,
                'drafts': 1,
                'first_post_at': oldest,
                'last_post_at': newest,
            },
        )

    def test_the_keys_are_exactly_the_five_required_ones(self) -> None:
        self.assertEqual(
            list(queries.posts_stats()),
            ['total', 'published', 'drafts', 'first_post_at', 'last_post_at'],
        )

    def test_empty_database(self) -> None:
        self.assertEqual(
            queries.posts_stats(),
            {
                'total': 0,
                'published': 0,
                'drafts': 0,
                'first_post_at': None,
                'last_post_at': None,
            },
        )

    def test_total_is_published_plus_drafts(self) -> None:
        for status in (DRAFT, DRAFT, Post.Status.PUBLISHED):
            create_post(status=status)

        stats = queries.posts_stats()

        self.assertEqual(stats['total'], stats['published'] + stats['drafts'])


class AverageCommentsPerPostTests(TestCase):
    def test_posts_without_comments_count_too(self) -> None:
        busy = create_post()
        create_post()
        for _ in range(3):
            create_comment(post=busy)

        with self.assertNumQueries(1):
            result = queries.average_comments_per_post()

        self.assertEqual(result, 1.5)

    def test_is_rounded_to_two_digits(self) -> None:
        busy = create_post()
        create_post()
        create_post()
        create_comment(post=busy)

        self.assertEqual(queries.average_comments_per_post(), 0.33)

    def test_drafts_are_not_counted(self) -> None:
        post = create_post()
        create_post(status=DRAFT)
        create_comment(post=post)
        create_comment(post=post)

        self.assertEqual(queries.average_comments_per_post(), 2.0)

    def test_without_posts_the_average_is_zero(self) -> None:
        result = queries.average_comments_per_post()

        self.assertEqual(result, 0.0)
        self.assertIsInstance(result, float)

    def test_returns_a_float(self) -> None:
        create_post()

        self.assertIsInstance(queries.average_comments_per_post(), float)
