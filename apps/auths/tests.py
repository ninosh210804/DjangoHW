from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import TestCase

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
