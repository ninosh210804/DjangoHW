"""The 50 ORM queries of Homework 3.

Run them with ``python manage.py queries`` (see the README). Every function
returns a lazy ``QuerySet`` or a plain value; the database does the work.
"""

from typing import Any

from django.db.models import QuerySet

from apps.auths.models import User
from apps.blog.constants import (
    NEWEST_FIRST,
    NEWEST_POSTS_LIMIT,
    POSTS_PER_PAGE,
)
from apps.blog.models import Category, Post

# --- Level 1: first queries -------------------------------------------------


def categories_by_name() -> QuerySet[Category]:
    """All categories, sorted by name A -> Z."""
    return Category.objects.order_by('name')


def published_posts() -> QuerySet[Post]:
    """Published posts, newest first."""
    return Post.objects.filter(status=Post.Status.PUBLISHED).order_by(
        *NEWEST_FIRST
    )


def newest_published_posts() -> QuerySet[Post]:
    """The newest published posts (LIMIT)."""
    return published_posts()[:NEWEST_POSTS_LIMIT]


def post_by_slug(slug: str) -> Post | None:
    """The post with this slug, or ``None`` when there is no such post."""
    return Post.objects.filter(slug=slug).first()


def active_users_count() -> int:
    """Number of active users; staff users are not counted."""
    return User.objects.filter(is_active=True, is_staff=False).count()


def has_drafts() -> bool:
    """Is there at least one draft post?"""
    return Post.objects.filter(status=Post.Status.DRAFT).exists()


def published_posts_page(page: int) -> QuerySet[Post]:
    """One page of published posts, newest first (page 1 is the first)."""
    if page < 1:
        raise ValueError(f'The page number starts at 1, got {page}.')
    start = (page - 1) * POSTS_PER_PAGE
    return published_posts()[start : start + POSTS_PER_PAGE]


QUERIES: dict[int, Any] = {
    1: categories_by_name,
    2: published_posts,
    3: newest_published_posts,
    4: post_by_slug,
    5: active_users_count,
    6: has_drafts,
    7: published_posts_page,
}
