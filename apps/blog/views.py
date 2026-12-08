from rest_framework import viewsets
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import ModelSerializer

from django.db.models import Model

from apps.blog.constants import NEWEST_FIRST
from apps.blog.mixins import PostLookupMixin
from apps.blog.models import Category, Tag
from apps.blog.pagination import PostPagination
from apps.blog.selectors import (
    published_posts,
    visible_posts,
    with_details,
)
from apps.blog.serializers import (
    CategorySerializer,
    PostDetailSerializer,
    PostListSerializer,
    TagSerializer,
)


class ReferenceListViewSet(viewsets.ViewSet):
    """``list()`` of a table that everyone may read (categories, tags).

    A plain ``ViewSet`` has no ``list()`` of its own, so it is written here
    once for both tables.
    """

    permission_classes = [AllowAny]
    # Public data: an old token in the header must not cause a 401.
    authentication_classes = []

    model: type[Model]
    serializer_class: type[ModelSerializer]

    def list(self, request: Request) -> Response:
        """All rows, A -> Z."""
        queryset = self.model.objects.order_by('name')
        return Response(self.serializer_class(queryset, many=True).data)


class CategoryViewSet(ReferenceListViewSet):
    model = Category
    serializer_class = CategorySerializer


class TagViewSet(ReferenceListViewSet):
    model = Tag
    serializer_class = TagSerializer


class PostViewSet(PostLookupMixin, viewsets.ViewSet):
    """Posts. Everyone may read; a draft is seen only by its author."""

    permission_classes = [AllowAny]
    # /posts/abc does not match: 404 instead of a 500 from filter(pk='abc').
    lookup_value_regex = r'\d+'

    def list(self, request: Request) -> Response:
        """Published posts, newest first, 10 per page; ?category=<slug>."""
        queryset = with_details(published_posts())
        category_slug = request.query_params.get('category')
        if category_slug:
            # A slug that does not exist gives an empty list, not an error.
            queryset = queryset.filter(category__slug=category_slug)
        # Pagination needs a sorted QuerySet.
        queryset = queryset.order_by(*NEWEST_FIRST)

        paginator = PostPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = PostListSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)

    def retrieve(self, request: Request, pk: str) -> Response:
        queryset = with_details(visible_posts(request.user))
        post = self.get_post(request, pk, queryset)
        return Response(PostDetailSerializer(post).data)
