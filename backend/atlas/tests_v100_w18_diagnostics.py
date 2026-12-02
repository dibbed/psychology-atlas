"""Bounded diagnostic dispatch, real validators, and sanitized results."""
import hashlib
import json
from uuid import uuid4
from unittest.mock import patch

from django.db import connection
from django.test import TestCase, override_settings
from django.core.management import call_command

from . import models as m
from .cms_diagnostics import CATALOG, bounded_reads
from .cms_models import AdminAuditEvent
from .cms_policy import CMSFailure
from .tests_v100_p01 import SecurityFixture, BASE


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class DiagnosticTests(SecurityFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.editor = self.sign_in(self.owner)

    def body(self, operation, target=0):
        return {"operation": operation, "target_id": target, "case_ref": str(uuid4())}

    def run_check(self, body):
        self.step_up(self.editor, self.owner, "operations_diagnostic", 1, body)
        response = self.post(self.editor, "operations/diagnostics/", body)
        self.assertEqual(response.status_code, 200, response.content)
        result = response.json()
        self.assertFalse(result["scientific_or_release_authorization"])
        self.assertEqual(set(result), {"operation", "scope", "status", "started_at", "as_of", "audit_id",
                                       "scientific_or_release_authorization"})
        event = AdminAuditEvent.objects.get(pk=result["audit_id"])
        self.assertEqual(event.action, "operations.diagnostic")
        self.assertEqual(event.target_id, body["target_id"] or None)
        self.assertNotIn(body["case_ref"], str(event.target_key))
        return result

    def test_closed_catalog_and_scope_bound_mfa(self):
        response = self.editor.get(BASE+"operations/diagnostics/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual({row["key"] for row in response.json()["operations"]}, set(CATALOG))
        self.assertFalse(response.json()["raw_output_available"])
        self.code(self.sign_in(self.scoped).get(BASE+"operations/diagnostics/"), "PERMISSION_DENIED")
        body = self.body("audit_recommendation_feedback", self.normal.pk)
        self.code(self.post(self.editor, "operations/diagnostics/", body), "STEP_UP_REQUIRED")
        self.step_up(self.editor, self.owner, "operations_diagnostic", 1, body)
        self.code(self.post(self.editor, "operations/diagnostics/", {**body, "target_id": self.staff.pk}), "STEP_UP_REQUIRED")
        for invalid in ({**body, "operation": "shell"}, {**body, "target_id": 0}):
            self.code(self.post(self.editor, "operations/diagnostics/", invalid), "INVALID_INPUT", 400)
        self.code(self.post(self.editor, "operations/diagnostics/", {**body, "argv": ["--help"]}), "INVALID_FIELDS", 400)

    def test_real_feedback_validator_scopes_to_one_user_and_preserves_rows(self):
        def feedback(user, key):
            return m.RecommendationFeedback.objects.create(
                user=user, recommendation_key=key, recommendation_type="concept_review",
                target_type="concept", target_id=1, reason_code="concept_progress_low",
                context_ref="current_progress", value="helpful", client_event_id=uuid4())
        serialized = json.dumps(["rec-v2", "concept_review", "concept", 1, "concept_progress_low",
                                 "current_progress"], ensure_ascii=True, separators=(",", ":")).encode()
        valid = feedback(self.normal, "r2_"+hashlib.sha256(serialized).hexdigest())
        invalid = feedback(self.staff, "PRIVATE_INVALID_KEY")
        self.assertEqual(self.run_check(self.body("audit_recommendation_feedback", self.normal.pk))["status"], "PASS")
        failed = self.run_check(self.body("audit_recommendation_feedback", self.staff.pk))
        self.assertEqual(failed["status"], "ISSUES_OR_UNAVAILABLE")
        self.assertNotIn("PRIVATE_INVALID_KEY", str(failed))
        self.assertEqual(m.RecommendationFeedback.objects.count(), 2)
        valid.refresh_from_db()
        invalid.refresh_from_db()
        self.assertEqual(invalid.recommendation_key, "PRIVATE_INVALID_KEY")

    def test_real_archive_validator_and_not_applicable_pinned_receipt(self):
        raw = '{"test":"synthetic"}'
        dataset = m.ResearchDataset.objects.create(key="isolated-archive", source_filename="private.json",
            source_sha256=hashlib.sha256(raw.encode()).hexdigest(), raw_text=raw,
            raw_document=json.loads(raw), ingestion_audit={"list_record_total":0})
        self.assertEqual(self.run_check(self.body("verify_research_datasets", dataset.pk))["status"], "PASS")
        self.assertEqual(self.run_check(self.body("verify_brain_receipt", dataset.pk))["status"], "NOT_APPLICABLE")
        m.ResearchDataset.objects.filter(pk=dataset.pk).update(raw_text="bad private text")
        self.assertEqual(self.run_check(self.body("verify_research_datasets", dataset.pk))["status"], "ISSUES_OR_UNAVAILABLE")
        dataset.refresh_from_db()
        self.assertEqual(dataset.raw_text, "bad private text")

    def test_other_registered_validators_on_empty_synthetic_scope(self):
        for op in ("audit_brain_atlas", "audit_assessments", "audit_v06_release"):
            with self.subTest(op=op):
                self.assertEqual(self.run_check(self.body(op))["status"], "PASS")
        self.assertEqual(self.run_check(self.body("audit_study_plans", self.normal.pk))["status"], "PASS")
        case = m.ClinicalCase.objects.create(slug="isolated-case", title="Synthetic", is_active=False)
        self.assertEqual(self.run_check(self.body("audit_case_graphs", case.pk))["status"], "PASS")

    def test_source_impact_exact_version_aggregate_and_no_private_payload(self):
        from .cms_source_models import SourceState
        source = m.SourceReference.objects.create(title="Synthetic source", citation="PRIVATE_SOURCE_TEXT")
        concept = m.Concept.objects.create(slug="diagnostic-source", name_en="Synthetic concept")
        m.ConceptSource.objects.create(concept=concept, source=source)
        state = SourceState.objects.create(source_pk=source.pk, version=3)
        body = {**self.body("source_impact", source.pk), "source_version": 3}
        self.step_up(self.editor, self.owner, "operations_diagnostic", 1, body)
        response = self.post(self.editor, "operations/diagnostics/", body)
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertEqual(data["scope"], "source")
        self.assertEqual(data["source_version"], 3)
        self.assertEqual(data["counts"]["canonical"], 1)
        self.assertFalse(data["scientific_or_release_authorization"])
        self.assertNotIn("PRIVATE_SOURCE_TEXT", str(data))
        self.assertNotIn("diagnostic-source", str(data))
        self.assertTrue(m.ConceptSource.objects.filter(concept=concept, source=source).exists())
        self.assertEqual(AdminAuditEvent.objects.get(pk=data["audit_id"]).action, "operations.diagnostic")
        stale = {**body, "case_ref": str(uuid4()), "source_version": 2}
        self.step_up(self.editor, self.owner, "operations_diagnostic", 1, stale)
        self.code(self.post(self.editor, "operations/diagnostics/", stale), "SOURCE_VERSION_CHANGED", 409)
        self.assertEqual(state.version, 3)

    def test_row_budget_and_sql_mutation_guard(self):
        with patch("atlas.cms_diagnostics.MAX_ROWS", -1):
            body = self.body("audit_recommendation_feedback", self.normal.pk)
            self.step_up(self.editor, self.owner, "operations_diagnostic", 1, body)
            self.code(self.post(self.editor, "operations/diagnostics/", body), "DIAGNOSTIC_LIMIT", 409)
        with self.assertRaises(CMSFailure) as error:
            with bounded_reads():
                m.Concept.objects.create(slug="forbidden", name_en="forbidden")
        self.assertEqual(str(error.exception.detail["code"]), "DIAGNOSTIC_READ_ONLY")
        self.assertFalse(m.Concept.objects.filter(slug="forbidden").exists())
