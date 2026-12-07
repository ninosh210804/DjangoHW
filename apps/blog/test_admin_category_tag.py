from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.blog.admin import CategoryAdmin, TagAdmin
from apps.blog.constants import CATEGORY_SECTION_POSTS_LIMIT
from apps.blog.factories import (
    create_category,
    create_post,
    create_tag,
    create_user,
    login_superuser,
)
from apps.blog.models import Category, Tag

POSTS_COUNT_COLUMN = 3  # position of "Posts" in list_display
SMALL = 2
LARGE = 10


class CategoryTagAdminTests(TestCase):
    def setUp(self) -> None:
        login_superuser(self.client)

    def changelist_url(self, model: str) -> str:
        return reverse(f'admin:blog_{model}_changelist')

    def count_queries(self, url: str) -> int:
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        return len(queries)

    def test_slug_is_prepopulated_from_name(self) -> None:
        for admin_class, model in (
            (CategoryAdmin, 'category'),
            (TagAdmin, 'tag'),
        ):
            with self.subTest(model=model):
                self.assertEqual(
                    admin_class.prepopulated_fields, {'slug': ('name',)}
                )
                response = self.client.get(reverse(f'admin:blog_{model}_add'))
                self.assertContains(response, 'data-prepopulated-fields')

    def test_search_by_name(self) -> None:
        create_category('Python')
        create_category('DevOps')
        create_tag('Docker')
        create_tag('Git')

        categories = self.client.get(
            self.changelist_url('category'), {'q': 'pyth'}
        )
        tags = self.client.get(self.changelist_url('tag'), {'q': 'doc'})

        self.assertEqual(
            [c.name for c in categories.context['cl'].result_list], ['Python']
        )
        self.assertEqual(
            [t.name for t in tags.context['cl'].result_list], ['Docker']
        )

    def test_posts_count_column_is_correct_and_sortable(self) -> None:
        author = create_user()
        busy, quiet = create_category('Busy'), create_category('Quiet')
        for _ in range(3):
            create_post(author, category=busy)
        create_post(author, category=quiet)

        for sign, expected in (
            ('', ['Quiet', 'Busy']),
            ('-', ['Busy', 'Quiet']),
        ):
            with self.subTest(order=sign or 'asc'):
                response = self.client.get(
                    self.changelist_url('category'),
                    {'o': f'{sign}{POSTS_COUNT_COLUMN}'},
                )
                result = response.context['cl'].result_list
                self.assertEqual([c.name for c in result], expected)
                self.assertEqual(
                    [c.posts_count for c in result],
                    sorted([3, 1], reverse=bool(sign)),
                )

    def test_tag_posts_count(self) -> None:
        tag = create_tag('Docker')
        for _ in range(2):
            create_post().tags.add(tag)

        response = self.client.get(self.changelist_url('tag'))

        self.assertEqual(response.context['cl'].result_list[0].posts_count, 2)

    def test_list_queries_do_not_depend_on_the_number_of_rows(self) -> None:
        author = create_user()
        for model, create in (
            ('category', create_category),
            ('tag', create_tag),
        ):
            for _ in range(SMALL):
                obj = create()
                post = create_post(
                    author, category=obj if model == 'category' else None
                )
                if model == 'tag':
                    post.tags.add(obj)
            small = self.count_queries(self.changelist_url(model))

            for _ in range(LARGE):
                obj = create()
                post = create_post(
                    author, category=obj if model == 'category' else None
                )
                if model == 'tag':
                    post.tags.add(obj)
            large = self.count_queries(self.changelist_url(model))

            with self.subTest(model=model):
                self.assertEqual(small, large)

    def test_category_row_expands_to_its_latest_posts(self) -> None:
        author = create_user()
        category = create_category('Python')
        other = create_category('Other')
        posts = [
            create_post(
                author, category=category, title=f'Python post {n:02d}'
            )
            for n in range(CATEGORY_SECTION_POSTS_LIMIT + 2)
        ]
        create_post(author, category=other, title='Unrelated post')

        response = self.client.get(self.changelist_url('category'))

        self.assertContains(response, 'Latest posts')
        # newest posts are shown, the oldest ones are cut off
        for post in posts[-CATEGORY_SECTION_POSTS_LIMIT:]:
            self.assertContains(response, post.title)
            self.assertContains(
                response, reverse('admin:blog_post_change', args=[post.pk])
            )
        for post in posts[:2]:
            self.assertNotContains(response, post.title)
        self.assertContains(response, 'Unrelated post')

    def test_tags_have_no_expandable_rows(self) -> None:
        create_post().tags.add(create_tag())

        response = self.client.get(self.changelist_url('tag'))

        self.assertNotContains(response, 'Latest posts')
        self.assertEqual(Tag.objects.count(), 1)
        self.assertEqual(Category.objects.count(), 0)
