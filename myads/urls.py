from django.urls import path

from .views import MyAdDetailAPIView, MyAdsInfoAPIView, RenewAdAPIView

urlpatterns = [
    path("", MyAdsInfoAPIView.as_view(), name="my-ads-info"),
    path("<int:pk>/", MyAdDetailAPIView.as_view(), name="my-ad-detail"),
    path("<int:pk>/renew/", RenewAdAPIView.as_view(), name="my-ad-renew"),
]
