from django.urls import path
from .views import AdvertisementCreateView, AdvertisementListAPIView


urlpatterns = [
    path("create/", AdvertisementCreateView.as_view(), name="advertisement-create"),
    path('', AdvertisementListAPIView.as_view(),name='advertisement-list')
    
]