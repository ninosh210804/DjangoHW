from typing import TYPE_CHECKING

from django.contrib.auth.base_user import BaseUserManager

from apps.auths.constants import (
    EMAIL_REQUIRED_ERROR,
    SUPERUSER_FLAG_ERROR,
    SUPERUSER_STAFF_ERROR,
)

if TYPE_CHECKING:
    from apps.auths.models import User


class UserManager(BaseUserManager):
    """Manager for the email-based custom user."""

    @classmethod
    def normalize_email(cls, email: str | None) -> str:
        """Strip the email and lowercase it (not only the domain part)."""
        return super().normalize_email(email).lower()

    def get_by_natural_key(self, username: str | None) -> 'User':
        """Look the user up by a normalized email (case-insensitive login)."""
        return super().get_by_natural_key(self.normalize_email(username))

    def _create_user(
        self,
        email: str,
        password: str | None,
        **extra_fields: str | bool,
    ) -> 'User':
        if not email:
            raise ValueError(EMAIL_REQUIRED_ERROR)
        user = self.model(email=self.normalize_email(email), **extra_fields)
        user.set_password(password)  # hashes the password
        user.save(using=self._db)
        return user

    def create_user(
        self,
        email: str,
        password: str | None = None,
        **extra_fields: str | bool,
    ) -> 'User':
        """Create and save a regular user."""
        extra_fields.setdefault('is_staff', False)
        extra_fields.setdefault('is_superuser', False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(
        self,
        email: str,
        password: str | None = None,
        **extra_fields: str | bool,
    ) -> 'User':
        """Create and save a superuser (staff + all permissions)."""
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        if extra_fields['is_staff'] is not True:
            raise ValueError(SUPERUSER_STAFF_ERROR)
        if extra_fields['is_superuser'] is not True:
            raise ValueError(SUPERUSER_FLAG_ERROR)
        return self._create_user(email, password, **extra_fields)
