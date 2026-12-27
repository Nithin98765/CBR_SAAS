from django.contrib import admin

from .models import AdLifetime


@admin.register(AdLifetime)
class AdLifetimeAdmin(admin.ModelAdmin):
    list_display = ["advertisement", "published_at", "expires_at", "expired_at", "renew_count", "free_renewal_used"]
    list_filter = ["free_renewal_used"]
    search_fields = ["advertisement__title", "advertisement__seller__email"]
