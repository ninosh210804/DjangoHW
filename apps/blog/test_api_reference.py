from collections.abc import Callable

from rest_framework import status
from rest_framework.test import APITestCase

from django.core.cache import cache
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.blog.factories import LOCAL_CACHES, create_category, create_tag
from apps.blog.models import Category, Tag

CATEGORIES_URL = '/api/blog/v1/categories'
TAGS_URL = '/api/blog/v1/tags'
FIELDS = {'id', 'name', 'slug'}


class ReferenceListTests:
    """Categories and tags work the same way: only ``list()``, A -> Z."""

    url: str
    url_name: str
    create: Callable[[str], Category | Tag]

    def setUp(self) -> None:
        super().setUp()
        cache.clear()

    def test_url_has_no_slash_at_the_end(self) -> None:
        self.assertEqual(reverse(self.url_name), self.url)

    def test_everyone_can_read_the_list(self) -> None:
        self.create('Alpha')

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_rows_are_sorted_a_to_z(self) -> None:
        for name in ('Gamma', 'Alpha', 'Beta'):
            self.create(name)

        response = self.client.get(self.url)

        self.assertEqual(
            [row['name'] for row in response.json()],
            ['Alpha', 'Beta', 'Gamma'],
        )

    def test_a_row_has_id_name_and_slug(self) -> None:
        row = self.create('Alpha')

        (item,) = self.client.get(self.url).json()

        self.assertEqual(set(item), FIELDS)
        self.assertEqual(
            item, {'id': row.pk, 'name': 'Alpha', 'slug': row.slug}
        )

    def test_the_answer_is_a_plain_list(self) -> None:
        response = self.client.get(self.url)

        self.assertEqual(response.json(), [])

    def test_one_query_for_any_number_of_rows(self) -> None:
        for number in range(8):
            self.create(f'Name {number}')

        with CaptureQueriesContext(connection) as context:
            self.client.get(self.url)

        self.assertEqual(len(context.captured_queries), 1)

    def test_an_old_token_does_not_break_a_public_list(self) -> None:
        response = self.client.get(
            self.url, HTTP_AUTHORIZATION='Bearer not-a-token'
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_writing_is_not_possible(self) -> None:
        for method in (
            self.client.post,
            self.client.put,
            self.client.patch,
            self.client.delete,
        ):
            response = method(self.url, {'name': 'New'}, format='json')

            self.assertEqual(
                response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED
            )

    def test_there_is_no_url_for_one_row(self) -> None:
        row = self.create('Alpha')

        response = self.client.get(f'{self.url}/{row.pk}')

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


@override_settings(CACHES=LOCAL_CACHES)
class CategoryListTests(ReferenceListTests, APITestCase):
    url = CATEGORIES_URL
    url_name = 'blog:category-list'
    create = staticmethod(create_category)


@override_settings(CACHES=LOCAL_CACHES)
class TagListTests(ReferenceListTests, APITestCase):
    url = TAGS_URL
    url_name = 'blog:tag-list'
    create = staticmethod(create_tag)
