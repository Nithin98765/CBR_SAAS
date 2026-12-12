from django.urls import path

from .views import (
    SignupAPIView,
    LoginAPIView,
    AdminLoginAPIView,
    VerifyMobileAPIView,
    CurrentUserAPIView,
    protected_dashboard_api,
    UserProfileAPIView
    
)

urlpatterns = [
    path("signup/",SignupAPIView.as_view(),name="signup"),
    path("login/",LoginAPIView.as_view(),name="login"),
    path("admin-login/", AdminLoginAPIView.as_view(), name="admin-login"),
    path("verify-mobile/", VerifyMobileAPIView.as_view(), name="verify-mobile"),
    path("me/", CurrentUserAPIView.as_view(), name="current-user"),
    path("protected/", protected_dashboard_api, name="protected-dashboard"),
    path("profile/", UserProfileAPIView.as_view(), name="user-profile")

]
