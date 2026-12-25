from django.db import migrations, models


def same_as_before(apps, schema_editor):
    """Test mode was one switch for both channels: it stays as it was on each."""
    apps.get_model("instagram", "SellerState").objects.filter(testing=True).update(tga_testing=True)


class Migration(migrations.Migration):

    dependencies = [("instagram", "0009_bitrix_deal")]

    operations = [
        migrations.AlterField("contact", "bot_upto", models.BigIntegerField(
            "javob berilgan xabar", blank=True, null=True,
            help_text="Sotuvchi javob bergan (yoki javob berayotgan) oxirgi kiruvchi xabar ID'si (instagram/ig_ai.py).")),
        migrations.AddField("sellerstate", "tga_testing",
                            models.BooleanField(default=False, verbose_name="sinov rejimi (Telegram akkaunt)")),
        migrations.AddField("sellerstate", "ig_seen_at",
                            models.DateTimeField(blank=True, null=True,
                                                 verbose_name="Instagram ko'prigi oxirgi marta murojaat qilgan")),
        migrations.AlterField("sellerstate", "testing",
                              models.BooleanField(default=False, verbose_name="sinov rejimi (Instagram)")),
        migrations.RunPython(same_as_before, migrations.RunPython.noop),
    ]
