from django.core.management.base import BaseCommand

from myaccount.services import purge_due_accounts


class Command(BaseCommand):
    help = "Delete accounts whose 30-day delete period is over."

    def handle(self, *args, **options):
        count = purge_due_accounts()
        self.stdout.write(self.style.SUCCESS(f"Deleted {count} account(s)."))
