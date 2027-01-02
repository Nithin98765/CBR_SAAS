
import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


class WhatsappAccount(models.Model):

    ACCOUNT_TYPE_CHOICES = [
        ("central", "Discuss Central Account"),
        ("seller", "Seller Business Account"),
    ]

    PROVIDER_CHOICES = [
        ("openbsp", "OpenBSP"),
    ]

    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("connected", "Connected"),
        ("disconnected", "Disconnected"),
    ]

    # Account ownership
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="whatsapp_accounts",
        null=True,
        blank=True,
    )

    account_type = models.CharField(
        max_length=20,
        choices=ACCOUNT_TYPE_CHOICES,
    )

    provider = models.CharField(
        max_length=20,
        choices=PROVIDER_CHOICES,
        default="openbsp",
    )

    # OpenBSP / Meta identifiers
    provider_account_id = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        unique=True,
    )

    waba_id = models.CharField(
        max_length=100,
        default="",
        blank=True,
    )

    phone_number_id = models.CharField(
        max_length=100,
        default="",
        blank=True,
    )

    phone_number = models.CharField(
        max_length=20,
        default="",
        blank=True,
    )

    display_name = models.CharField(
        max_length=100,
        default="",
        blank=True,
    )

    organization_id = models.CharField(
        max_length=100,
        default="",
        blank=True,
    )

    # Seller-specific Meta webhook configuration
    webhook_id = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )

    callback_url = models.URLField(
        max_length=500,
        null=True,
        blank=True,
        unique=True,
    )

    meta_verify_token_hash = models.CharField(
        max_length=128,
        blank=True,
        default="",
    )

    # OpenBSP onboarding reference
    onboarding_token_id = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        unique=True,
    )

    # Connection lifecycle
    connection_status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending",
    )

    is_active = models.BooleanField(default=True)

    connected_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "whatsapp_accounts"

        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(account_type="central", owner__isnull=True)
                    | Q(account_type="seller", owner__isnull=False)
                ),
                name="whatsapp_account_owner_type_check",
            ),

            models.UniqueConstraint(
                fields=["account_type"],
                condition=Q(account_type="central"),
                name="unique_central_account",
            ),

            models.UniqueConstraint(
                fields=["owner", "connection_status"],
                condition=Q(connection_status="connected"),
                name="unique_connected_account_per_seller",
            ),
        ]

        indexes = [
            models.Index(
                fields=["account_type", "connection_status"],
                name="w_a_type_status_idx",
            ),
            models.Index(
                fields=["owner", "is_active"],
                name="w_a_owner_active_idx",
            ),
        ]

        ordering = ["-created_at"]

    def __str__(self):
        if self.account_type == "central":
            return "Discuss Central Account"

        return f"WhatsApp Account ({self.owner_id})"
