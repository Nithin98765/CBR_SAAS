from django.urls import path

from .views import (
    SignupAPIView,
    LoginAPIView,
    AdminLoginAPIView,
    LoginOTPVerifyAPIView,
    VerifyEmailAPIView,
    ResendSignupOTPAPIView,
    VerifyMobileAPIView,
    CurrentUserAPIView,
    protected_dashboard_api,
    UserProfileAPIView,
    GoogleLoginAPIView,

)

urlpatterns = [
    path("signup/",SignupAPIView.as_view(),name="signup"),
    path("verify-email/", VerifyEmailAPIView.as_view(), name="verify-email"),
    path("resend-otp/", ResendSignupOTPAPIView.as_view(), name="resend-otp"),
    path("login/",LoginAPIView.as_view(),name="login"),
    path("admin-login/", AdminLoginAPIView.as_view(), name="admin-login"),
    path("login/verify-otp/", LoginOTPVerifyAPIView.as_view(), name="login-verify-otp"),
    path("verify-mobile/", VerifyMobileAPIView.as_view(), name="verify-mobile"),
    path("me/", CurrentUserAPIView.as_view(), name="current-user"),
    path("protected/", protected_dashboard_api, name="protected-dashboard"),
    path("profile/", UserProfileAPIView.as_view(), name="user-profile"),
    path("google-login/", GoogleLoginAPIView.as_view(), name="google-login"),

]
