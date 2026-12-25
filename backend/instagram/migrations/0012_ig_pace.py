from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("instagram", "0011_deal_followed")]

    operations = [
        migrations.AddField("sellerstate", "ig_next_send", models.DateTimeField(
            blank=True, null=True, verbose_name="Instagram'ga keyingi AI xabari shu vaqtdan")),
        migrations.AddField("sellerstate", "ig_limited", models.JSONField(
            blank=True, default=dict, verbose_name="Meta cheklovi: {reason, until}")),
    ]
