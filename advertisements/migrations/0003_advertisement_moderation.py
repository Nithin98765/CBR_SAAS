from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("advertisements", "0002_advertisementimage_and_more")]

    operations = [
        migrations.AlterField(
            model_name="advertisement",
            name="status",
            field=models.CharField(
                choices=[
                    ("draft", "Draft"),
                    ("pending", "Pending"),
                    ("published", "Published"),
                    ("rejected", "Rejected"),
                    ("sold", "Sold"),
                    ("paused", "Paused"),
                ],
                default="published",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="advertisement",
            name="moderation_reason",
            field=models.CharField(blank=True, default="", max_length=250),
        ),
    ]
