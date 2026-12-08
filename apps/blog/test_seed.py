from datetime import timedelta
from io import StringIO
from unittest import mock

from faker import Faker

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.models import Count, F
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.auths.models import User
from apps.blog.constants import (
    CATEGORY_NAMES,
    EDITED_POST_RATIO,
    MAX_EDIT_DELAY_DAYS,
    MAX_TAGS_PER_POST,
    MIN_EDIT_DELAY_DAYS,
    NO_CATEGORY_POST_RATIO,
    PUBLISHED_POST_RATIO,
    SEED_PASSWORD,
    SEED_PERIOD_DAYS,
    SLUG_MAX_LENGTH,
    TAG_NAMES,
)
from apps.blog.management.commands import seed as seed_module
from apps.blog.management.commands.seed import (
    build_unique_slug,
    count_by_ratio,
    random_edit_moment,
    random_moment,
)
from apps.blog.models import Category, Comment, Post, Tag

FAST_HASHER = ['django.contrib.auth.hashers.MD5PasswordHasher']
USERS = 20
POSTS = 100
COMMENTS = 60
SUPERUSER_EMAIL = 'root@example.com'


def run_seed(**options: int | bool) -> str:
    """Run the seed command and return what it printed."""
    out = StringIO()
    call_command('seed', stdout=out, **options)
    return out.getvalue()


def fixed_faker(**values: str) -> Faker:
    """A real Faker whose given methods always return the given value."""
    fake = Faker()
    for method, value in values.items():
        setattr(fake, method, lambda *args, _value=value, **kwargs: _value)
    return fake


def create_superuser() -> User:
    return User.objects.create_superuser(
        SUPERUSER_EMAIL, 'pass', first_name='Root', last_name='User'
    )


@override_settings(PASSWORD_HASHERS=FAST_HASHER)
class SeedCreationTests(TestCase):
    @classmethod
    def setUpTestData(cls) -> None:
        cls.output = run_seed(users=USERS, posts=POSTS, comments=COMMENTS)

    def test_creates_requested_numbers(self) -> None:
        self.assertEqual(User.objects.count(), USERS)
        self.assertEqual(Post.objects.count(), POSTS)
        self.assertEqual(Comment.objects.count(), COMMENTS)
        self.assertEqual(Category.objects.count(), len(CATEGORY_NAMES))
        self.assertEqual(Tag.objects.count(), len(TAG_NAMES))

    def test_users_have_unique_lowercase_emails_and_names(self) -> None:
        emails = list(User.objects.values_list('email', flat=True))

        self.assertEqual(len(set(emails)), USERS)
        self.assertTrue(all(email == email.lower() for email in emails))
        self.assertFalse(User.objects.filter(first_name='').exists())
        self.assertFalse(User.objects.filter(last_name='').exists())

    def test_users_share_one_hashed_password(self) -> None:
        passwords = set(User.objects.values_list('password', flat=True))
        user = User.objects.first()

        self.assertEqual(len(passwords), 1)  # hashed once, reused
        self.assertNotIn(SEED_PASSWORD, passwords)
        self.assertTrue(user.check_password(SEED_PASSWORD))

    def test_some_users_are_inactive_and_a_few_are_staff(self) -> None:
        self.assertTrue(User.objects.filter(is_active=False).exists())
        self.assertTrue(User.objects.filter(is_staff=True).exists())
        self.assertLess(User.objects.filter(is_staff=True).count(), USERS / 2)
        self.assertFalse(
            User.objects.filter(is_staff=True, is_active=False).exists()
        )

    def test_categories_and_tags_use_real_names_and_slugs(self) -> None:
        self.assertCountEqual(
            Category.objects.values_list('name', flat=True), CATEGORY_NAMES
        )
        self.assertCountEqual(
            Tag.objects.values_list('name', flat=True), TAG_NAMES
        )
        self.assertTrue(Category.objects.filter(slug='web-development'))
        self.assertTrue(Tag.objects.filter(slug='best-practices'))

    def test_post_status_split(self) -> None:
        published = Post.objects.filter(status=Post.Status.PUBLISHED).count()

        self.assertEqual(
            published, count_by_ratio(POSTS, PUBLISHED_POST_RATIO)
        )
        self.assertEqual(
            Post.objects.filter(status=Post.Status.DRAFT).count(),
            POSTS - published,
        )

    def test_some_posts_have_no_category(self) -> None:
        self.assertEqual(
            Post.objects.filter(category=None).count(),
            count_by_ratio(POSTS, NO_CATEGORY_POST_RATIO),
        )

    def test_posts_have_zero_to_five_tags(self) -> None:
        tag_counts = set(
            Post.objects.annotate(n=Count('tags')).values_list('n', flat=True)
        )

        self.assertLessEqual(max(tag_counts), MAX_TAGS_PER_POST)
        self.assertGreater(len(tag_counts), 1)  # not all the same

    def test_posts_have_unique_slugs_that_fit_the_field(self) -> None:
        slugs = list(Post.objects.values_list('slug', flat=True))

        self.assertEqual(len(set(slugs)), POSTS)
        self.assertTrue(all(len(slug) <= SLUG_MAX_LENGTH for slug in slugs))

    def test_post_bodies_have_several_paragraphs(self) -> None:
        for body in Post.objects.values_list('body', flat=True):
            self.assertGreaterEqual(body.count('\n\n'), 2)

    def test_comments_only_on_published_posts(self) -> None:
        self.assertFalse(
            Comment.objects.filter(post__status=Post.Status.DRAFT).exists()
        )

    def test_summary_is_printed(self) -> None:
        for label, count in (
            ('Users:', USERS),
            ('Categories:', len(CATEGORY_NAMES)),
            ('Tags:', len(TAG_NAMES)),
            ('Posts:', POSTS),
            ('Comments:', COMMENTS),
        ):
            line = next(
                line for line in self.output.splitlines() if label in line
            )
            self.assertIn(f'{count} created', line)
        self.assertRegex(self.output, r'Done in \d+\.\d{2} seconds')


@override_settings(PASSWORD_HASHERS=FAST_HASHER)
class SeedDatesTests(TestCase):
    """Posts and comments are spread over the last year (Homework 3)."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.before = timezone.now()
        run_seed(users=USERS, posts=POSTS, comments=COMMENTS)
        cls.after = timezone.now()

    def test_posts_are_created_within_the_last_year(self) -> None:
        year_ago = self.before - timedelta(days=SEED_PERIOD_DAYS)

        self.assertFalse(Post.objects.filter(created_at__lt=year_ago).exists())
        self.assertFalse(
            Post.objects.filter(created_at__gt=self.after).exists()
        )

    def test_posts_are_spread_over_the_whole_year(self) -> None:
        half_year_ago = self.before - timedelta(days=SEED_PERIOD_DAYS // 2)

        self.assertTrue(
            Post.objects.filter(created_at__lt=half_year_ago).exists()
        )
        self.assertTrue(
            Post.objects.filter(created_at__gt=half_year_ago).exists()
        )
        self.assertGreater(
            Post.objects.values('created_at').distinct().count(), POSTS // 2
        )

    def test_about_thirty_percent_of_posts_were_edited(self) -> None:
        edited = Post.objects.exclude(updated_at=F('created_at')).count()

        self.assertEqual(edited, count_by_ratio(POSTS, EDITED_POST_RATIO))

    def test_posts_that_were_not_edited_keep_the_creation_date(self) -> None:
        # Without bulk_update updated_at would be a few microseconds later.
        not_edited = Post.objects.filter(updated_at=F('created_at')).count()

        self.assertEqual(
            not_edited, POSTS - count_by_ratio(POSTS, EDITED_POST_RATIO)
        )

    def test_edit_comes_1_to_30_days_after_creation_but_not_after_now(
        self,
    ) -> None:
        edited = Post.objects.exclude(updated_at=F('created_at'))

        self.assertFalse(
            edited.filter(
                updated_at__gt=F('created_at')
                + timedelta(days=MAX_EDIT_DELAY_DAYS)
            ).exists()
        )
        self.assertFalse(edited.filter(updated_at__gt=self.after).exists())
        # Posts old enough for a full day must have waited at least a day.
        old_enough = edited.filter(
            created_at__lte=self.before - timedelta(days=MIN_EDIT_DELAY_DAYS)
        )
        self.assertFalse(
            old_enough.filter(
                updated_at__lt=F('created_at')
                + timedelta(days=MIN_EDIT_DELAY_DAYS)
            ).exists()
        )

    def test_a_comment_is_never_older_than_its_post(self) -> None:
        self.assertFalse(
            Comment.objects.filter(
                created_at__lt=F('post__created_at')
            ).exists()
        )
        self.assertFalse(
            Comment.objects.filter(created_at__gt=self.after).exists()
        )

    def test_comments_have_different_dates(self) -> None:
        distinct = Comment.objects.values('created_at').distinct().count()

        self.assertGreater(distinct, COMMENTS // 2)

    def test_comments_on_existing_posts_are_not_older_than_the_post(
        self,
    ) -> None:
        run_seed(users=0, posts=0, comments=COMMENTS)

        self.assertEqual(Comment.objects.count(), COMMENTS * 2)
        self.assertFalse(
            Comment.objects.filter(
                created_at__lt=F('post__created_at')
            ).exists()
        )


class RandomMomentTests(TestCase):
    def test_moment_is_between_start_and_end(self) -> None:
        end = timezone.now()
        start = end - timedelta(days=10)

        for _ in range(50):
            self.assertTrue(start <= random_moment(start, end) <= end)

    def test_moment_of_an_empty_interval_is_the_start(self) -> None:
        moment = timezone.now()

        self.assertEqual(random_moment(moment, moment), moment)

    def test_edit_is_1_to_30_days_after_creation(self) -> None:
        now = timezone.now()
        created = now - timedelta(days=SEED_PERIOD_DAYS)

        for _ in range(50):
            delay = random_edit_moment(created, now) - created
            self.assertGreaterEqual(delay, timedelta(days=MIN_EDIT_DELAY_DAYS))
            self.assertLessEqual(delay, timedelta(days=MAX_EDIT_DELAY_DAYS))

    def test_edit_is_never_later_than_now(self) -> None:
        now = timezone.now()
        created = now - timedelta(hours=3)

        for _ in range(50):
            self.assertLessEqual(random_edit_moment(created, now), now)


@override_settings(PASSWORD_HASHERS=FAST_HASHER)
class SeedRulesTests(TestCase):
    def test_second_run_does_not_crash_and_skips_existing(self) -> None:
        run_seed(users=USERS, posts=POSTS, comments=COMMENTS)

        output = run_seed(users=USERS, posts=POSTS, comments=COMMENTS)

        self.assertEqual(User.objects.count(), USERS * 2)
        self.assertEqual(Post.objects.count(), POSTS * 2)
        self.assertEqual(Category.objects.count(), len(CATEGORY_NAMES))
        self.assertEqual(Tag.objects.count(), len(TAG_NAMES))
        self.assertRegex(output, r'Categories:\s+0 created')
        self.assertEqual(
            User.objects.values('email').distinct().count(), USERS * 2
        )
        self.assertEqual(
            Post.objects.values('slug').distinct().count(), POSTS * 2
        )

    def test_emails_stay_unique_when_names_repeat(self) -> None:
        fake = fixed_faker(first_name='John', last_name='Doe')
        with mock.patch.object(seed_module, 'Faker', return_value=fake):
            run_seed(users=3, posts=0, comments=0)
            run_seed(users=2, posts=0, comments=0)

        self.assertCountEqual(
            User.objects.values_list('email', flat=True),
            [
                'john.doe@example.com',
                'john.doe2@example.com',
                'john.doe3@example.com',
                'john.doe4@example.com',
                'john.doe5@example.com',
            ],
        )

    def test_same_titles_get_numbered_slugs(self) -> None:
        fake = fixed_faker(sentence='My post.')
        with mock.patch.object(seed_module, 'Faker', return_value=fake):
            run_seed(users=1, posts=3, comments=0)

        self.assertCountEqual(
            Post.objects.values_list('slug', flat=True),
            ['my-post', 'my-post-2', 'my-post-3'],
        )

    def test_existing_categories_and_tags_are_skipped(self) -> None:
        Category.objects.create(name='Python', slug='python')

        output = run_seed(users=0, posts=0, comments=0)

        self.assertEqual(Category.objects.filter(name='Python').count(), 1)
        self.assertIn(f'{len(CATEGORY_NAMES) - 1} created', output)

    def test_password_is_hashed_once(self) -> None:
        with mock.patch.object(
            seed_module, 'make_password', wraps=seed_module.make_password
        ) as make_password:
            run_seed(users=USERS, posts=0, comments=0)

        make_password.assert_called_once_with(SEED_PASSWORD)

    def test_objects_are_not_saved_one_by_one(self) -> None:
        def fail(*args: object, **kwargs: object) -> None:
            raise AssertionError('save() must not be called in a loop')

        with (
            mock.patch.object(User, 'save', fail),
            mock.patch.object(Post, 'save', fail),
            mock.patch.object(Comment, 'save', fail),
        ):
            run_seed(users=5, posts=10, comments=10)

        self.assertEqual(Comment.objects.count(), 10)

    def test_clear_keeps_superusers_and_removes_the_rest(self) -> None:
        superuser = create_superuser()
        regular = User.objects.create_user(
            'old@example.com', 'pass', first_name='Old', last_name='User'
        )
        old_post = Post.objects.create(
            author=regular, title='Old', slug='old', body='Old'
        )

        run_seed(clear=True, users=3, posts=0, comments=0)

        self.assertTrue(User.objects.filter(pk=superuser.pk).exists())
        self.assertFalse(User.objects.filter(pk=regular.pk).exists())
        self.assertFalse(Post.objects.filter(pk=old_post.pk).exists())
        self.assertEqual(User.objects.count(), 1 + 3)

    def test_clear_message_is_printed(self) -> None:
        self.assertIn(
            'Existing data deleted',
            run_seed(clear=True, users=1, posts=0, comments=0),
        )


class SeedErrorTests(TestCase):
    def test_negative_numbers_are_rejected(self) -> None:
        for option in ('users', 'posts', 'comments'):
            with self.subTest(option=option):
                with self.assertRaisesMessage(
                    CommandError, f'--{option} must not be negative (got -1)'
                ):
                    run_seed(**{option: -1})

    def test_posts_without_users_are_rejected(self) -> None:
        with self.assertRaisesMessage(CommandError, 'there are no users'):
            run_seed(users=0, posts=5, comments=0)

        self.assertEqual(Post.objects.count(), 0)

    def test_comments_without_users_are_rejected(self) -> None:
        with self.assertRaisesMessage(CommandError, 'there are no users'):
            run_seed(users=0, posts=0, comments=5)

    def test_comments_without_published_posts_are_rejected(self) -> None:
        with self.assertRaisesMessage(
            CommandError, 'there are no published posts'
        ):
            run_seed(users=3, posts=0, comments=5)

    def test_comments_use_published_posts_that_already_exist(self) -> None:
        with override_settings(PASSWORD_HASHERS=FAST_HASHER):
            run_seed(users=3, posts=5, comments=0)
            run_seed(users=0, posts=0, comments=7)

        self.assertEqual(Comment.objects.count(), 7)

    def test_nothing_to_create_is_fine(self) -> None:
        output = run_seed(users=0, posts=0, comments=0)

        self.assertRegex(output, r'Users:\s+0 created')

    @override_settings(PASSWORD_HASHERS=FAST_HASHER)
    def test_clear_is_rolled_back_when_a_check_fails(self) -> None:
        regular = User.objects.create_user(
            'keep@example.com', 'pass', first_name='Keep', last_name='Me'
        )
        Post.objects.create(author=regular, title='Keep', slug='k', body='b')

        # After --clear no published post is left, so comments must fail.
        with self.assertRaises(CommandError):
            run_seed(clear=True, users=2, posts=0, comments=5)

        self.assertTrue(User.objects.filter(pk=regular.pk).exists())
        self.assertTrue(Post.objects.filter(slug='k').exists())


class BuildUniqueSlugTests(TestCase):
    def test_unique_title_is_slugified(self) -> None:
        used: set[str] = set()

        self.assertEqual(
            build_unique_slug('Hello, World!', used), 'hello-world'
        )
        self.assertEqual(used, {'hello-world'})

    def test_duplicates_get_numeric_suffix(self) -> None:
        used = {'my-post'}

        self.assertEqual(build_unique_slug('My post', used), 'my-post-2')
        self.assertEqual(build_unique_slug('My post', used), 'my-post-3')

    def test_long_titles_are_cut_and_stay_unique(self) -> None:
        title = 'word ' * 40
        used: set[str] = set()

        first = build_unique_slug(title, used)
        second = build_unique_slug(title, used)

        self.assertLessEqual(len(first), SLUG_MAX_LENGTH)
        self.assertLessEqual(len(second), SLUG_MAX_LENGTH)
        self.assertNotEqual(first, second)
        self.assertTrue(second.endswith('-2'))

    def test_title_without_slug_characters_uses_fallback(self) -> None:
        self.assertEqual(build_unique_slug('!!!', set()), 'post')
