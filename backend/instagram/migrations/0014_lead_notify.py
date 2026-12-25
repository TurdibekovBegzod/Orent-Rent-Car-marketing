from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("instagram", "0013_contact_heat")]

    operations = [
        migrations.AddField("sellerstate", "lead_notify", models.JSONField(
            blank=True, default=dict, verbose_name="lid xabarlari kimga: {who, by, at}")),
    ]
