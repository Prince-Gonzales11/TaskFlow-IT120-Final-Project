"""Wait until the database container accepts connections (used by entrypoint.sh)."""
import time

from django.core.management.base import BaseCommand, CommandError
from django.db import connections
from django.db.utils import OperationalError


class Command(BaseCommand):
    help = "Waits for the database to become available."

    def add_arguments(self, parser):
        parser.add_argument("--retries", type=int, default=30)
        parser.add_argument("--delay", type=float, default=1.0)

    def handle(self, *args, retries, delay, **options):
        connection = connections["default"]
        for attempt in range(1, retries + 1):
            try:
                connection.ensure_connection()
            except OperationalError:
                self.stdout.write(f"Database not ready yet (attempt {attempt}/{retries}), waiting {delay}s...")
                time.sleep(delay)
            else:
                self.stdout.write(self.style.SUCCESS("Database is available."))
                return
        raise CommandError("Database did not become available in time.")
