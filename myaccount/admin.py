from django.contrib import admin

from .models import AccountExtras


@admin.register(AccountExtras)
class AccountExtrasAdmin(admin.ModelAdmin):
    list_display = ("user", "display_name", "alternate_mobile", "deletion_requested_at", "delete_after")
    list_filter = ("delete_after",)
    search_fields = ("user__email", "user__mobile_number", "user__full_name", "alternate_mobile")
    readonly_fields = ("deletion_requested_at", "delete_after", "hidden_ads", "updated_at")
