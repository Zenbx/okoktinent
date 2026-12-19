from django.core.management.base import BaseCommand

from shop.services import BoutiqueService


class Command(BaseCommand):
    help = "Expire unpaid Boutique orders past their 15-minute reservation TTL."

    def handle(self, *args, **options):
        expired = BoutiqueService.expire_unpaid_orders()
        self.stdout.write(self.style.SUCCESS(f"Expired {expired} unpaid order(s)."))
