from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("atlas", "0080_w18_incident_control")]

    operations = [
        migrations.AddField(
            model_name="reviewpolicyrevision",
            name="restores_version",
            field=models.PositiveBigIntegerField(blank=True, null=True),
        ),
    ]
