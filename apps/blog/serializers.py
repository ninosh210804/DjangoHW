from rest_framework import serializers

from django.db import IntegrityError, transaction

from apps.auths.models import User
from apps.blog.constants import SLUG_CREATE_ATTEMPTS
from apps.blog.models import Category, Comment, Post, Tag
from apps.blog.slugs import unique_post_slug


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


class PostWriteSerializer(serializers.ModelSerializer):
    """The data of POST and PATCH.

    There is no ``slug`` and no ``author``: the server makes the slug once,
    when the post is created, and the author is the logged-in user.
    """

    class Meta:
        model = Post
        fields = ('title', 'body', 'category', 'tags', 'status')

    def create(self, validated_data: dict[str, object]) -> Post:
        """Create the post with a free slug.

        Two requests with one title can pick the same slug at the same
        moment. The UNIQUE constraint rejects the second INSERT, and then
        the slug is chosen again, now with the first post in the table.
        """
        for _ in range(SLUG_CREATE_ATTEMPTS - 1):
            try:
                return self.create_with_new_slug(validated_data)
            except IntegrityError:
                continue
        return self.create_with_new_slug(validated_data)  # may raise

    def create_with_new_slug(self, validated_data: dict[str, object]) -> Post:
        slug = unique_post_slug(str(validated_data['title']))
        with transaction.atomic():
            return super().create({**validated_data, 'slug': slug})


class CommentSerializer(serializers.ModelSerializer):
    author = AuthorSerializer(read_only=True)

    class Meta:
        model = Comment
        fields = ('id', 'author', 'body', 'created_at')


class CommentCreateSerializer(serializers.ModelSerializer):
    """Only the text comes from the client.

    The post is in the URL and the author is the logged-in user.
    """

    class Meta:
        model = Comment
        fields = ('body',)
