"""Reconcile any pre-erase or partial restore rows against PrivacyRestoreSuppression or an out-of-backup manifest."""
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from atlas.cms_policy import CMSFailure
from atlas.cms_privacy_erase import export_suppression_manifest, reconcile_restore_suppressions


class Command(BaseCommand):
    help = "Re-anonymize and purge restored personal/auth rows covered by PrivacyRestoreSuppression or an exported manifest."

    def add_arguments(self, parser):
        parser.add_argument("--export-manifest", dest="export_manifest", default="", help="Write zero-PII suppression manifest JSON path.")
        parser.add_argument("--manifest", dest="manifest", default="", help="Read external zero-PII suppression manifest JSON path before reconciling.")

    def handle(self, *args, **options):
        export_path = (options.get("export_manifest") or "").strip()
        manifest_path = (options.get("manifest") or "").strip()
        if export_path:
            payload = export_suppression_manifest()
            Path(export_path).write_text(json.dumps(payload, indent=2), encoding="utf-8")
            self.stdout.write(f"Exported suppression manifest entries: {len(payload['entries'])}")
            return
        manifest = None
        if manifest_path:
            try:
                manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise CommandError(f"Failed to read suppression manifest: {exc}") from exc
        try:
            count = reconcile_restore_suppressions(request_id="cli:reconcile_privacy_suppressions", manifest=manifest)
        except CMSFailure as exc:
            raise CommandError(str(exc.detail.get("code", "INVALID_INPUT"))) from exc
        self.stdout.write(f"Reconciled suppressed accounts: {count}")
