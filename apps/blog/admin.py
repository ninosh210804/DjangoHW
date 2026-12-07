from collections.abc import Iterable

from unfold.admin import ModelAdmin, TabularInline
from unfold.contrib.filters.admin import (
    AutocompleteSelectFilter,
    ChoicesDropdownFilter,
    MultipleRelatedDropdownFilter,
    RangeDateTimeFilter,
    RelatedDropdownFilter,
)
from unfold.contrib.forms.widgets import WysiwygWidget
from unfold.decorators import action, display
from unfold.sections import TableSection

from django.contrib import admin
from django.db import models
from django.db.models import Count, Model, Prefetch, QuerySet
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html
from django.utils.http import url_has_allowed_host_and_scheme, urlencode
from django.utils.text import Truncator
from django.utils.translation import ngettext

from apps.auths.models import User
from apps.blog.constants import (
    CATEGORY_SECTION_POSTS_LIMIT,
    COMMENT_BODY_PREVIEW_LENGTH,
    POST_COMMENTS_INLINE_PER_PAGE,
    POST_SECTION_COMMENTS_LIMIT,
)
from apps.blog.models import Category, Comment, Post, Tag

# Unfold label colors for the post status column.
STATUS_COLORS = {
    Post.Status.PUBLISHED: 'success',  # green
    Post.Status.DRAFT: 'warning',  # orange
}


def get_initials(user: User) -> str:
    return f'{user.first_name[:1]}{user.last_name[:1]}'.upper()


def redirect_back(request: HttpRequest, fallback: str) -> HttpResponse:
    """Go back to the page the action link was clicked on (keeps filters)."""
    referer = request.META.get('HTTP_REFERER', '')
    if referer and url_has_allowed_host_and_scheme(
        referer, allowed_hosts={request.get_host()}
    ):
        return redirect(referer)
    return redirect(fallback)


# --- Expandable list rows ---------------------------------------------------


class ModelList(list):
    """A list with the parts of the related-manager API that
    ``TableSection`` uses (``.model`` and ``.all()``)."""

    def __init__(self, model: type[Model], items: Iterable[Model]) -> None:
        super().__init__(items)
        self.model = model

    def all(self) -> 'ModelList':
        return self


class LatestRelatedSection(TableSection):
    """Table of related objects loaded by a sliced ``Prefetch(to_attr=...)``.

    A sliced Prefetch needs ``to_attr``, which yields a plain list, so it is
    wrapped for ``TableSection``. ``related_name`` is the ``to_attr`` name.
    """

    model: type[Model]

    def render(self) -> str:
        items = getattr(self.instance, self.related_name)
        setattr(self.instance, self.related_name, ModelList(self.model, items))
        return super().render()


class CategoryPostsSection(LatestRelatedSection):
    """Latest posts of a category, shown when its row is expanded."""

    model = Post
    verbose_name = 'Latest posts'
    related_name = 'latest_posts'  # set by CategoryAdmin.get_queryset
    fields = ['post_title', 'status', 'created_at']

    @display(description='Title')
    def post_title(self, post: Post) -> str:
        return format_html(
            '<a href="{}" class="text-primary-600 dark:text-primary-500">'
            '{}</a>',
            reverse('admin:blog_post_change', args=[post.pk]),
            post.title,
        )


class PostCommentsSection(LatestRelatedSection):
    """Latest comments of a post, shown when its row is expanded."""

    model = Comment
    verbose_name = 'Latest comments'
    related_name = 'latest_comments'  # set by PostAdmin.get_queryset
    fields = ['author', 'comment_body', 'created_at']

    @display(description='Comment')
    def comment_body(self, comment: Comment) -> str:
        return Truncator(comment.body).chars(COMMENT_BODY_PREVIEW_LENGTH)


# --- Category and Tag ---------------------------------------------------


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


# --- Post -----------------------------------------------------------------


class CommentInline(TabularInline):
    model = Comment
    extra = 0
    tab = True  # shown in its own tab
    per_page = POST_COMMENTS_INLINE_PER_PAGE
    fields = ('author', 'body', 'created_at')
    readonly_fields = ('created_at',)
    autocomplete_fields = ('author',)
    ordering = ('-created_at',)


@admin.register(Post)
class PostAdmin(ModelAdmin):
    # -- list ---------------------------------------------------------------
    list_display = (
        'post_header',
        'status_label',
        'category',
        'tags_dropdown',
        'comments_count',
        'created_at',
    )
    list_filter = [
        ('status', ChoicesDropdownFilter),
        ('category', RelatedDropdownFilter),
        ('tags', MultipleRelatedDropdownFilter),
        ('author', AutocompleteSelectFilter),
        ('created_at', RangeDateTimeFilter),
    ]
    list_filter_submit = True  # filters are applied with a button
    # On wide screens the filters stay open next to the list instead of
    # covering it (narrow screens still get the slide-in panel).
    list_filter_sheet = False
    search_fields = ('title', 'body', 'author__email')
    list_sections = [PostCommentsSection]  # click a row to see comments
    ordering = ('-created_at',)

    # -- actions ------------------------------------------------------------
    actions = ['publish_posts', 'move_to_drafts']  # bulk, with checkboxes
    actions_row = ['toggle_publish']  # in every row
    actions_list = ['publish_all_drafts']  # above the list
    actions_detail = ['open_comments']  # on the post page
    actions_submit_line = ['save_and_publish']  # next to the Save button

    # -- edit page ----------------------------------------------------------
    fieldsets = (
        (
            'Content',
            {'classes': ['tab'], 'fields': ('title', 'slug', 'body')},
        ),
        (
            'Classification',
            {
                'classes': ['tab'],
                'fields': ('category', 'tags', 'status'),
            },
        ),
        (
            'Meta',
            {
                'classes': ['tab'],
                'fields': ('author', 'created_at', 'updated_at'),
            },
        ),
    )
    readonly_fields = ('created_at', 'updated_at')
    prepopulated_fields = {'slug': ('title',)}  # slug fills in from title
    autocomplete_fields = ('author', 'category', 'tags')
    formfield_overrides = {models.TextField: {'widget': WysiwygWidget}}
    warn_unsaved_form = True  # warn when leaving with unsaved changes
    inlines = [CommentInline]

    def get_queryset(self, request: HttpRequest) -> QuerySet:
        latest_comments = Comment.objects.select_related('author').order_by(
            '-created_at', '-id'
        )[:POST_SECTION_COMMENTS_LIMIT]
        return (
            super()
            .get_queryset(request)
            .select_related('author', 'category')
            .prefetch_related(
                'tags',
                Prefetch(
                    'comments',
                    queryset=latest_comments,
                    to_attr='latest_comments',
                ),
            )
            # distinct: filtering by tags joins another table and would
            # otherwise multiply the count.
            .annotate(comments_count=Count('comments', distinct=True))
        )

    # -- list columns -------------------------------------------------------

    @display(description='Post', header=True, ordering='title')
    def post_header(self, obj: Post) -> list[str]:
        """Title, author and the author's initials in a circle."""
        author = obj.author
        return [
            obj.title,
            f'{author.first_name} {author.last_name}'.strip(),
            get_initials(author),
        ]

    @display(description='Status', ordering='status', label=STATUS_COLORS)
    def status_label(self, obj: Post) -> tuple[str, str]:
        # (key for the color, text to show)
        return obj.status, obj.get_status_display()

    @display(description='Tags', dropdown=True)
    def tags_dropdown(self, obj: Post) -> dict[str, object]:
        # len(), not .count(): .count() ignores the prefetch cache and
        # would run a new query for every row.
        tags = obj.tags.all()
        return {
            'title': ngettext('%(n)d tag', '%(n)d tags', len(tags))
            % {'n': len(tags)},
            'items': [
                {
                    'title': tag.name,
                    'link': reverse('admin:blog_tag_change', args=[tag.pk]),
                }
                for tag in tags
            ],
        }

    @display(description='Comments', ordering='comments_count')
    def comments_count(self, obj: Post) -> int:
        return obj.comments_count

    # -- bulk actions (checkboxes) ------------------------------------------

    @action(description='Publish selected posts', permissions=['change'])
    def publish_posts(
        self, request: HttpRequest, queryset: QuerySet[Post]
    ) -> None:
        updated = queryset.update(
            status=Post.Status.PUBLISHED, updated_at=timezone.now()
        )
        self.message_user(request, f'{updated} post(s) published.')

    @action(
        description='Move selected posts to drafts', permissions=['change']
    )
    def move_to_drafts(
        self, request: HttpRequest, queryset: QuerySet[Post]
    ) -> None:
        updated = queryset.update(
            status=Post.Status.DRAFT, updated_at=timezone.now()
        )
        self.message_user(request, f'{updated} post(s) moved to drafts.')

    # -- row action ---------------------------------------------------------

    @action(
        description='Publish / unpublish',
        icon='sync_alt',
        permissions=['change'],
    )
    def toggle_publish(
        self, request: HttpRequest, object_id: int
    ) -> HttpResponse:
        post = self.get_object(request, str(object_id))
        if post is None:
            raise Http404
        if post.status == Post.Status.PUBLISHED:
            post.status = Post.Status.DRAFT
            text = f'"{post.title}" moved to drafts.'
        else:
            post.status = Post.Status.PUBLISHED
            text = f'"{post.title}" published.'
        post.save(update_fields=['status', 'updated_at'])
        self.message_user(request, text)
        return redirect_back(request, reverse('admin:blog_post_changelist'))

    # -- list action (above the list) ---------------------------------------

    @action(
        description='Publish all drafts',
        icon='publish',
        permissions=['change'],
    )
    def publish_all_drafts(self, request: HttpRequest) -> HttpResponse:
        updated = Post.objects.filter(status=Post.Status.DRAFT).update(
            status=Post.Status.PUBLISHED, updated_at=timezone.now()
        )
        self.message_user(request, f'{updated} draft(s) published.')
        return redirect_back(request, reverse('admin:blog_post_changelist'))

    # -- detail action (post page) ------------------------------------------

    @action(description='Open comments', icon='forum', url_path='comments')
    def open_comments(
        self, request: HttpRequest, object_id: int
    ) -> HttpResponse:
        query = urlencode({'post__id__exact': object_id})
        return redirect(f'{reverse("admin:blog_comment_changelist")}?{query}')

    # -- submit line action (next to Save) ----------------------------------

    @action(description='Save & publish')
    def save_and_publish(self, request: HttpRequest, obj: Post) -> None:
        # Runs after the object has been saved with the form values.
        obj.status = Post.Status.PUBLISHED
        obj.save(update_fields=['status', 'updated_at'])
        self.message_user(request, f'"{obj.title}" published.')


# --- Comment ------------------------------------------------------------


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
