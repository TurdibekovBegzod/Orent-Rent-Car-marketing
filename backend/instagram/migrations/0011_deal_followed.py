from django.db import migrations, models


def follow_the_ones_there(apps, schema_editor):
    """Deals made before: opened in the column saved now, and what was written by then is in them."""
    from marketing import bitrix

    rows = apps.get_model("instagram", "BitrixDeal").objects.filter(status="sent", contact__isnull=False)
    if not rows.exists():
        return
    conn = bitrix.saved() or {}
    messages = apps.get_model("instagram", "Message").objects
    for row in rows:
        row.home = row.stage = f"{conn['category_id']}:{conn['stage_id']}" if conn else ""
        row.noted_upto = messages.filter(contact_id=row.contact_id, direction="in", sent_at__lte=row.sent_at).aggregate(
            n=models.Max("pk"))["n"] or 0
        row.save()


class Migration(migrations.Migration):

    dependencies = [("instagram", "0010_support_on_instagram")]

    operations = [
        migrations.AddField("bitrixdeal", "home", models.CharField(
            blank=True, default="", max_length=80, verbose_name="ochilgan ustuni (voronka:bosqich)"), preserve_default=False),
        migrations.AddField("bitrixdeal", "stage", models.CharField(
            blank=True, default="", max_length=80, verbose_name="hozirgi ustuni (voronka:bosqich)"), preserve_default=False),
        migrations.AddField("bitrixdeal", "closed", models.BooleanField(
            default=False, verbose_name="bitim yopilgan (yoki o'chirilgan)")),
        migrations.AddField("bitrixdeal", "noted_upto", models.BigIntegerField(
            blank=True, null=True, verbose_name="bitimga yozilgan oxirgi kiruvchi xabar ID'si")),
        migrations.RunPython(follow_the_ones_there, migrations.RunPython.noop),
    ]
