"""Synthetic incident control through real MFA and durable effect boundaries."""
from datetime import timedelta
from uuid import uuid4
from unittest.mock import patch

from django.db import DatabaseError
from django.test import TestCase, override_settings
from django.utils import timezone

from .cms_incident_models import IncidentControlReceipt
from .cms_incident import snapshot
from .cms_job_models import AdminArtifact, AdminJob
from .cms_jobs import enqueue_job, claim_job, checkpoint_job
from .cms_models import AdminAuditEvent
from .cms_policy import CMSFailure
from .cms_public_cache import graph_generation
from .cms_publication_plan_models import PublicationReceipt
from .models import Concept
from .tests_v100_p01 import BASE
from .tests_v100_p07_publication import PublicationFixture
from .tests_v100_p16_case_publication import CasePublicationFixture


@override_settings(CMS_PUBLICATION_TARGET="isolated-test",
                   PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class IncidentTests(PublicationFixture, TestCase):
    def control(self, action, *, proof=True, data=None):
        data = data or {"action": action, "version": snapshot()["version"],
                        "reason": "INCIDENT_SAFETY", "request_key": str(uuid4())}
        if proof:
            self.step_up(self.editor, self.owner, "operations_control", 1, data)
        return self.post(self.editor, "operations/control/", data, etag=f'"{data["version"]}"')

    def test_owner_step_up_receipt_conflict_and_atomic_cache_rollback(self):
        self.code(self.sign_in(self.scoped).get(BASE+"operations/control/"), "PERMISSION_DENIED")
        body = {"action": "pause_import", "reason": "INCIDENT_SAFETY", "version": 0, "request_key": str(uuid4())}
        self.code(self.control("pause_import", proof=False, data=body), "STEP_UP_REQUIRED")
        first = self.ok(self.control("pause_import", data=body), 201)
        self.assertTrue(first["import_paused"])
        self.assertTrue(self.ok(self.control("pause_import", proof=False, data=body))["replayed"])
        self.code(self.control("pause_import", proof=False, data={**body, "reason": "INCIDENT_INTEGRITY"}), "IDEMPOTENCY_CONFLICT", 409)
        self.code(self.control("resume_import", proof=False, data={**body, "action": "resume_import", "request_key": str(uuid4())}), "STALE_REVISION", 412)
        self.assertEqual(self.editor.get(BASE+"operations/control/")["ETag"], '"1"')
        before = graph_generation()
        data = {**body, "action": "invalidate_graph", "version": 1, "request_key": str(uuid4())}
        self.step_up(self.editor, self.owner, "operations_control", 1, data)
        with patch("atlas.cms_incident.AdminAuditEvent.objects.create", side_effect=DatabaseError("synthetic")):
            self.assertEqual(self.control("invalidate_graph", proof=False, data=data).status_code, 503)
        self.assertEqual(graph_generation(), before)
        self.assertEqual(snapshot()["version"], 1)
        receipt = self.ok(self.control("invalidate_graph", proof=False, data=data), 201)
        self.assertNotEqual(graph_generation(), before)
        self.assertEqual(receipt["graph_generation"], graph_generation())
        self.assertTrue(snapshot()["import_paused"])
        self.assertEqual(IncidentControlReceipt.objects.count(), 2)
        self.assertEqual(AdminAuditEvent.objects.filter(action="operations.control").count(), 2)

    def test_import_pause_fences_running_checkpoint_and_preserves_retry_budget(self):
        artifact = AdminArtifact.objects.create(kind="research_json", domain="research", owner=self.owner,
            owner_ref="SYNTHETIC", state="ready", storage_key=uuid4().hex+".json",
            filename="synthetic.json", sha256="a"*64, size=2, expires_at=timezone.now()+timedelta(days=1))
        sid = self.editor.session["cms_session_id"]
        key = uuid4()
        def enqueue(k):
            return enqueue_job(self.owner.pk, sid, artifact.pk, k, uuid4())
        original = enqueue(key)
        running = claim_job()
        checkpoint_job(running.pk, running.lease_token, lambda row: setattr(row, "checkpoint", {"offset": 100}))
        self.ok(self.control("pause_import"), 201)
        self.assertEqual(enqueue(key).pk, original.pk)
        with self.assertRaises(CMSFailure) as err:
            enqueue(uuid4())
        self.assertEqual(str(err.exception.detail["code"]), "IMPORT_PAUSED")
        with self.assertRaises(CMSFailure) as err:
            checkpoint_job(running.pk, running.lease_token, lambda row: self.fail("Paused effect dispatched"))
        self.assertEqual(str(err.exception.detail["code"]), "IMPORT_PAUSED")
        self.assertIsNone(claim_job())
        queued = AdminJob.objects.get(pk=running.pk)
        self.assertEqual((queued.status, queued.attempt, queued.checkpoint), ("queued", 0, {"offset": 100}))
        self.assertIsNone(queued.lease_token)
        health = self.ok(self.editor.get(BASE+"operations/health/"))
        self.assertEqual(health["jobs"]["queued_paused_count"], 1)
        self.assertEqual(health["jobs"]["queued_ready_count"], 0)
        self.ok(self.control("resume_import"), 201)
        replacement = claim_job()
        self.assertEqual(replacement.checkpoint, {"offset": 100})
        self.assertNotEqual(replacement.lease_token, running.lease_token)
        with self.assertRaises(CMSFailure) as err:
            checkpoint_job(running.pk, running.lease_token, lambda row: self.fail("Stale effect dispatched"))
        self.assertEqual(str(err.exception.detail["code"]), "LEASE_LOST")

    def test_publication_pause_is_actual_gate_and_replay_stays_safe(self):
        state = self.draft("concept", {"slug": "incident-test", "name_en": "Synthetic incident test",
                                      "simple_definition": "Synthetic"})
        self.review(state)
        self.rights(state, "core")
        self.rights(state, "core", "text")
        plan = self.freeze("core", state)
        self.ok(self.act(plan, "approve", proof=True), 201)
        data = self.request_data(plan)
        self.ok(self.control("pause_publication"), 201)
        self.code(self.act(plan, "apply", data, proof=True), "PUBLICATION_PAUSED", 409)
        self.assertFalse(Concept.objects.filter(slug="incident-test").exists())
        self.assertFalse(PublicationReceipt.objects.exists())
        self.ok(self.control("resume_publication"), 201)
        result = self.ok(self.act(plan, "apply", data, proof=True), 201)
        self.ok(self.control("pause_publication"), 201)
        self.assertEqual(self.ok(self.act(plan, "apply", data))["id"], result["id"])
        self.assertEqual(PublicationReceipt.objects.count(), 1)


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class CaseIncidentTests(CasePublicationFixture, TestCase):
    def control(self, action):
        body = {"action": action, "version": snapshot()["version"],
                "reason": "INCIDENT_SAFETY", "request_key": str(uuid4())}
        self.step_up(self.client_owner, self.owner, "operations_control", 1, body)
        response = self.post(self.client_owner, "operations/control/", body, etag=f'"{body["version"]}"')
        self.assertEqual(response.status_code, 201, response.content)

    def test_case_apply_paused_and_withdrawal_remains_available(self):
        from .cms_case_publication_models import CasePublicationReceipt
        endpoint, body = self.prepared_apply()
        self.control("pause_publication")
        self.step_up(self.client_owner, self.owner, "case_publish", self.rev.pk,
                     {"manifest_digest": body["manifest_digest"]})
        self.code(self.post(self.client_owner, endpoint+"apply/", body), "PUBLICATION_PAUSED", 409)
        self.case.refresh_from_db()
        self.assertFalse(self.case.is_active)
        self.assertFalse(CasePublicationReceipt.objects.exists())
        self.control("resume_publication")
        self.step_up(self.client_owner, self.owner, "case_publish", self.rev.pk,
                     {"manifest_digest": body["manifest_digest"]})
        self.assertEqual(self.post(self.client_owner, endpoint+"apply/", body).status_code, 200)
        self.control("pause_publication")
        self.step_up(self.client_owner, self.owner, "case_withdraw", self.rev.pk,
                     {"manifest_digest": body["manifest_digest"]})
        response = self.post(self.client_owner, endpoint+"withdraw/", {**body,"idempotency_key":str(uuid4())})
        self.assertEqual(response.status_code, 200, response.content)
        self.case.refresh_from_db()
        self.assertFalse(self.case.is_active)
        self.assertEqual(CasePublicationReceipt.objects.count(), 2)
