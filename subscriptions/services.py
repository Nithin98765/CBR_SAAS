"""Free ad limit, listing credits and category plans.

Every user gets FREE_AD_LIMIT free ads. After that, each ad uses 1 listing credit
from a prepaid pack for its category (Properties or Cars). A rejected ad gives its
free ad or credit back. Unused credits expire 90 days after the pack is activated.
"""

from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from advertisements.models import Advertisement

from .models import AdCharge, AdQuota, CreditPack, Subscription

FREE_AD_LIMIT = 1

PLAN_BASE_PRICE = Decimal("99.00")
GST_RATE = Decimal("0.18")
PLAN_VALIDITY_DAYS = 30

# The payment gateway is not connected yet, so plans cannot be bought.
PAYMENTS_LIVE = False

# Price of 10 listings, GST included. One listing costs a tenth of it.
LISTING_PACKAGES = {
    "properties": Decimal("599"),
    "cars": Decimal("199"),
}
CREDITS_PER_BLOCK = 10
PACKAGE_VALIDITY = timedelta(days=90)

# Ad category (advertisements app) -> listing pack category
AD_CATEGORY_TO_PACK = {
    "property": "properties",
    "car": "cars",
}


def listing_price(pack_category):
    """Price of one listing: the 10-listing price divided by 10 (599 -> 59.90)."""
    return (LISTING_PACKAGES[pack_category] / CREDITS_PER_BLOCK).quantize(Decimal("0.01"))


def custom_plan_price(pack_category, listings):
    """Custom plan: price of one listing x number of listings."""
    return (listing_price(pack_category) * listings).quantize(Decimal("0.01"))


def active_packs(user, pack_category=None):
    """Packs with credits left that have not expired, soonest to expire first."""
    packs = CreditPack.objects.filter(
        user=user,
        expires_at__gt=timezone.now(),
        credits_used__lt=F("credits_total"),
    )
    if pack_category:
        packs = packs.filter(category=pack_category)
    return packs.order_by("expires_at", "id")


def has_credit(user, ad_category):
    pack_category = AD_CATEGORY_TO_PACK.get(ad_category)
    return bool(pack_category) and active_packs(user, pack_category).exists()


def use_credit(user, ad_id, ad_category, kind="post"):
    """Take 1 credit for this ad from the pack that expires first. Returns the charge, or None."""
    pack_category = AD_CATEGORY_TO_PACK.get(ad_category)
    if not pack_category:
        return None
    with transaction.atomic():
        pack = active_packs(user, pack_category).select_for_update().first()
        if pack is None:
            return None
        pack.credits_used += 1
        pack.save(update_fields=["credits_used"])
        return AdCharge.objects.create(advertisement_id=ad_id, user=user, pack=pack, kind=kind)


def refund_credit(ad_id):
    """Give the credit that posted this ad back to its pack. Returns True if there was one."""
    with transaction.atomic():
        charge = (
            AdCharge.objects.select_for_update()
            .filter(advertisement_id=ad_id, kind="post", refunded=False)
            .first()
        )
        if charge is None:
            return False
        if charge.pack_id:
            CreditPack.objects.filter(pk=charge.pack_id, credits_used__gt=0).update(credits_used=F("credits_used") - 1)
        charge.refunded = True
        charge.save(update_fields=["refunded"])
        return True


def credit_paid_ad_ids(user_id):
    return AdCharge.objects.filter(user_id=user_id, kind="post", refunded=False).values_list("advertisement_id", flat=True)


def get_quota(user, lock=False):
    """The user's AdQuota row. lock=True holds it until the transaction ends."""
    quota, _ = AdQuota.objects.get_or_create(user=user)
    if lock:
        quota = AdQuota.objects.select_for_update().get(pk=quota.pk)
    return quota


def counted_ads(user_id):
    """Ads the seller has now that use up a free ad. Rejected ads and ads paid with a credit don't count."""
    return (
        Advertisement.objects.filter(seller_id=user_id)
        .exclude(status="rejected")
        .exclude(id__in=credit_paid_ad_ids(user_id))
        .count()
    )


def ads_posted(user, quota=None):
    """Ads ever posted. Older ads from before the counter existed count too; rejected ads don't."""
    quota = quota or get_quota(user)
    return max(quota.ads_posted, counted_ads(user.pk))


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
    return has_credit(user, category) or has_active_subscription(user, category)


def charge_ad(quota, advertisement):
    """Use the free ad, or else 1 credit, for an ad that has just started counting.

    Call after the ad is saved (inside the same transaction). Staff and plan holders
    without credits just add to the counter.
    """
    # Ads counted before this one (it is already saved, so take it off)
    before = max(quota.ads_posted, counted_ads(quota.user_id) - 1)
    if before >= FREE_AD_LIMIT and not quota.user.is_staff:
        if use_credit(quota.user, advertisement.pk, advertisement.category):
            return "credit"
    quota.ads_posted = before + 1
    quota.save(update_fields=["ads_posted", "updated_at"])
    return "free"


def record_post(quota, advertisement=None):
    """Count one more posted ad. Call inside the transaction that saves the ad."""
    if advertisement is not None:
        return charge_ad(quota, advertisement)
    quota.ads_posted = max(quota.ads_posted, counted_ads(quota.user_id) - 1) + 1
    quota.save(update_fields=["ads_posted", "updated_at"])
    return "free"


def plan_bill():
    gst = (PLAN_BASE_PRICE * GST_RATE).quantize(Decimal("0.01"))
    total = (PLAN_BASE_PRICE + gst).quantize(Decimal("1"))
    return {"base": PLAN_BASE_PRICE, "gst": gst, "total": total}
