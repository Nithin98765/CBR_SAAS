import logging

from django.core.cache import cache

from .services import purge_due_accounts

logger = logging.getLogger(__name__)

PURGE_EVERY_SECONDS = 60 * 60


class PurgeDeletedAccountsMiddleware:
    """At most once an hour, delete accounts whose 30 days are over.

    The hosting has no scheduled jobs, so this runs during normal traffic.
    `python manage.py purge_deleted_accounts` does the same by hand.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if cache.add("myaccount:purge-check", True, PURGE_EVERY_SECONDS):
            try:
                purge_due_accounts()
            except Exception:
                logger.exception("Purging deleted accounts failed")
        return response
