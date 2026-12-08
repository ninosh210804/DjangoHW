from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.blog import queries
from apps.blog.constants import NEWEST_POSTS_LIMIT, POSTS_PER_PAGE
from apps.blog.factories import (
    create_category,
    create_post,
    create_superuser,
    create_user,
)
from apps.blog.models import Post

DRAFT = Post.Status.DRAFT
PUBLISHED = Post.Status.PUBLISHED


def create_posts_over_days(count: int, **kwargs: object) -> list[Post]:
    """Posts created 1, 2, 3, ... days ago (the first one is the newest)."""
    now = timezone.now()
    return [
        create_post(created_at=now - timedelta(days=day), **kwargs)
        for day in range(1, count + 1)
    ]


class CategoriesByNameTests(TestCase):
    def test_categories_are_sorted_a_to_z(self) -> None:
        for name in ('Gamma', 'Alpha', 'Beta'):
            create_category(name)

        with self.assertNumQueries(1):
            names = [
                category.name for category in queries.categories_by_name()
            ]

        self.assertEqual(names, ['Alpha', 'Beta', 'Gamma'])

    def test_no_categories_gives_an_empty_result(self) -> None:
        self.assertEqual(list(queries.categories_by_name()), [])


class PublishedPostsTests(TestCase):
    def test_only_published_posts_newest_first(self) -> None:
        newest, older = create_posts_over_days(2)
        create_post(status=DRAFT)

        with self.assertNumQueries(1):
            result = list(queries.published_posts())

        self.assertEqual(result, [newest, older])

    def test_returns_a_queryset(self) -> None:
        self.assertTrue(hasattr(queries.published_posts(), 'query'))


class NewestPublishedPostsTests(TestCase):
    def test_returns_the_five_newest_published_posts(self) -> None:
        posts = create_posts_over_days(NEWEST_POSTS_LIMIT + 2)
        create_post(status=DRAFT, created_at=timezone.now())

        with self.assertNumQueries(1):
            result = list(queries.newest_published_posts())

        self.assertEqual(result, posts[:NEWEST_POSTS_LIMIT])

    def test_fewer_posts_than_the_limit(self) -> None:
        posts = create_posts_over_days(2)

        self.assertEqual(list(queries.newest_published_posts()), posts)


class PostBySlugTests(TestCase):
    def test_finds_the_post(self) -> None:
        post = create_post()
        create_post()

        with self.assertNumQueries(1):
            result = queries.post_by_slug(post.slug)

        self.assertEqual(result, post)

    def test_unknown_slug_gives_none_without_an_exception(self) -> None:
        create_post()

        with self.assertNumQueries(1):
            result = queries.post_by_slug('no-such-post')

        self.assertIsNone(result)

    def test_draft_posts_are_found_too(self) -> None:
        post = create_post(status=DRAFT)

        self.assertEqual(queries.post_by_slug(post.slug), post)


class ActiveUsersCountTests(TestCase):
    def test_counts_only_active_users_who_are_not_staff(self) -> None:
        create_user()
        create_user()
        create_user(is_active=False)
        create_user(is_staff=True)
        create_superuser()

        with self.assertNumQueries(1):
            result = queries.active_users_count()

        self.assertEqual(result, 2)

    def test_no_users(self) -> None:
        self.assertEqual(queries.active_users_count(), 0)


class HasDraftsTests(TestCase):
    def test_false_without_drafts(self) -> None:
        create_post(status=PUBLISHED)

        with self.assertNumQueries(1):
            result = queries.has_drafts()

        self.assertIs(result, False)

    def test_true_with_a_draft(self) -> None:
        create_post(status=DRAFT)

        self.assertIs(queries.has_drafts(), True)

    def test_uses_a_single_cheap_exists_query(self) -> None:
        create_post(status=DRAFT)

        with self.assertNumQueries(1) as context:
            queries.has_drafts()

        sql = context.captured_queries[0]['sql']
        self.assertIn('LIMIT 1', sql)
        self.assertNotIn('COUNT', sql)


class PublishedPostsPageTests(TestCase):
    @classmethod
    def setUpTestData(cls) -> None:
        cls.posts = create_posts_over_days(POSTS_PER_PAGE * 2 + 5)
        create_post(status=DRAFT, created_at=timezone.now())

    def page(self, number: int) -> list[Post]:
        with self.assertNumQueries(1):
            return list(queries.published_posts_page(number))

    def test_page_one_has_the_first_ten_posts(self) -> None:
        self.assertEqual(self.page(1), self.posts[:POSTS_PER_PAGE])

    def test_page_two_has_posts_eleven_to_twenty(self) -> None:
        self.assertEqual(
            self.page(2), self.posts[POSTS_PER_PAGE : POSTS_PER_PAGE * 2]
        )

    def test_last_page_can_be_shorter(self) -> None:
        self.assertEqual(self.page(3), self.posts[POSTS_PER_PAGE * 2 :])

    def test_page_after_the_last_is_empty(self) -> None:
        self.assertEqual(self.page(4), [])

    def test_pages_do_not_contain_drafts(self) -> None:
        shown = self.page(1) + self.page(2) + self.page(3)

        self.assertEqual(shown, self.posts)

    def test_page_numbers_start_at_one(self) -> None:
        with self.assertRaises(ValueError):
            queries.published_posts_page(0)
