from rest_framework.routers import SimpleRouter

from django.urls import URLPattern, URLResolver

from apps.blog.views import CategoryViewSet, PostViewSet, TagViewSet

app_name = 'blog'

# No "/" at the end of the URLs.
router = SimpleRouter(trailing_slash=False)
router.register('categories', CategoryViewSet, basename='category')
router.register('tags', TagViewSet, basename='tag')
router.register('posts', PostViewSet, basename='post')

urlpatterns: list[URLPattern | URLResolver] = router.urls
