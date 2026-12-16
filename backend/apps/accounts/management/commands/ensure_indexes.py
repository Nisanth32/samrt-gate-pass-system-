"""Management command to initialize MongoDB indexes idempotently."""
from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from common.exceptions import DatabaseUnavailableError
from database.indexes import ensure_indexes


class Command(BaseCommand):
    help = "Create or verify MongoDB indexes across all Smart Gate Pass collections."

    def handle(self, *args, **options):
        try:
            created = ensure_indexes()
        except DatabaseUnavailableError as exc:
            raise CommandError(exc.message) from exc

        for collection_name, index_names in created.items():
            self.stdout.write(
                self.style.SUCCESS(
                    f"[{collection_name}] verified {len(index_names)} index(es): {', '.join(index_names)}"
                )
            )
        self.stdout.write(self.style.SUCCESS("All MongoDB indexes are up to date."))
