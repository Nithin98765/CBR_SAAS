from django.urls import path
from .views import (
    AdvertisementCreateView,
    AdvertisementListAPIView,
    DashboardCountsAPIView,
    SellerAdvertisementListAPIView,
    SellerAdvertisementDetailAPIView,
    SellerAdvertisementStatusAPIView,
    AdvertisementViewAPIView,
    AdverstisementSearchAPIView,
    AdminAdvertisementListAPIView,
    AdminAdvertisementModerationAPIView,
    AIGenerateAdvertisementContentAPIView,
    AdvertisementRecommendationsAPIView
)


urlpatterns = [
    path("dashboard/counts/", DashboardCountsAPIView.as_view(), name="dashboard-counts"),
    path("mine/", SellerAdvertisementListAPIView.as_view(), name="my-advertisements"),
    path("mine/<int:pk>/", SellerAdvertisementDetailAPIView.as_view(), name="my-advertisement-detail"),
    path("mine/<int:pk>/status/", SellerAdvertisementStatusAPIView.as_view(), name="my-advertisement-status"),
    path("<int:pk>/view/", AdvertisementViewAPIView.as_view(), name="advertisement-view"),
    path("create/", AdvertisementCreateView.as_view(), name="advertisement-create"),
    path('', AdvertisementListAPIView.as_view(),name='advertisement-list'),
    path("search/", AdverstisementSearchAPIView.as_view(), name='adverstiment-search'),
    path("admin/", AdminAdvertisementListAPIView.as_view(), name="admin-advertisement-list"),
    path("admin/<int:pk>/moderation/", AdminAdvertisementModerationAPIView.as_view(), name="admin-advertisement-moderation"),
    path("ai/generate-content/", AIGenerateAdvertisementContentAPIView.as_view(), name="ai-generate-advertisement-content"),
    path("recommendations/",AdvertisementRecommendationsAPIView.as_view(),name="advertisement-recommendations"
),
    
    
]
