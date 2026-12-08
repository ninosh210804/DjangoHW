from datetime import timedelta
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from apps.blog import queries
from apps.blog.factories import (
    create_category,
    create_comment,
    create_post,
    create_tag,
    create_user,
)
from apps.blog.models import Category, Comment, Post, Tag

DRAFT = Post.Status.DRAFT
PUBLISHED = Post.Status.PUBLISHED


def fail(*args: object, **kwargs: object) -> None:
    raise AssertionError('save() must not be called in a loop')


class GetOrCreateTagTests(TestCase):
    def test_creates_the_tag_with_a_slug_from_the_name(self) -> None:
        tag, created = queries.get_or_create_tag('Django ORM')

        self.assertTrue(created)
        self.assertEqual((tag.name, tag.slug), ('Django ORM', 'django-orm'))

    def test_calling_twice_does_not_create_a_second_tag(self) -> None:
        first, first_created = queries.get_or_create_tag('Django ORM')
        second, second_created = queries.get_or_create_tag('Django ORM')

        self.assertEqual((first_created, second_created), (True, False))
        self.assertEqual(first, second)
        self.assertEqual(Tag.objects.count(), 1)

    def test_the_same_slug_in_another_letter_case_is_the_same_tag(
        self,
    ) -> None:
        first, _ = queries.get_or_create_tag('Django ORM')

        second, created = queries.get_or_create_tag('django orm')

        self.assertFalse(created)
        self.assertEqual(second, first)
        self.assertEqual(second.name, 'Django ORM')  # the name is not changed

    def test_an_existing_tag_is_found_with_one_query(self) -> None:
        # Like the seed and the admin: the slug is made from the name.
        existing = Tag.objects.create(name='Python', slug='python')

        with self.assertNumQueries(1):
            tag, created = queries.get_or_create_tag('Python')

        self.assertEqual((tag, created), (existing, False))

    def test_a_name_without_letters_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            queries.get_or_create_tag('???')

        self.assertEqual(Tag.objects.count(), 0)


class PublishOldDraftsTests(TestCase):
    def test_old_drafts_are_published_and_counted(self) -> None:
        now = timezone.now()
        old = create_post(status=DRAFT, created_at=now - timedelta(days=40))
        older = create_post(status=DRAFT, created_at=now - timedelta(days=200))
        recent = create_post(status=DRAFT, created_at=now - timedelta(days=5))
        published = create_post(created_at=now - timedelta(days=100))

        with self.assertNumQueries(1):
            changed = queries.publish_old_drafts(30)

        self.assertEqual(changed, 2)
        for post in (old, older, published):
            post.refresh_from_db()
            self.assertEqual(post.status, PUBLISHED)
        recent.refresh_from_db()
        self.assertEqual(recent.status, DRAFT)

    def test_updated_at_is_set_by_hand(self) -> None:
        created = timezone.now() - timedelta(days=60)
        post = create_post(status=DRAFT, created_at=created)

        before = timezone.now()
        queries.publish_old_drafts(30)

        post.refresh_from_db()
        self.assertGreaterEqual(post.updated_at, before)
        self.assertEqual(post.created_at, created)

    def test_published_posts_keep_their_updated_at(self) -> None:
        created = timezone.now() - timedelta(days=60)
        post = create_post(created_at=created)

        queries.publish_old_drafts(30)

        post.refresh_from_db()
        self.assertEqual(post.updated_at, created)

    def test_nothing_to_publish(self) -> None:
        create_post(status=DRAFT)

        self.assertEqual(queries.publish_old_drafts(30), 0)

    def test_posts_are_not_saved_one_by_one(self) -> None:
        create_post(
            status=DRAFT, created_at=timezone.now() - timedelta(days=60)
        )

        with mock.patch.object(Post, 'save', fail):
            self.assertEqual(queries.publish_old_drafts(30), 1)


class TagCategoryPostsTests(TestCase):
    def setUp(self) -> None:
        self.category = create_category('News')
        self.tag = create_tag('Hot')

    def test_every_post_of_the_category_gets_the_tag(self) -> None:
        posts = [
            create_post(category=self.category),
            create_post(category=self.category, status=DRAFT),
        ]
        other = create_post(category=create_category('Sport'))
        no_category = create_post()

        changed = queries.tag_category_posts(self.category.slug, self.tag.slug)

        self.assertEqual(changed, 2)
        for post in posts:
            self.assertIn(self.tag, post.tags.all())
        self.assertNotIn(self.tag, other.tags.all())
        self.assertNotIn(self.tag, no_category.tags.all())

    def test_a_post_that_has_the_tag_does_not_get_it_twice(self) -> None:
        tagged = create_post(category=self.category, tags=[self.tag])
        create_post(category=self.category)

        changed = queries.tag_category_posts(self.category.slug, self.tag.slug)

        self.assertEqual(changed, 2)  # the number of posts in the category
        self.assertEqual(tagged.tags.filter(pk=self.tag.pk).count(), 1)
        self.assertEqual(self.tag.posts.count(), 2)

    def test_running_it_again_changes_nothing(self) -> None:
        create_post(category=self.category)

        queries.tag_category_posts(self.category.slug, self.tag.slug)
        queries.tag_category_posts(self.category.slug, self.tag.slug)

        self.assertEqual(self.tag.posts.count(), 1)

    def test_other_tags_of_the_posts_are_kept(self) -> None:
        keep = create_tag('Keep')
        post = create_post(category=self.category, tags=[keep])

        queries.tag_category_posts(self.category.slug, self.tag.slug)

        self.assertCountEqual(post.tags.all(), [keep, self.tag])

    def test_category_without_posts(self) -> None:
        self.assertEqual(
            queries.tag_category_posts(self.category.slug, self.tag.slug), 0
        )
        self.assertEqual(self.tag.posts.count(), 0)

    def test_posts_are_not_saved_one_by_one(self) -> None:
        create_post(category=self.category)

        with mock.patch.object(Post, 'save', fail):
            queries.tag_category_posts(self.category.slug, self.tag.slug)

    def test_unknown_tag(self) -> None:
        with self.assertRaises(Tag.DoesNotExist):
            queries.tag_category_posts(self.category.slug, 'unknown')


class MergeCategoriesTests(TestCase):
    def setUp(self) -> None:
        self.source = create_category('Old')
        self.target = create_category('New')

    def test_posts_move_and_the_source_is_deleted(self) -> None:
        moved = [
            create_post(category=self.source),
            create_post(category=self.source, status=DRAFT),
        ]
        stays = create_post(category=self.target)
        other = create_post(category=create_category('Other'))

        count = queries.merge_categories(self.source.slug, self.target.slug)

        self.assertEqual(count, 2)
        self.assertFalse(Category.objects.filter(pk=self.source.pk).exists())
        for post in moved:
            post.refresh_from_db()
            self.assertEqual(post.category, self.target)
        stays.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual(stays.category, self.target)
        self.assertNotEqual(other.category, self.target)

    def test_posts_do_not_lose_their_category(self) -> None:
        # on_delete=SET_NULL: deleting first would leave posts without one.
        create_post(category=self.source)

        queries.merge_categories(self.source.slug, self.target.slug)

        self.assertFalse(Post.objects.filter(category__isnull=True).exists())

    def test_an_empty_source_is_just_deleted(self) -> None:
        self.assertEqual(
            queries.merge_categories(self.source.slug, self.target.slug), 0
        )
        self.assertFalse(Category.objects.filter(pk=self.source.pk).exists())

    def test_a_second_run_finds_nothing_and_does_not_fail(self) -> None:
        create_post(category=self.source)
        queries.merge_categories(self.source.slug, self.target.slug)

        self.assertEqual(
            queries.merge_categories(self.source.slug, self.target.slug), 0
        )

    def test_unknown_target_changes_nothing(self) -> None:
        post = create_post(category=self.source)

        with self.assertRaises(Category.DoesNotExist):
            queries.merge_categories(self.source.slug, 'unknown')

        post.refresh_from_db()
        self.assertEqual(post.category, self.source)
        self.assertTrue(Category.objects.filter(pk=self.source.pk).exists())

    def test_a_category_cannot_be_merged_into_itself(self) -> None:
        post = create_post(category=self.source)

        with self.assertRaises(ValueError):
            queries.merge_categories(self.source.slug, self.source.slug)

        post.refresh_from_db()
        self.assertEqual(post.category, self.source)

    def test_posts_are_not_saved_one_by_one(self) -> None:
        create_post(category=self.source)

        with mock.patch.object(Post, 'save', fail):
            queries.merge_categories(self.source.slug, self.target.slug)


class DeleteInactiveUsersCommentsTests(TestCase):
    def test_comments_of_inactive_users_are_deleted(self) -> None:
        inactive = create_user(is_active=False)
        active = create_user()
        post = create_post()
        for _ in range(3):
            create_comment(post=post, author=inactive)
        kept = create_comment(post=post, author=active)

        deleted = queries.delete_inactive_users_comments()

        self.assertEqual(deleted, 3)
        self.assertEqual(list(Comment.objects.all()), [kept])

    def test_only_comments_are_deleted(self) -> None:
        inactive = create_user(is_active=False)
        post = create_post(author=inactive)
        create_comment(post=post, author=inactive)

        queries.delete_inactive_users_comments()

        self.assertTrue(Post.objects.filter(pk=post.pk).exists())
        self.assertTrue(
            inactive.__class__.objects.filter(pk=inactive.pk).exists()
        )

    def test_nothing_to_delete(self) -> None:
        create_comment()

        self.assertEqual(queries.delete_inactive_users_comments(), 0)
        self.assertEqual(Comment.objects.count(), 1)

    def test_uses_a_single_delete_query(self) -> None:
        inactive = create_user(is_active=False)
        post = create_post()
        for _ in range(5):
            create_comment(post=post, author=inactive)

        with self.assertNumQueries(1):
            self.assertEqual(queries.delete_inactive_users_comments(), 5)
