from rest_framework import serializers

from apps.auths.models import User
from apps.blog.models import Category, Post, Tag


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ('id', 'name', 'slug')


class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ('id', 'name', 'slug')


class AuthorSerializer(serializers.ModelSerializer):
    """The author of a post or a comment: no email, nothing private."""

    class Meta:
        model = User
        fields = ('id', 'first_name', 'last_name')


class PostListSerializer(serializers.ModelSerializer):
    """A post in the list: the author, category and tags are objects."""

    author = AuthorSerializer(read_only=True)
    category = CategorySerializer(read_only=True)  # null without a category
    tags = TagSerializer(many=True, read_only=True)
    # A value of annotate() is not a model field: declare it here.
    comments_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Post
        fields = (
            'id',
            'title',
            'slug',
            'author',
            'category',
            'tags',
            'comments_count',
            'created_at',
        )


class PostDetailSerializer(PostListSerializer):
    """One post: the fields of the list, the body and the update date."""

    class Meta(PostListSerializer.Meta):
        fields = (*PostListSerializer.Meta.fields, 'body', 'updated_at')
