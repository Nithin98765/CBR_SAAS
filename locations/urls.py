from django.urls import path

from .views import (
    PincodeLookupAPIView,
    ReverseGeocodeAPIView,
    CurrentUserLocationAPIView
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

    path(
        "current/",
        CurrentUserLocationAPIView.as_view(),
        name="current-location"
    ),
]