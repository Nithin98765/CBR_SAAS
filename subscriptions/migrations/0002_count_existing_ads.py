from django.db import migrations
from django.db.models import Count


def count_existing_ads(apps, schema_editor):
    """Give every seller a counter that includes the ads they already have."""
    Advertisement = apps.get_model("advertisements", "Advertisement")
    AdQuota = apps.get_model("subscriptions", "AdQuota")

    for row in Advertisement.objects.values("seller_id").annotate(total=Count("id")):
        quota, _ = AdQuota.objects.get_or_create(user_id=row["seller_id"])
        if row["total"] > quota.ads_posted:
            quota.ads_posted = row["total"]
            quota.save(update_fields=["ads_posted"])


class Migration(migrations.Migration):

    dependencies = [
        ("subscriptions", "0001_initial"),
        ("advertisements", "0004_advertisement_view_count"),
    ]

    operations = [
        migrations.RunPython(count_existing_ads, migrations.RunPython.noop),
    ]
