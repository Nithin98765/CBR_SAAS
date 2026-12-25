from django.conf import settings
from django.db import models
from django.utils import timezone

from advertisements.models import Advertisement


class AdQuota(models.Model):
    """How many ads a user has ever posted. Deleting an ad does not lower it."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="ad_quota",
    )
    ads_posted = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user} - {self.ads_posted} ads posted"


class Subscription(models.Model):
    """A category plan: unlimited ads in one category until it expires."""

    STATUS_PENDING = "pending"
    STATUS_ACTIVE = "active"
    STATUS_EXPIRED = "expired"
    STATUS_CANCELLED = "cancelled"

    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending payment"),
        (STATUS_ACTIVE, "Active"),
        (STATUS_EXPIRED, "Expired"),
        (STATUS_CANCELLED, "Cancelled"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="subscriptions",
    )
    category = models.CharField(max_length=30, choices=Advertisement.CATEGORY_CHOICES)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)

    # Amount charged in rupees, GST included (for example 117.00).
    amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    # Order / payment id from the payment gateway, once it is connected.
    payment_reference = models.CharField(max_length=100, blank=True, default="")

    starts_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "category", "status"], name="sub_user_cat_status_idx"),
        ]

    def __str__(self):
        return f"{self.user} - {self.get_category_display()} ({self.get_status_display()})"

    @property
    def is_active(self):
        return (
            self.status == self.STATUS_ACTIVE
            and self.expires_at is not None
            and self.expires_at > timezone.now()
        )
