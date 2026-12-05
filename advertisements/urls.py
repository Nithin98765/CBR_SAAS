from django.urls import path
from .views import AdvertisementCreateView, AdvertisementListAPIView, AdverstisementSearchAPIView


urlpatterns = [
    path("create/", AdvertisementCreateView.as_view(), name="advertisement-create"),
    path('', AdvertisementListAPIView.as_view(),name='advertisement-list'),
    path("search/", AdverstisementSearchAPIView.as_view(), name='adverstiment-search')
    
    
]