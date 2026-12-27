import logging
import threading

from django.core.cache import cache
from django.db import connection, connections

from .jobs import run_daily_jobs
from .services import purge_due_accounts

logger = logging.getLogger(__name__)

CHECK_EVERY_SECONDS = 60 * 60


def _scheduled_work(in_thread=True):
    try:
        purge_due_accounts()
    except Exception:
        logger.exception("Purging deleted accounts failed")
    try:
        run_daily_jobs()
    except Exception:
        logger.exception("Daily jobs failed")
    finally:
        if in_thread:
            connections.close_all()


class PurgeDeletedAccountsMiddleware:
    """At most once an hour, start the scheduled work in the background:
    delete accounts whose 30 days are over, and the once-a-day jobs (ad expiry,
    saved-search alerts). The hosting has no scheduler, so normal traffic triggers it.

    `python manage.py purge_deleted_accounts` and `run_daily_jobs` do the same by hand.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if cache.add("myaccount:purge-check", True, CHECK_EVERY_SECONDS):
            if connection.vendor == "sqlite":
                # SQLite (local development) handles one writer at a time: run it here instead
                _scheduled_work(in_thread=False)
            else:
                threading.Thread(target=_scheduled_work, name="discuss-scheduled-work", daemon=True).start()
        return response
