from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from apps.blog import queries
from apps.blog.constants import EDITED_AFTER
from apps.blog.factories import (
    create_category,
    create_comment,
    create_post,
    create_tag,
    create_user,
)
from apps.blog.models import Post

DRAFT = Post.Status.DRAFT


class SearchPostsTests(TestCase):
    def test_finds_text_in_the_title_or_in_the_body(self) -> None:
        in_title = create_post(title='All about Django', body='Nothing')
        in_body = create_post(title='Other', body='We use DJANGO here')
        create_post(title='Flask', body='Nothing')

        with self.assertNumQueries(1):
            result = list(queries.search_posts('django'))

        self.assertCountEqual(result, [in_title, in_body])

    def test_a_post_with_the_text_in_both_places_is_found_once(self) -> None:
        post = create_post(title='Django', body='More django')

        self.assertEqual(list(queries.search_posts('django')), [post])

    def test_text_without_matches(self) -> None:
        create_post()

        self.assertEqual(list(queries.search_posts('zzzz')), [])


class PublishedPostsMissingInfoTests(TestCase):
    def setUp(self) -> None:
        self.category = create_category()
        self.tag = create_tag()

    def test_finds_posts_without_a_category_or_without_tags(self) -> None:
        no_category = create_post(category=None, tags=[self.tag])
        no_tags = create_post(category=self.category)
        create_post(category=self.category, tags=[self.tag])

        with self.assertNumQueries(1):
            result = list(queries.published_posts_missing_info())

        self.assertCountEqual(result, [no_category, no_tags])

    def test_a_post_missing_both_appears_once(self) -> None:
        bare = create_post(category=None)

        self.assertEqual(list(queries.published_posts_missing_info()), [bare])

    def test_a_post_with_many_tags_but_no_category_appears_once(self) -> None:
        post = create_post(
            category=None, tags=[self.tag, create_tag(), create_tag()]
        )

        result = queries.published_posts_missing_info()

        self.assertEqual(list(result), [post])

    def test_drafts_are_left_out(self) -> None:
        create_post(category=None, status=DRAFT)

        self.assertEqual(list(queries.published_posts_missing_info()), [])


class EditedPostsTests(TestCase):
    def test_only_posts_edited_more_than_an_hour_later(self) -> None:
        created = timezone.now() - timedelta(days=10)
        edited = create_post(
            created_at=created, updated_at=created + timedelta(days=2)
        )
        create_post(created_at=created)  # never edited
        create_post(
            created_at=created, updated_at=created + timedelta(minutes=59)
        )
        create_post(created_at=created, updated_at=created + EDITED_AFTER)

        with self.assertNumQueries(1):
            result = list(queries.edited_posts())

        self.assertEqual(result, [edited])

    def test_just_over_an_hour_counts(self) -> None:
        created = timezone.now() - timedelta(days=1)
        post = create_post(
            created_at=created,
            updated_at=created + EDITED_AFTER + timedelta(seconds=1),
        )

        self.assertEqual(list(queries.edited_posts()), [post])


class CommentsByPostAuthorTests(TestCase):
    def test_only_comments_under_the_authors_own_post(self) -> None:
        author = create_user()
        post = create_post(author=author)
        own = create_comment(post=post, author=author)
        create_comment(post=post, author=create_user())
        create_comment(
            post=create_post(), author=author
        )  # someone else's post

        with self.assertNumQueries(1):
            result = list(queries.comments_by_post_author())

        self.assertEqual(result, [own])


class CommentsBeforePostTests(TestCase):
    def test_finds_comments_older_than_their_post(self) -> None:
        now = timezone.now()
        post = create_post(created_at=now - timedelta(days=5))
        early = create_comment(post=post, created_at=now - timedelta(days=6))
        create_comment(post=post, created_at=now - timedelta(days=4))
        create_comment(post=post, created_at=post.created_at)

        with self.assertNumQueries(1):
            result = list(queries.comments_before_post())

        self.assertEqual(result, [early])

    def test_empty_when_the_dates_are_right(self) -> None:
        post = create_post(created_at=timezone.now() - timedelta(days=5))
        create_comment(post=post, created_at=timezone.now())

        self.assertEqual(list(queries.comments_before_post()), [])
