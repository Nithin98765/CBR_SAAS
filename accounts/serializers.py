import re
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from django.contrib.auth import authenticate

from .models import CustomUser, UserProfile


class SignupSerializer(serializers.Serializer):

    full_name = serializers.CharField(max_length=150)
    
    email = serializers.EmailField(max_length=255, required=False, allow_blank=True)

    mobile_number = serializers.CharField(max_length=16)

    password = serializers.CharField(write_only=True, trim_whitespace=False)

    confirm_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_full_name(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError("Full name is required.")

        return value
    
    def validate_email(self, value):
        if value:
            value = value.strip()
            if CustomUser.objects.filter(email=value).exists():
                raise serializers.ValidationError(
                    "This email address is already registered."
                )
        return value
    

    def validate_mobile_number(self, value):
        value = value.strip()

        # International format, e.g. +919876543210
        if not re.fullmatch(r"\+[1-9]\d{7,14}", value):
            raise serializers.ValidationError(
                "Enter a valid mobile number with country code."
            )

        if CustomUser.objects.filter(mobile_number=value).exists():
            raise serializers.ValidationError(
                "This mobile number is already registered."
            )

        return value

    def validate(self, attrs):

        if attrs["password"] != attrs["confirm_password"]:
            raise serializers.ValidationError(
                {"confirm_password": "Passwords do not match."}
            )

        validate_password(attrs["password"])

        return attrs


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
