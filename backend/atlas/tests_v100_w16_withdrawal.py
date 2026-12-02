"""Receipt-bound withdrawal, distinct from approval or scientific authority."""
from unittest.mock import patch
from django.test import TestCase, override_settings
from .cms_content_models import ContentState
from .cms_policy import CMSFailure
from .cms_publication_plan_models import PublicationApproval, PublicationReceipt
from .models import Concept
from .tests_v100_p01 import BASE
from .tests_v100_p07_publication import PublicationFixture


@override_settings(CMS_PUBLICATION_TARGET="isolated-test",
                   PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class PublicationWithdrawalTests(PublicationFixture, TestCase):
    def published(self):
        state = self.draft("concept", {"slug": "withdrawal-fixture", "name_en": "Synthetic withdrawal",
                                       "simple_definition": "Synthetic test only"})
        self.review(state)
        self.rights(state, "core")
        self.rights(state, "core", "text")
        plan = self.freeze("core", state)
        self.ok(self.act(plan, "approve", proof=True), 201)
        receipt = self.ok(self.act(plan, "apply", proof=True), 201)
        state.refresh_from_db()
        return state, plan, receipt

    def assert_visible(self, expected):
        self.assertEqual(self.client.get("/api/concepts/withdrawal-fixture/").status_code, 200 if expected else 404)
        self.assertEqual("withdrawal-fixture" in str(self.client.get("/api/search/", {"q": "Synthetic withdrawal"}).json()), expected)
        self.assertEqual("concept:withdrawal-fixture" in str(self.client.get("/api/concept-map/").json()), expected)

    def test_emergency_withdrawal_is_exact_atomic_recoverable_and_non_destructive(self):
        state, plan, receipt = self.published()
        self.assert_visible(True)
        data = self.request_data(plan, receipt_id=receipt["id"], reason="PUBLICATION_SAFETY")
        self.code(self.act(plan, "emergency_withdraw", data), "STEP_UP_REQUIRED")
        self.code(self.act(plan, "emergency_withdraw", {**data, "reason": "unbounded private text"}), "INVALID_INPUT", 400)
        self.code(self.act(plan, "emergency_withdraw", {**data, "receipt_id": receipt["id"] + 100}), "PUBLICATION_RECEIPT_MISMATCH", 409)
        self.step_up(self.editor, self.owner, "publication_emergency_withdraw", plan["id"], data)
        with patch("atlas.cms_editorial_publication._audit", side_effect=CMSFailure("TEST_ATOMIC_ROLLBACK", 503)):
            self.code(self.act(plan, "emergency_withdraw", data), "TEST_ATOMIC_ROLLBACK", 503)
        self.assert_visible(True)
        self.assertEqual(PublicationApproval.objects.count(), 1)
        result = self.ok(self.act(plan, "emergency_withdraw", data, proof=True), 201)
        self.assertTrue(result["emergency"])
        self.assertEqual(result["supersedes_receipt_id"], receipt["id"])
        self.assertEqual(result["withdrawal_reason"], "PUBLICATION_SAFETY")
        self.assertTrue(self.ok(self.act(plan, "emergency_withdraw", data))["recovered"])
        self.code(self.act(plan, "withdraw", data), "IDEMPOTENCY_CONFLICT", 409)
        self.code(self.act(plan, "emergency_withdraw", self.request_data(plan, receipt_id=receipt["id"],
                  reason="PUBLICATION_RIGHTS")), "PUBLICATION_ALREADY_WITHDRAWN", 409)
        self.assert_visible(False)
        state.refresh_from_db()
        self.assertEqual(state.publication, ContentState.Publication.WITHDRAWN)
        self.assertTrue(Concept.objects.filter(pk=state.canonical_pk, is_active=True).exists())
        self.assertTrue(PublicationReceipt.objects.filter(pk=receipt["id"]).exists())
        self.assertEqual(PublicationApproval.objects.count(), 2)
        status = self.ok(self.editor.get(BASE + f"publication/plans/{plan['id']}/release/"))
        self.assertEqual(status["approval"]["supersedes_receipt_id"], receipt["id"])

    def test_withdrawal_does_not_require_current_scientific_approval_and_never_reapplies(self):
        state, plan, receipt = self.published()
        from .cms_review_models import ReviewPolicy
        ReviewPolicy.objects.filter(pk=1).update(mode="two_person")
        data = self.request_data(plan, receipt_id=receipt["id"], reason="PUBLICATION_RIGHTS")
        row = self.ok(self.act(plan, "withdraw", data, proof=True), 201)
        self.assertFalse(row["emergency"])
        self.assert_visible(False)
        self.code(self.act(plan, "apply"), "PUBLICATION_ALREADY_APPLIED", 409)
        self.assertEqual(PublicationReceipt.objects.count(), 1)
