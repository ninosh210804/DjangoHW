from rest_framework.pagination import PageNumberPagination

from apps.blog.constants import POSTS_API_PAGE_SIZE


class PostPagination(PageNumberPagination):
    """``?page=2``; a plain ViewSet does not paginate, ``list()`` does it."""

    page_size = POSTS_API_PAGE_SIZE
