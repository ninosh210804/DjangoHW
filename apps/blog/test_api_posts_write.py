"""POST, PATCH and DELETE of /api/blog/v1/posts."""

from datetime import UTC, datetime
from unittest import mock

from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase

from apps.auths.models import User
from apps.blog import serializers
from apps.blog.constants import SLUG_MAX_LENGTH
from apps.blog.factories import (
    create_category,
    create_comment,
    create_post,
    create_superuser,
    create_tag,
    create_user,
)
from apps.blog.models import Comment, Post

LIST_URL = '/api/blog/v1/posts'
DETAIL_KEYS = {
    'id',
    'title',
    'slug',
    'author',
    'category',
    'tags',
    'comments_count',
    'created_at',
    'body',
    'updated_at',
}
BIG_NUMBER = 10**30


def detail_url(post_id: int | str) -> str:
    return f'{LIST_URL}/{post_id}'


def post_data(**changes: object) -> dict[str, object]:
    data = {'title': 'My post', 'body': 'The text of my post'}
    return {**data, **changes}


class PostWriteTestCase(APITestCase):
    def setUp(self) -> None:
        self.user = create_user()
        self.client.force_authenticate(self.user)

    def create_post_via_api(self, **changes: object) -> Response:
        return self.client.post(LIST_URL, post_data(**changes), format='json')


class CreatePostTests(PostWriteTestCase):
    def test_login_is_required(self) -> None:
        self.client.force_authenticate(None)
        response = self.create_post_via_api()
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(Post.objects.exists())

    def test_a_broken_token_is_401(self) -> None:
        self.client.force_authenticate(None)
        self.client.credentials(HTTP_AUTHORIZATION='Bearer not-a-token')
        response = self.create_post_via_api()
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_created(self) -> None:
        response = self.create_post_via_api()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        post = Post.objects.get()
        self.assertEqual(post.title, 'My post')
        self.assertEqual(post.body, 'The text of my post')

    def test_the_answer_is_the_one_post_format(self) -> None:
        category = create_category('Python')
        tag = create_tag('API')
        data = self.create_post_via_api(
            category=category.id, tags=[tag.id], status='published'
        ).json()
        self.assertEqual(set(data), DETAIL_KEYS)
        self.assertEqual(data['id'], Post.objects.get().id)
        self.assertEqual(data['slug'], 'my-post')
        self.assertEqual(data['author']['id'], self.user.id)
        self.assertEqual(
            data['category'],
            {'id': category.id, 'name': 'Python', 'slug': category.slug},
        )
        self.assertEqual(data['tags'][0]['name'], 'API')
        self.assertEqual(data['comments_count'], 0)
        self.assertRegex(data['created_at'], r'^\d{4}-\d\d-\d\dT[\d:]+Z$')
        self.assertRegex(data['updated_at'], r'^\d{4}-\d\d-\d\dT[\d:]+Z$')

    def test_author_is_the_logged_in_user(self) -> None:
        other = create_user()
        self.create_post_via_api(author=other.id)
        self.assertEqual(Post.objects.get().author, self.user)

    def test_default_status_is_draft(self) -> None:
        self.create_post_via_api()
        self.assertEqual(Post.objects.get().status, Post.Status.DRAFT)

    def test_published_post(self) -> None:
        self.create_post_via_api(status=Post.Status.PUBLISHED)
        self.assertEqual(Post.objects.get().status, Post.Status.PUBLISHED)

    def test_category_and_tags_are_saved(self) -> None:
        category = create_category()
        tags = [create_tag(), create_tag()]
        self.create_post_via_api(
            category=category.id, tags=[tag.id for tag in tags]
        )
        post = Post.objects.get()
        self.assertEqual(post.category, category)
        self.assertCountEqual(post.tags.all(), tags)

    def test_category_may_be_null(self) -> None:
        response = self.create_post_via_api(category=None)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIsNone(response.json()['category'])

    def test_form_data_works_too(self) -> None:
        tags = [create_tag(), create_tag()]
        response = self.client.post(
            LIST_URL,
            {**post_data(), 'tags': [tag.id for tag in tags]},
            format='multipart',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertCountEqual(Post.objects.get().tags.all(), tags)

    def test_the_slug_comes_from_the_title(self) -> None:
        response = self.create_post_via_api(title='Hello, World!')
        self.assertEqual(response.json()['slug'], 'hello-world')

    def test_slug_of_the_client_is_ignored(self) -> None:
        self.create_post_via_api(slug='my-own-slug')
        self.assertEqual(Post.objects.get().slug, 'my-post')

    def test_same_title_gets_a_numbered_slug(self) -> None:
        slugs = [self.create_post_via_api().json()['slug'] for _ in range(3)]
        self.assertEqual(slugs, ['my-post', 'my-post-2', 'my-post-3'])

    def test_slug_is_unique_with_posts_of_other_users(self) -> None:
        create_post(title='My post')
        Post.objects.update(slug='my-post')
        response = self.create_post_via_api()
        self.assertEqual(response.json()['slug'], 'my-post-2')

    def test_long_title_gives_a_slug_that_fits(self) -> None:
        title = 'long title ' * 18
        first = self.create_post_via_api(title=title).json()['slug']
        second = self.create_post_via_api(title=title).json()['slug']
        self.assertLessEqual(len(first), SLUG_MAX_LENGTH)
        self.assertLessEqual(len(second), SLUG_MAX_LENGTH)
        self.assertNotEqual(first, second)
        self.assertTrue(second.endswith('-2'))

    def test_title_without_letters_gets_a_fallback_slug(self) -> None:
        first = self.create_post_via_api(title='!!!').json()['slug']
        second = self.create_post_via_api(title='???').json()['slug']
        self.assertEqual([first, second], ['post', 'post-2'])

    def test_a_taken_slug_is_chosen_again(self) -> None:
        """Another request took the slug between the check and the INSERT."""
        create_post(title='Taken')
        Post.objects.update(slug='taken')
        with mock.patch.object(
            serializers, 'unique_post_slug', side_effect=['taken', 'free']
        ) as chooser:
            response = self.create_post_via_api()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.json()['slug'], 'free')
        self.assertEqual(chooser.call_count, 2)
        self.assertEqual(Post.objects.count(), 2)

    def test_wrong_data_is_400(self) -> None:
        category = create_category()
        cases = {
            'no title': {'body': 'text'},
            'no body': {'title': 'Title'},
            'empty': {},
            'blank title': post_data(title='   '),
            'blank body': post_data(body=''),
            'long title': post_data(title='x' * 201),
            'bad status': post_data(status='archived'),
            'unknown category': post_data(category=999999),
            'bad category': post_data(category='abc'),
            'huge category': post_data(category=BIG_NUMBER),
            'unknown tag': post_data(tags=[999999]),
            'bad tag': post_data(tags=['abc']),
            'tags is not a list': post_data(tags=category.id),
            'huge tag': post_data(tags=[BIG_NUMBER]),
        }
        for name, data in cases.items():
            with self.subTest(name):
                response = self.client.post(LIST_URL, data, format='json')
                self.assertEqual(
                    response.status_code, status.HTTP_400_BAD_REQUEST
                )
        self.assertFalse(Post.objects.exists())

    def test_the_errors_name_the_fields(self) -> None:
        response = self.client.post(LIST_URL, {}, format='json')
        self.assertEqual(set(response.json()), {'title', 'body'})

    def test_data_that_is_not_an_object_is_400(self) -> None:
        for payload in ('[]', '"text"', '123', 'null'):
            with self.subTest(payload=payload):
                response = self.client.post(
                    LIST_URL, payload, content_type='application/json'
                )
                self.assertEqual(
                    response.status_code, status.HTTP_400_BAD_REQUEST
                )

    def test_broken_json_is_400(self) -> None:
        response = self.client.post(
            LIST_URL, '{"title": ', content_type='application/json'
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_failed_request_leaves_no_post_behind(self) -> None:
        self.client.post(LIST_URL, post_data(tags=[999999]), format='json')
        self.assertFalse(Post.objects.exists())

    def test_the_new_post_can_be_read_back(self) -> None:
        post_id = self.create_post_via_api(status='published').json()['id']
        self.client.force_authenticate(None)
        response = self.client.get(detail_url(post_id))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()['title'], 'My post')


class UpdatePostTests(PostWriteTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.category = create_category()
        self.tag = create_tag()
        self.post = create_post(
            author=self.user,
            category=self.category,
            tags=[self.tag],
            status=Post.Status.PUBLISHED,
            title='Old title',
            body='Old body',
            created_at=datetime(2020, 1, 1, tzinfo=UTC),
        )

    def patch(self, data: object, post: Post | None = None) -> Response:
        post = post or self.post
        return self.client.patch(detail_url(post.id), data, format='json')

    def test_login_is_required(self) -> None:
        self.client.force_authenticate(None)
        response = self.patch({'title': 'New'})
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, 'Old title')

    def test_author_changes_the_post(self) -> None:
        response = self.patch({'title': 'New title', 'body': 'New body'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, 'New title')
        self.assertEqual(self.post.body, 'New body')

    def test_the_answer_is_the_one_post_format(self) -> None:
        create_comment(post=self.post)
        data = self.patch({'title': 'New title'}).json()
        self.assertEqual(set(data), DETAIL_KEYS)
        self.assertEqual(data['title'], 'New title')
        self.assertEqual(data['body'], 'Old body')
        self.assertEqual(data['comments_count'], 1)
        self.assertEqual(data['tags'][0]['id'], self.tag.id)
        self.assertEqual(data['category']['id'], self.category.id)

    def test_only_sent_fields_change(self) -> None:
        self.patch({'body': 'New body'})
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, 'Old title')
        self.assertEqual(self.post.category, self.category)
        self.assertEqual(list(self.post.tags.all()), [self.tag])
        self.assertEqual(self.post.status, Post.Status.PUBLISHED)

    def test_slug_stays_when_the_title_changes(self) -> None:
        old_slug = self.post.slug
        response = self.patch({'title': 'A completely new title'})
        self.assertEqual(response.json()['slug'], old_slug)
        self.post.refresh_from_db()
        self.assertEqual(self.post.slug, old_slug)

    def test_slug_and_author_of_the_client_are_ignored(self) -> None:
        old_slug = self.post.slug
        other = create_user()
        self.patch({'slug': 'hacked', 'author': other.id, 'id': 999})
        self.post.refresh_from_db()
        self.assertEqual(self.post.slug, old_slug)
        self.assertEqual(self.post.author, self.user)

    def test_updated_at_changes_and_created_at_does_not(self) -> None:
        self.patch({'title': 'New title'})
        self.post.refresh_from_db()
        self.assertEqual(
            self.post.created_at, datetime(2020, 1, 1, tzinfo=UTC)
        )
        self.assertGreater(self.post.updated_at, self.post.created_at)

    def test_status_category_and_tags_change(self) -> None:
        other_category = create_category()
        new_tags = [create_tag(), create_tag()]
        self.patch(
            {
                'status': 'draft',
                'category': other_category.id,
                'tags': [tag.id for tag in new_tags],
            }
        )
        self.post.refresh_from_db()
        self.assertEqual(self.post.status, Post.Status.DRAFT)
        self.assertEqual(self.post.category, other_category)
        self.assertCountEqual(self.post.tags.all(), new_tags)

    def test_category_and_tags_can_be_cleared(self) -> None:
        response = self.patch({'category': None, 'tags': []})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.post.refresh_from_db()
        self.assertIsNone(self.post.category)
        self.assertFalse(self.post.tags.exists())

    def test_author_changes_their_own_draft(self) -> None:
        draft = create_post(author=self.user, status=Post.Status.DRAFT)
        response = self.patch({'status': 'published'}, draft)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        draft.refresh_from_db()
        self.assertEqual(draft.status, Post.Status.PUBLISHED)

    def test_empty_patch_changes_nothing(self) -> None:
        response = self.patch({})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, 'Old title')

    def test_other_user_gets_403(self) -> None:
        self.client.force_authenticate(create_user())
        response = self.patch({'title': 'Hacked'})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, 'Old title')

    def test_staff_cannot_change_the_post_of_another_user(self) -> None:
        self.client.force_authenticate(create_superuser())
        response = self.patch({'title': 'Hacked'})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_403_comes_before_the_check_of_the_data(self) -> None:
        self.client.force_authenticate(create_user())
        response = self.patch({'title': ''})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_draft_of_another_user_is_404(self) -> None:
        draft = create_post(status=Post.Status.DRAFT)
        response = self.patch({'title': 'Hacked'}, draft)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_post_that_does_not_exist_is_404(self) -> None:
        response = self.client.patch(detail_url(999999), {}, format='json')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_bad_ids_are_404_not_500(self) -> None:
        for post_id in ('abc', '-1', '1.5', BIG_NUMBER):
            with self.subTest(post_id=post_id):
                response = self.client.patch(
                    detail_url(post_id), {}, format='json'
                )
                self.assertEqual(
                    response.status_code, status.HTTP_404_NOT_FOUND
                )

    def test_wrong_data_is_400(self) -> None:
        cases = {
            'blank title': {'title': ''},
            'null title': {'title': None},
            'blank body': {'body': ''},
            'long title': {'title': 'x' * 201},
            'bad status': {'status': 'archived'},
            'unknown category': {'category': 999999},
            'unknown tag': {'tags': [999999]},
            'huge tag': {'tags': [BIG_NUMBER]},
        }
        for name, data in cases.items():
            with self.subTest(name):
                response = self.patch(data)
                self.assertEqual(
                    response.status_code, status.HTTP_400_BAD_REQUEST
                )
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, 'Old title')

    def test_data_that_is_not_an_object_is_400(self) -> None:
        response = self.patch([1, 2])
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_put_is_not_allowed(self) -> None:
        response = self.client.put(
            detail_url(self.post.id), post_data(), format='json'
        )
        self.assertEqual(
            response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED
        )

    def test_put_needs_a_login_first(self) -> None:
        self.client.force_authenticate(None)
        response = self.client.put(
            detail_url(self.post.id), post_data(), format='json'
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class DeletePostTests(PostWriteTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.post = create_post(author=self.user)

    def delete(self, post: Post | None = None) -> Response:
        return self.client.delete(detail_url((post or self.post).id))

    def test_login_is_required(self) -> None:
        self.client.force_authenticate(None)
        response = self.delete()
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertTrue(Post.objects.filter(id=self.post.id).exists())

    def test_author_deletes_the_post(self) -> None:
        response = self.delete()
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(response.content, b'')
        self.assertFalse(Post.objects.filter(id=self.post.id).exists())

    def test_author_deletes_their_own_draft(self) -> None:
        draft = create_post(author=self.user, status=Post.Status.DRAFT)
        response = self.delete(draft)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

    def test_staff_deletes_the_post_of_another_user(self) -> None:
        other = create_post()
        self.client.force_authenticate(create_superuser())
        response = self.delete(other)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Post.objects.filter(id=other.id).exists())

    def test_other_user_gets_403(self) -> None:
        self.client.force_authenticate(create_user())
        response = self.delete()
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Post.objects.filter(id=self.post.id).exists())

    def test_draft_of_another_user_is_404(self) -> None:
        draft = create_post(status=Post.Status.DRAFT)
        response = self.delete(draft)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(Post.objects.filter(id=draft.id).exists())

    def test_the_second_delete_is_404(self) -> None:
        self.delete()
        self.assertEqual(self.delete().status_code, status.HTTP_404_NOT_FOUND)

    def test_bad_ids_are_404_not_500(self) -> None:
        for post_id in ('abc', '-1', BIG_NUMBER):
            with self.subTest(post_id=post_id):
                response = self.client.delete(detail_url(post_id))
                self.assertEqual(
                    response.status_code, status.HTTP_404_NOT_FOUND
                )

    def test_comments_go_with_the_post(self) -> None:
        create_comment(post=self.post)
        create_comment(post=self.post)
        self.delete()
        self.assertFalse(Comment.objects.exists())

    def test_users_stay(self) -> None:
        self.delete()
        self.assertTrue(User.objects.filter(id=self.user.id).exists())
