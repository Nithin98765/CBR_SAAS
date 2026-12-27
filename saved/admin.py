from django.contrib import admin

from .models import Favourite, SavedSearch, UserPreferences


@admin.register(Favourite)
class FavouriteAdmin(admin.ModelAdmin):
    list_display = ["user", "listing_id", "created_at"]
    search_fields = ["user__mobile_number", "user__email", "listing_id"]


@admin.register(SavedSearch)
class SavedSearchAdmin(admin.ModelAdmin):
    list_display = ["user", "label", "alerts", "created_at"]
    search_fields = ["user__mobile_number", "user__email", "label"]


@admin.register(UserPreferences)
class UserPreferencesAdmin(admin.ModelAdmin):
    list_display = ["user", "updated_at"]
    search_fields = ["user__mobile_number", "user__email"]
