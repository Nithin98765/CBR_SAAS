from django.urls import path

from .views import (
    FavouriteDetailAPIView,
    FavouriteListAPIView,
    PreferencesAPIView,
    SavedSearchDetailAPIView,
    SavedSearchListAPIView,
)

urlpatterns = [
    path("favourites/", FavouriteListAPIView.as_view(), name="favourites"),
    path("favourites/<str:listing_id>/", FavouriteDetailAPIView.as_view(), name="favourite-detail"),
    path("searches/", SavedSearchListAPIView.as_view(), name="saved-searches"),
    path("searches/<int:pk>/", SavedSearchDetailAPIView.as_view(), name="saved-search-detail"),
    path("preferences/", PreferencesAPIView.as_view(), name="preferences"),
]
