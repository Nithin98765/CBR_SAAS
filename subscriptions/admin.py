from django.contrib import admin

from .models import AdCharge, AdQuota, CreditPack, CustomPlanRequest, Subscription


@admin.register(AdQuota)
class AdQuotaAdmin(admin.ModelAdmin):
    list_display = ["user", "ads_posted", "updated_at"]
    search_fields = ["user__mobile_number", "user__email"]


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ["user", "category", "status", "amount", "starts_at", "expires_at"]
    list_filter = ["status", "category"]
    search_fields = ["user__mobile_number", "user__email", "payment_reference"]


@admin.register(CreditPack)
class CreditPackAdmin(admin.ModelAdmin):
    """Packs are created by payments, so staff can only look at them."""

    list_display = ["user", "category", "credits_total", "credits_used", "price_paid", "activated_at", "expires_at"]
    list_filter = ["category", "source"]
    search_fields = ["user__mobile_number", "user__email", "payment_reference"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(AdCharge)
class AdChargeAdmin(admin.ModelAdmin):
    list_display = ["advertisement_id", "user", "kind", "pack", "refunded", "created_at"]
    list_filter = ["kind", "refunded"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(CustomPlanRequest)
class CustomPlanRequestAdmin(admin.ModelAdmin):
    list_display = ["business_name", "category", "listings", "total_price", "contact_name", "contact_mobile", "status", "created_at"]
    list_filter = ["status", "category"]
    search_fields = ["business_name", "contact_name", "contact_mobile", "user__email"]
    readonly_fields = ["user", "category", "listings", "price_per_listing", "total_price", "created_at"]
