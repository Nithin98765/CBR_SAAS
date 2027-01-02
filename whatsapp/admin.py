
from django.contrib import admin
from .models import WhatsappAccount


@admin.register(WhatsappAccount)
class WhatsappAccountAdmin(admin.ModelAdmin):

    list_display = (
        "id",
        "account_type",
        "owner",
        "phone_number",
        "connection_status",
        "is_active",
        "created_at",
    )

    list_filter = (
        "account_type",
        "connection_status",
        "provider",
        "is_active",
    )

    search_fields = (
        "phone_number",
        "display_name",
        "waba_id",
        "phone_number_id",
    )

    readonly_fields = (
        "webhook_id",
        "created_at",
        "updated_at",
    )
