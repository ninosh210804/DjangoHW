from django.db import connection
from django.http import HttpResponse
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.auths.models import User
from apps.blog.factories import (
    PASSWORD,
    create_post,
    create_user,
    login_superuser,
)

NEW_PASSWORD = 'An0ther-long-pass!'
POSTS_COLUMN = 4  # position of "Posts" in list_display (1-based)
SMALL = 2
LARGE = 12


def listed_emails(response: HttpResponse) -> list[str]:
    return [u.email for u in response.context['cl'].result_list]


class UserListTests(TestCase):
    def setUp(self) -> None:
        self.admin = login_superuser(self.client)
        self.url = reverse('admin:auths_user_changelist')

    def test_header_column_shows_name_email_and_initials(self) -> None:
        User.objects.create_user(
            'ada@example.com', None, first_name='Ada', last_name='Lovelace'
        )

        response = self.client.get(self.url)

        self.assertContains(response, 'Ada Lovelace')
        self.assertContains(response, 'ada@example.com')
        self.assertContains(response, '>\n            AL\n')

    def test_active_and_staff_are_colored_labels(self) -> None:
        create_user('inactive@example.com', is_active=False)
        create_user('staff@example.com', is_staff=True)

        content = self.client.get(self.url).content.decode()

        self.assertIn('bg-green-100', content)  # Active
        self.assertIn('bg-red-100', content)  # Inactive
        self.assertIn('bg-blue-100', content)  # Staff
        for text in ('Active', 'Inactive', 'Staff', 'Regular'):
            self.assertIn(text, content)

    def test_posts_count_is_correct_and_sortable(self) -> None:
        busy, quiet = (
            create_user('busy@example.com'),
            create_user('q@example.com'),
        )
        for _ in range(3):
            create_post(busy)
        create_post(quiet)

        response = self.client.get(self.url, {'o': f'-{POSTS_COLUMN}'})
        counts = {
            u.email: u.posts_count for u in response.context['cl'].result_list
        }

        self.assertEqual(counts['busy@example.com'], 3)
        self.assertEqual(counts['q@example.com'], 1)
        self.assertEqual(
            listed_emails(response)[:2], ['busy@example.com', 'q@example.com']
        )

        ascending = self.client.get(self.url, {'o': str(POSTS_COLUMN)})
        self.assertEqual(
            [u.posts_count for u in ascending.context['cl'].result_list],
            sorted(u.posts_count for u in ascending.context['cl'].result_list),
        )

    def test_filters_are_radio_buttons_for_active_and_staff(self) -> None:
        create_user('inactive@example.com', is_active=False)
        create_user('staff@example.com', is_staff=True)

        page = self.client.get(self.url)
        inactive = self.client.get(self.url, {'is_active__exact': '0'})
        staff = self.client.get(self.url, {'is_staff__exact': '1'})

        self.assertContains(page, 'type="radio"')
        self.assertEqual(listed_emails(inactive), ['inactive@example.com'])
        self.assertCountEqual(
            listed_emails(staff), ['staff@example.com', self.admin.email]
        )

    def test_search_by_email_first_name_and_last_name(self) -> None:
        User.objects.create_user(
            'zed@example.com', None, first_name='Zebulon', last_name='Quark'
        )
        create_user('other@example.com')

        for term in ('zed@', 'zebul', 'quark'):
            with self.subTest(term=term):
                response = self.client.get(self.url, {'q': term})
                self.assertEqual(listed_emails(response), ['zed@example.com'])

    def test_list_queries_do_not_depend_on_the_number_of_rows(self) -> None:
        def count_queries() -> int:
            with CaptureQueriesContext(connection) as queries:
                response = self.client.get(self.url)
            self.assertEqual(response.status_code, 200)
            return len(queries)

        for _ in range(SMALL):
            create_post()
        small = count_queries()
        for _ in range(LARGE):
            create_post()
        large = count_queries()

        self.assertEqual(small, large)


class UserFormTests(TestCase):
    def setUp(self) -> None:
        self.admin = login_superuser(self.client)

    def test_change_form_is_split_into_tabs(self) -> None:
        user = create_user()

        response = self.client.get(
            reverse('admin:auths_user_change', args=[user.pk])
        )

        for tab in ('Personal info', 'Permissions', 'Important dates'):
            with self.subTest(tab=tab):
                self.assertContains(response, tab)
        self.assertContains(response, 'activeFieldsetTab')

    def test_change_form_saves_changes(self) -> None:
        user = create_user()
        url = reverse('admin:auths_user_change', args=[user.pk])
        data = {
            'email': 'Renamed@Example.com',
            'password': user.password,
            'first_name': 'New',
            'last_name': 'Name',
            'is_active': 'on',
            'last_login_0': '',
            'last_login_1': '',
        }

        response = self.client.post(url, data)

        self.assertEqual(response.status_code, 302, response.context)
        user.refresh_from_db()
        self.assertEqual(
            (user.email, user.first_name, user.last_name),
            ('renamed@example.com', 'New', 'Name'),
        )

    def test_add_form_asks_for_email_names_and_password_twice(self) -> None:
        response = self.client.get(reverse('admin:auths_user_add'))
        form = response.context['adminform'].form

        self.assertEqual(
            list(form.fields),
            ['email', 'first_name', 'last_name', 'password1', 'password2'],
        )

    def test_user_can_be_added_and_logs_in(self) -> None:
        response = self.client.post(
            reverse('admin:auths_user_add'),
            {
                'email': 'New.User@Example.com',
                'first_name': 'New',
                'last_name': 'User',
                'password1': PASSWORD,
                'password2': PASSWORD,
            },
        )

        self.assertEqual(response.status_code, 302)
        user = User.objects.get(email='new.user@example.com')
        self.assertTrue(user.check_password(PASSWORD))
        self.assertTrue(
            self.client.login(email='NEW.user@example.com', password=PASSWORD)
        )

    def test_password_can_be_changed_from_the_admin(self) -> None:
        user = create_user(password=PASSWORD)
        url = reverse('admin:auth_user_password_change', args=[user.pk])

        self.assertEqual(self.client.get(url).status_code, 200)
        response = self.client.post(
            url, {'password1': NEW_PASSWORD, 'password2': NEW_PASSWORD}
        )

        self.assertEqual(response.status_code, 302)
        user.refresh_from_db()
        self.assertTrue(user.check_password(NEW_PASSWORD))
        self.assertFalse(user.check_password(PASSWORD))


class UserActionsTests(TestCase):
    def setUp(self) -> None:
        self.admin = login_superuser(self.client)
        self.url = reverse('admin:auths_user_changelist')

    def run_action(self, action: str, users: list[User]) -> HttpResponse:
        return self.client.post(
            self.url,
            {'action': action, '_selected_action': [u.pk for u in users]},
            follow=True,
        )

    def test_activate_selected_users(self) -> None:
        users = [create_user(is_active=False) for _ in range(3)]
        untouched = create_user(is_active=False)

        response = self.run_action('activate_users', users)

        self.assertTrue(
            all(User.objects.get(pk=u.pk).is_active for u in users)
        )
        self.assertFalse(User.objects.get(pk=untouched.pk).is_active)
        self.assertContains(response, '3 user(s) activated.')

    def test_deactivate_selected_users(self) -> None:
        users = [create_user() for _ in range(3)]

        response = self.run_action('deactivate_users', users)

        self.assertFalse(
            any(User.objects.get(pk=u.pk).is_active for u in users)
        )
        self.assertContains(response, '3 user(s) deactivated.')

    def test_actions_use_a_single_update_query(self) -> None:
        users = [create_user() for _ in range(LARGE)]

        with CaptureQueriesContext(connection) as queries:
            self.run_action('deactivate_users', users)

        updates = [
            q for q in queries if q['sql'].startswith('UPDATE "auths_user"')
        ]
        self.assertEqual(len(updates), 1)

    def test_you_cannot_deactivate_yourself(self) -> None:
        other = create_user()

        response = self.run_action('deactivate_users', [self.admin, other])

        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)
        self.assertFalse(User.objects.get(pk=other.pk).is_active)
        self.assertContains(response, 'Your own account was skipped.')
