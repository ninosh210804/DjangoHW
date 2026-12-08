"""The 50 ORM queries of Homework 3.

Run them with ``python manage.py queries`` (see the README). Every function
returns a lazy ``QuerySet`` or a plain value; the database does the work.
"""

from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from django.db import transaction
from django.db.models import (
    Avg,
    Case,
    Count,
    Exists,
    F,
    Max,
    Min,
    OuterRef,
    Prefetch,
    Q,
    QuerySet,
    Subquery,
    Value,
    When,
)
from django.db.models.functions import Coalesce, Concat, TruncMonth
from django.utils import timezone
from django.utils.text import slugify

from apps.auths.models import User
from apps.blog.constants import (
    AVERAGE_DIGITS,
    EDITED_AFTER,
    FEED_SEPARATOR,
    NEWEST_FIRST,
    NEWEST_POSTS_LIMIT,
    NEWEST_POSTS_WITH_TAGS_SIZE,
    POPULARITY_HOT,
    POPULARITY_HOT_COMMENTS,
    POPULARITY_NORMAL,
    POPULARITY_NORMAL_COMMENTS,
    POPULARITY_QUIET,
    POSTS_PER_PAGE,
    PUBLISHED_FEED_SIZE,
    TAGS_SEPARATOR,
    TOP_AUTHORS_COUNT,
    UNCATEGORIZED_NAME,
)
from apps.blog.models import Category, Comment, Post, Tag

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


# --- Level 2: field lookups -------------------------------------------------


def posts_with_word_in_title(word: str) -> QuerySet[Post]:
    """Posts whose title contains ``word`` (letter case does not matter)."""
    return Post.objects.filter(title__icontains=word)


def users_with_email_domain(domain: str) -> QuerySet[User]:
    """Users whose email ends with ``@`` + ``domain``."""
    return User.objects.filter(email__iendswith=f'@{domain}')


def posts_without_category() -> QuerySet[Post]:
    """Posts that have no category."""
    return Post.objects.filter(category__isnull=True)


def categories_by_slugs(slugs: list[str]) -> QuerySet[Category]:
    """Categories whose slug is in ``slugs``."""
    return Category.objects.filter(slug__in=slugs)


def posts_in_month(year: int, month: int) -> QuerySet[Post]:
    """Posts created in this month of this year."""
    return Post.objects.filter(created_at__year=year, created_at__month=month)


def posts_last_days(days: int) -> QuerySet[Post]:
    """Posts created in the last ``days`` days."""
    since = timezone.now() - timedelta(days=days)
    return Post.objects.filter(created_at__gte=since)


def posts_between(start: date, end: date) -> QuerySet[Post]:
    """Posts created from ``start`` to ``end``, both days included.

    ``created_at__range=(start, end)`` would turn ``end`` into midnight and
    lose the posts written later that day, so the date part is compared.
    """
    return Post.objects.filter(created_at__date__range=(start, end))


# --- Level 3: queries across relations --------------------------------------


def author_published_posts(email: str) -> QuerySet[Post]:
    """Published posts of the author with this email (any letter case)."""
    return Post.objects.filter(
        author__email__iexact=email, status=Post.Status.PUBLISHED
    )


def posts_with_tag(tag_slug: str) -> QuerySet[Post]:
    """Posts that have the tag with this slug."""
    return Post.objects.filter(tags__slug=tag_slug)


def comments_in_category(category_slug: str) -> QuerySet[Comment]:
    """Comments on the posts of the category with this slug."""
    return Comment.objects.filter(post__category__slug=category_slug)


def users_with_published_posts() -> QuerySet[User]:
    """Users with at least one published post, every user once.

    The join repeats a user once for every published post, so ``distinct()``
    removes the copies.
    """
    return User.objects.filter(posts__status=Post.Status.PUBLISHED).distinct()


def posts_without_tags() -> QuerySet[Post]:
    """Posts that have no tags."""
    return Post.objects.filter(tags__isnull=True)


def users_without_comments() -> QuerySet[User]:
    """Users who have never written a comment."""
    return User.objects.filter(comments__isnull=True)


def posts_with_both_tags(first_slug: str, second_slug: str) -> QuerySet[Post]:
    """Posts that have both tags.

    Two ``filter()`` calls make two joins, so each tag is checked on its own.
    One ``filter(tags__slug__in=[...])`` would mean "one tag or the other",
    and two conditions in one ``filter()`` would need one tag with two slugs.
    """
    return Post.objects.filter(tags__slug=first_slug).filter(
        tags__slug=second_slug
    )


# --- Level 4: Q and F -------------------------------------------------------


def search_posts(text: str) -> QuerySet[Post]:
    """Posts with ``text`` in the title or in the body (any letter case)."""
    return Post.objects.filter(
        Q(title__icontains=text) | Q(body__icontains=text)
    )


def published_posts_missing_info() -> QuerySet[Post]:
    """Published posts without a category or without tags, each once.

    The join to the tags repeats a post once for each of its tags, so
    ``distinct()`` is needed.
    """
    return Post.objects.filter(
        Q(category__isnull=True) | Q(tags__isnull=True),
        status=Post.Status.PUBLISHED,
    ).distinct()


def edited_posts() -> QuerySet[Post]:
    """Posts edited more than an hour after they were created."""
    return Post.objects.filter(updated_at__gt=F('created_at') + EDITED_AFTER)


def comments_by_post_author() -> QuerySet[Comment]:
    """Comments that the author of the post wrote under their own post."""
    return Comment.objects.filter(author=F('post__author'))


def comments_before_post() -> QuerySet[Comment]:
    """Comments created before their post (empty with correct seed dates)."""
    return Comment.objects.filter(created_at__lt=F('post__created_at'))


# --- Level 5: values and values_list ----------------------------------------


def published_authors_emails() -> list[str]:
    """Emails of the authors of published posts: unique, sorted A -> Z."""
    emails = (
        User.objects.filter(posts__status=Post.Status.PUBLISHED)
        .values_list('email', flat=True)
        .distinct()
        .order_by('email')
    )
    return list(emails)


def published_posts_overview() -> list[dict[str, Any]]:
    """For each published post: ``title``, ``author_email``, category name.

    A post without a category gets "Uncategorized" (``Coalesce`` takes the
    first value that is not NULL).
    """
    posts = (
        Post.objects.filter(status=Post.Status.PUBLISHED)
        .order_by(*NEWEST_FIRST)
        .values(
            'title',
            author_email=F('author__email'),
            category_name=Coalesce(
                'category__name', Value(UNCATEGORIZED_NAME)
            ),
        )
    )
    return list(posts)


# --- Level 6: aggregate -----------------------------------------------------


def posts_stats() -> dict[str, Any]:
    """Number of posts (all, published, drafts) and the first/last post date.

    One ``aggregate()`` call is one SQL query, however many values it makes.
    """
    return Post.objects.aggregate(
        total=Count('id'),
        published=Count('id', filter=Q(status=Post.Status.PUBLISHED)),
        drafts=Count('id', filter=Q(status=Post.Status.DRAFT)),
        first_post_at=Min('created_at'),
        last_post_at=Max('created_at'),
    )


def average_comments_per_post() -> float:
    """Average number of comments of a published post (0 comments count).

    First every post gets its number of comments (``annotate``), then the
    database averages those numbers; both steps are one SQL query.
    """
    result = (
        Post.objects.filter(status=Post.Status.PUBLISHED)
        .annotate(comment_count=Count('comments'))
        .aggregate(average=Avg('comment_count', default=0.0))
    )
    return round(result['average'], AVERAGE_DIGITS)


# --- Level 7: annotate ------------------------------------------------------


def categories_with_post_count() -> QuerySet[Category]:
    """Every category with ``post_count``: most posts first, then by name."""
    return Category.objects.annotate(post_count=Count('posts')).order_by(
        '-post_count', 'name'
    )


def categories_with_published_count() -> QuerySet[Category]:
    """Every category with ``published_count``, also those with 0.

    The condition is a ``filter`` argument of ``Count``. A ``filter()``
    before ``annotate()`` would remove the categories without published posts.
    """
    return Category.objects.annotate(
        published_count=Count(
            'posts', filter=Q(posts__status=Post.Status.PUBLISHED)
        )
    ).order_by('-published_count', 'name')


def top_authors() -> QuerySet[User]:
    """The users with the most published posts, with ``published_count``."""
    return User.objects.annotate(
        published_count=Count(
            'posts', filter=Q(posts__status=Post.Status.PUBLISHED)
        )
    ).order_by('-published_count', 'email')[:TOP_AUTHORS_COUNT]


def popular_tags(min_posts: int) -> QuerySet[Tag]:
    """Tags used in at least ``min_posts`` posts, with ``post_count``."""
    return (
        Tag.objects.annotate(post_count=Count('posts'))
        .filter(post_count__gte=min_posts)
        .order_by('-post_count', 'name')
    )


def posts_per_status() -> list[dict[str, Any]]:
    """The number of posts of each status: ``{'status': ..., 'count': ...}``.

    ``values('status')`` before ``annotate()`` groups the rows by status.
    """
    rows = (
        Post.objects.values('status')
        .annotate(count=Count('id'))
        .order_by('status')
    )
    return list(rows)


def users_activity() -> QuerySet[User]:
    """Every user with ``post_count`` and ``comment_count``.

    Two joins to two "many" sides multiply each other (4 posts x 26 comments
    = 104 rows), so both counts use ``distinct=True``.
    """
    return User.objects.annotate(
        post_count=Count('posts', distinct=True),
        comment_count=Count('comments', distinct=True),
    ).order_by('email')


# --- Level 8: database functions and conditions -----------------------------


def search_users_by_full_name(text: str) -> QuerySet[User]:
    """Users whose full name ("First Last") contains ``text``.

    The name is built in the database first (``Concat``), because "john smi"
    is not inside any single column.
    """
    return User.objects.annotate(
        full_name=Concat('first_name', Value(' '), 'last_name')
    ).filter(full_name__icontains=text)


def published_posts_per_month() -> list[dict[str, Any]]:
    """Published posts per month, oldest month first.

    ``TruncMonth`` cuts a date to the first day of its month; the rows are
    grouped by it.
    """
    rows = (
        Post.objects.filter(status=Post.Status.PUBLISHED)
        .annotate(month=TruncMonth('created_at'))
        .values('month')
        .annotate(count=Count('id'))
        .order_by('month')
    )
    return list(rows)


def posts_with_popularity() -> QuerySet[Post]:
    """Every post with ``comment_count`` and ``popularity`` (hot/normal/quiet).

    ``When`` conditions are checked from top to bottom: the first match wins.
    """
    return Post.objects.annotate(comment_count=Count('comments')).annotate(
        popularity=Case(
            When(
                comment_count__gte=POPULARITY_HOT_COMMENTS,
                then=Value(POPULARITY_HOT),
            ),
            When(
                comment_count__gte=POPULARITY_NORMAL_COMMENTS,
                then=Value(POPULARITY_NORMAL),
            ),
            default=Value(POPULARITY_QUIET),
        )
    )


# --- Level 9: changing data -------------------------------------------------


def get_or_create_tag(name: str) -> tuple[Tag, bool]:
    """Return the tag with this name and ``True`` if it was just created.

    The tag is searched by its slug: the slug is unique and "Django ORM" and
    "django orm" give the same slug, so the second call finds the first tag.
    The name is used only when the tag is created. (Tags made by the seed or
    the admin get their slug from the name.)
    """
    slug = slugify(name)
    if not slug:
        raise ValueError(f'The name {name!r} gives an empty slug.')
    return Tag.objects.get_or_create(slug=slug, defaults={'name': name})


def publish_old_drafts(days: int) -> int:
    """Publish the drafts created more than ``days`` days ago.

    ``update()`` does not call ``save()``, so ``auto_now`` does not work and
    ``updated_at`` is set here. Returns the number of changed posts.
    """
    now = timezone.now()
    return Post.objects.filter(
        status=Post.Status.DRAFT, created_at__lt=now - timedelta(days=days)
    ).update(status=Post.Status.PUBLISHED, updated_at=now)


def tag_category_posts(category_slug: str, tag_slug: str) -> int:
    """Add the tag to every post of the category; return their number.

    ``add()`` skips the posts that already have the tag, so nobody gets it
    twice. The tag must exist (``Tag.DoesNotExist`` otherwise).
    """
    tag = Tag.objects.get(slug=tag_slug)
    post_ids = list(
        Post.objects.filter(category__slug=category_slug).values_list(
            'id', flat=True
        )
    )
    tag.posts.add(*post_ids)
    return len(post_ids)


def merge_categories(source_slug: str, target_slug: str) -> int:
    """Move the posts of the source category to the target and delete it.

    The posts are moved first: the category has ``on_delete=SET_NULL``, so
    deleting it first would leave its posts without a category. All steps run
    in one transaction. Returns the number of moved posts.
    """
    if source_slug == target_slug:
        raise ValueError('A category cannot be merged into itself.')
    with transaction.atomic():
        target = Category.objects.get(slug=target_slug)
        moved = Post.objects.filter(category__slug=source_slug).update(
            category=target
        )
        Category.objects.filter(slug=source_slug).delete()
    return moved


def delete_inactive_users_comments() -> int:
    """Delete the comments written by inactive users; return their number.

    ``delete()`` returns the total and a dict with a number for each model.
    """
    _, deleted = Comment.objects.filter(author__is_active=False).delete()
    return deleted.get(Comment._meta.label, 0)


# --- Level 10: select_related and prefetch_related --------------------------


def published_feed() -> list[str]:
    """The newest published posts as "title | author email | category".

    ``select_related`` joins the author and the category into the same SQL
    query, so reading them for each post sends no more queries (no N+1).
    """
    posts = (
        Post.objects.filter(status=Post.Status.PUBLISHED)
        .select_related('author', 'category')
        .order_by(*NEWEST_FIRST)[:PUBLISHED_FEED_SIZE]
    )
    return [
        FEED_SEPARATOR.join(
            (
                post.title,
                post.author.email,
                post.category.name if post.category else UNCATEGORIZED_NAME,
            )
        )
        for post in posts
    ]


def newest_posts_with_tags() -> list[str]:
    """The newest posts as "title: tag1, tag2" in 2 SQL queries.

    ``prefetch_related`` loads the tags of all posts with one extra query.
    The tags are sorted inside the ``Prefetch``: ``post.tags.order_by()``
    would send a new query for every post.
    """
    posts = Post.objects.prefetch_related(
        Prefetch('tags', queryset=Tag.objects.order_by('name'))
    ).order_by(*NEWEST_FIRST)[:NEWEST_POSTS_WITH_TAGS_SIZE]
    return [
        f'{post.title}: '
        f'{TAGS_SEPARATOR.join(tag.name for tag in post.tags.all())}'
        for post in posts
    ]


def categories_with_published_posts() -> dict[str, list[str]]:
    """{category name: titles of its published posts, newest first}.

    Only published posts are loaded, because the filter is inside the
    ``Prefetch`` (``to_attr`` keeps the result in ``published_posts``).
    Categories without published posts get an empty list. 2 SQL queries.
    """
    categories = Category.objects.order_by('name').prefetch_related(
        Prefetch(
            'posts',
            queryset=Post.objects.filter(
                status=Post.Status.PUBLISHED
            ).order_by(*NEWEST_FIRST),
            to_attr='published_posts',
        )
    )
    return {
        category.name: [post.title for post in category.published_posts]
        for category in categories
    }


# --- Level 11: Subquery and Exists ------------------------------------------


def posts_with_last_comment() -> QuerySet[Post]:
    """Published posts, each with ``last_comment``: its newest comment body.

    The inner query returns one column and one row (``values()`` and
    ``[:1]``); ``OuterRef('pk')`` is the id of the current post. A post
    without comments gets ``None``.
    """
    newest_comment = (
        Comment.objects.filter(post=OuterRef('pk'))
        .order_by(*NEWEST_FIRST)
        .values('body')[:1]
    )
    return Post.objects.filter(status=Post.Status.PUBLISHED).annotate(
        last_comment=Subquery(newest_comment)
    )


def posts_with_staff_comments() -> QuerySet[Post]:
    """Posts with at least one comment from a staff user.

    ``Exists`` only checks that a row is there, so no post is repeated and
    ``distinct()`` is not needed.
    """
    staff_comments = Comment.objects.filter(
        post=OuterRef('pk'), author__is_staff=True
    )
    return Post.objects.filter(Exists(staff_comments))


def users_with_draft_as_latest_post() -> QuerySet[User]:
    """Users whose newest post is a draft, with ``latest_post_status``.

    A subquery finds the status of the newest post of each user, then the
    users are filtered by that annotation. Users without posts get NULL.
    """
    latest_post_status = (
        Post.objects.filter(author=OuterRef('pk'))
        .order_by(*NEWEST_FIRST)
        .values('status')[:1]
    )
    return User.objects.annotate(
        latest_post_status=Subquery(latest_post_status)
    ).filter(latest_post_status=Post.Status.DRAFT)


# The number of a query -> its function (the command runs them by number).
QUERIES: dict[int, Callable[..., object]] = {
    1: categories_by_name,
    2: published_posts,
    3: newest_published_posts,
    4: post_by_slug,
    5: active_users_count,
    6: has_drafts,
    7: published_posts_page,
    8: posts_with_word_in_title,
    9: users_with_email_domain,
    10: posts_without_category,
    11: categories_by_slugs,
    12: posts_in_month,
    13: posts_last_days,
    14: posts_between,
    15: author_published_posts,
    16: posts_with_tag,
    17: comments_in_category,
    18: users_with_published_posts,
    19: posts_without_tags,
    20: users_without_comments,
    21: posts_with_both_tags,
    22: search_posts,
    23: published_posts_missing_info,
    24: edited_posts,
    25: comments_by_post_author,
    26: comments_before_post,
    27: published_authors_emails,
    28: published_posts_overview,
    29: posts_stats,
    30: average_comments_per_post,
    31: categories_with_post_count,
    32: categories_with_published_count,
    33: top_authors,
    34: popular_tags,
    35: posts_per_status,
    36: users_activity,
    37: search_users_by_full_name,
    38: published_posts_per_month,
    39: posts_with_popularity,
    40: get_or_create_tag,
    41: publish_old_drafts,
    42: tag_category_posts,
    43: merge_categories,
    44: delete_inactive_users_comments,
    45: published_feed,
    46: newest_posts_with_tags,
    47: categories_with_published_posts,
    48: posts_with_last_comment,
    49: posts_with_staff_comments,
    50: users_with_draft_as_latest_post,
}
