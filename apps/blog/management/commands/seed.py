import random
import time
from datetime import datetime, timedelta
from typing import Any

from faker import Faker

from django.contrib.auth.hashers import make_password
from django.core.management.base import (
    BaseCommand,
    CommandError,
    CommandParser,
)
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from apps.auths.models import User
from apps.blog.constants import (
    CATEGORY_NAMES,
    DEFAULT_COMMENTS,
    DEFAULT_POSTS,
    DEFAULT_USERS,
    EDITED_POST_RATIO,
    FALLBACK_SLUG,
    INACTIVE_USER_RATIO,
    MAX_BODY_PARAGRAPHS,
    MAX_COMMENT_SENTENCES,
    MAX_EDIT_DELAY_DAYS,
    MAX_TAGS_PER_POST,
    MIN_BODY_PARAGRAPHS,
    MIN_COMMENT_SENTENCES,
    MIN_EDIT_DELAY_DAYS,
    NO_CATEGORY_POST_RATIO,
    PUBLISHED_POST_RATIO,
    SEED_BATCH_SIZE,
    SEED_EMAIL_DOMAIN,
    SEED_NEGATIVE_ERROR,
    SEED_NO_PUBLISHED_POSTS_ERROR,
    SEED_NO_USERS_ERROR,
    SEED_PASSWORD,
    SEED_PERIOD_DAYS,
    SLUG_MAX_LENGTH,
    SLUG_SUFFIX_START,
    STAFF_USER_RATIO,
    TAG_NAMES,
    TITLE_WORDS,
)
from apps.blog.models import Category, Comment, Post, Tag


def build_unique_slug(text: str, used_slugs: set[str]) -> str:
    """Return a slug for ``text`` that is not in ``used_slugs``.

    Duplicates get a numeric suffix (my-post, my-post-2, ...). The slug is
    cut so that it always fits into ``SLUG_MAX_LENGTH``. The result is added
    to ``used_slugs``.
    """
    base = slugify(text)[:SLUG_MAX_LENGTH].strip('-') or FALLBACK_SLUG
    slug = base
    number = SLUG_SUFFIX_START
    while slug in used_slugs:
        suffix = f'-{number}'
        slug = f'{base[: SLUG_MAX_LENGTH - len(suffix)]}{suffix}'
        number += 1
    used_slugs.add(slug)
    return slug


def count_by_ratio(total: int, ratio: float) -> int:
    """Number of items out of ``total`` that match ``ratio``."""
    return round(total * ratio)


def random_moment(start: datetime, end: datetime) -> datetime:
    """A random moment from ``start`` to ``end`` (whole seconds)."""
    seconds = int((end - start).total_seconds())
    return start + timedelta(seconds=random.randint(0, seconds))


def random_edit_moment(created_at: datetime, now: datetime) -> datetime:
    """When a post was edited: 1-30 days after creation, never after now."""
    earliest = created_at + timedelta(days=MIN_EDIT_DELAY_DAYS)
    latest = created_at + timedelta(days=MAX_EDIT_DELAY_DAYS)
    return min(random_moment(earliest, latest), now)


class Command(BaseCommand):
    help = 'Fill the database with fake data.'

    fake: Faker

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            '--users',
            type=int,
            default=DEFAULT_USERS,
            help='Number of users to create',
        )
        parser.add_argument(
            '--posts',
            type=int,
            default=DEFAULT_POSTS,
            help='Number of posts to create',
        )
        parser.add_argument(
            '--comments',
            type=int,
            default=DEFAULT_COMMENTS,
            help='Number of comments to create',
        )
        parser.add_argument(
            '--clear',
            action='store_true',
            help='Delete existing data before seeding',
        )

    def handle(self, *args: Any, **options: Any) -> None:
        users_count: int = options['users']
        posts_count: int = options['posts']
        comments_count: int = options['comments']
        clear: bool = options['clear']

        for option, value in (
            ('users', users_count),
            ('posts', posts_count),
            ('comments', comments_count),
        ):
            if value < 0:
                raise CommandError(
                    SEED_NEGATIVE_ERROR.format(option=option, value=value)
                )

        started = time.perf_counter()
        now = timezone.now()  # one "now" for every date of this run
        self.fake = Faker()

        # One transaction: if a check below fails, --clear is rolled back too.
        with transaction.atomic():
            if clear:
                self._clear()
            created = {
                'Users': self._create_users(users_count),
                'Categories': self._create_categories(),
                'Tags': self._create_tags(),
            }
            user_ids = list(User.objects.values_list('id', flat=True))
            if (posts_count or comments_count) and not user_ids:
                raise CommandError(SEED_NO_USERS_ERROR)
            posts = self._create_posts(posts_count, user_ids, now)
            created['Posts'] = len(posts)
            created['Comments'] = self._create_comments(
                comments_count, user_ids, posts, now
            )

        # Printed after the commit: a failed run is rolled back entirely.
        if clear:
            self.stdout.write(
                self.style.WARNING(
                    'Existing data deleted (superusers were kept).'
                )
            )
        self._write_summary(created, time.perf_counter() - started)

    # -- clearing -----------------------------------------------------------

    def _clear(self) -> None:
        """Delete blog data and all users except superusers."""
        Comment.objects.all().delete()
        Post.objects.all().delete()
        Tag.objects.all().delete()
        Category.objects.all().delete()
        User.objects.filter(is_superuser=False).delete()

    # -- users --------------------------------------------------------------

    def _create_users(self, count: int) -> int:
        if not count:
            return 0
        used_emails = set(User.objects.values_list('email', flat=True))
        password = make_password(SEED_PASSWORD)  # hash once, reuse for all
        staff_count = count_by_ratio(count, STAFF_USER_RATIO)
        inactive_count = count_by_ratio(count, INACTIVE_USER_RATIO)

        users: list[User] = []
        for index in range(count):
            first_name = self.fake.first_name()
            last_name = self.fake.last_name()
            is_staff = index < staff_count
            is_inactive = staff_count <= index < staff_count + inactive_count
            users.append(
                User(
                    email=self._unique_email(
                        first_name, last_name, used_emails
                    ),
                    first_name=first_name,
                    last_name=last_name,
                    password=password,
                    is_staff=is_staff,
                    is_active=not is_inactive,
                )
            )
        User.objects.bulk_create(users, batch_size=SEED_BATCH_SIZE)
        return len(users)

    @staticmethod
    def _unique_email(
        first_name: str, last_name: str, used_emails: set[str]
    ) -> str:
        local_part = f'{slugify(first_name)}.{slugify(last_name)}'
        email = f'{local_part}@{SEED_EMAIL_DOMAIN}'
        number = SLUG_SUFFIX_START
        while email in used_emails:
            email = f'{local_part}{number}@{SEED_EMAIL_DOMAIN}'
            number += 1
        used_emails.add(email)
        return email

    # -- categories and tags ------------------------------------------------

    def _create_categories(self) -> int:
        return self._create_named(Category, CATEGORY_NAMES)

    def _create_tags(self) -> int:
        return self._create_named(Tag, TAG_NAMES)

    @staticmethod
    def _create_named(
        model: type[Category] | type[Tag], names: list[str]
    ) -> int:
        """Create the missing Category/Tag rows; skip existing ones."""
        used_names = set(model.objects.values_list('name', flat=True))
        used_slugs = set(model.objects.values_list('slug', flat=True))
        new_objects = []
        for name in names:
            slug = slugify(name)
            if name in used_names or slug in used_slugs:
                continue
            used_names.add(name)
            used_slugs.add(slug)
            new_objects.append(model(name=name, slug=slug))
        model.objects.bulk_create(new_objects)
        return len(new_objects)

    # -- posts --------------------------------------------------------------

    def _create_posts(
        self, count: int, user_ids: list[int], now: datetime
    ) -> list[Post]:
        """Create the posts and return them (with ids and real dates)."""
        if not count:
            return []
        category_ids = list(Category.objects.values_list('id', flat=True))
        tag_ids = list(Tag.objects.values_list('id', flat=True))
        used_slugs = set(Post.objects.values_list('slug', flat=True))

        published_count = count_by_ratio(count, PUBLISHED_POST_RATIO)
        statuses = [Post.Status.PUBLISHED] * published_count + [
            Post.Status.DRAFT
        ] * (count - published_count)
        random.shuffle(statuses)

        no_category_count = count_by_ratio(count, NO_CATEGORY_POST_RATIO)
        has_category = [False] * no_category_count + [True] * (
            count - no_category_count
        )
        random.shuffle(has_category)

        edited_count = count_by_ratio(count, EDITED_POST_RATIO)
        is_edited = [True] * edited_count + [False] * (count - edited_count)
        random.shuffle(is_edited)

        posts: list[Post] = []
        for status, with_category in zip(statuses, has_category, strict=True):
            title = self.fake.sentence(nb_words=TITLE_WORDS).rstrip('.')
            paragraphs = self.fake.paragraphs(
                nb=random.randint(MIN_BODY_PARAGRAPHS, MAX_BODY_PARAGRAPHS)
            )
            posts.append(
                Post(
                    author_id=random.choice(user_ids),
                    title=title,
                    slug=build_unique_slug(title, used_slugs),
                    body='\n\n'.join(paragraphs),
                    category_id=(
                        random.choice(category_ids)
                        if with_category and category_ids
                        else None
                    ),
                    status=status,
                )
            )
        # bulk_create does not call save(), so slugs are set above.
        Post.objects.bulk_create(posts, batch_size=SEED_BATCH_SIZE)
        self._set_post_dates(posts, is_edited, now)

        for post in posts:  # posts already have ids after bulk_create
            tags_count = random.randint(
                0, min(MAX_TAGS_PER_POST, len(tag_ids))
            )
            post.tags.set(random.sample(tag_ids, tags_count))
        return posts

    @staticmethod
    def _set_post_dates(
        posts: list[Post], is_edited: list[bool], now: datetime
    ) -> None:
        """Spread the posts over the last year with one ``bulk_update``.

        ``auto_now_add`` and ``auto_now`` overwrite the dates in
        ``bulk_create``, but ``bulk_update`` does not call ``save()`` and
        keeps the values. Without an edit ``updated_at`` must be exactly
        ``created_at`` (``bulk_create`` makes it a few microseconds later).
        """
        year_ago = now - timedelta(days=SEED_PERIOD_DAYS)
        for post, edited in zip(posts, is_edited, strict=True):
            post.created_at = random_moment(year_ago, now)
            post.updated_at = (
                random_edit_moment(post.created_at, now)
                if edited
                else post.created_at
            )
        Post.objects.bulk_update(
            posts, ['created_at', 'updated_at'], batch_size=SEED_BATCH_SIZE
        )

    # -- comments -----------------------------------------------------------

    def _create_comments(
        self,
        count: int,
        user_ids: list[int],
        new_posts: list[Post],
        now: datetime,
    ) -> int:
        if not count:
            return 0
        # The posts of this run are still in memory: no query is needed.
        # Without new published posts (for example ``--posts 0``) comment
        # the published posts that are already in the database.
        published = [
            post for post in new_posts if post.status == Post.Status.PUBLISHED
        ]
        if not published:
            published = list(
                Post.objects.filter(status=Post.Status.PUBLISHED).only(
                    'id', 'created_at'
                )
            )
        if not published:
            raise CommandError(SEED_NO_PUBLISHED_POSTS_ERROR)

        comments = [
            Comment(
                post=random.choice(published),
                author_id=random.choice(user_ids),
                body=' '.join(
                    self.fake.sentences(
                        nb=random.randint(
                            MIN_COMMENT_SENTENCES, MAX_COMMENT_SENTENCES
                        )
                    )
                ),
            )
            for _ in range(count)
        ]
        Comment.objects.bulk_create(comments, batch_size=SEED_BATCH_SIZE)
        # A comment is written after its post and not later than now.
        for comment in comments:
            comment.created_at = random_moment(comment.post.created_at, now)
        Comment.objects.bulk_update(
            comments, ['created_at'], batch_size=SEED_BATCH_SIZE
        )
        return len(comments)

    # -- output -------------------------------------------------------------

    def _write_summary(self, created: dict[str, int], elapsed: float) -> None:
        label_width = max(len(f'{label}:') for label in created)
        count_width = max(len(str(count)) for count in created.values())
        for label, count in created.items():
            self.stdout.write(
                f'{f"{label}:":<{label_width}} {count:>{count_width}} created'
            )
        self.stdout.write(self.style.SUCCESS(f'Done in {elapsed:.2f} seconds'))
