from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("main_app", "0015_metatokenconfig"),
    ]

    operations = [
        migrations.AlterField(
            model_name="metatokenconfig",
            name="app_id",
            field=models.CharField(blank=True, default="", max_length=100),
        ),
        migrations.AlterField(
            model_name="metatokenconfig",
            name="app_secret",
            field=models.CharField(blank=True, default="", max_length=255),
        ),
    ]