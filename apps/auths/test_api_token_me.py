from datetime import timedelta

from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.auths.constants import ACCESS_TOKEN_HEADER, REFRESH_TOKEN_HEADER
from apps.auths.models import User

FAST_HASHER = ['django.contrib.auth.hashers.MD5PasswordHasher']
PASSWORD = 'Str0ng-pass-123'
LOGIN_URL = '/api/auths/v1/users/login'
REFRESH_URL = '/api/auths/v1/token/refresh'
ME_URL = '/api/auths/v1/users/me'


def bearer(token: object) -> dict[str, str]:
    return {'HTTP_AUTHORIZATION': f'Bearer {token}'}


def expired(token: AccessToken | RefreshToken) -> str:
    """The same token, but it expired an hour ago (any token lifetime)."""
    token.set_exp(lifetime=-timedelta(hours=1))
    return str(token)


@override_settings(PASSWORD_HASHERS=FAST_HASHER)
class AuthApiTestCase(APITestCase):
    def setUp(self) -> None:
        self.user = User.objects.create_user(
            'emily.johnson@example.com',
            PASSWORD,
            first_name='Emily',
            last_name='Johnson',
        )

    def log_in(self) -> Response:
        return self.client.post(
            LOGIN_URL,
            {'email': 'emily.johnson@example.com', 'password': PASSWORD},
            format='json',
        )


class RefreshTokenTests(AuthApiTestCase):
    def refresh(self, token: object) -> Response:
        return self.client.post(REFRESH_URL, {'refresh': token}, format='json')

    def test_url_has_no_slash_at_the_end(self) -> None:
        self.assertEqual(reverse('auths:token-refresh'), REFRESH_URL)

    def test_new_access_token_comes_in_the_header(self) -> None:
        refresh = self.log_in().headers[REFRESH_TOKEN_HEADER]

        response = self.refresh(refresh)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        access = AccessToken(response.headers[ACCESS_TOKEN_HEADER])
        self.assertEqual(int(access['user_id']), self.user.pk)

    def test_the_body_has_no_tokens(self) -> None:
        refresh = self.log_in().headers[REFRESH_TOKEN_HEADER]

        response = self.refresh(refresh)

        self.assertEqual(response.json(), {})
        self.assertNotIn('access', response.content.decode())
        self.assertNotIn(REFRESH_TOKEN_HEADER, response.headers)

    def test_the_new_access_token_works_in_requests(self) -> None:
        refresh = self.log_in().headers[REFRESH_TOKEN_HEADER]
        access = self.refresh(refresh).headers[ACCESS_TOKEN_HEADER]

        response = self.client.get(ME_URL, **bearer(access))

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_a_bad_refresh_token_is_401(self) -> None:
        response = self.refresh('not-a-token')

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertNotIn(ACCESS_TOKEN_HEADER, response.headers)

    def test_an_expired_refresh_token_is_401(self) -> None:
        old = expired(RefreshToken.for_user(self.user))

        response = self.refresh(old)

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_an_access_token_cannot_be_used_as_a_refresh_token(self) -> None:
        access = self.log_in().headers[ACCESS_TOKEN_HEADER]

        response = self.refresh(access)

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_a_missing_refresh_token_is_400(self) -> None:
        response = self.client.post(REFRESH_URL, {}, format='json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('refresh', response.json())

    def test_an_old_access_token_in_the_header_does_not_matter(self) -> None:
        refresh = self.log_in().headers[REFRESH_TOKEN_HEADER]
        old_access = expired(AccessToken.for_user(self.user))

        response = self.client.post(
            REFRESH_URL,
            {'refresh': refresh},
            format='json',
            **bearer(old_access),
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_only_post_is_allowed(self) -> None:
        response = self.client.get(REFRESH_URL)

        self.assertEqual(
            response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED
        )


class MeTests(AuthApiTestCase):
    def authorize(self) -> None:
        access = self.log_in().headers[ACCESS_TOKEN_HEADER]
        self.client.credentials(**bearer(access))

    def test_without_a_token_it_is_401(self) -> None:
        for method in (self.client.get, self.client.patch):
            response = method(ME_URL)

            self.assertEqual(
                response.status_code, status.HTTP_401_UNAUTHORIZED
            )

    def test_get_returns_the_own_profile(self) -> None:
        self.authorize()

        response = self.client.get(ME_URL)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.json(),
            {
                'id': self.user.pk,
                'email': 'emily.johnson@example.com',
                'first_name': 'Emily',
                'last_name': 'Johnson',
            },
        )

    def test_get_reads_one_row(self) -> None:
        self.authorize()

        with CaptureQueriesContext(connection) as context:
            self.client.get(ME_URL)

        self.assertEqual(len(context.captured_queries), 1)

    def test_patch_changes_the_names(self) -> None:
        self.authorize()

        response = self.client.patch(
            ME_URL, {'first_name': 'Em', 'last_name': 'Jones'}, format='json'
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()['first_name'], 'Em')
        self.assertEqual(response.json()['last_name'], 'Jones')
        self.user.refresh_from_db()
        self.assertEqual(
            (self.user.first_name, self.user.last_name), ('Em', 'Jones')
        )

    def test_patch_can_change_one_name(self) -> None:
        self.authorize()

        response = self.client.patch(
            ME_URL, {'last_name': 'Smith'}, format='json'
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(
            (self.user.first_name, self.user.last_name), ('Emily', 'Smith')
        )

    def test_patch_ignores_email_and_other_fields(self) -> None:
        self.authorize()

        response = self.client.patch(
            ME_URL,
            {
                'email': 'hacker@example.com',
                'first_name': 'Em',
                'is_staff': True,
                'is_superuser': True,
                'password': 'new-password-123',
                'id': 999,
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()['email'], 'emily.johnson@example.com')
        self.assertEqual(response.json()['id'], self.user.pk)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, 'emily.johnson@example.com')
        self.assertEqual(self.user.first_name, 'Em')
        self.assertFalse(self.user.is_staff or self.user.is_superuser)
        self.assertTrue(self.user.check_password(PASSWORD))

    def test_patch_with_wrong_data_is_400(self) -> None:
        self.authorize()

        for data in ({'first_name': ''}, {'last_name': 'x' * 51}):
            response = self.client.patch(ME_URL, data, format='json')

            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, 'Emily')

    def test_put_and_delete_are_not_allowed(self) -> None:
        self.authorize()

        for method in (self.client.put, self.client.delete, self.client.post):
            response = method(ME_URL)

            self.assertEqual(
                response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED
            )

    def test_an_expired_access_token_is_401(self) -> None:
        old = expired(AccessToken.for_user(self.user))

        response = self.client.get(ME_URL, **bearer(old))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_a_refresh_token_cannot_be_used_as_an_access_token(self) -> None:
        refresh = self.log_in().headers[REFRESH_TOKEN_HEADER]

        response = self.client.get(ME_URL, **bearer(refresh))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_a_garbage_token_is_401(self) -> None:
        response = self.client.get(ME_URL, **bearer('garbage'))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_a_token_of_an_inactive_user_is_401(self) -> None:
        access = self.log_in().headers[ACCESS_TOKEN_HEADER]
        self.user.is_active = False
        self.user.save()

        response = self.client.get(ME_URL, **bearer(access))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_a_token_of_a_deleted_user_is_401(self) -> None:
        access = self.log_in().headers[ACCESS_TOKEN_HEADER]
        self.user.delete()

        response = self.client.get(ME_URL, **bearer(access))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_the_header_scheme_must_be_bearer(self) -> None:
        access = self.log_in().headers[ACCESS_TOKEN_HEADER]

        response = self.client.get(
            ME_URL, HTTP_AUTHORIZATION=f'Token {access}'
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
