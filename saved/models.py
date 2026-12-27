from django.conf import settings
from django.db import models


class Favourite(models.Model):
    """A listing the user marked with the heart."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="favourites")
    # Listing id as the website uses it (an advertisement id, or a sample listing's id).
    listing_id = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "listing_id"], name="unique_favourite_per_user"),
        ]

    def __str__(self):
        return f"{self.user} - {self.listing_id}"


class SavedSearch(models.Model):
    """A search (filters) the user saved to come back to."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_searches")
    label = models.CharField(max_length=150)
    # Website path with the filters, e.g. /categories/cars?sub=SUV
    path = models.CharField(max_length=500)
    # Daily email with new matching ads
    alerts = models.BooleanField(default=True)
    # New ads approved after this time are emailed in the next daily alert
    last_alerted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "path"], name="unique_saved_search_per_user"),
        ]

    def __str__(self):
        return f"{self.user} - {self.label}"


class UserPreferences(models.Model):
    """Notification and privacy switches, grouped by section: {"settings": {...}, "notifications": {...}}."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="preferences")
    data = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user} preferences"
