from django.urls import path

from .views import AdQuotaAPIView

urlpatterns = [
    path("quota/", AdQuotaAPIView.as_view(), name="ad-quota"),
]
