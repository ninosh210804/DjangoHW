from unfold.forms import (
    UserChangeForm,
)
from unfold.forms import (
    UserCreationForm as UnfoldUserCreationForm,
)

from apps.auths.models import User


class UserCreationForm(UnfoldUserCreationForm):
    """Admin "add user" form for the email-based user."""

    class Meta:
        model = User
        fields = ('email', 'first_name', 'last_name')


class UserAdminChangeForm(UserChangeForm):
    """Admin "change user" form for the email-based user."""

    class Meta:
        model = User
        fields = '__all__'
