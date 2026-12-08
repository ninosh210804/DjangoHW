from datetime import timedelta
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from apps.blog import queries
from apps.blog.constants import (
    NEWEST_POSTS_WITH_TAGS_SIZE,
    PUBLISHED_FEED_SIZE,
    UNCATEGORIZED_NAME,
)
from apps.blog.factories import (
    create_category,
    create_post,
    create_tag,
    create_user,
)
from apps.blog.models import Post

DRAFT = Post.Status.DRAFT
CATEGORIES = 6
POSTS_PER_CATEGORY = 3


def create_posts_over_days(count: int, **kwargs: object) -> list[Post]:
    """Posts created 1, 2, 3, ... days ago (the first one is the newest)."""
    now = timezone.now()
    return [
        create_post(created_at=now - timedelta(days=day), **kwargs)
        for day in range(1, count + 1)
    ]


class PublishedFeedTests(TestCase):
    def test_lines_have_title_author_and_category(self) -> None:
        author = create_user('ann@example.com')
        create_post(
            author=author, category=create_category('News'), title='Hello'
        )

        with self.assertNumQueries(1):
            result = queries.published_feed()

        self.assertEqual(result, ['Hello | ann@example.com | News'])

    def test_post_without_category_is_uncategorized(self) -> None:
        author = create_user('ann@example.com')
        create_post(author=author, title='Hello', category=None)

        self.assertEqual(
            queries.published_feed(),
            [f'Hello | ann@example.com | {UNCATEGORIZED_NAME}'],
        )

    def test_newest_first_and_without_drafts(self) -> None:
        newest, older = create_posts_over_days(2)
        create_post(status=DRAFT, created_at=timezone.now())

        result = queries.published_feed()

        self.assertEqual(
            [line.split(' | ')[0] for line in result],
            [newest.title, older.title],
        )

    def test_only_the_newest_posts_are_shown(self) -> None:
        create_posts_over_days(PUBLISHED_FEED_SIZE + 3)

        with self.assertNumQueries(1):
            result = queries.published_feed()

        self.assertEqual(len(result), PUBLISHED_FEED_SIZE)

    def test_still_one_query_when_the_limit_changes(self) -> None:
        category = create_category()
        create_posts_over_days(15, category=category)

        for size in (3, 10, 15):
            with (
                mock.patch.object(queries, 'PUBLISHED_FEED_SIZE', size),
                self.assertNumQueries(1),
            ):
                self.assertEqual(len(queries.published_feed()), size)


class NewestPostsWithTagsTests(TestCase):
    def test_lines_have_the_title_and_the_sorted_tags(self) -> None:
        zebra, apple = create_tag('Zebra'), create_tag('Apple')
        create_post(title='Tagged', tags=[zebra, apple])

        with self.assertNumQueries(2):
            result = queries.newest_posts_with_tags()

        self.assertEqual(result, ['Tagged: Apple, Zebra'])

    def test_a_post_without_tags_has_an_empty_list(self) -> None:
        create_post(title='Bare')

        self.assertEqual(queries.newest_posts_with_tags(), ['Bare: '])

    def test_newest_posts_first_drafts_included(self) -> None:
        newest, older = (
            create_posts_over_days(1)[0],
            create_post(
                status=DRAFT, created_at=timezone.now() - timedelta(days=9)
            ),
        )

        result = queries.newest_posts_with_tags()

        self.assertEqual(result, [f'{newest.title}: ', f'{older.title}: '])

    def test_only_the_newest_posts_are_shown(self) -> None:
        create_posts_over_days(NEWEST_POSTS_WITH_TAGS_SIZE + 4)

        self.assertEqual(
            len(queries.newest_posts_with_tags()), NEWEST_POSTS_WITH_TAGS_SIZE
        )

    def test_two_queries_however_many_posts_and_tags(self) -> None:
        tags = [create_tag() for _ in range(4)]
        create_posts_over_days(NEWEST_POSTS_WITH_TAGS_SIZE, tags=tags)

        with self.assertNumQueries(2):
            result = queries.newest_posts_with_tags()

        self.assertEqual(len(result), NEWEST_POSTS_WITH_TAGS_SIZE)


class CategoriesWithPublishedPostsTests(TestCase):
    def test_titles_of_published_posts_newest_first(self) -> None:
        news = create_category('News')
        sport = create_category('Sport')
        newest, older = create_posts_over_days(2, category=news)
        create_post(category=news, status=DRAFT, title='A draft')
        other = create_post(category=sport, title='Match')

        with self.assertNumQueries(2):
            result = queries.categories_with_published_posts()

        self.assertEqual(
            result,
            {
                'News': [newest.title, older.title],
                'Sport': [other.title],
            },
        )

    def test_a_category_without_published_posts_gets_an_empty_list(
        self,
    ) -> None:
        only_drafts = create_category('Drafts')
        create_post(category=only_drafts, status=DRAFT)
        create_category('Empty')

        self.assertEqual(
            queries.categories_with_published_posts(),
            {'Drafts': [], 'Empty': []},
        )

    def test_posts_without_a_category_are_left_out(self) -> None:
        create_post(category=None)

        self.assertEqual(queries.categories_with_published_posts(), {})

    def test_two_queries_however_many_categories_and_posts(self) -> None:
        for _ in range(CATEGORIES):
            category = create_category()
            create_posts_over_days(POSTS_PER_CATEGORY, category=category)

        with self.assertNumQueries(2):
            result = queries.categories_with_published_posts()

        self.assertEqual(len(result), CATEGORIES)
        self.assertEqual(
            {len(titles) for titles in result.values()}, {POSTS_PER_CATEGORY}
        )

    def test_categories_are_sorted_by_name(self) -> None:
        for name in ('Zeta', 'Alpha', 'Mid'):
            create_category(name)

        self.assertEqual(
            list(queries.categories_with_published_posts()),
            ['Alpha', 'Mid', 'Zeta'],
        )
