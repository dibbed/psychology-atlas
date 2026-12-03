"""Bounded, legal-hold-safe privacy retention enforcement command."""
import json

from django.core.management.base import BaseCommand, CommandError

from atlas.cms_policy import CMSFailure
from atlas.cms_privacy_retention import enforce_privacy_retention


class Command(BaseCommand):
    help = "Enforce privacy retention windows (dry-run by default; pass --apply when CMS_PRIVACY_RETENTION_ENFORCEMENT_ENABLED=1)."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Delete expired notes and activities within --batch-limit.")
        parser.add_argument("--batch-limit", type=int, default=500, help="Maximum rows deleted per run (1..5000).")

    def handle(self, *args, **options):
        try:
            summary = enforce_privacy_retention(
                apply=bool(options.get("apply")),
                batch_limit=int(options.get("batch_limit", 500)),
                request_id="cli:apply_privacy_retention",
            )
        except CMSFailure as exc:
            raise CommandError(str(exc.detail.get("code", "PRIVACY_RETENTION_DISABLED"))) from exc
        self.stdout.write(json.dumps(summary, ensure_ascii=False))
