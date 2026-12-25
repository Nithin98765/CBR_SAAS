from django.contrib import admin

from .models import AdQuota, Subscription


@admin.register(AdQuota)
class AdQuotaAdmin(admin.ModelAdmin):
    list_display = ["user", "ads_posted", "updated_at"]
    search_fields = ["user__mobile_number", "user__email"]


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ["user", "category", "status", "amount", "starts_at", "expires_at"]
    list_filter = ["status", "category"]
    search_fields = ["user__mobile_number", "user__email", "payment_reference"]
