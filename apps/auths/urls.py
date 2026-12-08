from rest_framework.routers import SimpleRouter

from django.urls import URLPattern, URLResolver

from apps.auths.views import UserViewSet

app_name = 'auths'

# No "/" at the end of the URLs.
router = SimpleRouter(trailing_slash=False)
router.register('users', UserViewSet, basename='user')

urlpatterns: list[URLPattern | URLResolver] = router.urls
