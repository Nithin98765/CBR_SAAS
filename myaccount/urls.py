from django.urls import path

from .views import (
    ContactSendCodeAPIView,
    ContactVerifyAPIView,
    DeleteAccountAPIView,
    DeleteSendCodeAPIView,
    ProfileAPIView,
)

urlpatterns = [
    path("profile/", ProfileAPIView.as_view(), name="account-profile"),
    path("contact/send-code/", ContactSendCodeAPIView.as_view(), name="account-contact-send-code"),
    path("contact/verify/", ContactVerifyAPIView.as_view(), name="account-contact-verify"),
    path("delete/send-code/", DeleteSendCodeAPIView.as_view(), name="account-delete-send-code"),
    path("delete/", DeleteAccountAPIView.as_view(), name="account-delete"),
]
