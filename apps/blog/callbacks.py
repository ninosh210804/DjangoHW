"""Callbacks used by the Unfold admin settings.

This module is imported by ``settings/base.py`` (for the tab links), so it
must not import models at module level: the app registry is not ready yet.
Models are imported inside the functions that need them.
"""

from django.http import HttpRequest

from settings.conf import ENV_ID, ENV_LOCAL, ENV_PROD

# BLOG_ENV_ID -> (badge text, Unfold label variant)
ENVIRONMENT_BADGES = {
    ENV_LOCAL: ('Local', 'warning'),  # orange
    ENV_PROD: ('Production', 'danger'),  # red
}


def environment_callback(request: HttpRequest) -> list[str]:
    """Badge in the header: Local (orange) or Production (red)."""
    label, variant = ENVIRONMENT_BADGES.get(
        ENV_ID, ENVIRONMENT_BADGES[ENV_LOCAL]
    )
    return [label, variant]


def drafts_badge(request: HttpRequest) -> str:
    """Number of draft posts for the "Posts" sidebar item."""
    from apps.blog.models import Post

    return str(Post.objects.filter(status=Post.Status.DRAFT).count())


def superuser_only(request: HttpRequest) -> bool:
    """Sidebar permission: show the item to superusers only."""
    return request.user.is_superuser
