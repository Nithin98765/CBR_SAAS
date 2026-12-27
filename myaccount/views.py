import uuid

from django.contrib.auth.hashers import check_password
from django.core.validators import validate_email
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from rest_framework import status
from PIL import Image, UnidentifiedImageError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from accounts.models import CustomUser, UserProfile
from accounts.services import OTPError

from .models import AccountCode, AccountExtras
from .serializers import PHONE_PATTERN, ProfileUpdateSerializer, clean_phone
from .services import (
    check_code,
    extras_for,
    issue_code,
    mask_email,
    schedule_deletion,
    send_email,
)

USER_FIELDS = ("full_name",)
EXTRAS_FIELDS = ("display_name", "alternate_mobile")
PROFILE_FIELDS = ("gender", "date_of_birth", "city", "locality", "pincode", "bio")


def _error(message, status_code=status.HTTP_400_BAD_REQUEST, field=None):
    return Response({field: [message]} if field else {"detail": message}, status=status_code)


def _otp_error(error):
    data = {"detail": error.message}
    if error.retry_after:
        data["retry_after"] = error.retry_after
    return Response(data, status=error.status_code)


def _password_ok(user, password):
    # Wrong passwords are 400, never 401, so the site does not sign the user out
    return bool(password) and user.check_password(password)


def _photo_url(profile, request):
    if not profile or not profile.profile_image:
        return ""
    url = profile.profile_image.url
    return request.build_absolute_uri(url) if request is not None else url


def profile_data(user, extras=None, request=None):
    extras = extras or extras_for(user)
    profile = UserProfile.objects.filter(user=user).first()
    return {
        "id": user.id,
        "full_name": user.full_name,
        "display_name": extras.display_name,
        "email": user.email or "",
        "mobile_number": user.mobile_number or "",
        "alternate_mobile": extras.alternate_mobile,
        "is_email_verified": user.is_email_verified,
        "is_mobile_verified": user.is_mobile_verified,
        "gender": profile.gender if profile else "",
        "date_of_birth": profile.date_of_birth.isoformat() if profile and profile.date_of_birth else None,
        "city": profile.city if profile else "",
        "locality": profile.locality if profile else "",
        "pincode": profile.pincode if profile else "",
        "bio": profile.bio if profile else "",
        "date_joined": user.date_joined.isoformat() if user.date_joined else None,
        "photo": _photo_url(profile, request),
    }


class ProfileAPIView(APIView):
    """GET / PATCH the signed-in user's profile."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        extras = extras_for(request.user)
        data = profile_data(request.user, extras, request)
        if extras.deletion_cancelled_notice:
            # Reported once, after a sign-in brought the account back
            data["deletion_cancelled"] = True
            AccountExtras.objects.filter(pk=extras.pk).update(deletion_cancelled_notice=False)
        return Response(data)

    def patch(self, request):
        user = request.user
        serializer = ProfileUpdateSerializer(data=request.data, partial=True, context={"user": user})
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data

        with transaction.atomic():
            user_changes = [field for field in USER_FIELDS if field in values]
            for field in user_changes:
                setattr(user, field, values[field])
            if user_changes:
                user.save(update_fields=user_changes)

            extras = extras_for(user, lock=True)
            for field in EXTRAS_FIELDS:
                if field in values:
                    setattr(extras, field, values[field].strip())
            extras.save()

            profile_changes = {field: values[field] for field in PROFILE_FIELDS if field in values}
            if profile_changes:
                profile, _ = UserProfile.objects.get_or_create(user=user)
                for field, value in profile_changes.items():
                    setattr(profile, field, value.strip() if isinstance(value, str) else value)
                profile.save()

        return Response(profile_data(user, extras, request))


def _clean_contact(field, value):
    """Normalise a new email or mobile number. Returns (value, error message)."""
    if field == AccountCode.Purpose.EMAIL:
        value = (value or "").strip().lower()
        try:
            validate_email(value)
        except DjangoValidationError:
            return value, "Enter a valid email address."
        return value, None
    value = clean_phone(value)
    if not PHONE_PATTERN.fullmatch(value):
        return value, "Enter a valid mobile number with country code."
    return value, None


def _contact_taken(user, field, value):
    if field == AccountCode.Purpose.EMAIL:
        return CustomUser.objects.filter(email__iexact=value).exclude(pk=user.pk).exists()
    return CustomUser.objects.filter(mobile_number=value).exclude(pk=user.pk).exists()


class ContactSendCodeAPIView(APIView):
    """Change email / mobile, step 1: new value + current password → a code.

    Email: the code goes to the new email, which proves the user owns it.
    Mobile: there is no SMS yet, so the code goes to the account's current email.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        field = request.data.get("field")
        if field not in (AccountCode.Purpose.EMAIL, AccountCode.Purpose.MOBILE):
            return _error("Choose email or mobile number.")
        if not _password_ok(user, request.data.get("current_password")):
            return _error("Your current password is incorrect.", field="current_password")

        value, problem = _clean_contact(field, request.data.get("value"))
        if problem:
            return _error(problem, field="value")

        current = (user.email or "").lower() if field == AccountCode.Purpose.EMAIL else user.mobile_number
        if value == current:
            return _error(
                "This is already your email address." if field == AccountCode.Purpose.EMAIL
                else "This is already your mobile number.",
                field="value",
            )
        if _contact_taken(user, field, value):
            return _error(
                "This email is already used by another account." if field == AccountCode.Purpose.EMAIL
                else "This mobile number is already used by another account.",
                field="value",
            )

        to_email = value if field == AccountCode.Purpose.EMAIL else user.email
        if not to_email:
            return _error("Add an email address to your account first.")

        try:
            issue_code(user, field, to_email, new_value=value)
        except OTPError as error:
            return _otp_error(error)

        return Response({"message": f"We emailed a 6-digit code to {mask_email(to_email)}. It is valid for 5 minutes."})


class ContactVerifyAPIView(APIView):
    """Change email / mobile, step 2: the code → the change is saved."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        field = request.data.get("field")
        if field not in (AccountCode.Purpose.EMAIL, AccountCode.Purpose.MOBILE):
            return _error("Choose email or mobile number.")

        try:
            record = check_code(user, field, request.data.get("otp"))
        except OTPError as error:
            return _otp_error(error)

        value = record.new_value
        old_email = user.email
        if _contact_taken(user, field, value):
            record.delete()
            return _error("This is now used by another account. Try a different one.")

        try:
            with transaction.atomic():
                if field == AccountCode.Purpose.EMAIL:
                    user.email = value
                    user.is_email_verified = True
                    user.save(update_fields=["email", "is_email_verified"])
                else:
                    user.mobile_number = value
                    # Confirmed through email; the number itself has not had an SMS check
                    user.is_mobile_verified = False
                    user.save(update_fields=["mobile_number", "is_mobile_verified"])
                    extras = extras_for(user, lock=True)
                    if extras.alternate_mobile == value:
                        extras.alternate_mobile = ""
                        extras.save(update_fields=["alternate_mobile", "updated_at"])
                record.delete()
        except IntegrityError:
            return _error("This is now used by another account. Try a different one.")

        if field == AccountCode.Purpose.EMAIL and old_email:
            # Let the old address know, in case this was not the owner
            try:
                send_email(
                    old_email,
                    user.full_name,
                    "Your DISCUSS email was changed",
                    f"Hi {user.full_name},\n\nThe email on your DISCUSS account was changed to {mask_email(value)}.\n"
                    "If this wasn't you, reset your password and contact support.",
                )
            except Exception:
                pass

        return Response(profile_data(user, request=request))


class DeleteSendCodeAPIView(APIView):
    """Delete account, step 1: current password → a code to the account's email."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        if not _password_ok(user, request.data.get("current_password")):
            return _error("Your password is incorrect.", field="current_password")
        if not user.email:
            return _error("Add an email address to your account first.")
        try:
            issue_code(user, AccountCode.Purpose.DELETE, user.email)
        except OTPError as error:
            return _otp_error(error)
        return Response({"message": f"We emailed a 6-digit code to {mask_email(user.email)}. It is valid for 5 minutes."})


class DeleteAccountAPIView(APIView):
    """Delete account, step 2: password + code → hidden now, deleted for good after 30 days."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        if not _password_ok(user, request.data.get("current_password")):
            return _error("Your password is incorrect.", field="current_password")
        try:
            record = check_code(user, AccountCode.Purpose.DELETE, request.data.get("otp"))
        except OTPError as error:
            return _otp_error(error)
        record.delete()

        extras = schedule_deletion(user)
        # Sign out on every device
        for token in OutstandingToken.objects.filter(user=user):
            BlacklistedToken.objects.get_or_create(token=token)

        return Response(
            {
                "message": "Your account is hidden and will be deleted after 30 days. Sign in before then to keep it.",
                "delete_after": extras.delete_after.isoformat(),
            }
        )


MAX_PHOTO_BYTES = 5 * 1024 * 1024
PHOTO_FORMATS = ("JPEG", "PNG")


class ProfilePhotoAPIView(APIView):
    """POST a new profile photo (multipart field "photo", JPG or PNG up to 5 MB); DELETE removes it."""

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        upload = request.FILES.get("photo")
        if upload is None:
            return _error("Choose a photo to upload.", field="photo")
        if upload.size > MAX_PHOTO_BYTES:
            return _error("The photo must be under 5 MB.", field="photo")
        try:
            picture = Image.open(upload)
            if picture.format not in PHOTO_FORMATS:
                return _error("Please choose a JPG or PNG photo.", field="photo")
            picture.verify()
            upload.seek(0)
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
            return _error("This file is not a valid image.", field="photo")

        profile, _ = UserProfile.objects.get_or_create(user=request.user)
        old = profile.profile_image.name if profile.profile_image else ""
        extension = "png" if picture.format == "PNG" else "jpg"
        profile.profile_image.save(f"user-{request.user.pk}-{uuid.uuid4().hex[:10]}.{extension}", upload, save=True)
        if old:
            try:
                profile.profile_image.storage.delete(old)
            except Exception:
                pass
        return Response(profile_data(request.user, request=request))

    def delete(self, request):
        profile = UserProfile.objects.filter(user=request.user).first()
        if profile and profile.profile_image:
            profile.profile_image.delete(save=True)
        return Response(profile_data(request.user, request=request))
