from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.test import APITestCase
from rest_framework.views import APIView

from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import TestCase, override_settings
from django.urls import URLPattern, include, path, reverse

from apps.auths.constants import (
    EMAIL_REQUIRED_ERROR,
    SUPERUSER_FLAG_ERROR,
    SUPERUSER_STAFF_ERROR,
)
from apps.auths.forms import UserCreationForm
from apps.auths.models import User

EMAIL = 'John.Doe@Example.COM'
NORMALIZED_EMAIL = 'john.doe@example.com'
PASSWORD = 'S3cret-pass!'
FIRST_NAME = 'John'
LAST_NAME = 'Doe'
NAMES = {'first_name': FIRST_NAME, 'last_name': LAST_NAME}


class UserModelTests(TestCase):
    def test_auth_user_model_is_custom_user(self) -> None:
        self.assertIs(get_user_model(), User)
        self.assertEqual(User.USERNAME_FIELD, 'email')

    def test_create_user_normalizes_email_and_hashes_password(self) -> None:
        user = User.objects.create_user(EMAIL, PASSWORD, **NAMES)

        self.assertEqual(user.email, NORMALIZED_EMAIL)
        self.assertNotEqual(user.password, PASSWORD)
        self.assertTrue(user.check_password(PASSWORD))
        self.assertEqual(str(user), NORMALIZED_EMAIL)

    def test_create_user_defaults(self) -> None:
        user = User.objects.create_user(EMAIL, PASSWORD, **NAMES)

        self.assertTrue(user.is_active)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_create_user_requires_email(self) -> None:
        with self.assertRaisesMessage(ValueError, EMAIL_REQUIRED_ERROR):
            User.objects.create_user('', PASSWORD, **NAMES)

    def test_email_is_unique(self) -> None:
        User.objects.create_user(EMAIL, PASSWORD, **NAMES)

        with self.assertRaises(IntegrityError):
            User.objects.create_user(NORMALIZED_EMAIL, PASSWORD, **NAMES)

    def test_authenticate_with_email(self) -> None:
        User.objects.create_user(EMAIL, PASSWORD, **NAMES)

        self.assertTrue(
            self.client.login(email=NORMALIZED_EMAIL, password=PASSWORD)
        )

    def test_login_email_is_case_insensitive(self) -> None:
        User.objects.create_user(EMAIL, PASSWORD, **NAMES)

        self.assertTrue(self.client.login(email=EMAIL, password=PASSWORD))

    def test_model_form_normalizes_email(self) -> None:
        form = UserCreationForm(
            data={
                'email': EMAIL,
                'password1': PASSWORD,
                'password2': PASSWORD,
                **NAMES,
            }
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().email, NORMALIZED_EMAIL)

    def test_model_form_rejects_duplicate_email_ignoring_case(self) -> None:
        User.objects.create_user(EMAIL, PASSWORD, **NAMES)
        form = UserCreationForm(
            data={
                'email': NORMALIZED_EMAIL.upper(),
                'password1': PASSWORD,
                'password2': PASSWORD,
                **NAMES,
            }
        )

        self.assertFalse(form.is_valid())
        self.assertIn('email', form.errors)


class CreateSuperuserTests(TestCase):
    def test_create_superuser_sets_flags(self) -> None:
        user = User.objects.create_superuser(EMAIL, PASSWORD, **NAMES)

        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)
        self.assertEqual(user.email, NORMALIZED_EMAIL)
        self.assertTrue(user.check_password(PASSWORD))

    def test_superuser_must_be_staff(self) -> None:
        with self.assertRaisesMessage(ValueError, SUPERUSER_STAFF_ERROR):
            User.objects.create_superuser(
                EMAIL, PASSWORD, is_staff=False, **NAMES
            )

    def test_superuser_must_have_superuser_flag(self) -> None:
        with self.assertRaisesMessage(ValueError, SUPERUSER_FLAG_ERROR):
            User.objects.create_superuser(
                EMAIL, PASSWORD, is_superuser=False, **NAMES
            )


class ProtectedView(APIView):
    """Test-only endpoint that requires a valid JWT access token."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        return Response({'email': request.user.email})


# The test module doubles as a URLconf for the protected endpoint.
urlpatterns: list[URLPattern] = [
    path('api/auth/', include('apps.auths.urls')),
    path('protected/', ProtectedView.as_view(), name='protected'),
]


@override_settings(ROOT_URLCONF=__name__)
class JWTAuthenticationTests(APITestCase):
    def setUp(self) -> None:
        self.user = User.objects.create_user(EMAIL, PASSWORD, **NAMES)
        self.token_url = reverse('auths:token_obtain_pair')

    def obtain_tokens(self) -> dict[str, str]:
        response = self.client.post(
            self.token_url, {'email': EMAIL, 'password': PASSWORD}
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return response.json()

    def test_obtain_token_pair_with_email_and_password(self) -> None:
        tokens = self.obtain_tokens()

        self.assertEqual(set(tokens), {'access', 'refresh'})

    def test_wrong_password_is_rejected(self) -> None:
        response = self.client.post(
            self.token_url, {'email': EMAIL, 'password': 'wrong'}
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_inactive_user_is_rejected(self) -> None:
        self.user.is_active = False
        self.user.save()

        response = self.client.post(
            self.token_url, {'email': EMAIL, 'password': PASSWORD}
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_protected_endpoint_requires_token(self) -> None:
        response = self.client.get(reverse('protected'))

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_access_token_authenticates_requests(self) -> None:
        access = self.obtain_tokens()['access']

        response = self.client.get(
            reverse('protected'), HTTP_AUTHORIZATION=f'Bearer {access}'
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json(), {'email': NORMALIZED_EMAIL})

    def test_refresh_token_cannot_authenticate_requests(self) -> None:
        refresh = self.obtain_tokens()['refresh']

        response = self.client.get(
            reverse('protected'), HTTP_AUTHORIZATION=f'Bearer {refresh}'
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_refresh_returns_new_access_token(self) -> None:
        refresh = self.obtain_tokens()['refresh']

        response = self.client.post(
            reverse('auths:token_refresh'), {'refresh': refresh}
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.json())

    def test_verify_accepts_valid_and_rejects_invalid_token(self) -> None:
        access = self.obtain_tokens()['access']
        verify_url = reverse('auths:token_verify')

        valid = self.client.post(verify_url, {'token': access})
        invalid = self.client.post(verify_url, {'token': 'not-a-token'})

        self.assertEqual(valid.status_code, status.HTTP_200_OK)
        self.assertEqual(invalid.status_code, status.HTTP_401_UNAUTHORIZED)
