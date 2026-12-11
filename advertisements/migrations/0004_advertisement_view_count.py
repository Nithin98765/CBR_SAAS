from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("advertisements", "0003_advertisement_moderation")]

    operations = [
        migrations.AddField(
            model_name="advertisement",
            name="view_count",
            field=models.PositiveBigIntegerField(default=0),
        ),
    ]
