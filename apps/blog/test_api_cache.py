"""The Redis cache of the categories and tags lists.

The tests keep the cache in memory (``LOCAL_CACHES``), so they work without
a running Redis. The Redis settings are checked without a connection.
"""

from collections.abc import Callable
from unittest import mock

from redis.exceptions import ConnectionError as RedisConnectionError

from rest_framework import status
from rest_framework.test import APITestCase

from django.core.cache import cache, caches
from django.test import override_settings

from apps.blog.constants import (
    CACHE_TIMEOUT_SECONDS,
    CATEGORIES_CACHE_KEY,
    TAGS_CACHE_KEY,
)
from apps.blog.factories import LOCAL_CACHES, create_category, create_tag
from apps.blog.models import Category, Tag
from apps.common import cache as safe_cache
from settings import base, conf

CATEGORIES_URL = '/api/blog/v1/categories'
TAGS_URL = '/api/blog/v1/tags'


class CachedListTests:
    """Categories and tags are cached the same way."""

    url: str
    key: str
    create: Callable[[str], Category | Tag]

    def setUp(self) -> None:
        super().setUp()
        cache.clear()

    def test_the_first_request_reads_the_database_and_fills_the_cache(
        self,
    ) -> None:
        row = self.create('Alpha')
        self.assertIsNone(cache.get(self.key))

        with self.assertNumQueries(1):
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            cache.get(self.key),
            [{'id': row.pk, 'name': 'Alpha', 'slug': row.slug}],
        )

    def test_the_second_request_has_no_sql(self) -> None:
        self.create('Alpha')
        first = self.client.get(self.url)

        with self.assertNumQueries(0):
            second = self.client.get(self.url)

        self.assertEqual(second.status_code, status.HTTP_200_OK)
        self.assertEqual(second.json(), first.json())

    def test_the_cache_keeps_a_list_of_plain_dicts(self) -> None:
        self.create('Alpha')
        self.create('Beta')
        self.client.get(self.url)

        cached = cache.get(self.key)

        self.assertIs(type(cached), list)
        self.assertTrue(all(type(item) is dict for item in cached))

    def test_the_order_is_kept_in_the_cache(self) -> None:
        for name in ('Gamma', 'Alpha', 'Beta'):
            self.create(name)
        self.client.get(self.url)

        names = [row['name'] for row in self.client.get(self.url).json()]

        self.assertEqual(names, ['Alpha', 'Beta', 'Gamma'])

    def test_an_empty_list_is_cached_too(self) -> None:
        self.client.get(self.url)

        with self.assertNumQueries(0):
            response = self.client.get(self.url)

        self.assertEqual(response.json(), [])

    def test_data_from_the_cache_is_used_while_it_is_there(self) -> None:
        self.create('Alpha')
        self.client.get(self.url)
        self.create('Beta')

        names = [row['name'] for row in self.client.get(self.url).json()]

        self.assertEqual(names, ['Alpha'])  # Beta is not in the cache yet

    def test_data_is_read_again_when_the_cache_is_empty(self) -> None:
        self.create('Alpha')
        self.client.get(self.url)
        self.create('Beta')
        cache.delete(self.key)  # the same as the end of 10 minutes

        names = [row['name'] for row in self.client.get(self.url).json()]

        self.assertEqual(names, ['Alpha', 'Beta'])

    def test_the_data_is_kept_for_ten_minutes(self) -> None:
        self.create('Alpha')
        with mock.patch.object(
            safe_cache.cache, 'set', wraps=cache.set
        ) as cache_set:
            self.client.get(self.url)

        cache_set.assert_called_once()
        args = cache_set.call_args.args
        self.assertEqual(args[0], self.key)
        self.assertEqual(args[2], CACHE_TIMEOUT_SECONDS)
        self.assertEqual(CACHE_TIMEOUT_SECONDS, 600)

    def test_a_hit_does_not_write_to_the_cache_again(self) -> None:
        self.client.get(self.url)
        with mock.patch.object(safe_cache.cache, 'set') as cache_set:
            self.client.get(self.url)
        cache_set.assert_not_called()

    def test_the_list_works_when_redis_is_down(self) -> None:
        self.create('Alpha')
        broken = mock.MagicMock()
        broken.get.side_effect = RedisConnectionError('down')
        broken.set.side_effect = RedisConnectionError('down')

        with mock.patch.object(safe_cache, 'cache', broken):
            response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual([row['name'] for row in response.json()], ['Alpha'])


@override_settings(CACHES=LOCAL_CACHES)
class CategoryCacheTests(CachedListTests, APITestCase):
    url = CATEGORIES_URL
    key = CATEGORIES_CACHE_KEY
    create = staticmethod(create_category)


@override_settings(CACHES=LOCAL_CACHES)
class TagCacheTests(CachedListTests, APITestCase):
    url = TAGS_URL
    key = TAGS_CACHE_KEY
    create = staticmethod(create_tag)


@override_settings(CACHES=LOCAL_CACHES)
class SeparateKeysTests(APITestCase):
    def setUp(self) -> None:
        cache.clear()

    def test_the_keys_are_constants(self) -> None:
        self.assertEqual(CATEGORIES_CACHE_KEY, 'categories')
        self.assertEqual(TAGS_CACHE_KEY, 'tags')

    def test_categories_and_tags_do_not_share_a_key(self) -> None:
        create_category('A category')
        create_tag('A tag')

        self.client.get(CATEGORIES_URL)
        self.client.get(TAGS_URL)

        self.assertEqual(
            cache.get(CATEGORIES_CACHE_KEY)[0]['name'], 'A category'
        )
        self.assertEqual(cache.get(TAGS_CACHE_KEY)[0]['name'], 'A tag')


class RedisSettingsTests(APITestCase):
    """The real settings, without a connection to Redis."""

    def test_redis_is_the_default_cache(self) -> None:
        default = base.CACHES['default']

        self.assertEqual(
            default['BACKEND'], 'django.core.cache.backends.redis.RedisCache'
        )
        self.assertEqual(default['LOCATION'], conf.REDIS_URL)

    def test_django_adds_a_prefix_to_the_key(self) -> None:
        with override_settings(CACHES=base.CACHES):
            redis_cache = caches['default']

            self.assertEqual(
                redis_cache.make_key(CATEGORIES_CACHE_KEY), ':1:categories'
            )
            self.assertEqual(redis_cache.make_key(TAGS_CACHE_KEY), ':1:tags')
