from unfold.forms import (
    UserChangeForm,
)
from unfold.forms import (
    UserCreationForm as UnfoldUserCreationForm,
)

from apps.auths.models import User


class UserCreationForm(UnfoldUserCreationForm):
    """Admin "add user" form for the email-based user."""

    # Django 5.1+ adds a "usable password" switch. Setting an inherited
    # declared field to None removes it: the form asks only for the email,
    # the names and the password twice.
    usable_password = None

    class Meta:
        model = User
        fields = ('email', 'first_name', 'last_name')


class UserAdminChangeForm(UserChangeForm):
    """Admin "change user" form for the email-based user."""

    class Meta:
        model = User
        fields = '__all__'
