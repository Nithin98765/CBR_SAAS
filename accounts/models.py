from django.db import models
from django.contrib.auth.models import (
    AbstractBaseUser,
    BaseUserManager,
    PermissionsMixin,
)
from django.conf import settings

# =====================================
# CUSTOM USER MANAGER
# =====================================


class CustomUserManager(BaseUserManager):

    def create_user(self, mobile_number=None, password=None, **extra_fields):

        # Mobile number is optional; stored as NULL when not given
        mobile_number = (mobile_number or "").strip() or None

        user = self.model(mobile_number=mobile_number, **extra_fields)

        user.set_password(password)
        user.save(using=self._db)

        return user

    def create_superuser(self, mobile_number, password=None, **extra_fields):

        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("is_mobile_verified", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True")

        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True")

        return self.create_user(mobile_number, password, **extra_fields)


# =====================================
# CUSTOM USER MODEL
# =====================================


class CustomUser(AbstractBaseUser, PermissionsMixin):

    mobile_number = models.CharField(max_length=16, unique=True, null=True, blank=True)

    email = models.EmailField(max_length=255, unique=True, null=True, blank=True)
    
    google_id = models.CharField(max_length=255, unique=True, null=True, blank=True)

    full_name = models.CharField(max_length=150)

    is_active = models.BooleanField(default=False)

    is_staff = models.BooleanField(default=False)

    is_superuser = models.BooleanField(default=False)

    is_mobile_verified = models.BooleanField(default=False)

    is_email_verified = models.BooleanField(default=False)

    date_joined = models.DateTimeField(auto_now_add=True)

    objects = CustomUserManager()

    USERNAME_FIELD = "mobile_number"

    REQUIRED_FIELDS = ["full_name", "email"]

    def __str__(self):
        # Mobile number is optional, so fall back to email / name (must always return text)
        return self.mobile_number or self.email or self.full_name


# =====================================
# MOBILE OTP MODEL
# =====================================


class MobileOTP(models.Model):

    class OTPPurpose(models.TextChoices):

        MOBILE_VERIFICATION = ("MOBILE_VERIFICATION", "Mobile Verification")

        PASSWORD_RESET = ("PASSWORD_RESET", "Password Reset")

        EMAIL_VERIFICATION = ("EMAIL_VERIFICATION", "Email Verification")

        LOGIN_OTP = ("LOGIN_OTP", "Login OTP")

    user = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name="otp_records"
    )

    otp_hash = models.CharField(max_length=128)

    purpose = models.CharField(max_length=30, choices=OTPPurpose.choices)

    expires_at = models.DateTimeField()

    attempts = models.PositiveSmallIntegerField(default=0)

    is_used = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:

        ordering = ["-created_at"]

        indexes = [
            models.Index(fields=["user", "purpose", "is_used"]),
        ]

    def __str__(self):
        return f"{self.user.mobile_number} - {self.purpose}"


# ====================================

# USER PROFILE MODEL

# =====================================


class UserProfile(models.Model):
    GENDER_CHOICES = [
        ("male", "Male"),
        ("female", "Female"),
        ("other", "Other"),
        ("prefer_not_to_say", "Prefer not to say"),
    ]
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )

    gender = models.CharField(
        max_length=30, choices=GENDER_CHOICES, blank=True, default=""
    )
    date_of_birth = models.DateField(null=True, blank=True)

    city = models.CharField(max_length=100, blank=True, default="")
    locality = models.CharField(max_length=150, blank=True, default="")
    pincode = models.CharField(max_length=6, blank=True, default="")

    # Preferred location for Discuss recommendations

    preferred_latitude = models.FloatField(null=True, blank=True)

    preferred_longitude = models.FloatField(null=True, blank=True)

    preferred_country = models.CharField(max_length=100, blank=True, default="")

    preferred_state = models.CharField(max_length=100, blank=True, default="")

    preferred_district = models.CharField(max_length=100, blank=True, default="")

    preferred_city = models.CharField(max_length=100, blank=True, default="")

    preferred_locality = models.CharField(max_length=150, blank=True, default="")

    preferred_pincode = models.CharField(max_length=10, blank=True, default="")

    preferred_location_source = models.CharField(
        max_length=20,
        choices=[
            ("current", "Current Location"),
            ("manual", "Manual Selection"),
        ],
        blank=True,
        default="",
    )

    bio = models.TextField(max_length=500, blank=True, default="")
    profile_image = models.ImageField(upload_to="profiles/", null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Profile - {self.user.full_name}"
