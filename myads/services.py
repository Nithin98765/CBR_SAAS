import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from advertisements.models import Advertisement
from myaccount.services import send_email
from subscriptions.models import AdCharge
from subscriptions.services import has_credit

from .models import AdLifetime

logger = logging.getLogger(__name__)

AD_LIFETIME = timedelta(days=90)
EXPIRED = "expired"
# Statuses a seller can edit; the ad then goes back to review
EDITABLE_STATUSES = ("draft", "pending", "published", "paused", "rejected")
EXPIRE_BATCH = 500

DEFAULT_FRONTEND_URL = "https://cbp-react-frontend.onrender.com"


def frontend_url(path=""):
    base = getattr(settings, "FRONTEND_URL", "") or DEFAULT_FRONTEND_URL
    return f"{base.rstrip('/')}{path}"


def start_clock(advertisement, now=None):
    """Start the 90 days the first time an ad is approved. Later approvals (after edits) keep the date."""
    now = now or timezone.now()
    lifetime, _ = AdLifetime.objects.get_or_create(advertisement=advertisement)
    if lifetime.expires_at is None:
        lifetime.published_at = now
        lifetime.expires_at = now + AD_LIFETIME
        lifetime.save(update_fields=["published_at", "expires_at", "updated_at"])
    return lifetime


def paid_with_credit(ad_id):
    return AdCharge.objects.filter(advertisement_id=ad_id, kind="post", refunded=False).exists()


def renew_cost(user, advertisement, lifetime=None):
    """How renewing this ad is paid for: "free", "credit" or "none" (needs a package)."""
    if user.is_staff:
        return "free"
    if lifetime is None:
        lifetime = AdLifetime.objects.filter(advertisement=advertisement).first()
    if not paid_with_credit(advertisement.pk) and not (lifetime and lifetime.free_renewal_used):
        return "free"
    if has_credit(user, advertisement.category):
        return "credit"
    return "none"


def expire_due_ads(now=None):
    """Mark live ads whose 90 days are over as expired, and tell the sellers. Returns how many."""
    now = now or timezone.now()
    due = list(
        AdLifetime.objects.filter(expires_at__lte=now, advertisement__status="published")
        .select_related("advertisement__seller")
        .order_by("expires_at")[:EXPIRE_BATCH]
    )
    count = 0
    for lifetime in due:
        with transaction.atomic():
            ad = Advertisement.objects.select_for_update().filter(pk=lifetime.advertisement_id, status="published").first()
            if ad is None:
                continue
            ad.status = EXPIRED
            ad.save(update_fields=["status", "updated_at"])
            AdLifetime.objects.filter(pk=lifetime.pk).update(expired_at=now)
        count += 1
        notify_expired(ad)
    return count


def _seller_email(ad):
    seller = ad.seller
    return seller.email if seller and seller.email and seller.is_active else None


def notify_expired(ad):
    to = _seller_email(ad)
    if not to:
        return
    try:
        send_email(
            to,
            ad.seller.full_name,
            "Your DISCUSS ad has expired",
            f"Hi {ad.seller.full_name},\n\n"
            f"Your ad \"{ad.title}\" was live for 90 days and has now expired, so buyers can't see it.\n\n"
            f"You can renew it from My Listings: {frontend_url('/account/listings')}\n",
        )
    except Exception:
        logger.exception("Could not send the expiry email for ad %s", ad.pk)


def notify_rejected(ad):
    to = _seller_email(ad)
    if not to:
        return
    reason = ad.moderation_reason or "It did not meet our listing rules."
    try:
        send_email(
            to,
            ad.seller.full_name,
            "Your DISCUSS ad was not approved",
            f"Hi {ad.seller.full_name},\n\n"
            f"Your ad \"{ad.title}\" was not approved.\n"
            f"Reason: {reason}\n\n"
            "Your free ad (or listing credit) has been given back. You can fix the ad and resubmit it "
            f"from My Listings: {frontend_url('/account/listings')}\n",
        )
    except Exception:
        logger.exception("Could not send the rejection email for ad %s", ad.pk)
