from datetime import timedelta

from rest_framework.permissions import IsAuthenticated
from rest_framework.settings import api_settings

from django.conf import settings
from django.test import SimpleTestCase

from apps.auths import constants
from settings import conf


class JWTSettingsTests(SimpleTestCase):
    def test_access_token_lives_15_minutes(self) -> None:
        self.assertEqual(
            settings.SIMPLE_JWT['ACCESS_TOKEN_LIFETIME'], timedelta(minutes=15)
        )
        self.assertEqual(
            constants.ACCESS_TOKEN_LIFETIME, timedelta(minutes=15)
        )

    def test_refresh_token_lives_one_day(self) -> None:
        self.assertEqual(
            settings.SIMPLE_JWT['REFRESH_TOKEN_LIFETIME'], timedelta(days=1)
        )
        self.assertEqual(constants.REFRESH_TOKEN_LIFETIME, timedelta(days=1))

    def test_token_header_names(self) -> None:
        self.assertEqual(constants.ACCESS_TOKEN_HEADER, 'X-Access-Token')
        self.assertEqual(constants.REFRESH_TOKEN_HEADER, 'X-Refresh-Token')

    def test_client_sends_the_access_token_as_a_bearer_token(self) -> None:
        self.assertEqual(settings.SIMPLE_JWT['AUTH_HEADER_TYPES'], ('Bearer',))


class RestFrameworkSettingsTests(SimpleTestCase):
    def test_endpoints_are_closed_by_default(self) -> None:
        self.assertEqual(
            api_settings.DEFAULT_PERMISSION_CLASSES, [IsAuthenticated]
        )


class RedisSettingsTests(SimpleTestCase):
    def test_redis_url_is_read_from_the_config(self) -> None:
        self.assertTrue(conf.REDIS_URL.startswith('redis://'))
