"""Slugs of posts: ``my-post``, ``my-post-2``, ``my-post-3``, ..."""

from django.utils.text import slugify

from apps.blog.constants import (
    FALLBACK_SLUG,
    SLUG_MAX_LENGTH,
    SLUG_SUFFIX_RESERVE,
    SLUG_SUFFIX_START,
)
from apps.blog.models import Post


def base_slug(text: str) -> str:
    """``Hello, World!`` -> ``hello-world``; no letters -> ``post``."""
    return slugify(text)[:SLUG_MAX_LENGTH].strip('-') or FALLBACK_SLUG


def build_unique_slug(text: str, used_slugs: set[str]) -> str:
    """Return a slug for ``text`` that is not in ``used_slugs``.

    Duplicates get a numeric suffix (my-post, my-post-2, ...). The slug is
    cut so that it always fits into ``SLUG_MAX_LENGTH``. The result is added
    to ``used_slugs``.
    """
    base = base_slug(text)
    slug = base
    number = SLUG_SUFFIX_START
    while slug in used_slugs:
        suffix = f'-{number}'
        slug = f'{base[: SLUG_MAX_LENGTH - len(suffix)]}{suffix}'
        number += 1
    used_slugs.add(slug)
    return slug


def unique_post_slug(title: str) -> str:
    """A slug for a new post that no other post has yet.

    Only the slugs that can collide are read (they start like the new one),
    not the whole table. The prefix is shorter than the slug, because a long
    slug is cut to make room for the suffix (``-2``, ``-10``, ...).
    """
    prefix = base_slug(title)[: SLUG_MAX_LENGTH - SLUG_SUFFIX_RESERVE]
    similar = Post.objects.filter(slug__startswith=prefix)
    return build_unique_slug(
        title, set(similar.values_list('slug', flat=True))
    )
