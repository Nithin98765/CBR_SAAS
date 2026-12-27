from django.apps import AppConfig


class MyAccountConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "myaccount"
    verbose_name = "My account"

    def ready(self):
        from . import signals  # noqa: F401
