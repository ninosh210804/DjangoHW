from rest_framework import serializers

from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction

from apps.auths.constants import EMAIL_TAKEN_ERROR, INVALID_LOGIN_ERROR
from apps.auths.models import User

USER_FIELDS = ('id', 'email', 'first_name', 'last_name')


class UserSerializer(serializers.ModelSerializer):
    """The user's data as the API shows it (never the password)."""

    class Meta:
        model = User
        fields = USER_FIELDS
        read_only_fields = USER_FIELDS


class ProfileUpdateSerializer(serializers.ModelSerializer):
    """Change the own profile: only the names. Any other field is ignored."""

    class Meta:
        model = User
        fields = ('first_name', 'last_name')


class RegisterSerializer(serializers.ModelSerializer):
    """Create a user. The password goes in and never comes out."""

    # Declared by hand: the automatic field would check that the email is
    # unique *before* it is made lower case, so "Emily@Example.com" would
    # pass and then fail with IntegrityError (500). validate_email() does it.
    email = serializers.EmailField()

    class Meta:
        model = User
        fields = (*USER_FIELDS, 'password')
        read_only_fields = ('id',)
        extra_kwargs = {
            'password': {'write_only': True, 'trim_whitespace': False},
        }

    def validate_email(self, value: str) -> str:
        email = User.objects.normalize_email(value)
        if User.objects.filter(email=email).exists():
            raise serializers.ValidationError(EMAIL_TAKEN_ERROR)
        return email

    def validate(self, attrs: dict[str, str]) -> dict[str, str]:
        """Check the password with AUTH_PASSWORD_VALIDATORS.

        The user data is given too, so a password that is too similar to the
        name or the email is rejected.
        """
        user = User(
            email=attrs['email'],
            first_name=attrs['first_name'],
            last_name=attrs['last_name'],
        )
        try:
            validate_password(attrs['password'], user=user)
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                {'password': list(error.messages)}
            ) from error
        return attrs

    def create(self, validated_data: dict[str, str]) -> User:
        # create_user() hashes the password (save() would store plain text).
        try:
            with transaction.atomic():
                return User.objects.create_user(**validated_data)
        except IntegrityError as error:
            # Two requests with the same email at the same moment.
            raise serializers.ValidationError(
                {'email': [EMAIL_TAKEN_ERROR]}
            ) from error


class LoginSerializer(serializers.Serializer):
    """Check the email and the password; every failure has one message."""

    email = serializers.CharField()
    password = serializers.CharField(trim_whitespace=False)

    def validate(self, attrs: dict[str, str]) -> dict[str, str | User]:
        # authenticate() finds the user by the lower-cased email and checks
        # the password. The message is the same for a wrong email, a wrong
        # password and an inactive user, so it never shows which emails exist.
        user = authenticate(email=attrs['email'], password=attrs['password'])
        if user is None or not user.is_active:
            raise serializers.ValidationError(INVALID_LOGIN_ERROR)
        return {**attrs, 'user': user}
