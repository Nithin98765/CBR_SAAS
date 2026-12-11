from django.contrib import admin

from .models import Advertisement, AdvertisementImage


class AdvertisementImageInline(admin.TabularInline):
    model = AdvertisementImage
    extra = 0
    readonly_fields = ("created_at",)


@admin.register(Advertisement)
class AdvertisementAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "seller",
        "category",
        "status",
        "price",
        "city",
        "created_at",
    )
    list_filter = ("status", "category", "created_at")
    search_fields = (
        "title",
        "description",
        "seller__mobile_number",
        "seller__full_name",
        "city",
        "locality",
    )
    readonly_fields = ("created_at", "updated_at")
    inlines = (AdvertisementImageInline,)
    date_hierarchy = "created_at"
