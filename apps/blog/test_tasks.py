"""The Celery app, the email task and its queueing by the comments view."""

import logging
from unittest import mock

from kombu.exceptions import OperationalError

from rest_framework import status
from rest_framework.test import APITestCase

from django.core import mail
from django.test import TestCase

from apps.blog import tasks, views
from apps.blog.constants import NEW_COMMENT_BODY, NEW_COMMENT_SUBJECT
from apps.blog.factories import create_comment, create_post, create_user
from apps.blog.models import Comment, Post
from apps.blog.tasks import send_new_comment_email
from settings import base, celery_app, conf
from settings.env import local

COMMENTS_URL = '/api/blog/v1/posts/{}/comments'


class CeleryAppTests(TestCase):
    def test_the_app_is_loaded_with_the_project(self) -> None:
        self.assertEqual(celery_app.main, 'blog')

    def test_the_broker_is_redis_from_the_settings(self) -> None:
        self.assertEqual(base.CELERY_BROKER_URL, conf.REDIS_URL)
        self.assertEqual(celery_app.conf.broker_url, conf.REDIS_URL)

    def test_the_task_is_found_in_the_blog_app(self) -> None:
        celery_app.loader.import_default_modules()
        self.assertIn(
            'apps.blog.tasks.send_new_comment_email', celery_app.tasks
        )

    def test_arguments_travel_as_json(self) -> None:
        self.assertEqual(celery_app.conf.task_serializer, 'json')
        self.assertEqual(list(celery_app.conf.accept_content), ['json'])

    def test_the_project_has_its_own_queue(self) -> None:
        """Other projects on one Redis use the queue called "celery"."""
        self.assertEqual(celery_app.conf.task_default_queue, 'blog')

    def test_the_email_goes_to_the_console_locally(self) -> None:
        self.assertEqual(
            local.EMAIL_BACKEND,
            'django.core.mail.backends.console.EmailBackend',
        )

    def test_the_sender_is_a_fake_address(self) -> None:
        self.assertEqual(base.DEFAULT_FROM_EMAIL, 'noreply@blog.local')


class SendNewCommentEmailTests(TestCase):
    def setUp(self) -> None:
        self.post_author = create_user()
        self.commenter = create_user()
        self.post = create_post(author=self.post_author, title='My post')
        self.comment = create_comment(
            post=self.post, author=self.commenter, body='Nice post!'
        )

    def test_one_email_goes_to_the_author_of_the_post(self) -> None:
        send_new_comment_email(self.comment.id)

        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, [self.post_author.email])
        self.assertEqual(message.from_email, 'noreply@blog.local')

    def test_the_subject_names_the_post(self) -> None:
        send_new_comment_email(self.comment.id)

        self.assertEqual(mail.outbox[0].subject, 'New comment on "My post"')
        self.assertEqual(
            NEW_COMMENT_SUBJECT.format(title='My post'),
            'New comment on "My post"',
        )

    def test_the_text_has_the_name_of_the_commenter_and_the_comment(
        self,
    ) -> None:
        send_new_comment_email(self.comment.id)

        body = mail.outbox[0].body
        full_name = f'{self.commenter.first_name} {self.commenter.last_name}'
        self.assertIn(full_name, body)
        self.assertIn('Nice post!', body)
        self.assertIn('My post', body)
        self.assertEqual(
            body,
            NEW_COMMENT_BODY.format(
                name=full_name, title='My post', body='Nice post!'
            ),
        )

    def test_no_email_for_a_comment_on_the_own_post(self) -> None:
        own = create_comment(post=self.post, author=self.post_author)

        send_new_comment_email(own.id)

        self.assertEqual(mail.outbox, [])

    def test_the_comment_is_loaded_with_one_query(self) -> None:
        with self.assertNumQueries(1):
            send_new_comment_email(self.comment.id)

    def test_a_deleted_comment_is_not_an_error(self) -> None:
        comment_id = self.comment.id
        self.comment.delete()

        with self.assertLogs(tasks.logger, logging.WARNING):
            send_new_comment_email(comment_id)

        self.assertEqual(mail.outbox, [])

    def test_a_line_break_in_the_title_does_not_break_the_email(self) -> None:
        post = create_post(author=self.post_author, title='Two\nlines\r\nhere')
        comment = create_comment(post=post, author=self.commenter)

        send_new_comment_email(comment.id)

        self.assertEqual(
            mail.outbox[0].subject, 'New comment on "Two lines here"'
        )

    def test_one_email_for_every_comment(self) -> None:
        second = create_comment(post=self.post, author=self.commenter)

        send_new_comment_email(self.comment.id)
        send_new_comment_email(second.id)

        self.assertEqual(len(mail.outbox), 2)

    def test_the_task_can_be_called_through_the_queue_api(self) -> None:
        """``delay()`` sends only the id, which is JSON."""
        with mock.patch.object(
            send_new_comment_email, 'apply_async'
        ) as apply_async:
            send_new_comment_email.delay(self.comment.id)

        apply_async.assert_called_once_with((self.comment.id,), {})


class QueueEmailTests(APITestCase):
    """The comment endpoint puts the task into the queue and goes on."""

    def setUp(self) -> None:
        self.user = create_user()
        self.post = create_post()
        self.client.force_authenticate(self.user)
        patcher = mock.patch.object(views.send_new_comment_email, 'delay')
        self.delay = patcher.start()
        self.addCleanup(patcher.stop)

    def comment(self, post: Post | None = None, body: str = 'Text') -> object:
        return self.client.post(
            COMMENTS_URL.format((post or self.post).id),
            {'body': body},
            format='json',
        )

    def test_the_task_gets_the_id_of_the_new_comment(self) -> None:
        response = self.comment()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        comment = Comment.objects.get()
        self.delay.assert_called_once_with(comment.id)
        self.assertIsInstance(self.delay.call_args.args[0], int)

    def test_the_answer_does_not_wait_for_the_email(self) -> None:
        self.comment()

        self.assertEqual(mail.outbox, [])  # the worker sends it, not the view

    def test_nothing_is_queued_for_wrong_data(self) -> None:
        response = self.comment(body='')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.delay.assert_not_called()

    def test_nothing_is_queued_for_a_draft(self) -> None:
        draft = create_post(author=self.user, status=Post.Status.DRAFT)

        response = self.comment(draft)

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.delay.assert_not_called()

    def test_nothing_is_queued_without_a_login(self) -> None:
        self.client.force_authenticate(None)

        response = self.comment()

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.delay.assert_not_called()

    def test_a_broken_queue_does_not_break_the_comment(self) -> None:
        self.delay.side_effect = OperationalError('Redis is down')

        with self.assertLogs(views.logger, logging.ERROR):
            response = self.comment()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Comment.objects.count(), 1)
