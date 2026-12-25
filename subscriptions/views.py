from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services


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
