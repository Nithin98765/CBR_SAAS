"""Forgot / reset password and change password, confirmed with an emailed code.

Same 6-digit email code as login (accounts.services): valid 5 minutes,
5 attempts, 60 seconds before a new code can be sent.
"""

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from .models import MobileOTP
from .serializers import PASSWORD_RULES, find_account
from .services import OTPError, issue_email_otp, verify_email_otp

RESET = MobileOTP.OTPPurpose.PASSWORD_RESET

FORGOT_MESSAGE = (
    "If an account matches, we've emailed a 6-digit code to its registered email address. "
    "It is valid for 5 minutes."
)


def _mask_email(email):
    name, _, domain = email.partition("@")
    return f"{name[:1]}{'*' * max(len(name) - 1, 2)}@{domain}"


def _error(message, status_code=status.HTTP_400_BAD_REQUEST, field=None):
    return Response({field: [message]} if field else {"detail": message}, status=status_code)


def _otp_error(error):
    data = {"detail": error.message}
    if error.retry_after:
        data["retry_after"] = error.retry_after
    return Response(data, status=error.status_code)


def _find(data):
    """The active account for an email or mobile number, or None."""
    email = (data.get("email") or "").strip()
    mobile = (data.get("mobile_number") or "").strip()
    user = find_account(email=email or None, mobile_number=None if email else mobile or None)
    if user and user.is_active and user.email:
        return user
    return None


def _password_problem(user, new_password, confirm_password):
    """A message explaining what's wrong with the new password, or None."""
    if not new_password:
        return "Enter a new password."
    if new_password != confirm_password:
        return "Passwords do not match."
    missing = [label for check, label in PASSWORD_RULES if not check(new_password)]
    if missing:
        return f"Password must contain: {', '.join(missing)}."
    try:
        validate_password(new_password, user)
    except DjangoValidationError as error:
        return " ".join(error.messages)
    return None


def _sign_out_everywhere(user):
    """Block every refresh token issued to this user, so other devices are signed out."""
    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)


def _wants_sign_out(data):
    value = data.get("sign_out_others", True)
    if isinstance(value, str):
        return value.strip().lower() not in ("false", "0", "no", "")
    return bool(value)


class ForgotPasswordAPIView(APIView):
    """Reset step 1: email a code to the account found by email or mobile number."""

    permission_classes = [AllowAny]

    def post(self, request):
        if not (request.data.get("email") or request.data.get("mobile_number")):
            return _error("Enter your email address or mobile number.")

        user = _find(request.data)
        if user:
            try:
                issue_email_otp(user, RESET)
            except OTPError as error:
                return _otp_error(error)

        # Same answer whether or not the account exists, so nobody can probe for accounts.
        return Response({"message": FORGOT_MESSAGE}, status=status.HTTP_200_OK)


class ResetPasswordAPIView(APIView):
    """Reset step 2: the emailed code plus the new password. The user then signs in again."""

    permission_classes = [AllowAny]

    def post(self, request):
        data = request.data
        user = _find(data)
        if not user:
            return _error("The code has expired. Request a new code.")

        problem = _password_problem(user, data.get("new_password", ""), data.get("confirm_password", ""))
        if problem:
            return _error(problem, field="new_password")

        try:
            verify_email_otp(user, RESET, str(data.get("otp", "")).strip())
        except OTPError as error:
            return _otp_error(error)

        with transaction.atomic():
            user.set_password(data["new_password"])
            user.save(update_fields=["password"])
            if _wants_sign_out(data):
                _sign_out_everywhere(user)

        return Response(
            {"message": "Your password has been changed. Sign in with your new password."},
            status=status.HTTP_200_OK,
        )


class PasswordChangeSendOTPAPIView(APIView):
    """Change step 1 (signed in): check the current password, then email a code."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        if not user.check_password(request.data.get("current_password", "")):
            return _error("Your current password is incorrect.", field="current_password")
        if not user.email:
            return _error("Add an email address to your account to change your password.")

        try:
            issue_email_otp(user, RESET)
        except OTPError as error:
            return _otp_error(error)

        return Response(
            {"message": f"Enter the 6-digit code sent to {_mask_email(user.email)}. It is valid for 5 minutes."},
            status=status.HTTP_200_OK,
        )


class PasswordChangeAPIView(APIView):
    """Change step 2 (signed in): current password, emailed code and the new password."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        data = request.data
        current = data.get("current_password", "")
        new_password = data.get("new_password", "")

        if not user.check_password(current):
            return _error("Your current password is incorrect.", field="current_password")
        if new_password and new_password == current:
            return _error("Choose a password different from your current one.", field="new_password")
        problem = _password_problem(user, new_password, data.get("confirm_password", ""))
        if problem:
            return _error(problem, field="new_password")

        try:
            verify_email_otp(user, RESET, str(data.get("otp", "")).strip())
        except OTPError as error:
            return _otp_error(error)

        with transaction.atomic():
            user.set_password(new_password)
            user.save(update_fields=["password"])
            if _wants_sign_out(data):
                _sign_out_everywhere(user)
            # Fresh tokens so this device stays signed in.
            refresh = RefreshToken.for_user(user)

        return Response(
            {
                "message": "Your password has been changed.",
                "tokens": {"refresh": str(refresh), "access": str(refresh.access_token)},
            },
            status=status.HTTP_200_OK,
        )
