"""Mixins shared by the API views of every app."""

from rest_framework.serializers import BaseSerializer


class ValidatedDataMixin:
    """Check the data of a request in one place.

    Every view that reads data from the client calls ``validated_serializer``
    instead of repeating ``is_valid(raise_exception=True)``.
    """

    def validated_serializer(
        self,
        serializer_class: type[BaseSerializer],
        data: object,
        **kwargs: object,
    ) -> BaseSerializer:
        """Build the serializer and check ``data``; wrong data -> 400."""
        serializer = serializer_class(data=data, **kwargs)
        serializer.is_valid(raise_exception=True)
        return serializer
