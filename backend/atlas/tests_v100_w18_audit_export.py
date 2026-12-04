"""Bounded snapshot CSV with real session permissions and auditable export."""
import csv
from io import StringIO
from unittest.mock import patch

from django.contrib.auth.models import Permission
from django.db import DatabaseError, models
from django.test import TestCase, override_settings

from .cms_content import digest
from .cms_models import AdminAuditEvent
from .tests_v100_p01 import BASE, SecurityFixture


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class AuditExportTests(SecurityFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.editor = self.sign_in(self.owner)
        self.event = AdminAuditEvent.objects.create(actor=self.owner, action="revision.created",
            outcome="success", target_kind="concept", target_key="123", diff=["name_en"],
            reason="DRAFT_CREATION")
        self.other = AdminAuditEvent.objects.create(actor=self.owner, action="revision.created",
            outcome="success", target_kind="concept", target_key="456", diff=["name_fa"],
            reason="DRAFT_CREATION")

    def get(self, client, ids):
        return client.get(BASE + "audit/export.csv/", {"ids": ids})

    def test_exact_snapshot_and_audited_redacted_csv(self):
        ids = [self.other.pk, self.event.pk]
        # Simulate damaged legacy metadata only in the disposable test DB.
        models.QuerySet.update(AdminAuditEvent.objects.filter(pk=self.event.pk),
            target_key="=HYPERLINK(SYNTHETIC)", diff=["name_en", "=PRIVATE_PAYLOAD"],
            error_code="=FORMULA")
        response = self.get(self.editor, ",".join(map(str, ids)))
        self.assertEqual(response.status_code, 200, response.content[:200])
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertIn("attachment", response["Content-Disposition"])
        body = response.content.decode()
        rows = list(csv.DictReader(StringIO(body)))
        self.assertEqual([int(row["id"]) for row in rows], ids)
        self.assertEqual(rows[1]["changed_fields"], "name_en")
        self.assertEqual(rows[1]["target_key"], "")
        self.assertNotIn("PRIVATE_PAYLOAD", body)
        self.assertNotIn("HYPERLINK", body)
        self.assertNotIn("FORMULA", body)
        self.assertNotIn(self.owner.username, body)
        receipt = AdminAuditEvent.objects.get(action="audit.exported")
        self.assertEqual(receipt.target_key, digest(ids))
        self.assertEqual(str(receipt.request_id), response["X-Request-ID"])

    def test_permissions_snapshot_validation_and_no_success_on_audit_failure(self):
        for name,caps in (("audit-read", ["cms_audit_view"]), ("export-only", ["cms_audit_export"])):
            actor = self.user(name, staff=True, caps=["cms_enter", *caps])
            self.code(self.get(self.sign_in(actor), str(self.event.pk)), "PERMISSION_DENIED")
        actor = self.user("audit-exporter", staff=True, caps=["cms_enter", "cms_audit_view", "cms_audit_export"])
        client = self.sign_in(actor)
        for malformed in ("", "0", "1,1", "1,-1", "9223372036854775808", ",".join(map(str, range(1,102)))):
            self.code(self.get(client, malformed), "INVALID_QUERY", 400)
        self.code(client.get(BASE+"audit/export.csv/", {"ids": self.event.pk, "fields": "actor"}), "INVALID_QUERY", 400)
        self.code(self.get(client, "999999999"), "NOT_FOUND", 404)
        self.assertEqual(self.get(client, str(self.event.pk)).status_code, 200)
        actor.user_permissions.remove(Permission.objects.get(codename="cms_audit_export", content_type__model="rolepolicy"))
        self.code(self.get(client, str(self.event.pk)), "PERMISSION_DENIED")
        count = AdminAuditEvent.objects.filter(action="audit.exported").count()
        with patch("atlas.cms_content_views.AdminAuditEvent.objects.create", side_effect=DatabaseError("synthetic outage")):
            failed = self.get(self.editor, str(self.event.pk))
        self.assertEqual(failed.status_code, 503)
        self.assertNotIn("text/csv", failed["Content-Type"])
        self.assertEqual(AdminAuditEvent.objects.filter(action="audit.exported").count(), count)
