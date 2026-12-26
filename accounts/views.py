from symtable import Class

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.decorators import api_view, permission_classes
from django.contrib.auth.hashers import check_password
from django.utils import timezone
from rest_framework import generics

from .serializers import (
    SignupSerializer,
    LoginSerializer,
    UserLoginSerializer,
    LoginOTPSerializer,
    UserProfileSerializer,
    find_account,
)
from .services import (
    OTPError,
    create_pending_user,
    issue_email_otp,
    verify_email_otp,
)
from .models import CustomUser, MobileOTP, UserProfile
from rest_framework_simplejwt.tokens import RefreshToken

from django.conf import settings
from django.db import transaction, IntegrityError


from google.oauth2 import id_token
from google.auth.transport.requests import Request as GoogleRequest
from google.auth.exceptions import GoogleAuthError


def _mask_email(email):
    name, _, domain = email.partition("@")
    return f"{name[:1]}{'*' * max(len(name) - 1, 2)}@{domain}"


def _otp_error_response(error):
    data = {"detail": error.message}
    if error.retry_after:
        data["retry_after"] = error.retry_after
    return Response(data, status=error.status_code)


def _login_response(user):
    refresh = RefreshToken.for_user(user)
    return Response(
        {
            "message": "Login successful.",
            "user": {
                "id": user.id,
                "mobile_number": user.mobile_number,
                "full_name": user.full_name,
                "is_mobile_verified": user.is_mobile_verified,
            },
            "tokens": {
                "refresh": str(refresh),
                "access": str(refresh.access_token),
            },
        },
        status=status.HTTP_200_OK,
    )


class SignupAPIView(APIView):

    permission_classes = [AllowAny]

    def post(self, request):

        serializer = SignupSerializer(data=request.data)

        serializer.is_valid(raise_exception=True)

        try:
            user = create_pending_user(
                full_name=serializer.validated_data["full_name"],
                email=serializer.validated_data["email"],
                mobile_number=serializer.validated_data.get("mobile_number"),
                password=serializer.validated_data["password"],
            )
        except OTPError as error:
            return _otp_error_response(error)

        return Response(
            {
                "success": True,
                "message": "Account created. Enter the 6-digit code sent to your email.",
                "data": {
                    "email": user.email,
                    "full_name": user.full_name,
                    "mobile_number": user.mobile_number,
                    "is_email_verified": user.is_email_verified,
                },
            },
            status=status.HTTP_201_CREATED,
        )


class VerifyEmailAPIView(APIView):
    """Signup step: confirm the emailed code, which activates the account."""

    permission_classes = [AllowAny]

    def post(self, request):
        email = str(request.data.get("email", "")).strip()
        otp = str(request.data.get("otp", "")).strip()
        user = find_account(email=email)

        if not user or user.is_email_verified:
            return Response(
                {"detail": "Account not found or already verified."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            verify_email_otp(user, MobileOTP.OTPPurpose.EMAIL_VERIFICATION, otp)
        except OTPError as error:
            return _otp_error_response(error)

        user.is_email_verified = True
        user.is_active = True
        user.save(update_fields=["is_email_verified", "is_active"])

        return Response(
            {"success": True, "message": "Email verified. You can sign in now."},
            status=status.HTTP_200_OK,
        )


class ResendSignupOTPAPIView(APIView):
    """Signup step: send a new verification code, after the 60-second wait."""

    permission_classes = [AllowAny]

    def post(self, request):
        email = str(request.data.get("email", "")).strip()
        user = find_account(email=email)

        if not user or user.is_email_verified:
            return Response(
                {"detail": "Account not found or already verified."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            issue_email_otp(user, MobileOTP.OTPPurpose.EMAIL_VERIFICATION)
        except OTPError as error:
            return _otp_error_response(error)

        return Response(
            {"success": True, "message": f"A new code was sent to {_mask_email(user.email)}."},
            status=status.HTTP_200_OK,
        )


class LoginAPIView(APIView):
    """Login step 1: check email or mobile plus password, then email a login code."""

    permission_classes = [AllowAny]

    def post(self, request):
        serializer = UserLoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]

        try:
            issue_email_otp(user, MobileOTP.OTPPurpose.LOGIN_OTP)
        except OTPError as error:
            return _otp_error_response(error)

        return Response(
            {
                "requires_otp": True,
                "message": f"Enter the 6-digit code sent to {_mask_email(user.email)}.",
            },
            status=status.HTTP_200_OK,
        )


class AdminLoginAPIView(APIView):
    """Authenticate staff accounts for the admin console only."""

    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        if not user.is_staff:
            return Response(
                {"detail": "This account does not have admin access."},
                status=status.HTTP_403_FORBIDDEN,
            )

        refresh = RefreshToken.for_user(user)
        return Response(
            {
                "message": "Admin login successful.",
                "user": {
                    "id": user.id,
                    "mobile_number": user.mobile_number,
                    "full_name": user.full_name,
                    "is_mobile_verified": user.is_mobile_verified,
                    "is_staff": user.is_staff,
                },
                "tokens": {
                    "refresh": str(refresh),
                    "access": str(refresh.access_token),
                },
            },
            status=status.HTTP_200_OK,
        )


class LoginOTPVerifyAPIView(APIView):
    """Login step 2: email or mobile, password and the emailed code together."""

    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginOTPSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]

        try:
            verify_email_otp(user, MobileOTP.OTPPurpose.LOGIN_OTP, serializer.validated_data["otp"])
        except OTPError as error:
            return _otp_error_response(error)

        return _login_response(user)


class CurrentUserAPIView(APIView):
    """Return the account associated with the supplied access token."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        return Response(
            {
                "id": user.id,
                "mobile_number": user.mobile_number,
                "full_name": user.full_name,
                "is_mobile_verified": user.is_mobile_verified,
            }
        )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def protected_dashboard_api(request):
    """Example function-based API that requires a valid JWT access token."""
    return Response(
        {
            "message": f"Welcome, {request.user.full_name}.",
            "user_id": request.user.id,
        }
    )


class VerifyMobileAPIView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        mobile_number = request.data.get("mobile_number", "").strip()
        otp = request.data.get("otp", "").strip()
        user = CustomUser.objects.filter(mobile_number=mobile_number).first()
        if not user:
            return Response(
                {"detail": "Account not found."}, status=status.HTTP_404_NOT_FOUND
            )
        if user.is_mobile_verified:
            return Response(
                {"detail": "Mobile number is already verified."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        record = user.otp_records.filter(
            purpose=MobileOTP.OTPPurpose.MOBILE_VERIFICATION,
            is_used=False,
        ).first()
        if not record or record.expires_at <= timezone.now():
            return Response(
                {"detail": "OTP expired. Request a new code."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if record.attempts >= 5:
            return Response(
                {"detail": "Too many attempts. Request a new code."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        if not check_password(otp, record.otp_hash):
            record.attempts += 1
            record.save(update_fields=["attempts"])
            return Response(
                {"detail": "Invalid verification code."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        record.is_used = True
        record.save(update_fields=["is_used"])
        user.is_mobile_verified = True
        user.is_active = True
        user.save(update_fields=["is_mobile_verified", "is_active"])
        return Response(
            {"success": True, "message": "Mobile number verified."},
            status=status.HTTP_200_OK,
        )
        
        
class UserProfileAPIView(generics.RetrieveUpdateAPIView):
    serializer_class = UserProfileSerializer
    permission_classes = [IsAuthenticated]
    
    def get_object(self):
        profile, created = UserProfile.objects.get_or_create(
            user = self.request.user
        )
        
        return profile
    
    
class GoogleLoginAPIView(APIView):
    
    
    permission_classes = [AllowAny]
    
    def post(self, request):
        
        # 1 Recieve Google ID token from the frontend
        token = request.data.get("id_token")
        
        if not token:
            return Response({"detail": "Google ID Token is required."}, status=status.HTTP_400_BAD_REQUEST)
        
        
        # 2 check backend Google Configuration
        
        client_id = getattr(settings, "GOOGLE_CLIENT_ID", None)
        
        if not client_id:
            return Response({"detail": "Google Client ID is not configured."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
        # 3 Verify the Google's ID token
        
        try:
            google_data = id_token.verify_oauth2_token(token, GoogleRequest(), audience=client_id)
            
        except (ValueError, GoogleAuthError) as e:
            return Response({"detail": "Invalid Google ID Token."}, status=status.HTTP_400_BAD_REQUEST)
        
        
        # 4 Validate required Google Claims
        
        if google_data.get("iss") not in ["accounts.google.com", "https://accounts.google.com"]:
            return Response({"detail": "Invalid Google ID Token issuer."}, status=status.HTTP_401_UNAUTHORIZED)
        
        if google_data.get("email_verified") is not True:
            return Response({"detail": "Google email is not verified."}, status=status.HTTP_403_FORBIDDEN)
        
        google_id = google_data.get("sub")
        email = (google_data.get("email") or "").strip().lower()
        
        if not google_id or not email:
            return Response({"detail": "Required Google account information is missing."}, status=status.HTTP_400_BAD_REQUEST)
        
        full_name = (
                google_data.get("name") or email.split("@")[0]
            ).strip()
        
        try:
            
            with transaction.atomic():
                # 5 First identify an existing Google-linked account
                
                user =(
                    CustomUser.objects.select_for_update()
                    .filter(google_id=google_id)
                    .first()
                )
                
                # 6 if not linked, find an  existing account by email and link it
                if user is None:
                    
                    user = (
                        
                        CustomUser.objects.select_for_update()
                        .filter(email__iexact=email)
                        .first()
                    )
                if user:
                    #Prevent linking if the account is already linked to another Google ID
                    if user.google_id and user.google_id != google_id:
                        return Response({"detail": "This email is already linked to another Google account."}, status=status.HTTP_409_CONFLICT)
                    
                    # A verified Google email can actiave a pending discuss account that has not yet verified its email
                    
                    if not user.is_email_verified:
                        user.is_email_verified = True
                        user.is_active = True
                        
                    elif not user.is_active:
                        return Response({"detail": "This account is inactive. Please contact support."}, status=status.HTTP_403_FORBIDDEN)
                    
                    if not user.google_id:
                        user.google_id = google_id
                        
                    user.save(update_fields=["google_id", "is_email_verified", "is_active"])
                else:

                    # 7. Create a new Discuss account
                    user = CustomUser.objects.create_user(
                        mobile_number=None,
                        password=None,
                        email=email,
                        full_name=full_name,
                        google_id=google_id,
                        is_email_verified=True,
                        is_active=True,
                    )

                # 8. Ensure the user's profile exists
                UserProfile.objects.get_or_create(user=user)

        except IntegrityError:
            return Response(
                {
                    "detail": (
                        "This Google account could not be linked because "
                        "of an account conflict. Please try again."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )

        # 9. Return your existing JWT response
        return _login_response(user)
                    
        
