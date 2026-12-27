from django.apps import AppConfig


class MyAdsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "myads"
    verbose_name = "My ads (expiry, edit, renew)"

    def ready(self):
        from . import signals  # noqa: F401
