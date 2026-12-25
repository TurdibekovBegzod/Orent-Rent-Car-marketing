from django.core.management.base import BaseCommand

from instagram.services import purge_old_events


class Command(BaseCommand):
    help = "Eski xom webhook hodisalarini o'chiradi (xabarlar va mijozlar saqlanib qoladi)."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=30, help="Necha kundan eskilari o'chirilsin (standart: 30).")

    def handle(self, *args, days: int, **options):
        deleted = purge_old_events(days)
        self.stdout.write(f"{deleted} ta webhook hodisasi o'chirildi ({days} kundan eski).")
