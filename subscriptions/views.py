import re
from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from .models import PACK_CATEGORIES, CustomPlanRequest

MAX_CUSTOM_REQUESTS_PER_DAY = 5


class AdQuotaAPIView(APIView):
    """The signed-in user's free ad count and active category plans."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        quota = services.get_quota(user)
        bill = services.plan_bill()

        return Response(
            {
                "free_ad_limit": services.FREE_AD_LIMIT,
                "ads_posted": services.ads_posted(user, quota),
                "free_ads_left": services.free_ads_left(user, quota),
                "unlimited": user.is_staff,
                "payments_live": services.PAYMENTS_LIVE,
                "plan": {
                    "base_price": str(bill["base"]),
                    "gst": str(bill["gst"]),
                    "total": str(bill["total"]),
                    "validity_days": services.PLAN_VALIDITY_DAYS,
                },
                "listing_prices": {
                    category: str(services.listing_price(category)) for category in services.LISTING_PACKAGES
                },
                "credit_packs": [
                    {
                        "category": pack.category,
                        "credits_total": pack.credits_total,
                        "credits_left": pack.credits_left,
                        "expires_at": pack.expires_at,
                    }
                    for pack in services.active_packs(user)
                ],
                "active_subscriptions": [
                    {
                        "category": subscription.category,
                        "starts_at": subscription.starts_at,
                        "expires_at": subscription.expires_at,
                    }
                    for subscription in services.active_subscriptions(user)
                ],
            }
        )


class CustomPlanSerializer(serializers.Serializer):
    category = serializers.ChoiceField(choices=PACK_CATEGORIES)
    listings = serializers.IntegerField(min_value=11, max_value=10000)
    business_name = serializers.CharField(max_length=120)
    contact_name = serializers.CharField(max_length=80)
    contact_mobile = serializers.CharField(max_length=20)
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True)

    def validate_contact_mobile(self, value):
        value = re.sub(r"[\s-]", "", value)
        if not re.fullmatch(r"\+[1-9]\d{7,14}", value):
            raise serializers.ValidationError("Enter a valid mobile number with country code.")
        return value


class CustomPlanRequestAPIView(APIView):
    """Request a custom plan: price = price of one listing x number of listings."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = CustomPlanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        recent = CustomPlanRequest.objects.filter(
            user=request.user, created_at__gte=timezone.now() - timedelta(days=1)
        ).count()
        if recent >= MAX_CUSTOM_REQUESTS_PER_DAY:
            return Response(
                {"detail": "You have sent several requests today. Our team will contact you soon."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        plan = CustomPlanRequest.objects.create(
            user=request.user,
            category=data["category"],
            listings=data["listings"],
            price_per_listing=services.listing_price(data["category"]),
            total_price=services.custom_plan_price(data["category"], data["listings"]),
            business_name=data["business_name"].strip(),
            contact_name=data["contact_name"].strip(),
            contact_mobile=data["contact_mobile"],
            notes=data.get("notes", "").strip(),
        )
        return Response(
            {
                "id": plan.id,
                "listings": plan.listings,
                "price_per_listing": str(plan.price_per_listing),
                "total_price": str(plan.total_price),
                "message": "Request sent. Our team will contact you to confirm.",
            },
            status=status.HTTP_201_CREATED,
        )
