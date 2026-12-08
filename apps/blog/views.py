import logging

from kombu.exceptions import OperationalError

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import (
    SAFE_METHODS,
    AllowAny,
    BasePermission,
    IsAuthenticated,
)
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import ModelSerializer

from django.db.models import Model

from apps.blog.constants import (
    CACHE_TIMEOUT_SECONDS,
    CATEGORIES_CACHE_KEY,
    NEWEST_FIRST,
    OLDEST_FIRST,
    TAGS_CACHE_KEY,
)
from apps.blog.mixins import PostLookupMixin
from apps.blog.models import Category, Tag
from apps.blog.pagination import PostPagination
from apps.blog.permissions import IsAuthorOrReadOnly, IsAuthorOrStaff
from apps.blog.selectors import (
    published_posts,
    visible_posts,
    with_details,
)
from apps.blog.serializers import (
    CategorySerializer,
    CommentCreateSerializer,
    CommentSerializer,
    PostDetailSerializer,
    PostListSerializer,
    PostWriteSerializer,
    TagSerializer,
)
from apps.blog.tasks import send_new_comment_email
from apps.common.cache import get_cached, set_cached
from apps.common.mixins import ValidatedDataMixin

logger = logging.getLogger(__name__)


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
    cache_key: str

    def list(self, request: Request) -> Response:
        """All rows, A -> Z. The cache is read first: a hit has no SQL."""
        data = get_cached(self.cache_key)
        if data is None:
            queryset = self.model.objects.order_by('name')
            data = self.serializer_class(queryset, many=True).data
            set_cached(self.cache_key, data, CACHE_TIMEOUT_SECONDS)
        return Response(data)


class CategoryViewSet(ReferenceListViewSet):
    model = Category
    serializer_class = CategorySerializer
    cache_key = CATEGORIES_CACHE_KEY


class TagViewSet(ReferenceListViewSet):
    model = Tag
    serializer_class = TagSerializer
    cache_key = TAGS_CACHE_KEY


# Who may call what. Reading is public; the rest needs a login, and for
# an existing post the object permissions run in ``get_post()``.
POST_PERMISSIONS: dict[str | None, list[type[BasePermission]]] = {
    'list': [AllowAny],
    'retrieve': [AllowAny],
    'create': [IsAuthenticated],
    'partial_update': [IsAuthenticated, IsAuthorOrReadOnly],
    'destroy': [IsAuthenticated, IsAuthorOrStaff],
    'comments': [IsAuthenticated],  # GET is opened in get_permissions
}


class PostViewSet(ValidatedDataMixin, PostLookupMixin, viewsets.ViewSet):
    """Posts. Everyone may read; a draft is seen only by its author."""

    # /posts/abc does not match: 404 instead of a 500 from filter(pk='abc').
    lookup_value_regex = r'\d+'

    def get_permissions(self) -> list[BasePermission]:
        classes = POST_PERMISSIONS.get(self.action, [IsAuthenticated])
        # Comments are one action for two methods: read them without a
        # login, write them with one.
        if self.action == 'comments' and self.request.method in SAFE_METHODS:
            classes = [AllowAny]
        return [permission() for permission in classes]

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

    def create(self, request: Request) -> Response:
        serializer = self.validated_serializer(
            PostWriteSerializer, request.data
        )
        post = serializer.save(author=request.user)
        return self.post_response(post.pk, status.HTTP_201_CREATED)

    def partial_update(self, request: Request, pk: str) -> Response:
        """Change a post. Only its author; the slug stays the same."""
        post = self.get_post(request, pk)
        serializer = self.validated_serializer(
            PostWriteSerializer, request.data, instance=post, partial=True
        )
        serializer.save()
        return self.post_response(post.pk)

    def destroy(self, request: Request, pk: str) -> Response:
        """Delete a post: its author or the staff."""
        post = self.get_post(request, pk)
        post.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=['get', 'post'], url_path='comments')
    def comments(self, request: Request, pk: str) -> Response:
        """GET: the comments of a post. POST: add one (a login is needed).

        Comments belong to published posts only: a draft has none, even for
        its author. Everyone who is logged in may comment, so there is no
        "author only" permission here.
        """
        post = self.get_post(request, pk, published_posts())
        if request.method == 'POST':
            serializer = self.validated_serializer(
                CommentCreateSerializer, request.data
            )
            comment = serializer.save(post=post, author=request.user)
            try:
                # The worker sends the email; the answer does not wait for it.
                send_new_comment_email.delay(comment.id)
            except OperationalError:
                # The queue (Redis) is down: the comment is saved anyway.
                logger.exception(
                    'Could not queue the email for comment %s', comment.id
                )
            return Response(
                CommentSerializer(comment).data,
                status=status.HTTP_201_CREATED,
            )
        comments = post.comments.select_related('author').order_by(
            *OLDEST_FIRST
        )
        return Response(CommentSerializer(comments, many=True).data)
