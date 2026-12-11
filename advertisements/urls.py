from django.urls import path
from .views import (
    AdvertisementCreateView,
    AdvertisementListAPIView,
    AdverstisementSearchAPIView,
    AdminAdvertisementListAPIView,
    AdminAdvertisementModerationAPIView,
)


urlpatterns = [
    path("create/", AdvertisementCreateView.as_view(), name="advertisement-create"),
    path('', AdvertisementListAPIView.as_view(),name='advertisement-list'),
    path("search/", AdverstisementSearchAPIView.as_view(), name='adverstiment-search'),
    path("admin/", AdminAdvertisementListAPIView.as_view(), name="admin-advertisement-list"),
    path("admin/<int:pk>/moderation/", AdminAdvertisementModerationAPIView.as_view(), name="admin-advertisement-moderation"),
    
    
]
