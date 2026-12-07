from django.contrib.auth.forms import BaseUserCreationForm, UserChangeForm

from apps.auths.models import User


class UserCreationForm(BaseUserCreationForm):
    """Admin "add user" form for the email-based user."""

    class Meta:
        model = User
        fields = ('email', 'first_name', 'last_name')


class UserAdminChangeForm(UserChangeForm):
    """Admin "change user" form for the email-based user."""

    class Meta:
        model = User
        fields = '__all__'
