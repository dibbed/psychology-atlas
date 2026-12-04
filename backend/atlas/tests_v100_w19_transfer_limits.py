"""W19 bounded transfer admission policy; isolated synthetic data only."""
import uuid
from unittest.mock import patch

from django.db import DatabaseError
from django.test import TransactionTestCase, override_settings

from .cms_job_models import AdminArtifact, AdminJob
from .cms_jobs import run_once
from .cms_models import AdminAuditEvent, AdminSession
from .models import Concept, Flashcard, ResearchDataset
from .cms_case_editor import revision_etag
from .tests_v100_p01 import BASE
from .tests_v100_p06_artifacts import ArtifactFixture, research_document

DEFAULTS = {"upload_max_bytes": 25 * 1024 * 1024,
            "research_export_max_records": 5000,
            "research_export_max_bytes": 1024 * 1024,
            "learning_export_max_items": 20}


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class TransferLimitsTests(ArtifactFixture, TransactionTestCase):
    endpoint = "settings/transfer-limits/"

    def body(self, version=0, **changes):
        return {**DEFAULTS, "expected_version": version, "reason": "TEAM_POLICY", **changes}

    def change(self, data):
        self.step_up(self.client, self.owner, "transfer_limits", 1, data)
        return self.post(self.client, self.endpoint, data, etag=f'"{data["expected_version"]}"')

    def test_typed_preview_authority_stale_rollback_and_audit(self):
        initial = self.client.get(BASE + self.endpoint)
        self.assertEqual(initial.status_code, 200, initial.content)
        self.assertEqual(initial["ETag"], '"0"')
        self.assertEqual(initial.json()["limits"], DEFAULTS)
        other = self.sign_in(self.scoped)
        self.assertEqual(other.get(BASE + self.endpoint).status_code, 403)
        data = self.body(upload_max_bytes=128)
        self.assertEqual(self.post(other, self.endpoint + "preview/", data, etag='"0"').status_code, 403)
        for bad in (False, 0, 25 * 1024 * 1024 + 1, 1.5, "128"):
            self.assertEqual(self.post(self.client, self.endpoint + "preview/",
                {**data, "upload_max_bytes": bad}, etag='"0"').status_code, 400)
        preview = self.post(self.client, self.endpoint + "preview/", data, etag='"0"')
        self.assertEqual(preview.status_code, 200, preview.content)
        self.assertEqual(preview.json()["current"], DEFAULTS)
        self.assertEqual(preview.json()["proposed"]["upload_max_bytes"], 128)
        self.assertEqual(self.client.get(BASE + self.endpoint).json()["limits"], DEFAULTS)
        self.code(self.post(self.client, self.endpoint, data, etag='"0"'), "STEP_UP_REQUIRED")
        self.step_up(self.client, self.owner, "transfer_limits", 1, data)
        proof = AdminSession.objects.get(pk=self.sid).step_up
        with patch("atlas.cms_transfer_limits.AdminAuditEvent.objects.create",
                   side_effect=DatabaseError("synthetic audit failure")):
            self.assertEqual(self.post(self.client, self.endpoint, data, etag='"0"').status_code, 503)
        self.assertEqual(AdminSession.objects.get(pk=self.sid).step_up, proof)
        self.assertEqual(self.client.get(BASE + self.endpoint).json()["history"]["count"], 0)
        self.code(self.post(self.client, self.endpoint, {**data, "upload_max_bytes": 129}, etag='"0"'), "STEP_UP_REQUIRED")
        self.assertEqual(self.post(self.client, self.endpoint, data, etag='"0"').status_code, 200)
        self.code(self.post(self.client, self.endpoint + "preview/", data, etag='"0"'), "STALE_REVISION", 412)
        self.assertEqual(self.change(self.body(1, restores_version=0)).status_code, 200)
        snapshot = self.client.get(BASE + self.endpoint).json()
        self.assertEqual(snapshot["limits"], DEFAULTS)
        self.assertEqual([row["version"] for row in snapshot["history"]["results"]], [2, 1])
        self.assertEqual(snapshot["history"]["results"][0]["restores_version"], 0)
        from .cms_settings_models import TransferLimitRevision
        from django.core.exceptions import ValidationError
        with self.assertRaises(ValidationError):
            TransferLimitRevision.objects.filter(version=1).update(upload_max_bytes=9)
        self.assertEqual(AdminAuditEvent.objects.filter(action="settings.transfer_limits").count(), 2)

    def test_upload_policy_blocks_new_bytes_not_existing_artifact_integrity(self):
        old = self.ready(research_document(count=3))
        original = (self.root / AdminArtifact.objects.get(pk=old["id"]).storage_key).read_bytes()
        self.assertEqual(self.change(self.body(upload_max_bytes=32)).status_code, 200)
        count = AdminArtifact.objects.count()
        self.code(self.upload(research_document(count=3)), "TRANSFER_LIMIT", 400)
        self.assertEqual(AdminArtifact.objects.count(), count)
        self.assertEqual(self.download(old).content, original)
        self.assertEqual(self.change(self.body(1, restores_version=0)).status_code, 200)
        self.assertEqual(self.upload(research_document(count=3)).status_code, 201)

    def test_research_policy_only_restricts_new_manifest_not_accepted_job(self):
        artifact = self.ready(research_document(count=3))
        response = self.post(self.client, "research/imports/", {
            "artifact_id": artifact["id"], "request_key": str(uuid.uuid4())})
        self.assertEqual(response.status_code, 202, response.content)
        self.assertEqual(run_once().status, "succeeded")
        dataset = ResearchDataset.objects.get()
        request = {"target_kind": "dataset", "target_id": dataset.pk,
                   "projection": ["id", "section"], "request_key": str(uuid.uuid4())}
        queued = self.post(self.client, "research/exports/", request)
        self.assertEqual(queued.status_code, 202, queued.content)
        self.assertEqual(self.change(self.body(research_export_max_records=1,
            research_export_max_bytes=32)).status_code, 200)
        counts = (AdminArtifact.objects.count(), AdminJob.objects.count())
        self.code(self.post(self.client, "research/exports/", {**request, "request_key": str(uuid.uuid4())}), "TRANSFER_LIMIT", 400)
        self.assertEqual((AdminArtifact.objects.count(), AdminJob.objects.count()), counts)
        retry = self.post(self.client, "research/exports/", request)
        self.assertEqual(retry.json()["job"]["id"], queued.json()["job"]["id"])
        job = run_once()
        self.assertEqual(job.status, "succeeded", job.error_code)
        self.assertEqual(self.client.get(BASE + f"artifacts/{job.output_artifact_id}/download/?purpose=research_review").status_code, 200)
        # A one-row selection meets the record limit, but not the byte limit.
        record = dataset.records.first()
        self.code(self.post(self.client, "research/exports/", {**request,
            "target_kind": "record", "target_id": record.pk,
            "request_key": str(uuid.uuid4())}), "TRANSFER_LIMIT", 400)

    def test_learning_item_admission_preserves_accepted_manifest(self):
        concept = Concept.objects.create(slug="w19-limit-concept", name_en="Synthetic")
        cards = [Flashcard.objects.create(slug=f"w19-limit-card-{i}", front="Synthetic",
            back="Synthetic", concept=concept, is_active=False, seed_managed=False) for i in range(2)]
        request = {"items": [{"kind": "flashcard", "resource_id": card.pk,
                    "etag": f'"{revision_etag(card)}"'} for card in cards], "request_key": str(uuid.uuid4())}
        endpoint = "learning/transfer/export/"
        queued = self.post(self.client, endpoint, request)
        self.assertEqual(queued.status_code, 202, queued.content)
        self.assertEqual(self.change(self.body(learning_export_max_items=1)).status_code, 200)
        counts = (AdminArtifact.objects.count(), AdminJob.objects.count())
        self.code(self.post(self.client, endpoint, {**request, "request_key": str(uuid.uuid4())}), "TRANSFER_LIMIT", 400)
        self.assertEqual((AdminArtifact.objects.count(), AdminJob.objects.count()), counts)
        self.assertEqual(self.post(self.client, endpoint, request).json()["job"]["id"], queued.json()["job"]["id"])
        job = run_once()
        self.assertEqual(job.status, "succeeded", job.error_code)
        self.assertEqual(self.client.get(BASE + f"artifacts/{job.output_artifact_id}/download/?purpose=learning_authoring").status_code, 200)
