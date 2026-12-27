import re

from django.utils import timezone
from rest_framework import serializers

from accounts.models import CustomUser, UserProfile

PHONE_PATTERN = re.compile(r"\+[1-9]\d{7,14}")


def clean_phone(value):
    return re.sub(r"[\s-]", "", value or "")


class ProfileUpdateSerializer(serializers.Serializer):
    """Fields a user may change on their own profile. Email and mobile change through a code."""

    full_name = serializers.CharField(max_length=150, required=False)
    display_name = serializers.CharField(max_length=80, required=False, allow_blank=True)
    alternate_mobile = serializers.CharField(max_length=20, required=False, allow_blank=True)
    gender = serializers.ChoiceField(choices=UserProfile.GENDER_CHOICES, required=False, allow_blank=True)
    date_of_birth = serializers.DateField(required=False, allow_null=True)
    city = serializers.CharField(max_length=100, required=False, allow_blank=True)
    locality = serializers.CharField(max_length=150, required=False, allow_blank=True)
    pincode = serializers.CharField(max_length=6, required=False, allow_blank=True)
    bio = serializers.CharField(max_length=500, required=False, allow_blank=True)

    def validate_full_name(self, value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError("Enter your full name.")
        return value

    def validate_alternate_mobile(self, value):
        value = clean_phone(value)
        if not value:
            return ""
        if not PHONE_PATTERN.fullmatch(value):
            raise serializers.ValidationError("Enter a valid mobile number with country code.")
        user = self.context["user"]
        if value == user.mobile_number:
            raise serializers.ValidationError("Enter a number different from your main mobile number.")
        if CustomUser.objects.filter(mobile_number=value).exclude(pk=user.pk).exists():
            raise serializers.ValidationError("This number is the main number of another account.")
        return value

    def validate_date_of_birth(self, value):
        if value and (value > timezone.localdate() or value.year < 1900):
            raise serializers.ValidationError("Enter a valid date of birth.")
        return value

    def validate_pincode(self, value):
        value = value.strip()
        if value and not re.fullmatch(r"\d{6}", value):
            raise serializers.ValidationError("Enter a 6-digit PIN code.")
        return value
