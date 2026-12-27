"""Jobs that run once a day during normal traffic (the free hosting plan has no scheduler).

`python manage.py run_daily_jobs` runs them by hand.
"""

import logging
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import JobRun

logger = logging.getLogger(__name__)

DAILY = timedelta(hours=24)


def _claim(name, every, force=False):
    """True if this process should run the job now (and records the run)."""
    now = timezone.now()
    with transaction.atomic():
        job, _ = JobRun.objects.get_or_create(name=name)
        job = JobRun.objects.select_for_update().get(pk=job.pk)
        if not force and job.last_run and now - job.last_run < every:
            return False
        job.last_run = now
        job.save(update_fields=["last_run"])
    return True


def run_daily_jobs(force=False):
    """Expire ads that are 90 days old, then send the saved-search alert emails."""
    from myads.services import expire_due_ads
    from saved.alerts import send_saved_search_alerts

    results = {}
    if _claim("expire_ads", DAILY, force):
        try:
            results["expired_ads"] = expire_due_ads()
        except Exception:
            logger.exception("Expiring ads failed")
    if _claim("saved_search_alerts", DAILY, force):
        try:
            results["alert_emails"] = send_saved_search_alerts()
        except Exception:
            logger.exception("Saved search alerts failed")
    return results
