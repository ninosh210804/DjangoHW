"""Callbacks used by the Unfold admin settings.

This module is imported by ``settings/base.py`` (for the tab links), so it
must not import models at module level: the app registry is not ready yet.
Models are imported inside the functions that need them.
"""

from django.http import HttpRequest
from django.urls import reverse
from django.utils.http import urlencode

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


# --- Tabs above the post list (links are functions of the request: a
# --- reverse_lazy(...) + "?..." expression would crash on startup) -------

STATUS_FILTER_PARAM = 'status__exact'  # query string of the status filter


def posts_all_link(request: HttpRequest) -> str:
    return reverse('admin:blog_post_changelist')


def posts_published_link(request: HttpRequest) -> str:
    from apps.blog.models import Post

    query = urlencode({STATUS_FILTER_PARAM: Post.Status.PUBLISHED})
    return f'{posts_all_link(request)}?{query}'


def posts_drafts_link(request: HttpRequest) -> str:
    from apps.blog.models import Post

    query = urlencode({STATUS_FILTER_PARAM: Post.Status.DRAFT})
    return f'{posts_all_link(request)}?{query}'
