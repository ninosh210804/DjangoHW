from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.blog import queries
from apps.blog.factories import (
    create_comment,
    create_post,
    create_user,
)
from apps.blog.models import Post

DRAFT = Post.Status.DRAFT


class PostsWithLastCommentTests(TestCase):
    def test_last_comment_is_the_body_of_the_newest_comment(self) -> None:
        now = timezone.now()
        post = create_post()
        create_comment(
            post=post, body='old', created_at=now - timedelta(days=3)
        )
        create_comment(post=post, body='newest', created_at=now)
        create_comment(
            post=post, body='middle', created_at=now - timedelta(days=1)
        )

        with self.assertNumQueries(1):
            result = list(queries.posts_with_last_comment())

        self.assertEqual(result, [post])
        self.assertEqual(result[0].last_comment, 'newest')

    def test_a_post_without_comments_has_none(self) -> None:
        create_post()

        self.assertIsNone(queries.posts_with_last_comment()[0].last_comment)

    def test_every_post_has_its_own_last_comment(self) -> None:
        first, second = create_post(), create_post()
        create_comment(post=first, body='for the first')
        create_comment(post=second, body='for the second')

        result = {
            post.pk: post.last_comment
            for post in queries.posts_with_last_comment()
        }

        self.assertEqual(
            result, {first.pk: 'for the first', second.pk: 'for the second'}
        )

    def test_only_published_posts(self) -> None:
        create_post(status=DRAFT)

        self.assertEqual(list(queries.posts_with_last_comment()), [])

    def test_comments_with_the_same_date_use_the_newest_id(self) -> None:
        now = timezone.now()
        post = create_post()
        create_comment(post=post, body='first', created_at=now)
        create_comment(post=post, body='second', created_at=now)

        self.assertEqual(
            queries.posts_with_last_comment()[0].last_comment, 'second'
        )


class PostsWithStaffCommentsTests(TestCase):
    def test_posts_with_a_comment_from_a_staff_user(self) -> None:
        staff = create_user(is_staff=True)
        regular = create_user()
        with_staff = create_post()
        create_comment(post=with_staff, author=regular)
        create_comment(post=with_staff, author=staff)
        only_regular = create_post()
        create_comment(post=only_regular, author=regular)
        create_post()

        with self.assertNumQueries(1):
            result = list(queries.posts_with_staff_comments())

        self.assertEqual(result, [with_staff])

    def test_a_post_with_many_staff_comments_appears_once(self) -> None:
        staff = create_user(is_staff=True)
        post = create_post()
        for _ in range(4):
            create_comment(post=post, author=staff)

        self.assertEqual(list(queries.posts_with_staff_comments()), [post])

    def test_exists_is_used_and_distinct_is_not(self) -> None:
        with self.assertNumQueries(1) as context:
            list(queries.posts_with_staff_comments())

        sql = context.captured_queries[0]['sql']
        self.assertIn('EXISTS', sql)
        self.assertNotIn('DISTINCT', sql)


class UsersWithDraftAsLatestPostTests(TestCase):
    def test_users_whose_newest_post_is_a_draft(self) -> None:
        now = timezone.now()
        draft_last = create_user('draft@example.com')
        create_post(author=draft_last, created_at=now - timedelta(days=5))
        create_post(author=draft_last, status=DRAFT, created_at=now)
        published_last = create_user('published@example.com')
        create_post(
            author=published_last,
            status=DRAFT,
            created_at=now - timedelta(days=5),
        )
        create_post(author=published_last, created_at=now)
        create_user('none@example.com')

        with self.assertNumQueries(1):
            result = list(queries.users_with_draft_as_latest_post())

        self.assertEqual(result, [draft_last])
        self.assertEqual(result[0].latest_post_status, DRAFT)

    def test_a_user_with_only_a_draft_is_found(self) -> None:
        author = create_user()
        create_post(author=author, status=DRAFT)

        self.assertEqual(
            list(queries.users_with_draft_as_latest_post()), [author]
        )

    def test_users_without_posts_are_left_out(self) -> None:
        create_user()

        self.assertEqual(list(queries.users_with_draft_as_latest_post()), [])

    def test_the_posts_of_other_users_do_not_matter(self) -> None:
        now = timezone.now()
        quiet = create_user()
        create_post(author=quiet, created_at=now - timedelta(days=9))
        drafter = create_user()
        create_post(author=drafter, status=DRAFT, created_at=now)

        result = list(queries.users_with_draft_as_latest_post())

        self.assertEqual(result, [drafter])
        self.assertNotIn(quiet, result)
