from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from advertisements.models import Advertisement

from .services import notify_rejected, start_clock


@receiver(post_save, sender=Advertisement)
def track_ad_status(sender, instance, created, **kwargs):
    """Start the 90-day clock when an ad is first approved; email the seller when it is rejected.

    The status before saving is remembered by the subscriptions app's pre_save signal.
    """
    before = getattr(instance, "_status_before_save", None)
    if instance.status == "published" and (created or before != "published"):
        start_clock(instance)
    if instance.status == "rejected" and not created and before != "rejected":
        transaction.on_commit(lambda: notify_rejected(instance))
