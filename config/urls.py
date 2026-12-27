"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.conf import settings
from django.urls import path, include, re_path
from django.views.static import serve
from rest_framework_simplejwt.views import TokenRefreshView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/", include("accounts.urls")),
    path("api/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("api/advertisements/", include("advertisements.urls")),
    path("api/messages/", include("messaging.urls")),
    path("api/locations/", include("locations.urls")),
    path("api/subscriptions/", include("subscriptions.urls")),
    path("api/saved/", include("saved.urls")),
    path("api/account/", include("myaccount.urls")),
    path("api/my-ads/", include("myads.urls")),
]

# User-uploaded advertisement photos need a public URL in development and
# on the current single-service deployment. For larger deployments, move
# MEDIA_ROOT to durable object storage/CDN.
urlpatterns += [
    re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
    # Keep image URLs generated before MEDIA_URL was configured working.
    re_path(
        r"^advertisements/(?P<path>.*\.(?:jpg|jpeg|png|avif|webp))$",
        serve,
        {"document_root": settings.BASE_DIR / "advertisements"},
    ),
]
