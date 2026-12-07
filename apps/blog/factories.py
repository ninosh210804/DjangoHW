"""Small helpers that create model instances for the tests."""

from itertools import count

from django.test import Client

from apps.auths.models import User
from apps.blog.models import Category, Comment, Post, Tag

PASSWORD = 'S3cret-pass!'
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
) -> Post:
    number = next(_counter)
    return Post.objects.create(
        author=author or create_user(),
        category=category,
        status=status,
        title=title or f'Post number {number}',
        slug=f'post-{number}',
        body=f'Body of post {number}',
    )


def create_comment(
    post: Post | None = None,
    author: User | None = None,
    body: str = 'A comment',
) -> Comment:
    return Comment.objects.create(
        post=post or create_post(),
        author=author or create_user(),
        body=body,
    )
