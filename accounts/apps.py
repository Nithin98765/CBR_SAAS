from django.apps import AppConfig
from django.db.models.signals import post_migrate


class AccountsConfig(AppConfig):
    name = "accounts"

    def ready(self):
        import logging

        from .test_account import describe_test_account, ensure_test_account

        post_migrate.connect(ensure_test_account, sender=self)
        # Shows in the server logs at every start, so it is easy to see if the settings arrived.
        logging.getLogger(__name__).warning(describe_test_account())
