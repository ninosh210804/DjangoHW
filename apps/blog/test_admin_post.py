from datetime import UTC, datetime

from unfold.contrib.forms.widgets import WysiwygWidget

from django.contrib.auth.models import Permission
from django.db import connection
from django.http import HttpResponse
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.blog.admin import CommentInline, PostAdmin
from apps.blog.constants import (
    POST_COMMENTS_INLINE_PER_PAGE,
    POST_SECTION_COMMENTS_LIMIT,
)
from apps.blog.factories import (
    create_category,
    create_comment,
    create_post,
    create_tag,
    create_user,
    login_superuser,
)
from apps.blog.models import Post

COMMENTS_COLUMN = 5  # position of "Comments" in list_display (1-based)
SMALL = 2
LARGE = 12
DRAFT = Post.Status.DRAFT
PUBLISHED = Post.Status.PUBLISHED


def post_ids(response: HttpResponse) -> list[int]:
    return [p.pk for p in response.context['cl'].result_list]


def refreshed(post: Post) -> Post:
    return Post.objects.get(pk=post.pk)


class PostListTests(TestCase):
    def setUp(self) -> None:
        login_superuser(self.client)
        self.url = reverse('admin:blog_post_changelist')

    def test_header_column_shows_title_and_author(self) -> None:
        author = create_user('writer@example.com')
        author.first_name, author.last_name = 'Wanda', 'Writer'
        author.save()
        create_post(author, title='Hello admin')

        response = self.client.get(self.url)

        self.assertContains(response, 'Hello admin')
        self.assertContains(response, 'Wanda Writer')
        self.assertContains(response, '>\n            WW\n')  # initials

    def test_status_is_a_colored_label(self) -> None:
        create_post(status=PUBLISHED)
        create_post(status=DRAFT)

        content = self.client.get(self.url).content.decode()

        self.assertIn('bg-green-100', content)  # published
        self.assertIn('bg-orange-100', content)  # draft
        self.assertIn('Published', content)
        self.assertIn('Draft', content)

    def test_category_column(self) -> None:
        create_post(category=create_category('Django'))

        self.assertContains(self.client.get(self.url), 'Django')

    def test_tags_are_shown_as_a_dropdown(self) -> None:
        post = create_post()
        post.tags.add(create_tag('alpha'), create_tag('beta'))

        response = self.client.get(self.url)

        self.assertContains(response, '2 tags')
        self.assertContains(response, 'alpha')
        self.assertContains(response, 'beta')
        self.assertContains(response, 'openDropdownId')

    def test_comments_count_is_correct_and_sortable(self) -> None:
        busy, quiet = create_post(), create_post()
        for _ in range(3):
            create_comment(busy)
        create_comment(quiet)

        desc = self.client.get(self.url, {'o': f'-{COMMENTS_COLUMN}'})
        asc = self.client.get(self.url, {'o': str(COMMENTS_COLUMN)})

        self.assertEqual(post_ids(desc), [busy.pk, quiet.pk])
        self.assertEqual(post_ids(asc), [quiet.pk, busy.pk])
        self.assertEqual(
            [p.comments_count for p in desc.context['cl'].result_list], [3, 1]
        )

    def test_created_at_column(self) -> None:
        self.assertIn('created_at', PostAdmin.list_display)

    def test_list_queries_do_not_depend_on_the_number_of_rows(self) -> None:
        def add_posts(number: int) -> None:
            for _ in range(number):
                post = create_post(category=create_category())
                post.tags.add(create_tag(), create_tag())
                create_comment(post)
                create_comment(post)

        def count_queries() -> int:
            with CaptureQueriesContext(connection) as queries:
                response = self.client.get(self.url)
            self.assertEqual(response.status_code, 200)
            return len(queries)

        add_posts(SMALL)
        small = count_queries()
        add_posts(LARGE)
        large = count_queries()

        self.assertEqual(small, large)

    def test_tabs_all_published_and_drafts(self) -> None:
        published = create_post(status=PUBLISHED)
        draft = create_post(status=DRAFT)

        page = self.client.get(self.url)
        only_published = self.client.get(self.url + '?status__exact=published')
        only_drafts = self.client.get(self.url + '?status__exact=draft')

        for title in ('All', 'Published', 'Drafts'):
            self.assertContains(page, title)
        self.assertContains(page, '?status__exact=published')
        self.assertContains(page, '?status__exact=draft')
        self.assertCountEqual(post_ids(page), [published.pk, draft.pk])
        self.assertEqual(post_ids(only_published), [published.pk])
        self.assertEqual(post_ids(only_drafts), [draft.pk])


class PostFilterTests(TestCase):
    def setUp(self) -> None:
        login_superuser(self.client)
        self.url = reverse('admin:blog_post_changelist')

    def test_filters_are_applied_with_a_button(self) -> None:
        self.assertTrue(PostAdmin.list_filter_submit)

    def test_filters_stay_open_next_to_the_list_on_wide_screens(
        self,
    ) -> None:
        self.assertFalse(PostAdmin.list_filter_sheet)

    def test_filter_widgets_are_rendered(self) -> None:
        # Django hides a related-object filter with fewer than 2 choices.
        for _ in range(2):
            create_post(category=create_category()).tags.add(create_tag())

        content = self.client.get(self.url).content.decode()

        for parameter in (
            'status__exact',
            'category__id__exact',
            'tags__id__exact',
            'author__id__exact',
            'created_at_from_0',
            'created_at_to_0',
        ):
            with self.subTest(parameter=parameter):
                self.assertIn(parameter, content)
        self.assertIn('data-ajax--url', content)  # author autocomplete

    def test_filter_by_status_and_category(self) -> None:
        category = create_category()
        wanted = create_post(category=category, status=PUBLISHED)
        create_post(category=category, status=DRAFT)
        create_post(status=PUBLISHED)

        response = self.client.get(
            self.url,
            {'status__exact': 'published', 'category__id__exact': category.pk},
        )

        self.assertEqual(post_ids(response), [wanted.pk])

    def test_filter_by_several_tags_does_not_duplicate_posts(self) -> None:
        first, second = create_tag(), create_tag()
        both, only_first, none = create_post(), create_post(), create_post()
        both.tags.add(first, second)
        only_first.tags.add(first)
        for _ in range(3):
            create_comment(both)

        response = self.client.get(
            self.url, {'tags__id__exact': [first.pk, second.pk]}
        )

        self.assertCountEqual(post_ids(response), [both.pk, only_first.pk])
        counts = {
            p.pk: p.comments_count for p in response.context['cl'].result_list
        }
        self.assertEqual(counts[both.pk], 3)  # not 3 * number of tags
        self.assertNotIn(none.pk, counts)

    def test_filter_by_author(self) -> None:
        author = create_user()
        wanted = create_post(author)
        create_post()

        response = self.client.get(self.url, {'author__id__exact': author.pk})

        self.assertEqual(post_ids(response), [wanted.pk])

    def test_filter_by_created_at_range(self) -> None:
        old, new = create_post(), create_post()
        Post.objects.filter(pk=old.pk).update(
            created_at=datetime(2026, 1, 10, 12, tzinfo=UTC)
        )
        Post.objects.filter(pk=new.pk).update(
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

        self.assertEqual(post_ids(response), [new.pk])

    def test_search_by_title_body_and_author_email(self) -> None:
        by_title = create_post(title='Zebra headline')
        by_body = create_post()
        Post.objects.filter(pk=by_body.pk).update(body='contains quokka text')
        by_author = create_post(create_user('findme@example.com'))
        create_post()

        for term, expected in (
            ('zebra', by_title),
            ('quokka', by_body),
            ('findme@', by_author),
        ):
            with self.subTest(term=term):
                response = self.client.get(self.url, {'q': term})
                self.assertEqual(post_ids(response), [expected.pk])


class PostExpandableRowTests(TestCase):
    def setUp(self) -> None:
        login_superuser(self.client)
        self.url = reverse('admin:blog_post_changelist')

    def test_row_shows_the_latest_comments_of_the_post(self) -> None:
        post, other = create_post(), create_post()
        comments = [
            create_comment(post, body=f'Comment text {n:02d}')
            for n in range(POST_SECTION_COMMENTS_LIMIT + 2)
        ]
        create_comment(other, body='Comment of another post')

        response = self.client.get(self.url)

        self.assertContains(response, 'Latest comments')
        for comment in comments[-POST_SECTION_COMMENTS_LIMIT:]:
            self.assertContains(response, comment.body)
        for comment in comments[:2]:
            self.assertNotContains(response, comment.body)
        self.assertContains(response, 'Comment of another post')


class PostBulkActionTests(TestCase):
    def setUp(self) -> None:
        login_superuser(self.client)
        self.url = reverse('admin:blog_post_changelist')

    def run_action(self, action: str, posts: list[Post]) -> HttpResponse:
        return self.client.post(
            self.url,
            {'action': action, '_selected_action': [p.pk for p in posts]},
            follow=True,
        )

    def test_publish_selected_posts(self) -> None:
        posts = [create_post(status=DRAFT) for _ in range(3)]
        untouched = create_post(status=DRAFT)

        response = self.run_action('publish_posts', posts)

        self.assertTrue(all(refreshed(p).status == PUBLISHED for p in posts))
        self.assertEqual(refreshed(untouched).status, DRAFT)
        self.assertContains(response, '3 post(s) published.')

    def test_move_selected_posts_to_drafts(self) -> None:
        posts = [create_post(status=PUBLISHED) for _ in range(3)]

        response = self.run_action('move_to_drafts', posts)

        self.assertTrue(all(refreshed(p).status == DRAFT for p in posts))
        self.assertContains(response, '3 post(s) moved to drafts.')

    def test_bulk_actions_update_updated_at_with_one_query(self) -> None:
        posts = [create_post(status=DRAFT) for _ in range(LARGE)]
        before = {p.pk: refreshed(p).updated_at for p in posts}

        with CaptureQueriesContext(connection) as queries:
            self.run_action('publish_posts', posts)

        updates = [
            q for q in queries if q['sql'].startswith('UPDATE "blog_post"')
        ]
        self.assertEqual(len(updates), 1)
        self.assertTrue(
            all(refreshed(p).updated_at > before[p.pk] for p in posts)
        )

    def test_bulk_actions_need_the_change_permission(self) -> None:
        viewer = create_user('viewer@example.com', is_staff=True)
        viewer.user_permissions.add(
            Permission.objects.get(codename='view_post')
        )
        self.client.force_login(viewer)
        post = create_post(status=DRAFT)

        self.run_action('publish_posts', [post])

        self.assertEqual(refreshed(post).status, DRAFT)


class PostRowListAndDetailActionTests(TestCase):
    def setUp(self) -> None:
        login_superuser(self.client)
        self.list_url = reverse('admin:blog_post_changelist')

    def test_row_action_toggles_the_status_of_one_post(self) -> None:
        draft = create_post(status=DRAFT)
        other = create_post(status=DRAFT)
        url = reverse('admin:blog_post_toggle_publish', args=[draft.pk])

        self.client.get(url)
        self.assertEqual(refreshed(draft).status, PUBLISHED)
        self.client.get(url)

        self.assertEqual(refreshed(draft).status, DRAFT)
        self.assertEqual(refreshed(other).status, DRAFT)

    def test_row_action_goes_back_to_the_list_with_its_filters(self) -> None:
        post = create_post()
        back = f'{self.list_url}?status__exact=published'

        response = self.client.get(
            reverse('admin:blog_post_toggle_publish', args=[post.pk]),
            HTTP_REFERER=f'http://testserver{back}',
        )

        self.assertRedirects(
            response, f'http://testserver{back}', fetch_redirect_response=False
        )

    def test_row_action_ignores_foreign_referers(self) -> None:
        post = create_post()

        response = self.client.get(
            reverse('admin:blog_post_toggle_publish', args=[post.pk]),
            HTTP_REFERER='https://evil.example.org/phish',
        )

        self.assertRedirects(
            response, self.list_url, fetch_redirect_response=False
        )

    def test_row_action_for_unknown_post_is_404(self) -> None:
        response = self.client.get(
            reverse('admin:blog_post_toggle_publish', args=[999999])
        )

        self.assertEqual(response.status_code, 404)

    def test_actions_are_listed_in_the_rows_and_above_the_list(self) -> None:
        create_post()

        response = self.client.get(self.list_url)

        self.assertContains(response, 'Publish / unpublish')
        self.assertContains(response, 'Publish all drafts')

    def test_publish_all_drafts(self) -> None:
        drafts = [create_post(status=DRAFT) for _ in range(3)]
        published = create_post(status=PUBLISHED)

        response = self.client.get(
            reverse('admin:blog_post_publish_all_drafts'), follow=True
        )

        self.assertTrue(all(refreshed(p).status == PUBLISHED for p in drafts))
        self.assertEqual(refreshed(published).status, PUBLISHED)
        self.assertContains(response, '3 draft(s) published.')

    def test_row_and_list_actions_need_the_change_permission(self) -> None:
        viewer = create_user('viewer@example.com', is_staff=True)
        viewer.user_permissions.add(
            Permission.objects.get(codename='view_post')
        )
        self.client.force_login(viewer)
        post = create_post(status=DRAFT)

        toggle = self.client.get(
            reverse('admin:blog_post_toggle_publish', args=[post.pk])
        )
        publish_all = self.client.get(
            reverse('admin:blog_post_publish_all_drafts')
        )

        self.assertEqual(toggle.status_code, 403)
        self.assertEqual(publish_all.status_code, 403)
        self.assertEqual(refreshed(post).status, DRAFT)

    def test_detail_action_opens_the_comments_of_the_post(self) -> None:
        post, other = create_post(), create_post()
        wanted = create_comment(post)
        create_comment(other)

        response = self.client.get(
            reverse('admin:blog_post_open_comments', args=[post.pk]),
            follow=True,
        )

        self.assertEqual(
            response.redirect_chain[0][0],
            f'{reverse("admin:blog_comment_changelist")}'
            f'?post__id__exact={post.pk}',
        )
        self.assertEqual(
            [c.pk for c in response.context['cl'].result_list], [wanted.pk]
        )

    def test_detail_action_button_is_on_the_post_page(self) -> None:
        post = create_post()

        response = self.client.get(
            reverse('admin:blog_post_change', args=[post.pk])
        )

        self.assertContains(response, 'Open comments')
        self.assertContains(
            response,
            reverse('admin:blog_post_open_comments', args=[post.pk]),
        )


def change_form_data(post: Post, **overrides: object) -> dict[str, object]:
    """POST data of the post edit form (with the empty comments inline)."""
    data: dict[str, object] = {
        'title': post.title,
        'slug': post.slug,
        'body': post.body,
        'category': post.category_id or '',
        'tags': [t.pk for t in post.tags.all()],
        'status': post.status,
        'author': post.author_id,
        'comments-TOTAL_FORMS': 0,
        'comments-INITIAL_FORMS': 0,
        'comments-MIN_NUM_FORMS': 0,
        'comments-MAX_NUM_FORMS': 1000,
    }
    data.update(overrides)
    return data


class PostEditPageTests(TestCase):
    def setUp(self) -> None:
        login_superuser(self.client)
        self.post = create_post(status=DRAFT)
        self.url = reverse('admin:blog_post_change', args=[self.post.pk])

    def test_fields_are_split_into_tabs(self) -> None:
        response = self.client.get(self.url)

        for tab in ('Content', 'Classification', 'Meta', 'Comments'):
            with self.subTest(tab=tab):
                self.assertContains(response, tab)
        self.assertContains(response, 'activeFieldsetTab')
        names = [
            name
            for name, options in PostAdmin.fieldsets
            if 'tab' in options['classes']
        ]
        self.assertEqual(names, ['Content', 'Classification', 'Meta'])

    def test_each_tab_has_the_requested_fields(self) -> None:
        fields = {name: o['fields'] for name, o in PostAdmin.fieldsets}

        self.assertEqual(fields['Content'], ('title', 'slug', 'body'))
        self.assertEqual(
            fields['Classification'], ('category', 'tags', 'status')
        )
        self.assertEqual(
            fields['Meta'], ('author', 'created_at', 'updated_at')
        )

    def test_dates_are_read_only(self) -> None:
        response = self.client.get(self.url)
        form_fields = response.context['adminform'].form.fields

        self.assertEqual(
            PostAdmin.readonly_fields, ('created_at', 'updated_at')
        )
        self.assertNotIn('created_at', form_fields)
        self.assertNotIn('updated_at', form_fields)

    def test_slug_is_prepopulated_from_the_title(self) -> None:
        self.assertEqual(PostAdmin.prepopulated_fields, {'slug': ('title',)})
        response = self.client.get(reverse('admin:blog_post_add'))

        self.assertContains(response, 'data-prepopulated-fields')

    def test_author_category_and_tags_use_autocomplete(self) -> None:
        self.assertEqual(
            PostAdmin.autocomplete_fields, ('author', 'category', 'tags')
        )
        response = self.client.get(self.url)

        self.assertGreaterEqual(
            response.content.decode().count('data-ajax--url'), 3
        )

    def test_autocomplete_endpoint_finds_categories_and_tags(self) -> None:
        category, tag = create_category('Quokkas'), create_tag('Wombats')
        endpoint = reverse('admin:autocomplete')
        base = {'app_label': 'blog', 'model_name': 'post'}

        categories = self.client.get(
            endpoint, {**base, 'field_name': 'category', 'term': 'quok'}
        )
        tags = self.client.get(
            endpoint, {**base, 'field_name': 'tags', 'term': 'wombat'}
        )

        self.assertEqual(
            [r['id'] for r in categories.json()['results']], [str(category.pk)]
        )
        self.assertEqual(
            [r['id'] for r in tags.json()['results']], [str(tag.pk)]
        )

    def test_body_is_edited_with_a_wysiwyg_editor(self) -> None:
        response = self.client.get(self.url)
        widget = response.context['adminform'].form.fields['body'].widget

        self.assertIsInstance(widget, WysiwygWidget)

    def test_unsaved_changes_warning_is_enabled(self) -> None:
        self.assertTrue(PostAdmin.warn_unsaved_form)

    def test_comments_inline_is_a_tab_with_10_per_page(self) -> None:
        for number in range(POST_COMMENTS_INLINE_PER_PAGE + 5):
            create_comment(self.post, body=f'Inline comment {number}')

        response = self.client.get(self.url)
        formset = response.context['inline_admin_formsets'][0].formset

        self.assertTrue(CommentInline.tab)
        self.assertEqual(CommentInline.per_page, POST_COMMENTS_INLINE_PER_PAGE)
        self.assertEqual(
            len(formset.page.object_list), POST_COMMENTS_INLINE_PER_PAGE
        )
        self.assertEqual(formset.paginator.num_pages, 2)

    def test_save_keeps_the_status_chosen_in_the_form(self) -> None:
        response = self.client.post(
            self.url, change_form_data(self.post, title='Changed', _save='1')
        )

        self.assertEqual(response.status_code, 302)
        post = refreshed(self.post)
        self.assertEqual((post.title, post.status), ('Changed', DRAFT))

    def test_save_and_publish_saves_the_form_and_publishes(self) -> None:
        category = create_category()
        tag = create_tag()

        response = self.client.post(
            self.url,
            change_form_data(
                self.post,
                title='Edited and published',
                category=category.pk,
                tags=[tag.pk],
                blog_post_save_and_publish='1',
            ),
            follow=True,
        )

        post = refreshed(self.post)
        self.assertEqual(post.status, PUBLISHED)
        self.assertEqual(post.title, 'Edited and published')  # saved first
        self.assertEqual(post.category, category)
        self.assertEqual(list(post.tags.all()), [tag])
        self.assertContains(response, 'Edited and published')
        self.assertContains(response, 'published.')

    def test_save_and_publish_button_is_next_to_save(self) -> None:
        response = self.client.get(self.url)

        self.assertContains(response, 'Save &amp; publish')
        self.assertContains(response, 'blog_post_save_and_publish')

    def test_new_post_can_be_created_and_published_in_one_step(self) -> None:
        author = create_user()
        data = change_form_data(
            self.post,
            title='Brand new',
            slug='brand-new',
            body='Fresh body',
            status=DRAFT,
            author=author.pk,
            category='',
            tags=[],
            blog_post_save_and_publish='1',
        )

        response = self.client.post(reverse('admin:blog_post_add'), data)

        self.assertEqual(response.status_code, 302)
        created = Post.objects.get(slug='brand-new')
        self.assertEqual(created.status, PUBLISHED)
        self.assertEqual(created.author, author)
