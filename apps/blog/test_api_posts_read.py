"""GET /api/blog/v1/posts and GET /api/blog/v1/posts/<id>."""

from datetime import UTC, datetime, timedelta
from unittest import mock

from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase

from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.blog import pagination
from apps.blog.constants import POSTS_API_PAGE_SIZE
from apps.blog.factories import (
    create_category,
    create_comment,
    create_post,
    create_superuser,
    create_tag,
    create_user,
)
from apps.blog.models import Post

LIST_URL = '/api/blog/v1/posts'
LIST_KEYS = {
    'id',
    'title',
    'slug',
    'author',
    'category',
    'tags',
    'comments_count',
    'created_at',
}
DETAIL_KEYS = {*LIST_KEYS, 'body', 'updated_at'}
BIG_NUMBER = 10**30


def detail_url(post_id: int | str) -> str:
    return f'{LIST_URL}/{post_id}'


class PostListTests(APITestCase):
    def get_list(self, query: str = '') -> Response:
        return self.client.get(f'{LIST_URL}{query}')

    def test_everyone_can_read_without_a_token(self) -> None:
        create_post()
        response = self.get_list()
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_the_answer_is_a_page_with_count_and_links(self) -> None:
        create_post()
        data = self.get_list().json()
        self.assertEqual(set(data), {'count', 'next', 'previous', 'results'})
        self.assertEqual(data['count'], 1)
        self.assertIsNone(data['next'])
        self.assertIsNone(data['previous'])

    def test_only_published_posts_are_listed(self) -> None:
        published = create_post()
        create_post(status=Post.Status.DRAFT)
        ids = [item['id'] for item in self.get_list().json()['results']]
        self.assertEqual(ids, [published.id])

    def test_drafts_are_hidden_even_from_their_author(self) -> None:
        author = create_user()
        create_post(author=author, status=Post.Status.DRAFT)
        self.client.force_authenticate(author)
        self.assertEqual(self.get_list().json()['count'], 0)

    def test_newest_first(self) -> None:
        start = datetime(2026, 1, 1, tzinfo=UTC)
        old = create_post(created_at=start)
        new = create_post(created_at=start + timedelta(days=2))
        middle = create_post(created_at=start + timedelta(days=1))
        ids = [item['id'] for item in self.get_list().json()['results']]
        self.assertEqual(ids, [new.id, middle.id, old.id])

    def test_page_has_ten_posts(self) -> None:
        for _ in range(POSTS_API_PAGE_SIZE + 2):
            create_post()
        data = self.get_list().json()
        self.assertEqual(POSTS_API_PAGE_SIZE, 10)
        self.assertEqual(len(data['results']), 10)
        self.assertEqual(data['count'], 12)
        self.assertIn('page=2', data['next'])
        self.assertIsNone(data['previous'])

    def test_second_page_has_the_rest_without_repeats(self) -> None:
        for _ in range(POSTS_API_PAGE_SIZE + 2):
            create_post()
        first = self.get_list().json()['results']
        second = self.get_list('?page=2').json()
        self.assertEqual(len(second['results']), 2)
        self.assertIsNone(second['next'])
        self.assertIsNotNone(second['previous'])
        first_ids = {item['id'] for item in first}
        second_ids = {item['id'] for item in second['results']}
        self.assertFalse(first_ids & second_ids)

    def test_a_page_that_does_not_exist_is_404(self) -> None:
        create_post()
        for page in ('2', '0', '-1', 'abc', str(BIG_NUMBER)):
            with self.subTest(page=page):
                response = self.get_list(f'?page={page}')
                self.assertEqual(
                    response.status_code, status.HTTP_404_NOT_FOUND
                )

    def test_filter_by_category_slug(self) -> None:
        python = create_category()
        other = create_category()
        wanted = create_post(category=python)
        create_post(category=other)
        create_post()
        response = self.get_list(f'?category={python.slug}')
        ids = [item['id'] for item in response.json()['results']]
        self.assertEqual(ids, [wanted.id])

    def test_filter_does_not_show_drafts(self) -> None:
        category = create_category()
        create_post(category=category, status=Post.Status.DRAFT)
        response = self.get_list(f'?category={category.slug}')
        self.assertEqual(response.json()['count'], 0)

    def test_unknown_category_gives_an_empty_list(self) -> None:
        create_post()
        response = self.get_list('?category=no-such-category')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()['results'], [])
        self.assertEqual(response.json()['count'], 0)

    def test_empty_category_means_no_filter(self) -> None:
        create_post()
        self.assertEqual(self.get_list('?category=').json()['count'], 1)

    def test_fields_of_a_post(self) -> None:
        author = create_user()
        category = create_category('Python')
        first_tag = create_tag('API')
        second_tag = create_tag('ORM')
        post = create_post(
            author=author, category=category, tags=[first_tag, second_tag]
        )
        item = self.get_list().json()['results'][0]
        self.assertEqual(set(item), LIST_KEYS)
        self.assertEqual(item['id'], post.id)
        self.assertEqual(item['title'], post.title)
        self.assertEqual(item['slug'], post.slug)
        self.assertNotIn('body', item)

    def test_author_is_an_object_without_private_data(self) -> None:
        author = create_user()
        create_post(author=author)
        item = self.get_list().json()['results'][0]
        self.assertEqual(
            item['author'],
            {
                'id': author.id,
                'first_name': author.first_name,
                'last_name': author.last_name,
            },
        )

    def test_category_is_an_object(self) -> None:
        category = create_category('Python')
        create_post(category=category)
        item = self.get_list().json()['results'][0]
        self.assertEqual(
            item['category'],
            {'id': category.id, 'name': 'Python', 'slug': category.slug},
        )

    def test_category_is_null_without_a_category(self) -> None:
        create_post()
        self.assertIsNone(self.get_list().json()['results'][0]['category'])

    def test_tags_are_objects(self) -> None:
        tag = create_tag('API')
        create_post(tags=[tag])
        item = self.get_list().json()['results'][0]
        self.assertEqual(
            item['tags'], [{'id': tag.id, 'name': 'API', 'slug': tag.slug}]
        )

    def test_tags_are_an_empty_list_without_tags(self) -> None:
        create_post()
        self.assertEqual(self.get_list().json()['results'][0]['tags'], [])

    def test_comments_count(self) -> None:
        busy = create_post(created_at=datetime(2026, 1, 2, tzinfo=UTC))
        quiet = create_post(created_at=datetime(2026, 1, 1, tzinfo=UTC))
        for _ in range(3):
            create_comment(post=busy)
        counts = {
            item['id']: item['comments_count']
            for item in self.get_list().json()['results']
        }
        self.assertEqual(counts, {busy.id: 3, quiet.id: 0})

    def test_comments_count_is_not_multiplied_by_tags(self) -> None:
        """Count() over a JOIN with tags must not count a comment twice."""
        post = create_post(tags=[create_tag(), create_tag(), create_tag()])
        create_comment(post=post)
        create_comment(post=post)
        item = self.get_list().json()['results'][0]
        self.assertEqual(item['comments_count'], 2)

    def test_date_format(self) -> None:
        create_post(created_at=datetime(2026, 5, 14, 9, 31, tzinfo=UTC))
        item = self.get_list().json()['results'][0]
        self.assertEqual(item['created_at'], '2026-05-14T09:31:00Z')

    def test_number_of_queries_does_not_grow_with_posts(self) -> None:
        def count_queries() -> int:
            with CaptureQueriesContext(connection) as queries:
                self.assertEqual(
                    self.get_list().status_code, status.HTTP_200_OK
                )
            return len(queries)

        create_post()
        baseline = count_queries()
        for _ in range(POSTS_API_PAGE_SIZE - 1):
            post = create_post(
                category=create_category(), tags=[create_tag(), create_tag()]
            )
            create_comment(post=post)
        self.assertEqual(count_queries(), baseline)

    def test_number_of_queries_with_a_smaller_page(self) -> None:
        """With 2 posts per page the count stays the same as with 10."""
        for _ in range(5):
            create_post(
                category=create_category(), tags=[create_tag(), create_tag()]
            )

        def count_queries() -> int:
            with CaptureQueriesContext(connection) as queries:
                self.get_list()
            return len(queries)

        full_page = count_queries()
        with mock.patch.object(pagination.PostPagination, 'page_size', 2):
            self.assertEqual(count_queries(), full_page)

    def test_query_count_is_small(self) -> None:
        """count + page of posts (JOINs) + tags of the page."""
        post = create_post(category=create_category(), tags=[create_tag()])
        create_comment(post=post)
        with CaptureQueriesContext(connection) as queries:
            self.get_list()
        self.assertLessEqual(len(queries), 3)


class PostDetailTests(APITestCase):
    def test_everyone_can_read_a_published_post(self) -> None:
        post = create_post()
        response = self.client.get(detail_url(post.id))
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_fields_of_the_post(self) -> None:
        author = create_user()
        category = create_category('Django')
        tag = create_tag('REST')
        created = datetime(2026, 5, 14, 9, 31, tzinfo=UTC)
        updated = datetime(2026, 5, 15, 10, 0, 5, tzinfo=UTC)
        post = create_post(
            author=author,
            category=category,
            tags=[tag],
            body='The whole text',
            created_at=created,
            updated_at=updated,
        )
        create_comment(post=post)
        data = self.client.get(detail_url(post.id)).json()
        self.assertEqual(set(data), DETAIL_KEYS)
        self.assertEqual(data['id'], post.id)
        self.assertEqual(data['title'], post.title)
        self.assertEqual(data['slug'], post.slug)
        self.assertEqual(data['body'], 'The whole text')
        self.assertEqual(data['author']['id'], author.id)
        self.assertEqual(
            set(data['author']), {'id', 'first_name', 'last_name'}
        )
        self.assertEqual(data['category']['name'], 'Django')
        self.assertEqual(data['tags'][0]['name'], 'REST')
        self.assertEqual(data['comments_count'], 1)
        self.assertEqual(data['created_at'], '2026-05-14T09:31:00Z')
        self.assertEqual(data['updated_at'], '2026-05-15T10:00:05Z')

    def test_category_is_null_without_a_category(self) -> None:
        post = create_post()
        data = self.client.get(detail_url(post.id)).json()
        self.assertIsNone(data['category'])
        self.assertEqual(data['tags'], [])
        self.assertEqual(data['comments_count'], 0)

    def test_draft_is_hidden_from_anonymous_users(self) -> None:
        post = create_post(status=Post.Status.DRAFT)
        response = self.client.get(detail_url(post.id))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_draft_is_hidden_from_other_users(self) -> None:
        post = create_post(status=Post.Status.DRAFT)
        self.client.force_authenticate(create_user())
        response = self.client.get(detail_url(post.id))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_draft_is_hidden_from_staff_too(self) -> None:
        post = create_post(status=Post.Status.DRAFT)
        self.client.force_authenticate(create_superuser())
        response = self.client.get(detail_url(post.id))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_author_sees_their_own_draft(self) -> None:
        author = create_user()
        post = create_post(author=author, status=Post.Status.DRAFT)
        self.client.force_authenticate(author)
        response = self.client.get(detail_url(post.id))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()['id'], post.id)

    def test_post_that_does_not_exist_is_404(self) -> None:
        response = self.client.get(detail_url(999999))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_bad_ids_are_404_not_500(self) -> None:
        for post_id in ('abc', '1.5', '-1', 'null', BIG_NUMBER):
            with self.subTest(post_id=post_id):
                response = self.client.get(detail_url(post_id))
                self.assertEqual(
                    response.status_code, status.HTTP_404_NOT_FOUND
                )

    def test_number_of_queries_does_not_depend_on_tags_and_comments(
        self,
    ) -> None:
        plain = create_post()
        rich = create_post(
            category=create_category(),
            tags=[create_tag(), create_tag(), create_tag()],
        )
        for _ in range(3):
            create_comment(post=rich)

        def count_queries(post: Post) -> int:
            with CaptureQueriesContext(connection) as queries:
                self.client.get(detail_url(post.id))
            return len(queries)

        self.assertEqual(count_queries(rich), count_queries(plain))
        self.assertLessEqual(count_queries(rich), 2)
