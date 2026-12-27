from django.conf import settings
from django.db import models


class AccountExtras(models.Model):
    """Profile extras and the delete-account state, kept beside the accounts app."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="account_extras",
    )
    display_name = models.CharField(max_length=80, blank=True, default="")
    # Optional second number buyers can call. Not verified.
    alternate_mobile = models.CharField(max_length=16, blank=True, default="")

    # Delete account: hidden now, deleted for good after delete_after unless the user signs in.
    deletion_requested_at = models.DateTimeField(null=True, blank=True)
    delete_after = models.DateTimeField(null=True, blank=True, db_index=True)
    # {advertisement id: status before it was hidden}
    hidden_ads = models.JSONField(default=dict, blank=True)
    # Set when a sign-in cancels a deletion; the next profile read reports it once.
    deletion_cancelled_notice = models.BooleanField(default=False)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "account extras"
        verbose_name_plural = "account extras"

    def __str__(self):
        return f"Extras - {self.user}"

    @property
    def deletion_pending(self):
        return self.delete_after is not None


class AccountCode(models.Model):
    """A 6-digit code for an email change, a mobile change or deleting the account."""

    class Purpose(models.TextChoices):
        EMAIL = "email", "Change email"
        MOBILE = "mobile_number", "Change mobile number"
        DELETE = "delete", "Delete account"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="account_codes",
    )
    purpose = models.CharField(max_length=20, choices=Purpose.choices)
    # The new email or mobile number the code is for (empty for delete)
    new_value = models.CharField(max_length=255, blank=True, default="")
    code_hash = models.CharField(max_length=255)
    attempts = models.PositiveSmallIntegerField(default=0)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "purpose"], name="one_account_code_per_purpose"),
        ]

    def __str__(self):
        return f"{self.get_purpose_display()} code for {self.user}"


class JobRun(models.Model):
    """When a scheduled job last ran, so the daily jobs run once a day across all server processes."""

    name = models.CharField(max_length=50, unique=True)
    last_run = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.name} (last run {self.last_run})"
