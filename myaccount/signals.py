from django.db.models.signals import post_save
from django.dispatch import receiver
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken

from .services import cancel_deletion


@receiver(post_save, sender=OutstandingToken)
def cancel_deletion_on_sign_in(sender, instance, created, **kwargs):
    """New sign-in tokens mean the user signed in again: cancel a pending deletion.

    Covers every sign-in path (password + code, Google, admin) without changing them.
    """
    if created and instance.user_id:
        cancel_deletion(instance.user)
