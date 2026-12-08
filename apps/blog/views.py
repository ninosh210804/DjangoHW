from rest_framework import viewsets
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import ModelSerializer

from django.db.models import Model

from apps.blog.models import Category, Tag
from apps.blog.serializers import CategorySerializer, TagSerializer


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
