from django.db import transaction
from django.db.models.signals import pre_delete
from django.dispatch import receiver

from advertisements.models import Advertisement

from .models import AdQuota


@receiver(pre_delete, sender=Advertisement)
def keep_count_when_ad_deleted(sender, instance, **kwargs):
    """Deleting an ad must not give the free ad (or a credit) back.

    Before the ad is removed, make sure the counter includes every ad the
    seller still has, so older ads posted before the counter existed count too.
    """
    with transaction.atomic():
        quota, _ = AdQuota.objects.get_or_create(user_id=instance.seller_id)
        quota = AdQuota.objects.select_for_update().get(pk=quota.pk)
        ads_now = Advertisement.objects.filter(seller_id=instance.seller_id).count()
        if ads_now > quota.ads_posted:
            quota.ads_posted = ads_now
            quota.save(update_fields=["ads_posted", "updated_at"])
