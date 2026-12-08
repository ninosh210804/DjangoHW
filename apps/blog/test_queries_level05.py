from django.test import TestCase

from apps.blog import queries
from apps.blog.constants import UNCATEGORIZED_NAME
from apps.blog.factories import create_category, create_post, create_user
from apps.blog.models import Post

DRAFT = Post.Status.DRAFT


class PublishedAuthorsEmailsTests(TestCase):
    def test_unique_emails_sorted_a_to_z(self) -> None:
        zoe = create_user('zoe@example.com')
        ann = create_user('ann@example.com')
        for _ in range(3):  # three posts must still give one email
            create_post(author=zoe)
        create_post(author=ann)

        with self.assertNumQueries(1):
            result = queries.published_authors_emails()

        self.assertEqual(result, ['ann@example.com', 'zoe@example.com'])

    def test_result_is_a_plain_list_of_strings(self) -> None:
        create_post()

        result = queries.published_authors_emails()

        self.assertIsInstance(result, list)
        self.assertTrue(all(isinstance(email, str) for email in result))

    def test_authors_who_only_have_drafts_are_left_out(self) -> None:
        create_post(author=create_user('draft@example.com'), status=DRAFT)

        self.assertEqual(queries.published_authors_emails(), [])


class PublishedPostsOverviewTests(TestCase):
    def test_each_post_has_exactly_three_keys(self) -> None:
        author = create_user('ann@example.com')
        category = create_category('News')
        create_post(author=author, category=category, title='First')

        with self.assertNumQueries(1):
            result = queries.published_posts_overview()

        self.assertEqual(
            result,
            [
                {
                    'title': 'First',
                    'author_email': 'ann@example.com',
                    'category_name': 'News',
                }
            ],
        )

    def test_post_without_category_is_uncategorized(self) -> None:
        create_post(category=None)

        result = queries.published_posts_overview()

        self.assertEqual(result[0]['category_name'], UNCATEGORIZED_NAME)

    def test_drafts_are_left_out(self) -> None:
        create_post(status=DRAFT)

        self.assertEqual(queries.published_posts_overview(), [])

    def test_one_query_however_many_posts(self) -> None:
        category = create_category()
        for _ in range(5):
            create_post(category=category)

        with self.assertNumQueries(1):
            result = queries.published_posts_overview()

        self.assertEqual(len(result), 5)
        self.assertIsInstance(result, list)
