"""W19 real public notice, bounded owner settings and append-only history."""
from unittest.mock import patch

from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import DatabaseError
from django.test import Client, TestCase, override_settings

from .cms_models import AdminAuditEvent, AdminSession
from .cms_review_models import ReviewPolicy
from .tests_v100_p01 import BASE, SecurityFixture


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class SystemNoticeTests(SecurityFixture, TestCase):
    endpoint = "settings/system-notice/"
    public_endpoint = "/api/system-notice/"

    def setUp(self):
        super().setUp()
        self.editor = self.sign_in(self.owner)
        self.public = Client()

    def body(self, kind="maintenance", message="Synthetic maintenance only", version=0, **extra):
        return {"kind": kind, "message": message, "expected_version": version,
                "reason": "TEAM_POLICY", **extra}

    def public_data(self, kind="none", message=""):
        r = self.public.get(self.public_endpoint)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertIn("no-store", r["Cache-Control"])
        self.assertEqual(r.json(), {"kind": kind, "message": message})
        return r.json()

    def change(self, data):
        self.step_up(self.editor, self.owner, "system_notice", 1, data)
        return self.post(self.editor, self.endpoint, data, etag=f'"{data["expected_version"]}"')

    def test_notice_preview_is_private_and_rollback_appends(self):
        self.public_data()
        self.assertEqual(self.public.post(self.public_endpoint, {}).status_code, 405)
        initial = self.editor.get(BASE + self.endpoint)
        self.assertEqual(initial.status_code, 200)
        self.assertEqual(initial["ETag"], '"0"')
        self.assertEqual(initial.json()["kind"], "none")
        self.assertEqual(initial.json()["message"], "")
        self.assertEqual(initial.json()["history"]["count"], 0)
        policy = list(ReviewPolicy.objects.values_list("mode", "version"))
        data = self.body()
        preview = self.post(self.editor, self.endpoint + "preview/", data, etag='"0"')
        self.assertEqual(preview.status_code, 200, preview.content)
        self.assertEqual(preview.json()["current"], {"kind": "none", "message": ""})
        self.assertEqual(preview.json()["proposed"], {"kind": data["kind"], "message": data["message"]})
        self.public_data()
        self.code(self.post(self.editor, self.endpoint, data, etag='"0"'), "STEP_UP_REQUIRED")
        self.assertEqual(self.change(data).status_code, 200)
        self.public_data(data["kind"], data["message"])
        self.assertEqual(self.change(self.body("none", "", 1, restores_version=0)).status_code, 200)
        self.public_data()
        history = self.editor.get(BASE + self.endpoint).json()["history"]
        self.assertEqual([row["version"] for row in history["results"]], [2, 1])
        self.assertEqual(history["results"][0]["restores_version"], 0)
        self.assertEqual(history["results"][1]["message"], data["message"])
        self.assertEqual(list(ReviewPolicy.objects.values_list("mode", "version")), policy)

    def test_rejects_unscoped_invalid_and_stale_changes(self):
        other = self.sign_in(self.scoped)
        base = self.body()
        self.assertEqual(other.get(BASE + self.endpoint).status_code, 403)
        for route in (self.endpoint, self.endpoint + "preview/"):
            self.assertEqual(self.post(other, route, base, etag='"0"').status_code, 403)
        for data in ({**base, "kind": "secret"}, {**base, "message": ""},
                     {**base, "message": " "}, {**base, "message": "a" * 401},
                     {**base, "message": "bad\x00text"}, {**base, "kind": "none"},
                     {**base, "message": True}, {**base, "extra": 1},
                     {**base, "expected_version": False}, {**base, "restores_version": 1}):
            with self.subTest(data=data):
                r = self.post(self.editor, self.endpoint + "preview/", data, etag='"0"')
                self.assertEqual(r.status_code, 400, r.content)
        self.code(self.post(self.editor, self.endpoint + "preview/", base, etag='"1"'),
                  "STALE_REVISION", 412)
        self.public_data()

    def test_audit_failure_rolls_back_notice_history_and_proof(self):
        data = self.body("info", "Synthetic notice")
        self.step_up(self.editor, self.owner, "system_notice", 1, data)
        session_id = self.editor.session["cms_session_id"]
        proof = AdminSession.objects.get(pk=session_id).step_up
        with patch("atlas.cms_system_notice.AdminAuditEvent.objects.create",
                   side_effect=DatabaseError("synthetic audit failure")):
            r = self.post(self.editor, self.endpoint, data, etag='"0"')
        self.assertEqual(r.status_code, 503)
        self.public_data()
        notice = apps.get_model("atlas", "SystemNotice")
        revision = apps.get_model("atlas", "SystemNoticeRevision")
        self.assertFalse(notice.objects.exists())
        self.assertFalse(revision.objects.exists())
        self.assertEqual(AdminSession.objects.get(pk=session_id).step_up, proof)
        self.code(self.post(self.editor, self.endpoint, {**data, "message": "Altered"}, etag='"0"'),
                  "STEP_UP_REQUIRED")
        self.assertEqual(self.post(self.editor, self.endpoint, data, etag='"0"').status_code, 200)
        self.public_data("info", "Synthetic notice")
        self.assertEqual(AdminSession.objects.get(pk=session_id).step_up, {})
        event = AdminAuditEvent.objects.get(action="settings.system_notice")
        self.assertEqual((event.diff, event.base_revision, event.new_revision), (["kind", "message"], 0, 1))
        self.assertNotIn(data["message"], str(event.diff))
        row = revision.objects.get(version=1)
        for change in (lambda: row.save(), lambda: row.delete(),
                       lambda: revision.objects.filter(pk=row.pk).update(message="changed"),
                       lambda: revision.objects.filter(pk=row.pk).delete()):
            with self.assertRaises(ValidationError):
                change()
        self.code(self.post(self.editor, self.endpoint, data, etag='"0"'), "STALE_REVISION", 412)
        self.assertEqual(revision.objects.count(), 1)
