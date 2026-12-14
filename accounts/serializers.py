import re
from django.contrib.auth.hashers import check_password
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from django.contrib.auth import authenticate

from .models import CustomUser, UserProfile


PASSWORD_RULES = [
    (lambda pw: len(pw) >= 8, "at least 8 characters"),
    (lambda pw: re.search(r"[A-Z]", pw), "1 uppercase letter"),
    (lambda pw: re.search(r"[a-z]", pw), "1 lowercase letter"),
    (lambda pw: re.search(r"\d", pw), "1 number"),
    (lambda pw: re.search(r"[^A-Za-z0-9\s]", pw), "1 special character"),
]


class SignupSerializer(serializers.Serializer):

    full_name = serializers.CharField(max_length=150)

    email = serializers.EmailField(max_length=255)

    # Optional. Stored for later use but not verified (no free SMS provider).
    mobile_number = serializers.CharField(max_length=16, required=False, allow_blank=True, allow_null=True)

    password = serializers.CharField(write_only=True, trim_whitespace=False)

    confirm_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_full_name(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError("Full name is required.")

        return value

    def validate_email(self, value):
        value = value.strip().lower()
        # A pending account (inactive, never verified) may sign up again to get a new code.
        registered = (
            CustomUser.objects.filter(email__iexact=value)
            .exclude(is_active=False, is_email_verified=False)
            .exists()
        )
        if registered:
            raise serializers.ValidationError(
                "This email address is already registered."
            )
        return value

    def validate_mobile_number(self, value):
        value = (value or "").strip()
        if not value:
            return None

        # International format, e.g. +919876543210
        if not re.fullmatch(r"\+[1-9]\d{7,14}", value):
            raise serializers.ValidationError(
                "Enter a valid mobile number with country code."
            )

        return value

    def validate(self, attrs):

        mobile_number = attrs.get("mobile_number")
        if mobile_number:
            taken = CustomUser.objects.filter(mobile_number=mobile_number)
            pending = find_pending_account(attrs.get("email"))
            if pending:
                taken = taken.exclude(pk=pending.pk)
            if taken.exists():
                raise serializers.ValidationError(
                    {"mobile_number": "This mobile number is already registered."}
                )

        if attrs["password"] != attrs["confirm_password"]:
            raise serializers.ValidationError(
                {"confirm_password": "Passwords do not match."}
            )

        missing = [label for check, label in PASSWORD_RULES if not check(attrs["password"])]
        if missing:
            raise serializers.ValidationError(
                {"password": f"Password must contain: {', '.join(missing)}."}
            )

        validate_password(attrs["password"])

        return attrs


def find_pending_account(email):
    """An account that signed up but never verified its email (and is not active)."""
    if not email:
        return None
    return CustomUser.objects.filter(
        email__iexact=email.strip(), is_active=False, is_email_verified=False
    ).first()


def find_account(email=None, mobile_number=None):
    """Find an account by email (preferred) or by mobile number."""
    if email:
        return CustomUser.objects.filter(email__iexact=email.strip()).first()
    if mobile_number:
        return CustomUser.objects.filter(mobile_number=mobile_number.strip()).first()
    return None


class UserLoginSerializer(serializers.Serializer):
    """Step 1 of sign-in: email or mobile plus password. A login code is then emailed."""

    email = serializers.EmailField(max_length=255, required=False, allow_blank=True)

    mobile_number = serializers.CharField(max_length=16, required=False, allow_blank=True)

    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        email = (attrs.get("email") or "").strip()
        mobile_number = (attrs.get("mobile_number") or "").strip()

        if not email and not mobile_number:
            raise serializers.ValidationError(
                {"detail": "Enter your email or mobile number."}
            )

        user = find_account(email=email, mobile_number=None if email else mobile_number)

        if user is None or not check_password(attrs["password"], user.password):
            raise serializers.ValidationError(
                {"detail": "Invalid email/mobile or password."}
            )

        if not user.is_email_verified:
            raise serializers.ValidationError(
                {"detail": "Please verify your email first. Sign up again with the same email to get a new code."}
            )

        if not user.is_active:
            raise serializers.ValidationError(
                {"detail": "Your account is inactive. Please contact support."}
            )

        attrs["user"] = user

        return attrs


class LoginOTPSerializer(UserLoginSerializer):
    """Step 2 of sign-in: the same identity and password, plus the emailed code."""

    otp = serializers.CharField(max_length=6, min_length=6)


class LoginSerializer(serializers.Serializer):

    mobile_number = serializers.CharField(max_length=16)

    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):

        mobile_number = attrs.get("mobile_number")
        password = attrs.get("password")

        # Authenticate using CustomUser.USERNAME_FIELD
        user = authenticate(
            request=self.context.get("request"),
            username=mobile_number,
            password=password,
        )

        if user is None:
            raise serializers.ValidationError(
                {"detail": "Invalid mobile number or password."}
            )

        # Extra verification check
        if not user.is_mobile_verified:
            raise serializers.ValidationError(
                {"detail": "Please verify your mobile number first."}
            )

        if not user.is_active:
            raise serializers.ValidationError(
                {"detail": "Your account is inactive. Please contact support."}
            )

        attrs["user"] = user

        return attrs


class UserProfileSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="user.full_name", required=False)
    email = serializers.EmailField(source="user.email",required=False, allow_null=True,allow_blank=True)
    
    mobile_number = serializers.CharField(source="user.mobile_number",read_only=True)
    is_mobile_verified = serializers.BooleanField(source="user.is_mobile_verified",read_only=True)
    
    
    class Meta:
        model = UserProfile
        
        fields =[
            "full_name",
            "email",
            "mobile_number",
            "is_mobile_number",
            "gender",
            "date_of_birth",
            "city",
            "locality",
            "pincode",
            "bio",
            "profile_image",
            "created_at",
            "updated_at",
        ]
        
        read_only_fields = [
            "created_at",
            "updated_at"
        ]
        
    def update(self, instance, validated_data):
        user_data = validated_data.pop("user", {})
            
        user = instance.user
            
        for field, value in user_data.items():
            setattr(user,field, value)
            
        if user_data:
            user.save()
                
                
        for field, value in validated_data.items():
            setattr(instance, field, value)
                
        instance.save()

            
        return instance
