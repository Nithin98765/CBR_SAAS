"""Free ad limit and category plans.

Every user gets FREE_AD_LIMIT free ads. After that, posting in a category
needs an active Subscription for that category.
"""

from decimal import Decimal

from django.utils import timezone

from .models import AdQuota, Subscription

FREE_AD_LIMIT = 1

PLAN_BASE_PRICE = Decimal("99.00")
GST_RATE = Decimal("0.18")
PLAN_VALIDITY_DAYS = 30

# The payment gateway is not connected yet, so plans cannot be bought.
PAYMENTS_LIVE = False


def get_quota(user, lock=False):
    """The user's AdQuota row. lock=True holds it until the transaction ends."""
    quota, _ = AdQuota.objects.get_or_create(user=user)
    if lock:
        quota = AdQuota.objects.select_for_update().get(pk=quota.pk)
    return quota


def ads_posted(user, quota=None):
    """Ads ever posted. Older ads from before the counter existed count too."""
    quota = quota or get_quota(user)
    return max(quota.ads_posted, user.advertisements.count())


def free_ads_left(user, quota=None):
    return max(FREE_AD_LIMIT - ads_posted(user, quota), 0)


def active_subscriptions(user):
    return Subscription.objects.filter(
        user=user,
        status=Subscription.STATUS_ACTIVE,
        expires_at__gt=timezone.now(),
    )


def has_active_subscription(user, category):
    return active_subscriptions(user).filter(category=category).exists()


def can_post(user, category, quota=None):
    """Can this user publish one more ad in this category right now?"""
    if user.is_staff:
        return True
    if free_ads_left(user, quota) > 0:
        return True
    return has_active_subscription(user, category)


def record_post(quota):
    """Count one more posted ad. Call inside the transaction that saves the ad."""
    quota.ads_posted = max(quota.ads_posted, quota.user.advertisements.count() - 1) + 1
    quota.save(update_fields=["ads_posted", "updated_at"])


def plan_bill():
    gst = (PLAN_BASE_PRICE * GST_RATE).quantize(Decimal("0.01"))
    total = (PLAN_BASE_PRICE + gst).quantize(Decimal("1"))
    return {"base": PLAN_BASE_PRICE, "gst": gst, "total": total}
