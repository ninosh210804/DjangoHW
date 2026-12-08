from rest_framework.routers import SimpleRouter

from django.urls import URLPattern, URLResolver

from apps.blog.views import CategoryViewSet, TagViewSet

app_name = 'blog'

# No "/" at the end of the URLs.
router = SimpleRouter(trailing_slash=False)
router.register('categories', CategoryViewSet, basename='category')
router.register('tags', TagViewSet, basename='tag')

urlpatterns: list[URLPattern | URLResolver] = router.urls
