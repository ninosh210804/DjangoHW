"""Small helpers that create model instances for the tests."""

from datetime import datetime
from itertools import count

from django.db.models import Model
from django.test import Client

from apps.auths.models import User
from apps.blog.models import Category, Comment, Post, Tag

PASSWORD = 'S3cret-pass!'
# Tests keep the cache in memory: they do not need a running Redis.
LOCAL_CACHES = {
    'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'},
}
_counter = count(1)


def create_user(
    email: str | None = None,
    password: str | None = None,
    **extra_fields: bool,
) -> User:
    """Create a user. Without a password it is unusable, which is much
    faster than hashing one (tests log in with ``force_login``)."""
    number = next(_counter)
    return User.objects.create_user(
        email or f'user{number}@example.com',
        password,
        first_name=f'First{number}',
        last_name=f'Last{number}',
        **extra_fields,
    )


def create_superuser() -> User:
    number = next(_counter)
    return User.objects.create_superuser(
        f'root{number}@example.com',
        None,
        first_name='Root',
        last_name='User',
    )


def login_superuser(client: Client) -> User:
    user = create_superuser()
    client.force_login(user)
    return user


def set_dates(instance: Model, **dates: datetime) -> None:
    """Set ``created_at`` / ``updated_at`` of a saved object.

    ``auto_now_add`` and ``auto_now`` overwrite the dates when an object is
    created, but ``update()`` keeps them.
    """
    type(instance).objects.filter(pk=instance.pk).update(**dates)
    for name, value in dates.items():
        setattr(instance, name, value)


def create_category(name: str | None = None) -> Category:
    number = next(_counter)
    name = name or f'Category {number}'
    return Category.objects.create(name=name, slug=f'category-{number}')


def create_tag(name: str | None = None) -> Tag:
    number = next(_counter)
    name = name or f'Tag {number}'
    return Tag.objects.create(name=name, slug=f'tag-{number}')


def create_post(
    author: User | None = None,
    category: Category | None = None,
    status: str = Post.Status.PUBLISHED,
    title: str | None = None,
    body: str | None = None,
    tags: list[Tag] | None = None,
    created_at: datetime | None = None,
    updated_at: datetime | None = None,
) -> Post:
    """Create a post. Without ``updated_at`` it equals ``created_at``."""
    number = next(_counter)
    post = Post.objects.create(
        author=author or create_user(),
        category=category,
        status=status,
        title=title or f'Post number {number}',
        slug=f'post-{number}',
        body=body or f'Body of post {number}',
    )
    if tags:
        post.tags.set(tags)
    if created_at is not None:
        set_dates(
            post, created_at=created_at, updated_at=updated_at or created_at
        )
    elif updated_at is not None:
        set_dates(post, updated_at=updated_at)
    return post


def create_comment(
    post: Post | None = None,
    author: User | None = None,
    body: str = 'A comment',
    created_at: datetime | None = None,
) -> Comment:
    comment = Comment.objects.create(
        post=post or create_post(),
        author=author or create_user(),
        body=body,
    )
    if created_at is not None:
        set_dates(comment, created_at=created_at)
    return comment
