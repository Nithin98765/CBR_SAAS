from django.core.management.base import BaseCommand

from myaccount.jobs import run_daily_jobs


class Command(BaseCommand):
    help = "Expire 90-day-old ads and send saved-search alert emails (normally run once a day automatically)."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Run even if the jobs ran in the last 24 hours.")

    def handle(self, *args, **options):
        results = run_daily_jobs(force=options["force"])
        self.stdout.write(self.style.SUCCESS(f"Done: {results or 'nothing due'}"))
