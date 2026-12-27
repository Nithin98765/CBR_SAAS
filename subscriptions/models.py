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


# Listing packages are sold for these categories only (see the billing specification)
PACK_CATEGORIES = [
    ("properties", "Properties"),
    ("cars", "Cars"),
]


class CreditPack(models.Model):
    """Prepaid listing credits for one category, valid for 90 days.

    Created when a package is paid for. Payments are not live yet, so there are none for now.
    """

    SOURCE_CHOICES = [
        ("payment", "Online payment"),
        ("custom", "Custom plan"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="credit_packs",
    )
    category = models.CharField(max_length=20, choices=PACK_CATEGORIES)
    credits_total = models.PositiveIntegerField()
    credits_used = models.PositiveIntegerField(default=0)
    # Rupees, GST included
    price_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    source = models.CharField(max_length=20, choices=SOURCE_CHOICES, default="payment")
    payment_reference = models.CharField(max_length=100, blank=True, default="")
    activated_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["expires_at"]
        indexes = [
            models.Index(fields=["user", "category", "expires_at"], name="pack_user_cat_exp_idx"),
        ]

    def __str__(self):
        return f"{self.user} - {self.credits_total} {self.get_category_display()} credits"

    @property
    def credits_left(self):
        return max(self.credits_total - self.credits_used, 0)

    @property
    def is_active(self):
        # Unused credits expire with the package
        return self.credits_left > 0 and self.expires_at > timezone.now()


class AdCharge(models.Model):
    """The credit pack that paid for posting or renewing an ad. Free ads have no charge."""

    KIND_CHOICES = [
        ("post", "Posted the ad"),
        ("renewal", "Renewed the ad"),
    ]

    # Kept as a plain id so the record stays when the ad is deleted
    advertisement_id = models.PositiveIntegerField(db_index=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="ad_charges",
    )
    pack = models.ForeignKey(CreditPack, on_delete=models.SET_NULL, null=True, blank=True, related_name="charges")
    kind = models.CharField(max_length=20, choices=KIND_CHOICES, default="post")
    # A rejected ad gives its credit back to the same pack
    refunded = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Ad {self.advertisement_id} - {self.get_kind_display()}"


class CustomPlanRequest(models.Model):
    """A request for more listings than the published packages. The team follows up."""

    STATUS_CHOICES = [
        ("new", "New"),
        ("contacted", "Contacted"),
        ("closed", "Closed"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="custom_plan_requests",
    )
    category = models.CharField(max_length=20, choices=PACK_CATEGORIES)
    listings = models.PositiveIntegerField()
    # Price of one listing = price of 10 listings / 10; total = that x listings (GST included)
    price_per_listing = models.DecimalField(max_digits=10, decimal_places=2)
    total_price = models.DecimalField(max_digits=12, decimal_places=2)
    business_name = models.CharField(max_length=120)
    contact_name = models.CharField(max_length=80)
    contact_mobile = models.CharField(max_length=16)
    notes = models.TextField(max_length=500, blank=True, default="")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="new")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.business_name} - {self.listings} {self.get_category_display()} listings"
