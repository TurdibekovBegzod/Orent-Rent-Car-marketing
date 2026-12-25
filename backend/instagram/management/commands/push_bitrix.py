from django.core.management.base import BaseCommand

from instagram.bitrix_leads import follow, late, push


class Command(BaseCommand):
    help = "Navbatdagi yangi lidlarni Bitrix24'ga yozadi, ochilgan bitimlarni kuzatadi (har daqiqada: rentcar-bitrix.timer)."

    def handle(self, *args, **options):
        late()
        sent = push()
        if sent:
            self.stdout.write(f"{sent} ta lid Bitrix24'ga yozildi.")
        noted = follow()
        if noted:
            self.stdout.write(f"{noted} ta bitimga mijozning yangi gapi izoh qilib yozildi.")
