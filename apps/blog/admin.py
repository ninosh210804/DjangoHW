from unfold.admin import ModelAdmin
from unfold.contrib.filters.admin import (
    AutocompleteSelectFilter,
    RangeDateTimeFilter,
)
from unfold.decorators import display
from unfold.sections import TableSection

from django.contrib import admin
from django.db.models import Count, Prefetch, QuerySet
from django.http import HttpRequest
from django.urls import reverse
from django.utils.html import format_html
from django.utils.text import Truncator

from apps.blog.constants import (
    CATEGORY_SECTION_POSTS_LIMIT,
    COMMENT_BODY_PREVIEW_LENGTH,
)
from apps.blog.models import Category, Comment, Post, Tag


class PostsCountAdmin(ModelAdmin):
    """Slug + name admin with a sortable "number of posts" column."""

    list_display = ('name', 'slug', 'posts_count')
    search_fields = ('name',)
    prepopulated_fields = {'slug': ('name',)}  # slug fills in as you type

    def get_queryset(self, request: HttpRequest) -> QuerySet:
        # One query for all rows instead of .count() per row.
        return (
            super().get_queryset(request).annotate(posts_count=Count('posts'))
        )

    @display(description='Posts', ordering='posts_count')
    def posts_count(self, obj: Category | Tag) -> int:
        return obj.posts_count


class PostList(list[Post]):
    """A list with the two bits of the related-manager API that
    ``TableSection`` uses (``.model`` and ``.all()``)."""

    model = Post

    def all(self) -> 'PostList':
        return self


class CategoryPostsSection(TableSection):
    """Latest posts of a category, shown when its row is expanded."""

    verbose_name = 'Latest posts'
    related_name = 'latest_posts'  # set by CategoryAdmin.get_queryset
    fields = ['post_title', 'status', 'created_at']

    def render(self) -> str:
        # A sliced Prefetch needs ``to_attr``, which yields a plain list.
        self.instance.latest_posts = PostList(self.instance.latest_posts)
        return super().render()

    @display(description='Title')
    def post_title(self, post: Post) -> str:
        return format_html(
            '<a href="{}" class="text-primary-600 dark:text-primary-500">'
            '{}</a>',
            reverse('admin:blog_post_change', args=[post.pk]),
            post.title,
        )


@admin.register(Category)
class CategoryAdmin(PostsCountAdmin):
    list_sections = [CategoryPostsSection]

    def get_queryset(self, request: HttpRequest) -> QuerySet:
        # Prefetch the latest posts of every row in one extra query, so
        # expanding rows does not cause N+1 queries.
        latest_posts = Post.objects.order_by('-created_at', '-id')[
            :CATEGORY_SECTION_POSTS_LIMIT
        ]
        return (
            super()
            .get_queryset(request)
            .prefetch_related(
                Prefetch(
                    'posts', queryset=latest_posts, to_attr='latest_posts'
                )
            )
        )


@admin.register(Tag)
class TagAdmin(PostsCountAdmin):
    pass


@admin.register(Post)
class PostAdmin(ModelAdmin):
    list_display = ('title', 'author', 'category', 'status', 'created_at')
    list_filter = ('status', 'category', 'tags')
    search_fields = ('title', 'body')
    prepopulated_fields = {'slug': ('title',)}
    raw_id_fields = ('author',)
    filter_horizontal = ('tags',)


@admin.register(Comment)
class CommentAdmin(ModelAdmin):
    list_display = ('post_title', 'author', 'short_body', 'created_at')
    # Both foreign keys are read in the list, so load them in the same
    # query instead of one query per row (N+1).
    list_select_related = ('post', 'author')
    list_filter = [
        ('post', AutocompleteSelectFilter),
        ('author', AutocompleteSelectFilter),
        ('created_at', RangeDateTimeFilter),
    ]
    list_filter_submit = True  # filters are applied with a button
    search_fields = ('body', 'author__email', 'post__title')
    autocomplete_fields = ('post', 'author')
    ordering = ('-created_at',)

    @display(description='Post', ordering='post__title')
    def post_title(self, obj: Comment) -> str:
        return obj.post.title

    @display(description='Comment')
    def short_body(self, obj: Comment) -> str:
        return Truncator(obj.body).chars(COMMENT_BODY_PREVIEW_LENGTH)
