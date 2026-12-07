from datetime import UTC, datetime

from django.db import connection
from django.http import HttpResponse
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.blog.admin import CommentAdmin
from apps.blog.constants import COMMENT_BODY_PREVIEW_LENGTH
from apps.blog.factories import (
    create_comment,
    create_post,
    create_user,
    login_superuser,
)
from apps.blog.models import Comment

LONG_BODY = 'word ' * 40
SMALL = 2
LARGE = 12


def comment_ids(response: HttpResponse) -> list[int]:
    return [c.pk for c in response.context['cl'].result_list]


class CommentAdminTests(TestCase):
    def setUp(self) -> None:
        login_superuser(self.client)
        self.url = reverse('admin:blog_comment_changelist')

    def test_list_shows_post_author_short_body_and_date(self) -> None:
        post = create_post(title='A very specific title')
        author = create_user('commenter@example.com')
        comment = create_comment(post, author, LONG_BODY)

        response = self.client.get(self.url)

        self.assertContains(response, 'A very specific title')
        self.assertContains(response, 'commenter@example.com')
        self.assertNotContains(response, LONG_BODY.strip())
        short = CommentAdmin(Comment, None).short_body(comment)
        self.assertEqual(len(short), COMMENT_BODY_PREVIEW_LENGTH)
        self.assertTrue(short.endswith('…'))
        self.assertContains(response, short)

    def test_short_body_keeps_short_comments_unchanged(self) -> None:
        comment = create_comment(body='Short one')

        self.assertEqual(
            CommentAdmin(Comment, None).short_body(comment), 'Short one'
        )

    def test_filters_are_applied_with_a_button(self) -> None:
        self.assertTrue(CommentAdmin.list_filter_submit)

    def test_filter_by_post_and_author(self) -> None:
        post, author = create_post(), create_user()
        wanted = create_comment(post, author)
        create_comment(post, create_user())
        create_comment(create_post(), author)

        by_post = self.client.get(self.url, {'post__id__exact': post.pk})
        by_author = self.client.get(self.url, {'author__id__exact': author.pk})
        by_both = self.client.get(
            self.url,
            {'post__id__exact': post.pk, 'author__id__exact': author.pk},
        )

        self.assertEqual(len(comment_ids(by_post)), 2)
        self.assertEqual(len(comment_ids(by_author)), 2)
        self.assertEqual(comment_ids(by_both), [wanted.pk])

    def test_filter_by_created_at_range(self) -> None:
        old = create_comment()
        new = create_comment()
        Comment.objects.filter(pk=old.pk).update(
            created_at=datetime(2026, 1, 10, 12, tzinfo=UTC)
        )
        Comment.objects.filter(pk=new.pk).update(
            created_at=datetime(2026, 3, 10, 12, tzinfo=UTC)
        )

        response = self.client.get(
            self.url,
            {
                'created_at_from_0': '2026-02-01',
                'created_at_from_1': '00:00:00',
                'created_at_to_0': '2026-04-01',
                'created_at_to_1': '23:59:59',
            },
        )

        self.assertEqual(comment_ids(response), [new.pk])

    def test_filter_widgets_are_rendered(self) -> None:
        response = self.client.get(self.url)

        self.assertContains(response, 'created_at_from_0')
        self.assertContains(response, 'data-ajax--url')  # autocomplete

    def test_search_by_body_author_email_and_post_title(self) -> None:
        by_body = create_comment(body='Unique-body-text here')
        by_author = create_comment(author=create_user('findme@example.com'))
        by_post = create_comment(post=create_post(title='Zebra headline'))
        create_comment()

        for term, expected in (
            ('unique-body', by_body),
            ('findme@', by_author),
            ('zebra', by_post),
        ):
            with self.subTest(term=term):
                response = self.client.get(self.url, {'q': term})
                self.assertEqual(comment_ids(response), [expected.pk])

    def test_form_uses_autocomplete_for_post_and_author(self) -> None:
        self.assertEqual(CommentAdmin.autocomplete_fields, ('post', 'author'))

        response = self.client.get(reverse('admin:blog_comment_add'))

        self.assertContains(response, 'data-ajax--url', count=2)

    def test_autocomplete_endpoint_finds_authors_and_posts(self) -> None:
        author = create_user('autocomplete@example.com')
        post = create_post(title='Autocomplete post')
        endpoint = reverse('admin:autocomplete')
        base = {'app_label': 'blog', 'model_name': 'comment'}

        authors = self.client.get(
            endpoint, {**base, 'field_name': 'author', 'term': 'autocompl'}
        )
        posts = self.client.get(
            endpoint, {**base, 'field_name': 'post', 'term': 'Autocomplete'}
        )

        self.assertEqual(
            [r['id'] for r in authors.json()['results']], [str(author.pk)]
        )
        self.assertEqual(
            [r['id'] for r in posts.json()['results']], [str(post.pk)]
        )

    def test_list_queries_do_not_depend_on_the_number_of_rows(self) -> None:
        def count_queries() -> int:
            with CaptureQueriesContext(connection) as queries:
                response = self.client.get(self.url)
            self.assertEqual(response.status_code, 200)
            return len(queries)

        for _ in range(SMALL):
            create_comment()
        small = count_queries()
        for _ in range(LARGE):
            create_comment()
        large = count_queries()

        self.assertEqual(small, large)
