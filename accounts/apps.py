from django.apps import AppConfig
from django.db.models.signals import post_migrate


class AccountsConfig(AppConfig):
    name = "accounts"

    def ready(self):
        from .test_account import ensure_test_account

        post_migrate.connect(ensure_test_account, sender=self)
