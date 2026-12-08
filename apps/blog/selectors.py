"""QuerySets of posts that the API endpoints share."""

from django.contrib.auth.models import AnonymousUser
from django.db.models import Count, Q, QuerySet

from apps.auths.models import User
from apps.blog.models import Post


def with_details(queryset: QuerySet[Post]) -> QuerySet[Post]:
    """Add what the post serializers read, without N+1.

    The author and the category come with the same query (JOIN), the tags
    with one more query for all posts, and the number of comments is counted
    by the database.
    """
    return (
        queryset.select_related('author', 'category')
        .prefetch_related('tags')
        .annotate(comments_count=Count('comments'))
    )


def published_posts() -> QuerySet[Post]:
    """Posts that everyone may see: the published ones."""
    return Post.objects.filter(status=Post.Status.PUBLISHED)


def visible_posts(user: User | AnonymousUser) -> QuerySet[Post]:
    """Posts this user may see: the published ones and their own drafts.

    An anonymous user has no ``id``, so ``filter(author=user)`` would fail
    with TypeError (500). ``is_authenticated`` is checked first.
    """
    visible = Q(status=Post.Status.PUBLISHED)
    if user.is_authenticated:
        visible |= Q(author=user)
    return Post.objects.filter(visible)
