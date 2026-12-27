from django.urls import path

from .views import AdQuotaAPIView, CustomPlanRequestAPIView

urlpatterns = [
    path("quota/", AdQuotaAPIView.as_view(), name="ad-quota"),
    path("custom-plan/", CustomPlanRequestAPIView.as_view(), name="custom-plan-request"),
]
