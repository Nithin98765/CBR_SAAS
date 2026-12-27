from django.core.management.base import BaseCommand

from myads.services import expire_due_ads


class Command(BaseCommand):
    help = "Mark ads that have been live for 90 days as expired."

    def handle(self, *args, **options):
        count = expire_due_ads()
        self.stdout.write(self.style.SUCCESS(f"Expired {count} ad(s)."))
