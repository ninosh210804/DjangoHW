import time

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.auths.models import User
from apps.blog.models import Category, Comment, Post, Tag

PASSWORD = 'S3cret-pass!'
POST_BODY = 'Post body'
COMMENT_BODY = 'Nice post'


def create_user(email: str = 'author@example.com') -> User:
    return User.objects.create_user(
        email, PASSWORD, first_name='Ann', last_name='Author'
    )


def create_post(
    author: User,
    slug: str = 'first-post',
    **extra_fields: Category | str,
) -> Post:
    return Post.objects.create(
        author=author,
        title='First post',
        slug=slug,
        body=POST_BODY,
        **extra_fields,
    )


class CategoryAndTagTests(TestCase):
    def test_category_name_and_slug_are_unique(self) -> None:
        Category.objects.create(name='News', slug='news')

        with self.assertRaises(IntegrityError), transaction.atomic():
            Category.objects.create(name='News', slug='other')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Category.objects.create(name='Other', slug='news')

    def test_tag_name_and_slug_are_unique(self) -> None:
        Tag.objects.create(name='python', slug='python')

        with self.assertRaises(IntegrityError), transaction.atomic():
            Tag.objects.create(name='python', slug='other')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Tag.objects.create(name='other', slug='python')


class PostTests(TestCase):
    def setUp(self) -> None:
        self.author = create_user()

    def test_status_choices(self) -> None:
        self.assertEqual(Post.Status.values, ['draft', 'published'])

    def test_status_defaults_to_draft(self) -> None:
        post = create_post(self.author)

        self.assertEqual(post.status, Post.Status.DRAFT)

    def test_slug_is_unique(self) -> None:
        create_post(self.author, slug='same')

        with self.assertRaises(IntegrityError):
            create_post(self.author, slug='same')

    def test_timestamps_are_set_automatically(self) -> None:
        post = create_post(self.author)
        created_at, updated_at = post.created_at, post.updated_at
        self.assertIsNotNone(created_at)
        self.assertIsNotNone(updated_at)

        time.sleep(0.01)
        post.title = 'Changed'
        post.save()

        self.assertEqual(post.created_at, created_at)
        self.assertGreater(post.updated_at, updated_at)

    def test_category_is_optional_and_set_null_on_delete(self) -> None:
        category = Category.objects.create(name='News', slug='news')
        post = create_post(self.author, category=category)

        category.delete()
        post.refresh_from_db()

        self.assertIsNone(post.category)
        self.assertTrue(Post.objects.filter(pk=post.pk).exists())

    def test_tags_may_be_empty(self) -> None:
        post = create_post(self.author)

        post.full_clean()  # tags are blank-able, no ValidationError
        self.assertEqual(post.tags.count(), 0)

    def test_many_to_many_tags(self) -> None:
        python = Tag.objects.create(name='python', slug='python')
        django = Tag.objects.create(name='django', slug='django')
        post = create_post(self.author)

        post.tags.add(python, django)

        self.assertCountEqual(post.tags.all(), [python, django])
        self.assertEqual(list(python.posts.all()), [post])

    def test_invalid_status_is_rejected_by_validation(self) -> None:
        post = create_post(self.author)
        post.status = 'archived'

        with self.assertRaises(ValidationError):
            post.full_clean()

    def test_deleting_author_cascades_to_posts(self) -> None:
        create_post(self.author)

        self.author.delete()

        self.assertEqual(Post.objects.count(), 0)


class CommentTests(TestCase):
    def setUp(self) -> None:
        self.author = create_user()
        self.post = create_post(self.author)

    def test_created_at_is_set_automatically(self) -> None:
        comment = Comment.objects.create(
            post=self.post, author=self.author, body=COMMENT_BODY
        )

        self.assertIsNotNone(comment.created_at)
        self.assertEqual(list(self.post.comments.all()), [comment])

    def test_deleting_post_cascades_to_comments(self) -> None:
        Comment.objects.create(
            post=self.post, author=self.author, body=COMMENT_BODY
        )

        self.post.delete()

        self.assertEqual(Comment.objects.count(), 0)

    def test_deleting_comment_author_cascades_to_comments(self) -> None:
        commenter = create_user('commenter@example.com')
        Comment.objects.create(
            post=self.post, author=commenter, body=COMMENT_BODY
        )

        commenter.delete()

        self.assertEqual(Comment.objects.count(), 0)
        self.assertTrue(Post.objects.filter(pk=self.post.pk).exists())
