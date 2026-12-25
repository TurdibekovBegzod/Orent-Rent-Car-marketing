from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("instagram", "0014_lead_notify")]

    operations = [
        migrations.AddField("contact", "released_at", models.DateTimeField(
            blank=True, null=True, verbose_name="sotuvchiga qaytarilgan",
            help_text="Xodim «Sotuvchiga qaytarish»ni bosgan vaqt: undan oldin xodim yozgan xabarlar AI'ni endi jim "
                      "turg'izmaydi (instagram/seller.py silent_until).")),
        migrations.CreateModel(
            name="SellerSkipped",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("scope", models.CharField(default="instagram", max_length=10, verbose_name="kanal")),
                ("who", models.CharField(max_length=64, verbose_name="@username yoki ID")),
                ("by", models.CharField(blank=True, max_length=150, verbose_name="kim qo'shgan")),
                ("at", models.DateTimeField(auto_now_add=True, verbose_name="qo'shilgan")),
            ],
            options={
                "verbose_name": "AI javob bermaydigan odam",
                "verbose_name_plural": "AI javob bermaydigan odamlar",
                "constraints": [models.UniqueConstraint(fields=("scope", "who"), name="seller_skipped_once")],
            },
        ),
    ]
