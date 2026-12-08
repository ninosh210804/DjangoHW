from unittest import mock

from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from django.db import IntegrityError, connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.auths.constants import (
    ACCESS_TOKEN_HEADER,
    ACCESS_TOKEN_LIFETIME,
    EMAIL_TAKEN_ERROR,
    INVALID_LOGIN_ERROR,
    REFRESH_TOKEN_HEADER,
    REFRESH_TOKEN_LIFETIME,
)
from apps.auths.models import User

FAST_HASHER = ['django.contrib.auth.hashers.MD5PasswordHasher']
PASSWORD = 'Str0ng-pass-123'
REGISTER_URL = '/api/auths/v1/users/register'
LOGIN_URL = '/api/auths/v1/users/login'
USER_KEYS = {'id', 'email', 'first_name', 'last_name'}


def registration_data(**changes: str) -> dict[str, str]:
    data = {
        'email': 'emily.johnson@example.com',
        'password': PASSWORD,
        'first_name': 'Emily',
        'last_name': 'Johnson',
    }
    return {**data, **changes}


@override_settings(PASSWORD_HASHERS=FAST_HASHER)
class RegisterTests(APITestCase):
    def register(self, **changes: str) -> Response:
        return self.client.post(
            REGISTER_URL, registration_data(**changes), format='json'
        )

    def test_urls_have_no_slash_at_the_end(self) -> None:
        self.assertEqual(reverse('auths:user-register'), REGISTER_URL)
        self.assertEqual(reverse('auths:user-login'), LOGIN_URL)

    def test_creates_the_user_and_answers_with_201(self) -> None:
        response = self.register()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = User.objects.get(email='emily.johnson@example.com')
        self.assertEqual(
            response.json(),
            {
                'id': user.pk,
                'email': 'emily.johnson@example.com',
                'first_name': 'Emily',
                'last_name': 'Johnson',
            },
        )

    def test_the_password_never_comes_out(self) -> None:
        response = self.register()

        self.assertNotIn('password', response.json())
        self.assertNotIn(PASSWORD, response.content.decode())

    def test_the_password_is_hashed_and_can_be_used_to_log_in(self) -> None:
        self.register()

        user = User.objects.get()
        self.assertNotEqual(user.password, PASSWORD)
        self.assertTrue(user.check_password(PASSWORD))

    def test_the_email_is_saved_in_lower_case(self) -> None:
        response = self.register(email='Emily.Johnson@Example.COM')

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.json()['email'], 'emily.johnson@example.com')
        self.assertEqual(User.objects.get().email, 'emily.johnson@example.com')

    def test_the_same_email_in_another_case_is_a_duplicate(self) -> None:
        self.register(email='emily.johnson@example.com')

        response = self.register(email='Emily.Johnson@Example.com')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json()['email'], [EMAIL_TAKEN_ERROR])
        self.assertEqual(User.objects.count(), 1)

    def test_the_same_email_twice_is_a_duplicate(self) -> None:
        self.register()

        response = self.register()

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_a_race_for_one_email_is_a_400_and_not_a_500(self) -> None:
        # The check passes, but the INSERT fails: another request was faster.
        with mock.patch.object(
            User.objects, 'create_user', side_effect=IntegrityError
        ):
            response = self.register()

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json()['email'], [EMAIL_TAKEN_ERROR])

    def test_password_validators_from_the_settings_are_used(self) -> None:
        response = self.register(password='12345678')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        messages = response.json()['password']
        self.assertIn('This password is too common.', messages)
        self.assertIn('This password is entirely numeric.', messages)
        self.assertFalse(User.objects.exists())

    def test_a_short_password_is_rejected(self) -> None:
        response = self.register(password='Ab1')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(
            any('too short' in m for m in response.json()['password'])
        )

    def test_a_password_like_the_email_is_rejected(self) -> None:
        response = self.register(password='emily.johnson')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('password', response.json())

    def test_missing_fields_are_400(self) -> None:
        response = self.client.post(REGISTER_URL, {}, format='json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(set(response.json()), set(registration_data()))

    def test_blank_names_and_a_bad_email_are_400(self) -> None:
        for field, value in (
            ('first_name', ''),
            ('last_name', ''),
            ('email', 'not-an-email'),
            ('email', ''),
        ):
            response = self.register(**{field: value})

            self.assertEqual(response.status_code, 400, (field, value))
            self.assertIn(field, response.json())

    def test_a_name_longer_than_the_field_is_400(self) -> None:
        response = self.register(first_name='x' * 51)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_it_cannot_make_a_staff_user(self) -> None:
        response = self.client.post(
            REGISTER_URL,
            {**registration_data(), 'is_staff': True, 'is_superuser': True},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = User.objects.get()
        self.assertFalse(user.is_staff or user.is_superuser)

    def test_a_user_is_created_with_one_insert(self) -> None:
        with CaptureQueriesContext(connection) as context:
            self.register()

        inserts = [
            query
            for query in context.captured_queries
            if query['sql'].startswith('INSERT')
        ]
        self.assertEqual(len(inserts), 1)

    def test_the_user_is_made_with_create_user(self) -> None:
        with mock.patch.object(
            User.objects, 'create_user', wraps=User.objects.create_user
        ) as create_user:
            self.register()

        create_user.assert_called_once()

    def test_an_old_token_does_not_block_registration(self) -> None:
        response = self.client.post(
            REGISTER_URL,
            registration_data(),
            format='json',
            HTTP_AUTHORIZATION='Bearer not-a-token',
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_only_post_is_allowed(self) -> None:
        response = self.client.get(REGISTER_URL)

        self.assertEqual(
            response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED
        )


@override_settings(PASSWORD_HASHERS=FAST_HASHER)
class LoginTests(APITestCase):
    def setUp(self) -> None:
        self.user = User.objects.create_user(
            'emily.johnson@example.com',
            PASSWORD,
            first_name='Emily',
            last_name='Johnson',
        )

    def login(
        self, email: str = 'emily.johnson@example.com', **changes: str
    ) -> Response:
        data = {'email': email, 'password': PASSWORD, **changes}
        return self.client.post(LOGIN_URL, data, format='json')

    def test_the_user_is_in_the_body_and_the_tokens_in_the_headers(
        self,
    ) -> None:
        response = self.login()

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
        self.assertIn(ACCESS_TOKEN_HEADER, response.headers)
        self.assertIn(REFRESH_TOKEN_HEADER, response.headers)

    def test_the_body_has_no_tokens_and_no_password(self) -> None:
        response = self.login()

        self.assertEqual(set(response.json()), USER_KEYS)
        for token in (
            response.headers[ACCESS_TOKEN_HEADER],
            response.headers[REFRESH_TOKEN_HEADER],
        ):
            self.assertNotIn(token, response.content.decode())

    def test_the_tokens_belong_to_the_user(self) -> None:
        response = self.login()

        access = AccessToken(response.headers[ACCESS_TOKEN_HEADER])
        refresh = RefreshToken(response.headers[REFRESH_TOKEN_HEADER])
        self.assertEqual(int(access['user_id']), self.user.pk)
        self.assertEqual(int(refresh['user_id']), self.user.pk)

    def test_token_lifetimes_are_15_minutes_and_one_day(self) -> None:
        response = self.login()

        access = AccessToken(response.headers[ACCESS_TOKEN_HEADER])
        refresh = RefreshToken(response.headers[REFRESH_TOKEN_HEADER])
        self.assertEqual(access['exp'] - access['iat'], 15 * 60)
        self.assertEqual(refresh['exp'] - refresh['iat'], 24 * 60 * 60)
        self.assertEqual(ACCESS_TOKEN_LIFETIME.total_seconds(), 15 * 60)
        self.assertEqual(REFRESH_TOKEN_LIFETIME.total_seconds(), 24 * 60 * 60)

    def test_the_email_works_in_any_case(self) -> None:
        response = self.login(email='EMILY.Johnson@Example.COM')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()['id'], self.user.pk)

    def test_every_failure_has_the_same_400_message(self) -> None:
        self.user.is_active = False
        inactive = User.objects.create_user(
            'inactive@example.com', PASSWORD, first_name='In', last_name='Act'
        )
        inactive.is_active = False
        inactive.save()
        self.user.is_active = True

        answers = [
            self.login(password='wrong-password'),  # wrong password
            self.login(email='nobody@example.com'),  # no such email
            self.login(email='inactive@example.com'),  # inactive user
            self.login(email='not an email'),  # not even an email
        ]

        for response in answers:
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertEqual(
                response.json(), {'non_field_errors': [INVALID_LOGIN_ERROR]}
            )
            self.assertNotIn(ACCESS_TOKEN_HEADER, response.headers)

    def test_missing_fields_are_400(self) -> None:
        response = self.client.post(LOGIN_URL, {}, format='json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(set(response.json()), {'email', 'password'})

    def test_a_blank_password_is_400(self) -> None:
        response = self.login(password='')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_an_old_token_does_not_block_login(self) -> None:
        response = self.client.post(
            LOGIN_URL,
            {'email': 'emily.johnson@example.com', 'password': PASSWORD},
            format='json',
            HTTP_AUTHORIZATION='Bearer not-a-token',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_only_post_is_allowed(self) -> None:
        response = self.client.get(LOGIN_URL)

        self.assertEqual(
            response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED
        )

    def test_a_user_who_registered_can_log_in(self) -> None:
        self.client.post(
            REGISTER_URL,
            registration_data(email='New.User@Example.com'),
            format='json',
        )

        response = self.login(email='new.user@example.com')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
