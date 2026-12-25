from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("instagram", "0012_ig_pace")]

    operations = [
        migrations.AddField("contact", "heat", models.CharField(
            blank=True, max_length=4, verbose_name="qiziqish darajasi",
            choices=[("cold", "Sovuq"), ("warm", "Iliq"), ("hot", "Issiq")],
            help_text="AI har javobdan oldin lid kartasidan belgilaydi (instagram/tga_lead.py heat). Bo'sh: belgilanmagan.")),
    ]
