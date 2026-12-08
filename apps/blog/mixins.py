"""Mixins of the blog API views."""

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from django.db.models import QuerySet
from django.shortcuts import get_object_or_404

from apps.blog.models import Post
from apps.blog.selectors import visible_posts, with_details
from apps.blog.serializers import PostDetailSerializer


class PostLookupMixin:
    """What every post endpoint needs, written once.

    A plain ``ViewSet`` has no ``get_object()``, so the lookup is here.
    """

    def get_post(
        self,
        request: Request,
        pk: str | int,
        queryset: QuerySet[Post] | None = None,
    ) -> Post:
        """Find the post or answer 404, then check the object permissions.

        By default a draft is found only by its author: for everyone else
        it does not exist. Another ``queryset`` can be given instead.
        """
        if queryset is None:
            queryset = visible_posts(request.user)
        post = get_object_or_404(queryset, pk=pk)
        # A plain ViewSet does not call this by itself.
        self.check_object_permissions(request, post)  # type: ignore[attr-defined]
        return post

    def post_response(
        self, pk: int, status_code: int = status.HTTP_200_OK
    ) -> Response:
        """The "one post" answer, read again so the counters are fresh."""
        post = with_details(Post.objects.all()).get(pk=pk)
        return Response(PostDetailSerializer(post).data, status=status_code)
