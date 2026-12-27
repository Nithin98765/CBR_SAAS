from datetime import timedelta

from django.db import migrations
from django.utils import timezone

AD_LIFETIME = timedelta(days=90)
# Ads that are already older than 90 days get a week's notice instead of vanishing at once
GRACE = timedelta(days=7)


def start_clock(apps, schema_editor):
    """Give every live ad a 90-day expiry date counted from when it was posted."""
    Advertisement = apps.get_model("advertisements", "Advertisement")
    AdLifetime = apps.get_model("myads", "AdLifetime")
    now = timezone.now()
    for ad in Advertisement.objects.filter(status="published", lifetime__isnull=True):
        AdLifetime.objects.create(
            advertisement=ad,
            published_at=ad.created_at,
            expires_at=max(ad.created_at + AD_LIFETIME, now + GRACE),
        )


class Migration(migrations.Migration):

    dependencies = [
        ("myads", "0001_initial"),
        ("advertisements", "0004_advertisement_view_count"),
    ]

    operations = [
        migrations.RunPython(start_clock, migrations.RunPython.noop),
    ]
