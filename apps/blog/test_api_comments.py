"""GET and POST of /api/blog/v1/posts/<id>/comments."""

from datetime import UTC, datetime, timedelta
from unittest import mock

from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase

from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.blog import views
from apps.blog.factories import (
    create_comment,
    create_post,
    create_superuser,
    create_user,
)
from apps.blog.models import Comment, Post

POSTS_URL = '/api/blog/v1/posts'
COMMENT_KEYS = {'id', 'author', 'body', 'created_at'}
BIG_NUMBER = 10**30


def comments_url(post_id: int | str) -> str:
    return f'{POSTS_URL}/{post_id}/comments'


class CommentListTests(APITestCase):
    def setUp(self) -> None:
        self.post = create_post()

    def get_comments(self, post: Post | None = None) -> Response:
        return self.client.get(comments_url((post or self.post).id))

    def test_everyone_can_read_without_a_token(self) -> None:
        create_comment(post=self.post)
        response = self.get_comments()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.json()), 1)

    def test_the_answer_is_a_plain_list(self) -> None:
        self.assertEqual(self.get_comments().json(), [])

    def test_oldest_first(self) -> None:
        start = datetime(2026, 3, 1, tzinfo=UTC)
        late = create_comment(post=self.post, created_at=start + timedelta(1))
        early = create_comment(post=self.post, created_at=start)
        middle = create_comment(
            post=self.post, created_at=start + timedelta(hours=5)
        )
        ids = [item['id'] for item in self.get_comments().json()]
        self.assertEqual(ids, [early.id, middle.id, late.id])

    def test_fields_of_a_comment(self) -> None:
        author = create_user()
        comment = create_comment(
            post=self.post,
            author=author,
            body='Nice post',
            created_at=datetime(2026, 5, 14, 9, 31, tzinfo=UTC),
        )
        item = self.get_comments().json()[0]
        self.assertEqual(set(item), COMMENT_KEYS)
        self.assertEqual(item['id'], comment.id)
        self.assertEqual(item['body'], 'Nice post')
        self.assertEqual(item['created_at'], '2026-05-14T09:31:00Z')
        self.assertEqual(
            item['author'],
            {
                'id': author.id,
                'first_name': author.first_name,
                'last_name': author.last_name,
            },
        )

    def test_only_comments_of_this_post(self) -> None:
        mine = create_comment(post=self.post)
        create_comment(post=create_post())
        ids = [item['id'] for item in self.get_comments().json()]
        self.assertEqual(ids, [mine.id])

    def test_draft_has_no_comments_for_anyone(self) -> None:
        author = create_user()
        draft = create_post(author=author, status=Post.Status.DRAFT)
        create_comment(post=draft)
        viewers = {
            'anonymous': None,
            'author': author,
            'other': create_user(),
            'staff': create_superuser(),
        }
        for name, viewer in viewers.items():
            with self.subTest(name):
                self.client.force_authenticate(viewer)
                response = self.get_comments(draft)
                self.assertEqual(
                    response.status_code, status.HTTP_404_NOT_FOUND
                )

    def test_post_that_does_not_exist_is_404(self) -> None:
        response = self.client.get(comments_url(999999))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_bad_ids_are_404_not_500(self) -> None:
        for post_id in ('abc', '-1', '1.5', BIG_NUMBER):
            with self.subTest(post_id=post_id):
                response = self.client.get(comments_url(post_id))
                self.assertEqual(
                    response.status_code, status.HTTP_404_NOT_FOUND
                )

    def test_number_of_queries_does_not_grow_with_comments(self) -> None:
        def count_queries() -> int:
            with CaptureQueriesContext(connection) as queries:
                self.get_comments()
            return len(queries)

        create_comment(post=self.post)
        baseline = count_queries()
        for _ in range(10):
            create_comment(post=self.post)  # every one has a new author
        self.assertEqual(count_queries(), baseline)
        self.assertLessEqual(baseline, 2)  # the post and its comments


class AddCommentTests(APITestCase):
    def setUp(self) -> None:
        self.user = create_user()
        self.post = create_post()
        self.client.force_authenticate(self.user)
        # No Redis in the tests: the task is not put into the queue.
        patcher = mock.patch.object(views.send_new_comment_email, 'delay')
        patcher.start()
        self.addCleanup(patcher.stop)

    def add_comment(
        self, data: object = None, post: Post | None = None
    ) -> Response:
        if data is None:
            data = {'body': 'My comment'}
        return self.client.post(
            comments_url((post or self.post).id), data, format='json'
        )

    def test_login_is_required(self) -> None:
        self.client.force_authenticate(None)
        response = self.add_comment()
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(Comment.objects.exists())

    def test_a_broken_token_is_401(self) -> None:
        self.client.force_authenticate(None)
        self.client.credentials(HTTP_AUTHORIZATION='Bearer not-a-token')
        response = self.add_comment()
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_created(self) -> None:
        response = self.add_comment()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        comment = Comment.objects.get()
        self.assertEqual(comment.body, 'My comment')
        self.assertEqual(comment.post, self.post)
        self.assertEqual(comment.author, self.user)

    def test_the_answer_is_one_comment(self) -> None:
        data = self.add_comment().json()
        comment = Comment.objects.get()
        self.assertEqual(set(data), COMMENT_KEYS)
        self.assertEqual(data['id'], comment.id)
        self.assertEqual(data['body'], 'My comment')
        self.assertEqual(data['author']['id'], self.user.id)
        self.assertRegex(data['created_at'], r'^\d{4}-\d\d-\d\dT[\d:]+Z$')

    def test_only_the_body_is_taken_from_the_client(self) -> None:
        other_user = create_user()
        other_post = create_post()
        self.add_comment(
            {
                'body': 'Text',
                'author': other_user.id,
                'post': other_post.id,
                'id': 12345,
                'created_at': '2000-01-01T00:00:00Z',
            }
        )
        comment = Comment.objects.get()
        self.assertEqual(comment.author, self.user)
        self.assertEqual(comment.post, self.post)
        self.assertNotEqual(comment.id, 12345)
        self.assertGreater(comment.created_at.year, 2020)

    def test_any_logged_in_user_may_comment(self) -> None:
        """Not only the author of the post."""
        self.assertNotEqual(self.post.author, self.user)
        response = self.add_comment()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_author_may_comment_on_their_own_post(self) -> None:
        own = create_post(author=self.user)
        response = self.add_comment(post=own)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_the_comment_is_in_the_list_and_the_counter(self) -> None:
        self.add_comment({'body': 'First'})
        self.add_comment({'body': 'Second'})
        self.client.force_authenticate(None)
        listed = self.client.get(comments_url(self.post.id)).json()
        self.assertEqual(
            [item['body'] for item in listed], ['First', 'Second']
        )
        post = self.client.get(f'{POSTS_URL}/{self.post.id}').json()
        self.assertEqual(post['comments_count'], 2)

    def test_empty_body_is_400(self) -> None:
        cases = {
            'empty': {'body': ''},
            'spaces': {'body': '   '},
            'null': {'body': None},
            'no body': {},
            'a list': {'body': ['a']},
            'an object': {'body': {'a': 1}},
        }
        for name, data in cases.items():
            with self.subTest(name):
                response = self.add_comment(data)
                self.assertEqual(
                    response.status_code, status.HTTP_400_BAD_REQUEST
                )
        self.assertFalse(Comment.objects.exists())

    def test_the_error_names_the_body(self) -> None:
        response = self.add_comment({'body': ''})
        self.assertEqual(set(response.json()), {'body'})

    def test_data_that_is_not_an_object_is_400(self) -> None:
        response = self.add_comment([1, 2])
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_draft_is_404_even_for_its_author(self) -> None:
        draft = create_post(author=self.user, status=Post.Status.DRAFT)
        response = self.add_comment(post=draft)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(Comment.objects.exists())

    def test_draft_of_another_user_is_404(self) -> None:
        draft = create_post(status=Post.Status.DRAFT)
        response = self.add_comment(post=draft)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_post_that_does_not_exist_is_404(self) -> None:
        response = self.client.post(
            comments_url(999999), {'body': 'Text'}, format='json'
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_bad_ids_are_404_not_500(self) -> None:
        for post_id in ('abc', '-1', BIG_NUMBER):
            with self.subTest(post_id=post_id):
                response = self.client.post(
                    comments_url(post_id), {'body': 'Text'}, format='json'
                )
                self.assertEqual(
                    response.status_code, status.HTTP_404_NOT_FOUND
                )

    def test_404_comes_before_the_check_of_the_data(self) -> None:
        response = self.client.post(
            comments_url(999999), {'body': ''}, format='json'
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_other_methods_are_not_allowed(self) -> None:
        url = comments_url(self.post.id)
        for method in (self.client.put, self.client.patch, self.client.delete):
            with self.subTest(method=method.__name__):
                response = method(url)
                self.assertEqual(
                    response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED
                )
