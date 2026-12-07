from unfold.admin import ModelAdmin
from unfold.contrib.filters.admin import BooleanRadioFilter
from unfold.decorators import action, display
from unfold.forms import AdminPasswordChangeForm

from django.contrib import admin, messages
from django.contrib.auth.admin import GroupAdmin as DjangoGroupAdmin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.models import Group
from django.db.models import Count, QuerySet
from django.http import HttpRequest

from apps.auths.forms import UserAdminChangeForm, UserCreationForm
from apps.auths.models import User

# Keys returned by the label columns and their Unfold colors.
STATUS_ACTIVE = 'active'
STATUS_INACTIVE = 'inactive'
ROLE_STAFF = 'staff'
ROLE_REGULAR = 'regular'
ACTIVE_LABELS = {STATUS_ACTIVE: 'success', STATUS_INACTIVE: 'danger'}
ROLE_LABELS = {ROLE_STAFF: 'info', ROLE_REGULAR: ''}  # '' = neutral

# Django registers Group with the plain admin, which looks broken inside
# Unfold: register it again with the Unfold ModelAdmin.
admin.site.unregister(Group)


@admin.register(Group)
class GroupAdmin(DjangoGroupAdmin, ModelAdmin):
    pass


@admin.register(User)
class UserAdmin(DjangoUserAdmin, ModelAdmin):
    form = UserAdminChangeForm
    add_form = UserCreationForm
    change_password_form = AdminPasswordChangeForm

    # Django's UserAdmin is written for a model with ``username``; every
    # option that mentions it is replaced below.
    ordering = ('email',)
    list_display = (
        'user_header',
        'active_label',
        'staff_label',
        'posts_count',
    )
    list_filter = [
        ('is_active', BooleanRadioFilter),
        ('is_staff', BooleanRadioFilter),
    ]
    search_fields = ('email', 'first_name', 'last_name')
    actions = ['activate_users', 'deactivate_users']

    # Always visible block + tabs (fieldsets with the "tab" class).
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        (
            'Personal info',
            {'classes': ['tab'], 'fields': ('first_name', 'last_name')},
        ),
        (
            'Permissions',
            {
                'classes': ['tab'],
                'fields': (
                    'is_active',
                    'is_staff',
                    'is_superuser',
                    'groups',
                    'user_permissions',
                ),
            },
        ),
        (
            'Important dates',
            {'classes': ['tab'], 'fields': ('last_login',)},
        ),
    )
    add_fieldsets = (
        (
            None,
            {
                'classes': ('wide',),
                'fields': (
                    'email',
                    'first_name',
                    'last_name',
                    'password1',
                    'password2',
                ),
            },
        ),
    )

    def get_queryset(self, request: HttpRequest) -> QuerySet:
        # Count posts in the same query instead of one query per row.
        return (
            super().get_queryset(request).annotate(posts_count=Count('posts'))
        )

    # -- list columns -------------------------------------------------------

    @display(description='User', header=True, ordering='email')
    def user_header(self, obj: User) -> list[str]:
        """Full name, email and the initials shown in a circle."""
        full_name = f'{obj.first_name} {obj.last_name}'.strip()
        initials = f'{obj.first_name[:1]}{obj.last_name[:1]}'.upper()
        return [full_name, obj.email, initials]

    @display(description='Active', ordering='is_active', label=ACTIVE_LABELS)
    def active_label(self, obj: User) -> tuple[str, str]:
        if obj.is_active:
            return STATUS_ACTIVE, 'Active'
        return STATUS_INACTIVE, 'Inactive'

    @display(description='Staff', ordering='is_staff', label=ROLE_LABELS)
    def staff_label(self, obj: User) -> tuple[str, str]:
        if obj.is_staff:
            return ROLE_STAFF, 'Staff'
        return ROLE_REGULAR, 'Regular'

    @display(description='Posts', ordering='posts_count')
    def posts_count(self, obj: User) -> int:
        return obj.posts_count

    # -- bulk actions -------------------------------------------------------

    @action(description='Activate selected users', permissions=['change'])
    def activate_users(
        self, request: HttpRequest, queryset: QuerySet[User]
    ) -> None:
        updated = queryset.update(is_active=True)  # one query for all rows
        self.message_user(request, f'{updated} user(s) activated.')

    @action(description='Deactivate selected users', permissions=['change'])
    def deactivate_users(
        self, request: HttpRequest, queryset: QuerySet[User]
    ) -> None:
        # Deactivating yourself would lock you out of the admin.
        updated = queryset.exclude(pk=request.user.pk).update(is_active=False)
        self.message_user(request, f'{updated} user(s) deactivated.')
        if queryset.filter(pk=request.user.pk).exists():
            self.message_user(
                request,
                'Your own account was skipped.',
                level=messages.WARNING,
            )
