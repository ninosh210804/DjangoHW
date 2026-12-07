"""Callbacks used by the Unfold admin settings.

This module is imported by ``settings/base.py`` (for the tab links), so it
must not import models at module level: the app registry is not ready yet.
Models are imported inside the functions that need them.
"""

import json

from django.http import HttpRequest
from django.urls import reverse
from django.utils.http import urlencode

from apps.blog.constants import (
    CHART_BAR_MAX_THICKNESS,
    CHART_BAR_RADIUS,
    CHART_HEIGHT,
    PERCENT_TOTAL,
    TOP_AUTHORS_LIMIT,
    UNCATEGORIZED_LABEL,
)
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


# --- Dashboard (UNFOLD["DASHBOARD_CALLBACK"]) -----------------------------


def percent(part: int, whole: int) -> int:
    """Share of ``part`` in ``whole`` as a whole number of percent."""
    return round(part * PERCENT_TOTAL / whole) if whole else 0


def dashboard_callback(
    request: HttpRequest, context: dict[str, object]
) -> dict[str, object]:
    """Add the data of the admin home page to the template context.

    Everything is counted in the database (a handful of queries), nothing is
    counted by looping over objects in Python.
    """
    from django.db.models import Count, Q
    from django.utils.html import format_html

    from apps.auths.models import User
    from apps.blog.models import Category, Comment, Post

    # One query for the post numbers.
    totals = Post.objects.aggregate(
        published=Count('id', filter=Q(status=Post.Status.PUBLISHED)),
        drafts=Count('id', filter=Q(status=Post.Status.DRAFT)),
        uncategorized=Count('id', filter=Q(category__isnull=True)),
    )
    published, drafts = totals['published'], totals['drafts']

    # Cards: total users, published posts, drafts, comments.
    context['dashboard_cards'] = [
        {
            'title': 'Users',
            'value': User.objects.count(),
            'icon': 'group',
            'href': reverse('admin:auths_user_changelist'),
        },
        {
            'title': 'Published posts',
            'value': published,
            'icon': 'article',
            'href': posts_published_link(request),
        },
        {
            'title': 'Drafts',
            'value': drafts,
            'icon': 'edit_note',
            'href': posts_drafts_link(request),
        },
        {
            'title': 'Comments',
            'value': Comment.objects.count(),
            'icon': 'forum',
            'href': reverse('admin:blog_comment_changelist'),
        },
    ]

    # Bar chart (Chart.js format): posts per category.
    per_category = list(
        Category.objects.annotate(posts_count=Count('posts'))
        .order_by('-posts_count', 'name')
        .values_list('name', 'posts_count')
    )
    if totals['uncategorized']:
        per_category.append((UNCATEGORIZED_LABEL, totals['uncategorized']))
    context['posts_chart'] = json.dumps(
        {
            'labels': [name for name, _ in per_category],
            'datasets': [
                {
                    'label': 'Posts',
                    'data': [number for _, number in per_category],
                    'backgroundColor': 'var(--color-primary-600)',
                    'borderRadius': CHART_BAR_RADIUS,
                    'maxBarThickness': CHART_BAR_MAX_THICKNESS,
                }
            ],
        }
    )
    context['chart_height'] = CHART_HEIGHT

    # Table: top authors by number of posts.
    top_authors = (
        User.objects.annotate(posts_count=Count('posts'))
        .filter(posts_count__gt=0)
        .order_by('-posts_count', 'email')[:TOP_AUTHORS_LIMIT]
    )
    context['top_authors'] = {
        'headers': ['Author', 'Email', 'Posts'],
        'rows': [
            [
                format_html(
                    '<a href="{}" class="text-primary-600 '
                    'dark:text-primary-500">{}</a>',
                    reverse('admin:auths_user_change', args=[user.pk]),
                    f'{user.first_name} {user.last_name}'.strip(),
                ),
                user.email,
                user.posts_count,
            ]
            for user in top_authors
        ],
    }

    # Progress bars: share of published and draft posts. The draft share is
    # the remainder, so the two always add up to exactly 100%.
    total_posts = published + drafts
    published_share = percent(published, total_posts)
    drafts_share = PERCENT_TOTAL - published_share if total_posts else 0
    context['status_progress'] = [
        {
            'title': 'Published',
            'value': published_share,
            'description': f'{published_share}%',
        },
        {
            'title': 'Drafts',
            'value': drafts_share,
            'description': f'{drafts_share}%',
        },
    ]
    return context
