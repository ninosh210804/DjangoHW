from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from apps.blog.constants import SLUG_MAX_LENGTH
from apps.blog.factories import create_post
from apps.blog.management.commands import seed
from apps.blog.models import Post
from apps.blog.slugs import build_unique_slug, unique_post_slug


class BuildUniqueSlugTests(TestCase):
    """The function moved from the seed command; its tests are in test_seed."""

    def test_is_the_function_the_seed_command_uses(self) -> None:
        self.assertIs(seed.build_unique_slug, build_unique_slug)


class UniquePostSlugTests(TestCase):
    def make_post_with_slug(self, slug: str) -> Post:
        post = create_post()
        Post.objects.filter(pk=post.pk).update(slug=slug)
        return post

    def test_free_slug(self) -> None:
        self.assertEqual(unique_post_slug('Hello, World!'), 'hello-world')

    def test_taken_slug_gets_a_suffix(self) -> None:
        self.make_post_with_slug('my-post')
        self.assertEqual(unique_post_slug('My post'), 'my-post-2')

    def test_the_first_free_number_is_used(self) -> None:
        for slug in ('my-post', 'my-post-2', 'my-post-3'):
            self.make_post_with_slug(slug)
        self.assertEqual(unique_post_slug('My post'), 'my-post-4')

    def test_a_gap_in_the_numbers_is_filled(self) -> None:
        for slug in ('my-post', 'my-post-3'):
            self.make_post_with_slug(slug)
        self.assertEqual(unique_post_slug('My post'), 'my-post-2')

    def test_similar_slug_does_not_count(self) -> None:
        self.make_post_with_slug('my-post-about-django')
        self.assertEqual(unique_post_slug('My post'), 'my-post')

    def test_long_title_is_cut_and_still_unique(self) -> None:
        title = 'word ' * 30
        first = unique_post_slug(title)
        self.make_post_with_slug(first)
        second = unique_post_slug(title)
        self.make_post_with_slug(second)
        third = unique_post_slug(title)
        self.assertEqual(len(first), SLUG_MAX_LENGTH - 1)  # no "-" at the end
        self.assertEqual(len({first, second, third}), 3)
        for slug in (first, second, third):
            self.assertLessEqual(len(slug), SLUG_MAX_LENGTH)

    def test_title_without_letters(self) -> None:
        self.assertEqual(unique_post_slug('!!!'), 'post')
        self.make_post_with_slug('post')
        self.assertEqual(unique_post_slug('???'), 'post-2')

    def test_one_query_and_not_the_whole_table(self) -> None:
        for _ in range(5):
            create_post()
        with CaptureQueriesContext(connection) as queries:
            unique_post_slug('My post')
        self.assertEqual(len(queries), 1)
        self.assertIn('LIKE', queries[0]['sql'])

    def test_only_similar_slugs_are_read(self) -> None:
        other = self.make_post_with_slug('something-else')
        with CaptureQueriesContext(connection) as queries:
            unique_post_slug('My post')
        self.assertNotIn(other.slug, queries[0]['sql'])
        self.assertIn("'my-post%'", queries[0]['sql'])
