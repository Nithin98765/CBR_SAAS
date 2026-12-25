from django.urls import path

from .views import (
    PincodeLookupAPIView,
    ReverseGeocodeAPIView
)

urlpatterns = [
    path(
        "pincode/<str:pincode>/",
        PincodeLookupAPIView.as_view(),
        name="pincode-lookup"
    ),

    path(
        "reverse-geocode/",
        ReverseGeocodeAPIView.as_view(),
        name="reverse-geocode"
    ),
]