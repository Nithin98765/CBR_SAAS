from django.urls import path
from .views import PincodeLookupAPIView

urlpatterns = [
    path(
        "pincode/<str:pincode>/",
        PincodeLookupAPIView.as_view(),
        name="pincode-lookup"
    ),
]