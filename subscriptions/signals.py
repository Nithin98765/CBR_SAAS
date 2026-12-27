from django.db import transaction
from django.db.models.signals import post_save, pre_delete, pre_save
from django.dispatch import receiver

from advertisements.models import Advertisement

from .models import AdQuota
from .services import counted_ads, refund_credit


def _locked_quota(user_id):
    quota, _ = AdQuota.objects.get_or_create(user_id=user_id)
    return AdQuota.objects.select_for_update().get(pk=quota.pk)


@receiver(pre_delete, sender=Advertisement)
def keep_count_when_ad_deleted(sender, instance, **kwargs):
    """Deleting an ad must not give the free ad (or a credit) back.

    Before the ad is removed, make sure the counter includes every ad the
    seller still has, so older ads posted before the counter existed count too.
    Rejected ads are not counted: they already gave the free ad back.
    """
    with transaction.atomic():
        quota = _locked_quota(instance.seller_id)
        ads_now = counted_ads(instance.seller_id)
        if ads_now > quota.ads_posted:
            quota.ads_posted = ads_now
            quota.save(update_fields=["ads_posted", "updated_at"])


@receiver(pre_save, sender=Advertisement)
def remember_old_status(sender, instance, **kwargs):
    instance._status_before_save = (
        Advertisement.objects.filter(pk=instance.pk).values_list("status", flat=True).first()
        if instance.pk else None
    )


@receiver(post_save, sender=Advertisement)
def give_back_free_ad_when_rejected(sender, instance, created, **kwargs):
    """A rejected ad gives its free ad or credit back.

    Resubmitting it (or an admin approving it after all) never needs a credit: it only
    counts towards the free ad again.
    """
    before = getattr(instance, "_status_before_save", None)
    if created or before is None or before == instance.status:
        return
    rejected_now = instance.status == "rejected"
    if rejected_now == (before == "rejected"):
        return

    with transaction.atomic():
        quota = _locked_quota(instance.seller_id)
        if rejected_now:
            if refund_credit(instance.pk):
                return
            # counted_ads() already leaves this ad out; count it too before taking it off,
            # for ads posted before the counter existed
            others = counted_ads(instance.seller_id)
            quota.ads_posted = max(quota.ads_posted, others + 1) - 1
            quota.save(update_fields=["ads_posted", "updated_at"])
        else:
            quota.ads_posted = max(quota.ads_posted, counted_ads(instance.seller_id) - 1) + 1
            quota.save(update_fields=["ads_posted", "updated_at"])
