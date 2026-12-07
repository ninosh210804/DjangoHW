from unittest import mock

from django.conf import settings
from django.contrib.auth.models import Permission
from django.test import RequestFactory, TestCase
from django.urls import reverse

from apps.auths.models import User
from apps.blog import callbacks
from apps.blog.models import Post
from settings.conf import ENV_LOCAL, ENV_PROD

PASSWORD = 'S3cret-pass!'
PRIMARY_SHADES = [
    '50',
    '100',
    '200',
    '300',
    '400',
    '500',
    '600',
    '700',
    '800',
    '900',
    '950',
]


def create_user(email: str, **extra_fields: bool) -> User:
    return User.objects.create_user(
        email, PASSWORD, first_name='Test', last_name='User', **extra_fields
    )


class CallbacksTests(TestCase):
    def setUp(self) -> None:
        self.request = RequestFactory().get('/admin/')
        self.author = create_user('author@example.com')

    def test_environment_badge_for_local_is_orange(self) -> None:
        with mock.patch.object(callbacks, 'ENV_ID', ENV_LOCAL):
            result = callbacks.environment_callback(self.request)

        self.assertEqual(result, ['Local', 'warning'])

    def test_environment_badge_for_production_is_red(self) -> None:
        with mock.patch.object(callbacks, 'ENV_ID', ENV_PROD):
            result = callbacks.environment_callback(self.request)

        self.assertEqual(result, ['Production', 'danger'])

    def test_drafts_badge_counts_only_drafts(self) -> None:
        for index, status in enumerate(
            [Post.Status.DRAFT, Post.Status.DRAFT, Post.Status.PUBLISHED]
        ):
            Post.objects.create(
                author=self.author,
                title=f'Post {index}',
                slug=f'post-{index}',
                body='Body',
                status=status,
            )

        self.assertEqual(callbacks.drafts_badge(self.request), '2')

    def test_superuser_only(self) -> None:
        self.request.user = create_user('staff@example.com', is_staff=True)
        self.assertFalse(callbacks.superuser_only(self.request))

        self.request.user = User.objects.create_superuser(
            'root@example.com', PASSWORD, first_name='Root', last_name='User'
        )
        self.assertTrue(callbacks.superuser_only(self.request))


class UnfoldSettingsTests(TestCase):
    def test_branding_is_configured(self) -> None:
        for key in (
            'SITE_TITLE',
            'SITE_HEADER',
            'SITE_SUBHEADER',
            'SITE_SYMBOL',
        ):
            with self.subTest(key=key):
                self.assertTrue(settings.UNFOLD[key])

    def test_primary_palette_has_all_shades(self) -> None:
        self.assertEqual(
            list(settings.UNFOLD['COLORS']['primary']), PRIMARY_SHADES
        )

    def test_site_dropdown_has_at_least_two_links(self) -> None:
        links = settings.UNFOLD['SITE_DROPDOWN']

        self.assertGreaterEqual(len(links), 2)
        self.assertTrue(
            all(item['link'].startswith('https://') for item in links)
        )

    def test_command_searches_models(self) -> None:
        self.assertTrue(settings.UNFOLD['COMMAND']['search_models'])

    def test_unfold_is_above_django_admin(self) -> None:
        apps = settings.INSTALLED_APPS

        self.assertLess(
            apps.index('unfold'), apps.index('django.contrib.admin')
        )
        for app in ('unfold.contrib.filters', 'unfold.contrib.forms'):
            self.assertIn(app, apps)


class SidebarTests(TestCase):
    def setUp(self) -> None:
        self.url = reverse('admin:index')
        author = create_user('author@example.com')
        for index in range(3):
            Post.objects.create(
                author=author,
                title=f'Draft {index}',
                slug=f'draft-{index}',
                body='Body',
            )

    def test_superuser_sees_the_whole_menu(self) -> None:
        self.client.force_login(
            User.objects.create_superuser(
                'root@example.com', PASSWORD, first_name='R', last_name='U'
            )
        )

        with mock.patch.object(callbacks, 'ENV_ID', ENV_LOCAL):
            response = self.client.get(self.url)

        for text in (
            'Blog API',
            'Local',
            'Overview',
            'Dashboard',
            'Content',
            'Posts',
            'Comments',
            'Categories',
            'Tags',
            'Users &amp; Access',
            'Users',
            'Groups',
            'GitHub repository',
        ):
            with self.subTest(text=text):
                self.assertContains(response, text)

    def test_posts_item_shows_the_number_of_drafts(self) -> None:
        self.client.force_login(
            User.objects.create_superuser(
                'root@example.com', PASSWORD, first_name='R', last_name='U'
            )
        )

        response = self.client.get(self.url)

        self.assertRegex(
            response.content.decode(),
            r'<span>Posts</span>\s*'
            r'<span class="sidebar-badge[^"]*">\s*3\s*</span>',
        )

    def navigation_permissions(self, group_title: str) -> list[bool]:
        """has_permission flags of the sidebar items of one group."""
        response = self.client.get(self.url)
        groups = response.context['sidebar_navigation']
        group = next(g for g in groups if g['title'] == group_title)
        return [item['has_permission'] for item in group['items']]

    def test_users_and_access_is_visible_to_superusers(self) -> None:
        self.client.force_login(
            User.objects.create_superuser(
                'root@example.com', PASSWORD, first_name='R', last_name='U'
            )
        )

        self.assertEqual(
            self.navigation_permissions('Users & Access'), [True, True]
        )

    def test_users_and_access_is_hidden_from_non_superusers(self) -> None:
        staff = create_user('staff@example.com', is_staff=True)
        staff.user_permissions.add(
            *Permission.objects.filter(
                codename__in=['view_post', 'view_user', 'view_group']
            )
        )
        self.client.force_login(staff)

        # Unfold keeps the group title in the HTML and hides it with CSS,
        # so check the permission flags the template is built from.
        self.assertEqual(
            self.navigation_permissions('Users & Access'), [False, False]
        )
        self.assertEqual(
            self.navigation_permissions('Content'), [True, True, True, True]
        )
