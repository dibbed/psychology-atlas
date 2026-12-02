"""Advisory editorial deadlines: policy history, exact submission clock and scope."""
from datetime import timedelta
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import DatabaseError
from django.test import TransactionTestCase, override_settings
from django.utils import timezone

from .cms_content_models import ContentRevision
from .cms_models import AdminAuditEvent, AdminSession
from .cms_review_models import ReviewDeadlinePolicy, ReviewDeadlineRevision, ReviewPolicy
from .tests_v100_p01 import BASE
from .tests_v100_p04 import ReviewFixture


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ReviewDeadlineTests(ReviewFixture, TransactionTestCase):
    endpoint = "reviews/deadline-policy/"

    def change(self, days, version, restore=None):
        data = {"days": days, "reason": "TEAM_POLICY", "expected_version": version}
        if restore is not None:
            data["restores_version"] = restore
        self.step_up(self.client, self.owner, "review_deadline_policy", 1, data)
        return self.post(self.client, self.endpoint, data, etag=f'"{version}"')

    def at_revision_time(self, at):
        # Age only immutable fixture revisions, not MFA/session clocks.
        field = ContentRevision._meta.get_field("created_at")
        def pre_save(instance, add):
            instance.created_at = at
            return at
        return patch.object(field, "pre_save", side_effect=pre_save)

    def test_deadline_is_advisory_previewed_audited_and_rollback_appends(self):
        initial = self.client.get(BASE + self.endpoint)
        self.assertEqual(initial.status_code, 200, initial.content)
        self.assertIsNone(initial.json()["days"])
        self.assertEqual(initial["ETag"], '"0"')
        self.draft()
        submitted_at = timezone.now() - timedelta(days=3)
        with self.at_revision_time(submitted_at):
            self.submit()
        self.assertEqual(self.detail()["editorial_deadline"]["status"], "disabled")
        scientific_policy = tuple(ReviewPolicy.objects.values_list("mode", "version"))
        before = self.snapshot()
        data = {"days": 2, "reason": "TEAM_POLICY", "expected_version": 0}
        preview = self.post(self.client, self.endpoint + "preview/", data, etag='"0"')
        self.assertEqual(preview.status_code, 200, preview.content)
        self.assertEqual(preview.json()["current"]["overdue"], 0)
        self.assertEqual(preview.json()["proposed"]["overdue"], 1)
        self.assertFalse(preview.json()["public_write"])
        self.assertEqual(self.snapshot(), before)
        denied = self.post(self.client, self.endpoint, data, etag='"0"')
        self.assertEqual(denied.json()["code"], "STEP_UP_REQUIRED")
        self.assertEqual(self.change(2, 0).status_code, 200)
        result = self.detail()["editorial_deadline"]
        self.assertEqual(result["status"], "overdue")
        self.assertEqual(result["policy_version"], 1)
        self.assertEqual(result["submitted_at"], submitted_at.isoformat().replace("+00:00", "Z"))
        self.assertEqual(tuple(ReviewPolicy.objects.values_list("mode", "version")), scientific_policy)
        for key in ("states", "revisions", "tasks", "decisions", "policy_history"):
            self.assertEqual(self.snapshot()[key], before[key])
        queue = self.client.get(BASE + "reviews/").json()["results"]
        matching = next(row for row in queue if row["record"]["id"] == str(self.state.pk))
        self.assertEqual(matching["editorial_deadline"]["status"], "overdue")
        self.assertEqual(self.change(None, 1, restore=0).status_code, 200)
        self.assertEqual(self.detail()["editorial_deadline"]["status"], "disabled")
        history = self.client.get(BASE + self.endpoint).json()["history"]["results"]
        self.assertEqual([row["version"] for row in history], [2, 1])
        self.assertEqual(history[0]["restores_version"], 0)
        self.assertIsNone(history[0]["days"])

    def test_deadline_uses_submission_not_draft_age_and_ends_on_reopen(self):
        self.assertEqual(self.change(1, 0).status_code, 200)
        with self.at_revision_time(timezone.now() - timedelta(days=10)):
            self.draft()
        self.assertEqual(self.detail()["editorial_deadline"]["status"], "not_applicable")
        self.submit()
        self.assertEqual(self.detail()["editorial_deadline"]["status"], "due_soon")
        self.ok(self.action("reopen"))
        self.assertEqual(self.detail()["editorial_deadline"]["status"], "not_applicable")

    def test_audit_failure_rolls_back_policy_history_and_mfa_consumption(self):
        data = {"days": 7, "reason": "TEAM_POLICY", "expected_version": 0}
        self.step_up(self.client, self.owner, "review_deadline_policy", 1, data)
        session_id = self.client.session["cms_session_id"]
        proof = AdminSession.objects.get(pk=session_id).step_up
        with patch("atlas.cms_review_deadlines.AdminAuditEvent.objects.create", side_effect=DatabaseError("synthetic audit failure")):
            response = self.post(self.client, self.endpoint, data, etag='"0"')
        self.assertEqual(response.status_code, 503)
        self.assertFalse(ReviewDeadlinePolicy.objects.exists())
        self.assertFalse(ReviewDeadlineRevision.objects.exists())
        self.assertEqual(AdminSession.objects.get(pk=session_id).step_up, proof)
        self.code(self.post(self.client, self.endpoint, {**data, "days": 8}, etag='"0"'), "STEP_UP_REQUIRED")
        self.ok(self.post(self.client, self.endpoint, data, etag='"0"'))
        self.assertEqual(AdminSession.objects.get(pk=session_id).step_up, {})
        event = AdminAuditEvent.objects.get(action="review.deadline_policy")
        self.assertEqual((event.diff, event.base_revision, event.new_revision), (["days"], 0, 1))
        revision = ReviewDeadlineRevision.objects.get(version=1)
        for write in (lambda: revision.save(), lambda: revision.delete(),
                      lambda: ReviewDeadlineRevision.objects.filter(pk=revision.pk).update(days=8),
                      lambda: ReviewDeadlineRevision.objects.filter(pk=revision.pk).delete()):
            with self.assertRaises(ValidationError):
                write()
        self.code(self.post(self.client, self.endpoint, data, etag='"0"'), "STALE_REVISION", 412)
        self.assertEqual(ReviewDeadlineRevision.objects.count(), 1)

    def test_invalid_stale_and_unprivileged_policy_changes_fail_closed(self):
        base = {"days": 3, "reason": "TEAM_POLICY", "expected_version": 0}
        for invalid in (False, 0, 91, "3", [], {}):
            with self.subTest(invalid=invalid):
                r = self.post(self.client, self.endpoint + "preview/",
                              {**base, "days": invalid}, etag='"0"')
                self.assertEqual(r.status_code, 400, r.content)
        for route in (self.endpoint, self.endpoint + "preview/"):
            r = self.post(self.signed(self.editor), route, base, etag='"0"')
            self.assertEqual(r.status_code, 403, r.content)
        r = self.post(self.client, self.endpoint + "preview/", base, etag='"1"')
        self.assertEqual(r.status_code, 412, r.content)
        self.assertEqual(self.client.get(BASE + self.endpoint).json()["version"], 0)
