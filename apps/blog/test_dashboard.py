import json
from unittest import mock

from django.db import connection
from django.test import RequestFactory, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.blog import callbacks
from apps.blog.constants import (
    CHART_BAR_MAX_THICKNESS,
    TOP_AUTHORS_LIMIT,
    UNCATEGORIZED_LABEL,
)
from apps.blog.factories import (
    create_category,
    create_comment,
    create_post,
    create_user,
    login_superuser,
)
from apps.blog.models import Post
from settings.conf import ENV_LOCAL

DRAFT = Post.Status.DRAFT
PUBLISHED = Post.Status.PUBLISHED
MAX_DASHBOARD_QUERIES = 20


class DashboardCallbackTests(TestCase):
    """The callback is tested directly: it returns plain Python data."""

    def setUp(self) -> None:
        self.request = RequestFactory().get('/admin/')

    def run_callback(self) -> dict[str, object]:
        return callbacks.dashboard_callback(self.request, {})

    def cards(self) -> dict[str, int]:
        result = self.run_callback()
        return {
            card['title']: card['value'] for card in result['dashboard_cards']
        }

    def test_cards_show_the_four_totals(self) -> None:
        author = create_user()
        post = create_post(author=author, status=PUBLISHED)
        create_post(author=author, status=PUBLISHED)
        create_post(author=author, status=DRAFT)
        create_comment(post=post, author=author)

        self.assertEqual(
            self.cards(),
            {
                'Users': 1,
                'Published posts': 2,
                'Drafts': 1,
                'Comments': 1,
            },
        )

    def test_cards_are_zero_on_empty_database(self) -> None:
        self.assertEqual(
            self.cards(),
            {'Users': 0, 'Published posts': 0, 'Drafts': 0, 'Comments': 0},
        )

    def test_cards_link_to_filtered_lists(self) -> None:
        result = self.run_callback()
        links = {
            card['title']: card['href'] for card in result['dashboard_cards']
        }

        self.assertEqual(
            links['Users'], reverse('admin:auths_user_changelist')
        )
        self.assertEqual(
            links['Comments'], reverse('admin:blog_comment_changelist')
        )
        self.assertIn('status__exact=published', links['Published posts'])
        self.assertIn('status__exact=draft', links['Drafts'])

    def chart(self) -> dict[str, list]:
        data = json.loads(self.run_callback()['posts_chart'])
        dataset = data['datasets'][0]
        return dict(zip(data['labels'], dataset['data'], strict=True))

    def test_chart_counts_posts_per_category(self) -> None:
        news = create_category('News')
        sport = create_category('Sport')
        create_category('Empty')
        create_post(category=news)
        create_post(category=news, status=DRAFT)
        create_post(category=sport)

        self.assertEqual(self.chart(), {'News': 2, 'Sport': 1, 'Empty': 0})

    def test_chart_has_posts_without_category_bar(self) -> None:
        create_post(category=None)
        create_post(category=None)

        self.assertEqual(self.chart(), {UNCATEGORIZED_LABEL: 2})

    def test_chart_has_no_uncategorized_bar_when_all_have_category(
        self,
    ) -> None:
        create_post(category=create_category('News'))

        self.assertNotIn(UNCATEGORIZED_LABEL, self.chart())

    def test_chart_is_sorted_by_number_of_posts(self) -> None:
        small = create_category('Small')
        big = create_category('Big')
        create_post(category=small)
        create_post(category=big)
        create_post(category=big)

        data = json.loads(self.run_callback()['posts_chart'])

        self.assertEqual(data['labels'], ['Big', 'Small'])

    def test_chart_bars_are_wide_enough_to_read(self) -> None:
        create_post(category=create_category('News'))

        dataset = json.loads(self.run_callback()['posts_chart'])['datasets'][0]

        self.assertEqual(dataset['maxBarThickness'], CHART_BAR_MAX_THICKNESS)

    def test_chart_is_empty_on_empty_database(self) -> None:
        data = json.loads(self.run_callback()['posts_chart'])

        self.assertEqual(data['labels'], [])
        self.assertEqual(data['datasets'][0]['data'], [])

    def top_authors(self) -> list[list[object]]:
        return self.run_callback()['top_authors']['rows']

    def test_top_authors_are_ordered_by_posts_count(self) -> None:
        few = create_user('few@example.com')
        many = create_user('many@example.com')
        create_post(author=few)
        for _ in range(3):
            create_post(author=many)

        rows = self.top_authors()

        self.assertEqual(
            [(row[1], row[2]) for row in rows],
            [('many@example.com', 3), ('few@example.com', 1)],
        )

    def test_top_authors_are_limited_to_five(self) -> None:
        for number in range(TOP_AUTHORS_LIMIT + 3):
            create_post(author=create_user(f'author{number}@example.com'))

        self.assertEqual(len(self.top_authors()), TOP_AUTHORS_LIMIT)

    def test_top_authors_skip_users_without_posts(self) -> None:
        create_user('lazy@example.com')

        self.assertEqual(self.top_authors(), [])

    def test_top_authors_count_drafts_too(self) -> None:
        author = create_user('writer@example.com')
        create_post(author=author, status=DRAFT)
        create_post(author=author, status=PUBLISHED)

        self.assertEqual(self.top_authors()[0][2], 2)

    def test_top_authors_count_posts_once_despite_comments(self) -> None:
        author = create_user('writer@example.com')
        post = create_post(author=author)
        for _ in range(3):
            create_comment(post=post)

        self.assertEqual(self.top_authors()[0][2], 1)

    def test_top_author_name_links_to_user_page(self) -> None:
        author = create_user('writer@example.com')
        create_post(author=author)

        name_cell = str(self.top_authors()[0][0])

        self.assertIn(
            reverse('admin:auths_user_change', args=[author.pk]), name_cell
        )
        self.assertIn(f'{author.first_name} {author.last_name}', name_cell)

    def test_top_author_name_is_escaped(self) -> None:
        author = create_user('writer@example.com')
        author.first_name = '<script>alert(1)</script>'
        author.save()
        create_post(author=author)

        name_cell = str(self.top_authors()[0][0])

        self.assertNotIn('<script>', name_cell)

    def progress(self) -> dict[str, int]:
        result = self.run_callback()['status_progress']
        return {item['title']: item['value'] for item in result}

    def test_progress_shows_published_and_draft_share(self) -> None:
        for status in [PUBLISHED, PUBLISHED, PUBLISHED, DRAFT]:
            create_post(status=status)

        self.assertEqual(self.progress(), {'Published': 75, 'Drafts': 25})

    def test_progress_always_adds_up_to_one_hundred(self) -> None:
        for status in [PUBLISHED, DRAFT, DRAFT]:
            create_post(status=status)

        progress = self.progress()

        self.assertEqual(sum(progress.values()), 100)

    def test_progress_is_zero_on_empty_database(self) -> None:
        self.assertEqual(self.progress(), {'Published': 0, 'Drafts': 0})

    def test_progress_description_is_a_percentage(self) -> None:
        create_post(status=PUBLISHED)

        result = self.run_callback()['status_progress']

        self.assertEqual(result[0]['description'], '100%')
        self.assertEqual(result[1]['description'], '0%')


class PercentTests(TestCase):
    def test_percent_rounds_to_whole_number(self) -> None:
        self.assertEqual(callbacks.percent(1, 3), 33)
        self.assertEqual(callbacks.percent(2, 3), 67)

    def test_percent_of_zero_is_zero(self) -> None:
        self.assertEqual(callbacks.percent(0, 0), 0)


class DashboardPageTests(TestCase):
    def setUp(self) -> None:
        self.admin = login_superuser(self.client)
        self.url = reverse('admin:index')

    def test_page_renders_all_blocks(self) -> None:
        category = create_category('Gardening')
        author = create_user('gardener@example.com')
        create_post(author=author, category=category)
        create_post(author=author, category=category, status=DRAFT)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Published posts')
        self.assertContains(response, 'Drafts')
        self.assertContains(response, 'Comments')
        self.assertContains(response, 'Posts per category')
        self.assertContains(response, 'Gardening')
        self.assertContains(response, 'Published vs drafts')
        self.assertContains(response, 'Top authors')
        self.assertContains(response, 'gardener@example.com')
        self.assertContains(response, '50%')

    def test_page_renders_on_empty_database(self) -> None:
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Top authors')

    def test_cards_values_are_in_context(self) -> None:
        create_post(status=PUBLISHED)

        response = self.client.get(self.url)

        values = {
            card['title']: card['value']
            for card in response.context['dashboard_cards']
        }
        # The superuser who is logged in counts as a user as well.
        self.assertEqual(values['Users'], 2)
        self.assertEqual(values['Published posts'], 1)

    def test_page_shows_environment_badge(self) -> None:
        with mock.patch.object(callbacks, 'ENV_ID', ENV_LOCAL):
            response = self.client.get(self.url)

        self.assertContains(response, 'Local')

    def test_anonymous_user_is_redirected_to_login(self) -> None:
        self.client.logout()

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('admin:login'), response['Location'])

    def test_staff_user_without_permissions_still_sees_page(self) -> None:
        staff = create_user(is_staff=True)
        self.client.force_login(staff)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

    def test_number_of_queries_does_not_grow_with_data(self) -> None:
        with CaptureQueriesContext(connection) as small:
            self.client.get(self.url)

        for _ in range(15):
            post = create_post(category=create_category())
            create_comment(post=post)

        with CaptureQueriesContext(connection) as big:
            self.client.get(self.url)

        self.assertEqual(len(small), len(big))
        self.assertLessEqual(len(big), MAX_DASHBOARD_QUERIES)
