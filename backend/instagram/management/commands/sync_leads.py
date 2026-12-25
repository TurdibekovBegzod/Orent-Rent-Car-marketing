from django.core.management.base import BaseCommand

from instagram.leads import sync


class Command(BaseCommand):
    help = "Meta lid-formalaridan webhook o'tkazib yuborgan lidlarni o'qiydi (har 10 daqiqada: rentcar-leads.timer)."

    def handle(self, *args, **options):
        new = sync()
        if new:
            self.stdout.write(f"{new} ta yangi lid o'qildi.")
