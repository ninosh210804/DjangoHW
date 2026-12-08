"""Root URL configuration."""

from django.contrib import admin
from django.urls import URLPattern, URLResolver, include, path

urlpatterns: list[URLPattern | URLResolver] = [
    path('admin/', admin.site.urls),
    path('api/auths/v1/', include('apps.auths.urls')),
    path('api/blog/v1/', include('apps.blog.urls')),
]
