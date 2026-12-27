from django.db import models

from advertisements.models import Advertisement


class AdLifetime(models.Model):
    """When an ad went live and when it expires (90 days after it was first approved, or renewed)."""

    advertisement = models.OneToOneField(
        Advertisement,
        on_delete=models.CASCADE,
        related_name="lifetime",
    )
    published_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    expired_at = models.DateTimeField(null=True, blank=True)
    renew_count = models.PositiveIntegerField(default=0)
    # The free ad can be renewed once for free
    free_renewal_used = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Ad {self.advertisement_id} expires {self.expires_at}"
