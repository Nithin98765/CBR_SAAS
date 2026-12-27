from django.db import migrations
from django.db.models import Count


def give_back_rejected(apps, schema_editor):
    """Rejected ads give the free ad back: take them off the counters."""
    Advertisement = apps.get_model("advertisements", "Advertisement")
    AdQuota = apps.get_model("subscriptions", "AdQuota")

    rejected = Advertisement.objects.filter(status="rejected").values("seller_id").annotate(total=Count("id"))
    for row in rejected:
        quota = AdQuota.objects.filter(user_id=row["seller_id"]).first()
        if quota and quota.ads_posted:
            quota.ads_posted = max(quota.ads_posted - row["total"], 0)
            quota.save(update_fields=["ads_posted"])


class Migration(migrations.Migration):

    dependencies = [
        ("subscriptions", "0002_count_existing_ads"),
        ("advertisements", "0004_advertisement_view_count"),
    ]

    operations = [
        migrations.RunPython(give_back_rejected, migrations.RunPython.noop),
    ]
