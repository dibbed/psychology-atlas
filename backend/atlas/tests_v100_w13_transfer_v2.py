"""P13 W13-02 Portable Citation Transfer v2 fail-closed verification (SQLite & PostgreSQL)."""
import copy
import hashlib
import json
import sys
import tempfile
import uuid
from datetime import timedelta
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from .cms_governance import LEARNING_RIGHTS_TYPES, resource_binding
from .cms_job_models import AdminArtifact, AdminJob
from .cms_jobs import run_once
from .cms_learning_evidence import CLAIM_CONTEXT_VERSION, _claim_context, _source_context_digest
from .cms_learning_evidence_models import LearningEvidenceRevision, LearningEvidenceSource
from .cms_learning_io import SCHEMA as SCHEMA_V1
from .cms_models import AdminAuditEvent, RolePolicy
from .cms_review_models import ReviewPolicy
from .models import (
    Category,
    CognitiveDistortionPracticeAttempt,
    CognitiveDistortionPracticeChoice,
    CognitiveDistortionPracticeItem,
    Concept,
    DailyChallenge,
    DailyChallengeAttempt,
    DailyChallengeChoice,
    Disorder,
    DisorderSource,
    Flashcard,
    Quiz,
    QuizAttempt,
    QuizAttemptAnswer,
    QuizChoice,
    QuizQuestion,
    SourceReference,
    StudyActivity,
    UserConceptProgress,
    UserFlashcardProgress,
    UserProgress,
)
from .tests_v100_p01 import BASE, PASSWORD, SecurityFixture

TRANSFER = "learning/transfer/"
V2_STAGES = TRANSFER + "v2/stages/"
SCHEMA_V2 = "psychology-atlas-learning-authoring-v2"


class PortableTransferV2Fixture(SecurityFixture):
    def setUp(self):
        super().setUp()
        ReviewPolicy.objects.get_or_create(pk=1, defaults={"mode": "two_person", "version": 1})
        self.temp_dir = tempfile.TemporaryDirectory()
        self.override = override_settings(CMS_ARTIFACT_ROOT=self.temp_dir.name)
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(self.temp_dir.cleanup)

        self.cat = Category.objects.create(slug="v2-cat", name_en="V2 Cat")
        self.disorder = Disorder.objects.create(category=self.cat, slug="v2-disorder", name_en="V2 Disorder", is_active=True)
        self.concept = Concept.objects.create(slug="v2-concept", name_en="V2 Concept", is_active=True)
        self.dist_a = Concept.objects.create(
            slug="v2-distortion-a", name_en="Catastrophizing",
            subtype=Concept.Subtype.COGNITIVE_DISTORTION, is_active=True,
        )
        self.dist_b = Concept.objects.create(
            slug="v2-distortion-b", name_en="Black and white",
            subtype=Concept.Subtype.COGNITIVE_DISTORTION, is_active=True,
        )

        self.editor = self.user("v2-editor", staff=True, caps=(
            "cms_enter", "cms_learning_view", "cms_learning_create", "cms_learning_edit",
            "cms_learning_validate", "cms_learning_preview", "cms_learning_export",
            "cms_source_view", "cms_source_create", "cms_source_edit",
            "cms_rights_decide", "cms_review_decide_learning_rights", "cms_review_decide_source_rights",
            "cms_artifact_upload", "cms_artifact_download",
        ))
        self.reviewer = self.user("v2-reviewer", staff=True, caps=(
            "cms_enter", "cms_learning_view", "cms_learning_preview",
            "cms_source_view", "cms_rights_decide", "cms_rights_revoke",
            "cms_artifact_download",
            "cms_review_decide_learning_rights", "cms_review_decide_source_rights",
        ))
        self.learning_only = self.user("v2-learning-only", staff=True, caps=(
            "cms_enter", "cms_learning_view", "cms_learning_create", "cms_learning_edit",
            "cms_learning_export", "cms_artifact_upload", "cms_artifact_download",
        ))
        self.client = self.sign_in(self.editor)
        self.rev_client = self.sign_in(self.reviewer)
        self.learning_only_client = self.sign_in(self.learning_only)

        self.source = SourceReference.objects.create(
            title="Cognitive Behavior Therapy Manual",
            organization="Synthetic Institute",
            citation="Manual p. 42",
            url="https://example.org/manual/",
            publication_year=2024,
            source_type="textbook",
            authors=["A. Author", "B. Researcher"],
            doi="10.1000/v2-manual-001",
            pmid="12345678",
        )
        self.license_source = SourceReference.objects.create(
            title="Publisher Redistribution License Schedule",
            organization="Synthetic Publisher",
            url="https://example.org/license-schedule",
        )

        # Build evidence-bound private drafts in all 4 learning families
        self.quiz = Quiz.objects.create(
            slug="v2-draft-quiz", title="V2 Draft Quiz", description="Private v2 quiz",
            disorder=self.disorder, is_active=False, seed_managed=False,
        )
        self.question = QuizQuestion.objects.create(
            quiz=self.quiz, prompt="V2 Quiz Question?", explanation="V2 quiz rationale",
            sort_order=0, is_active=True,
        )
        QuizChoice.objects.create(question=self.question, text="Correct option", is_correct=True, sort_order=0, is_active=True)
        QuizChoice.objects.create(question=self.question, text="Distractor option", is_correct=False, sort_order=1, is_active=True)

        self.card = Flashcard.objects.create(
            slug="v2-draft-card", front="V2 Front", back="V2 Back claim", hint="V2 Hint",
            difficulty=Flashcard.Difficulty.INTERMEDIATE, concept=self.concept, disorder=self.disorder,
            is_active=False, seed_managed=False,
        )
        self.daily = DailyChallenge.objects.create(
            prompt="V2 Daily prompt", explanation="V2 Daily explanation claim",
            concept=self.concept, disorder=self.disorder, is_active=False, seed_managed=False,
        )
        DailyChallengeChoice.objects.create(challenge=self.daily, text="Daily right", is_correct=True, sort_order=0, is_active=True)
        DailyChallengeChoice.objects.create(challenge=self.daily, text="Daily wrong", is_correct=False, sort_order=1, is_active=True)

        self.practice = CognitiveDistortionPracticeItem.objects.create(
            slug="v2-draft-practice", prompt="V2 Distortion vignette", explanation="V2 Distortion explanation claim",
            difficulty=CognitiveDistortionPracticeItem.Difficulty.BASIC, target_concept=self.dist_a,
            is_active=False, seed_managed=False,
        )
        CognitiveDistortionPracticeChoice.objects.create(
            item=self.practice, concept=self.dist_a, text="Catastrophizing choice", is_correct=True, sort_order=0, is_active=True,
        )
        CognitiveDistortionPracticeChoice.objects.create(
            item=self.practice, concept=self.dist_b, text="Black and white choice", is_correct=False, sort_order=1, is_active=True,
        )

        # Historical learner rows that must stay invariant across all v2 workflows
        self.hist_quiz = Quiz.objects.create(slug="v2-hist-quiz", title="Historical Quiz", disorder=self.disorder, is_active=True)
        hq = QuizQuestion.objects.create(quiz=self.hist_quiz, prompt="Hist Q", is_active=True)
        hc = QuizChoice.objects.create(question=hq, text="Hist C", is_correct=True, is_active=True)
        att = QuizAttempt.objects.create(user=self.normal, quiz=self.hist_quiz, status="completed", score=100, correct_count=1, total_questions=1)
        QuizAttemptAnswer.objects.create(attempt=att, question=hq, selected_choice=hc, is_correct=True)
        UserFlashcardProgress.objects.create(user=self.normal, flashcard=Flashcard.objects.create(slug="v2-hist-card", front="HF", back="HB", is_active=True))
        hd = DailyChallenge.objects.create(prompt="HD", is_active=True)
        hdc = DailyChallengeChoice.objects.create(challenge=hd, text="HDC", is_correct=True, is_active=True)
        DailyChallengeAttempt.objects.create(user=self.normal, challenge=hd, activity_date=timezone.localdate(), selected_choice=hdc, is_correct=True)
        hp = CognitiveDistortionPracticeItem.objects.create(slug="v2-hist-dist", prompt="HP", explanation="HE", target_concept=self.dist_a, is_active=True)
        hpc = CognitiveDistortionPracticeChoice.objects.create(item=hp, concept=self.dist_a, text="HPC", is_correct=True, is_active=True)
        CognitiveDistortionPracticeAttempt.objects.create(user=self.normal, item=hp, selected_choice=hpc, is_correct=True)
        StudyActivity.objects.create(user=self.normal, activity_type=StudyActivity.Kind.QUIZ_COMPLETED, quiz=self.hist_quiz)
        UserProgress.objects.create(user=self.normal, disorder=self.disorder, progress_percent=50)
        UserConceptProgress.objects.create(user=self.normal, concept=self.concept, status=UserConceptProgress.Status.COMPLETED, progress_percent=100)
        self.before_history = self.history_snapshot()

    def history_snapshot(self):
        return {
            "qa": list(QuizAttempt.objects.order_by("pk").values()),
            "qaa": list(QuizAttemptAnswer.objects.order_by("pk").values()),
            "ufp": list(UserFlashcardProgress.objects.order_by("pk").values()),
            "dca": list(DailyChallengeAttempt.objects.order_by("pk").values()),
            "cdpa": list(CognitiveDistortionPracticeAttempt.objects.order_by("pk").values()),
            "sa": list(StudyActivity.objects.order_by("pk").values()),
            "up": list(UserProgress.objects.order_by("pk").values()),
            "ucp": list(UserConceptProgress.objects.order_by("pk").values()),
        }

    def ok(self, response, expected=200):
        self.assertEqual(response.status_code, expected, response.content[:400])
        return response.json()

    def bind_evidence(self, ev_kind, pk, source=None, locator="Section 4.2, p. 42"):
        source = source or self.source
        res = self.client.get(BASE + f"learning/evidence/{ev_kind}/{pk}/")
        self.assertEqual(res.status_code, 200, res.content[:400])
        hdr_etag = res.headers["ETag"]
        resp = self.post(self.client, f"learning/evidence/{ev_kind}/{pk}/", {
            "sources": [{"source_id": source.pk, "locator": locator}],
            "change_reason": "Attach synthetic evidence",
        }, etag=hdr_etag)
        return self.ok(resp, 200)

    def bind_all_four(self):
        self.bind_evidence("quiz-question", self.question.pk)
        self.bind_evidence("flashcard", self.card.pk)
        self.bind_evidence("daily", self.daily.pk)
        self.bind_evidence("distortions", self.practice.pk)

    def approve_redistribution(self, resource_type, pk, material="text", status="allowed", expires_on=None, use_artifact=True):
        binding = resource_binding(resource_type, pk)
        if resource_type == "source_reference" or not use_artifact:
            evidence = [{"source_id": self.license_source.pk, "locator": "Schedule A, Clause 4"}]
        else:
            art = self.upload_raw(json.dumps({
                "schema_version": "psychology-atlas-evidence-v1",
                "title": "Synthetic rights evidence",
                "source_url": "https://example.org/rights-proof",
                "locator": "Rights schedule section 1",
            }).encode(), kind="evidence_json", validate=True, extra={
                "resource_type": resource_type,
                "resource_id": str(pk),
                "resource_version": binding["resource_version"],
            })
            evidence = [{"artifact_id": str(art.pk), "locator": "Rights schedule section 1"}]
        today = timezone.localdate()
        today_s = str(today)
        payload_data = {
            "resource_type": resource_type,
            "resource_id": pk,
            "resource_version": binding["resource_version"],
            "evidence": evidence,
            "reason": "CORRECTION_REQUIRED",
            "material": material,
            "intended_use": "redistribution",
            "status": status,
            "rightsholder": "Synthetic Publisher",
            "holder_identification": "Fixture ID 1",
            "holder_evidence": evidence,
            "public_access": "private",
            "reviewed_on": today_s,
            "effective_on": today_s,
            "limitations": "Synthetic redistribution test only",
        }
        if expires_on is not None:
            payload_data["expires_on"] = expires_on
        rec = self.ok(self.post(self.client, "governance/rights/", payload_data), 201)["record"]
        url = f"governance/rights/{rec['id']}/"
        assigned = self.ok(self.post(self.client, url + "assign/", {"reviewer_id": self.reviewer.pk}, etag=f'"{rec["version"]}"'))["record"]
        approved = self.ok(self.post(self.rev_client, url + "decide/", {
            "outcome": "approve", "reason": "RIGHTS_SCOPE_VERIFIED", "self_review_ack": True,
        }, etag=f'"{assigned["version"]}"'))["record"]
        return approved

    def approve_all_redistribution(self):
        self.approve_redistribution("source_reference", self.source.pk, material="text")
        for rtype, pk in (
            ("learning_quiz_revision", self.quiz.pk),
            ("learning_flashcard_revision", self.card.pk),
            ("learning_daily_revision", self.daily.pk),
            ("learning_distortion_revision", self.practice.pk),
        ):
            self.approve_redistribution(rtype, pk, material="item")

    def upload_raw(self, raw_bytes, kind="learning_json", validate=False, filename="transfer.json", client=None, extra=None):
        c = client or self.client
        upload = SimpleUploadedFile(filename, raw_bytes, content_type="application/json")
        body = {"kind": kind, "file": upload}
        if extra:
            body.update(extra)
        res = c.post(BASE + "artifacts/", body, HTTP_X_CSRFTOKEN=self.csrf(c))
        art_data = self.ok(res, 201)["artifact"]
        art = AdminArtifact.objects.get(pk=art_data["id"])
        if validate:
            v = self.post(c, f"artifacts/{art.pk}/validate/", {}, etag=f'"{art.version}"')
            self.ok(v, 200)
            art.refresh_from_db()
        return art

    def etag_for(self, kind, pk):
        from .cms_case_editor import revision_etag
        model = {"quiz": Quiz, "flashcard": Flashcard, "daily": DailyChallenge, "distortions": CognitiveDistortionPracticeItem}[kind]
        return f'"{revision_etag(model.objects.get(pk=pk))}"'

    def selected_items_payload(self):
        return [
            {"kind": "quiz", "resource_id": self.quiz.pk, "etag": self.etag_for("quiz", self.quiz.pk)},
            {"kind": "flashcard", "resource_id": self.card.pk, "etag": self.etag_for("flashcard", self.card.pk)},
            {"kind": "daily", "resource_id": self.daily.pk, "etag": self.etag_for("daily", self.daily.pk)},
            {"kind": "distortions", "resource_id": self.practice.pk, "etag": self.etag_for("distortions", self.practice.pk)},
        ]


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class PortableCitationTransferV2Tests(PortableTransferV2Fixture, TransactionTestCase):
    def test_v2_selection_requires_source_view_and_preserves_v1_evidence_exclusion(self):
        self.bind_all_four()
        # v1 still excludes evidence-bound drafts
        v1_sel = self.ok(self.client.get(BASE + TRANSFER + "selection/?kind=quiz"))
        self.assertFalse(any(row["resource_id"] == self.quiz.pk for row in v1_sel["results"]))
        self.code(self.post(self.client, TRANSFER + "export/", {
            "items": self.selected_items_payload(), "request_key": str(uuid.uuid4()),
        }), "LEARNING_EVIDENCE_TRANSFER_UNSUPPORTED", status=409)

        # learning-only actor without cms_source_view is denied transfer_format=v2
        self.assertEqual(self.learning_only_client.get(BASE + TRANSFER + "selection/?kind=quiz&transfer_format=v2").status_code, 403)

        # v2 picker includes evidence-bound items with explicit redistribution readiness
        v2_sel = self.ok(self.client.get(BASE + TRANSFER + "selection/?kind=quiz&transfer_format=v2"))
        row = next(r for r in v2_sel["results"] if r["resource_id"] == self.quiz.pk)
        self.assertTrue(row["has_evidence"])
        self.assertFalse(row["redistribution_ready"])

    def test_v2_export_fails_closed_on_missing_expired_revoked_conflicted_and_stale_evidence(self):
        self.bind_all_four()
        # 1. Missing redistribution rights -> 409
        self.code(self.post(self.client, TRANSFER + "export/", {
            "format": "v2", "items": self.selected_items_payload(), "request_key": str(uuid.uuid4()),
        }), "LEARNING_REDISTRIBUTION_DENIED", status=409)

        # 2. Missing source rights even when item rights exist -> 409
        item_govs = {}
        for rtype, pk in (
            ("learning_quiz_revision", self.quiz.pk),
            ("learning_flashcard_revision", self.card.pk),
            ("learning_daily_revision", self.daily.pk),
            ("learning_distortion_revision", self.practice.pk),
        ):
            item_govs[rtype] = self.approve_redistribution(rtype, pk, material="item", use_artifact=(rtype != "learning_quiz_revision"))
        self.code(self.post(self.client, TRANSFER + "export/", {
            "format": "v2", "items": self.selected_items_payload(), "request_key": str(uuid.uuid4()),
        }), "LEARNING_REDISTRIBUTION_DENIED", status=409)

        # 3. Expired source rights -> 409 (approved valid today, evaluated past expires_on)
        expired_rec = self.approve_redistribution(
            "source_reference", self.source.pk, material="text",
            expires_on=str(timezone.localdate()),
        )
        with patch("django.utils.timezone.localdate", return_value=timezone.localdate() + timedelta(days=2)):
            self.code(self.post(self.client, TRANSFER + "export/", {
                "format": "v2", "items": self.selected_items_payload(), "request_key": str(uuid.uuid4()),
            }), "LEARNING_REDISTRIBUTION_DENIED", status=409)

        # Reopen and clear expiry on the same governance record so rights become active cleanly
        url = f"governance/rights/{expired_rec['id']}/"
        reopened = self.ok(self.post(self.client, url + "reopen/", {}, etag=f'"{expired_rec["version"]}"'))["record"]
        updated = self.ok(self.client.patch(
            BASE + url,
            data=json.dumps({"expires_on": None, "reason": "CORRECTION_REQUIRED"}),
            content_type="application/json",
            HTTP_IF_MATCH=f'"{reopened["version"]}"',
            HTTP_X_CSRFTOKEN=self.csrf(self.client),
        ))["record"]
        reassigned = self.ok(self.post(self.client, url + "assign/", {"reviewer_id": self.reviewer.pk}, etag=f'"{updated["version"]}"'))["record"]
        src_rec = self.ok(self.post(self.rev_client, url + "decide/", {
            "outcome": "approve", "reason": "RIGHTS_SCOPE_VERIFIED", "self_review_ack": True,
        }, etag=f'"{reassigned["version"]}"'))["record"]
        self.bind_all_four()
        # Stale quiz claim (prompt modified: triggers version mismatch on rights; after re-approving rights without rebinding evidence, evidence drift still blocks!)
        self.question.prompt = "Changed claim without rebinding"
        self.question.save(update_fields=("prompt",))
        self.code(self.post(self.client, TRANSFER + "export/", {
            "format": "v2", "items": [{"kind": "quiz", "resource_id": self.quiz.pk, "etag": self.etag_for("quiz", self.quiz.pk)}],
            "request_key": str(uuid.uuid4()),
        }), "LEARNING_REDISTRIBUTION_DENIED", status=409)
        # Reopen & approve existing quiz item governance record for the new version without rebinding evidence
        q_gov = item_govs["learning_quiz_revision"]
        q_url = f"governance/rights/{q_gov['id']}/"
        q_reopen = self.ok(self.post(self.client, q_url + "reopen/", {}, etag=f'"{q_gov["version"]}"'))["record"]
        new_q_ver = resource_binding("learning_quiz_revision", self.quiz.pk)["resource_version"]
        q_upd = self.ok(self.client.patch(
            BASE + q_url,
            data=json.dumps({"resource_version": new_q_ver, "reason": "CORRECTION_REQUIRED"}),
            content_type="application/json",
            HTTP_IF_MATCH=f'"{q_reopen["version"]}"',
            HTTP_X_CSRFTOKEN=self.csrf(self.client),
        ))["record"]
        q_assign = self.ok(self.post(self.client, q_url + "assign/", {"reviewer_id": self.reviewer.pk}, etag=f'"{q_upd["version"]}"'))["record"]
        self.ok(self.post(self.rev_client, q_url + "decide/", {
            "outcome": "approve", "reason": "RIGHTS_SCOPE_VERIFIED", "self_review_ack": True,
        }, etag=f'"{q_assign["version"]}"'))
        self.code(self.post(self.client, TRANSFER + "export/", {
            "format": "v2", "items": [{"kind": "quiz", "resource_id": self.quiz.pk, "etag": self.etag_for("quiz", self.quiz.pk)}],
            "request_key": str(uuid.uuid4()),
        }), "LEARNING_EVIDENCE_REQUIRES_REVIEW", status=409)
        # Re-bind after prompt update so evidence becomes fresh again
        self.bind_evidence("quiz-question", self.question.pk)

        # 4. Impact scope denial when source is also referenced by Brain anatomical entity
        from .models import BrainAnatomicalEntity, BrainAnatomicalEntitySource
        brain_ent = BrainAnatomicalEntity.objects.create(
            slug="v2-brain-ent", name_en="V2 Brain Entity",
            kind=BrainAnatomicalEntity.Kind.REGION, laterality=BrainAnatomicalEntity.Laterality.BILATERAL,
        )
        BrainAnatomicalEntitySource.objects.create(entity=brain_ent, source=self.source, note="Protected scope")
        self.code(self.post(self.client, TRANSFER + "export/", {
            "format": "v2", "items": [{"kind": "quiz", "resource_id": self.quiz.pk, "etag": self.etag_for("quiz", self.quiz.pk)}],
            "request_key": str(uuid.uuid4()),
        }), "SOURCE_IMPACT_SCOPE_DENIED", status=403)
        BrainAnatomicalEntitySource.objects.all().delete()

        # 5. Late rights revocation between enqueue and worker execution -> worker fails closed
        req_key = str(uuid.uuid4())
        enq = self.ok(self.post(self.client, TRANSFER + "export/", {
            "format": "v2", "items": [{"kind": "quiz", "resource_id": self.quiz.pk, "etag": self.etag_for("quiz", self.quiz.pk)}],
            "request_key": req_key,
        }), 202)["job"]
        s_url = f"governance/rights/{src_rec['id']}/"
        self.ok(self.post(self.rev_client, s_url + "revoke/", {
            "reason": "CORRECTION_REQUIRED",
        }, etag=f'"{src_rec["version"]}"'))
        finished = run_once()
        self.assertEqual((finished.status, finished.error_code), ("failed", "LEARNING_REDISTRIBUTION_DENIED"))
        self.assertIsNone(finished.output_artifact_id)

    def test_v2_export_download_reenforces_rights_and_roundtrips_staged_import(self):
        self.approve_all_redistribution()
        self.bind_all_four()

        # Enqueue and run v2 export across all 4 families
        enq = self.ok(self.post(self.client, TRANSFER + "export/", {
            "format": "v2", "items": self.selected_items_payload(), "request_key": str(uuid.uuid4()),
        }), 202)["job"]
        job = run_once()
        self.assertEqual(job.status, "succeeded", job.error_code)
        output_id = job.output_artifact_id
        self.assertIsNotNone(output_id)

        # Download succeeds while redistribution rights are active
        dl = self.client.get(BASE + f"artifacts/{output_id}/download/?purpose=learning_authoring")
        self.assertEqual(dl.status_code, 200)
        bundle_bytes = dl.content
        bundle = json.loads(bundle_bytes.decode("utf-8"))

        # Verify v2 envelope schema, no PK leakage, deterministic export-local paths, requires_review
        self.assertEqual(bundle["schema_version"], SCHEMA_V2)
        self.assertEqual(len(bundle["items"]), 4)
        self.assertEqual(len(bundle["source_manifest"]), 1)
        src_entry = bundle["source_manifest"][0]
        self.assertFalse(any(k in src_entry for k in ("id", "pk", "source_id")))
        self.assertEqual(src_entry["normalized_doi"], "10.1000/v2-manual-001")
        self.assertEqual(src_entry["redistribution_rights"]["status"], "allowed")
        self.assertEqual(src_entry["redistribution_rights"]["intended_use"], "redistribution")
        paths = {b["claim_path"]: b for b in bundle["claim_bindings"]}
        self.assertEqual(set(paths), {
            "daily-1/daily/explanation",
            "distortions-2/distortions/explanation",
            "flashcard-3/flashcard/back",
            "quiz-4/quiz-question/0",
        })
        for binding in bundle["claim_bindings"]:
            self.assertEqual(binding["claim_context_version"], CLAIM_CONTEXT_VERSION)
            self.assertEqual(binding["review_state"], "requires_review")
            self.assertEqual(binding["sources"], [{"source_key": src_entry["source_key"], "locator": "Section 4.2, p. 42"}])

        # Revoke source rights AFTER export worker succeeded -> subsequent download fails closed!
        from .cms_governance_models import GovernanceRecord
        src_gov = GovernanceRecord.objects.get(resource_type="source_reference", resource_id=self.source.pk, intended_use="redistribution", status="approved")
        self.ok(self.post(self.rev_client, f"governance/rights/{src_gov.pk}/revoke/", {
            "reason": "CORRECTION_REQUIRED",
        }, etag=f'"{src_gov.version}"'))
        denied_dl = self.client.get(BASE + f"artifacts/{output_id}/download/?purpose=learning_authoring")
        self.assertEqual(denied_dl.status_code, 409)
        self.assertEqual(denied_dl.json()["code"], "LEARNING_REDISTRIBUTION_DENIED")

        # --- Prepare clean target slugs in the same DB (simulating fresh destination import with target source) ---
        # Rename exported slugs/prompts slightly? Wait: to import into same DB we need non-colliding slugs in bundle,
        # so let's re-export fresh items OR upload a freshly exported clean bundle after clearing original items:
        # Easier: approve fresh destination source with exact matching DOI + valid redistribution rights, delete originals?
        # Even better: archive won't free slug, so let's simulate second destination by changing original item slugs in place first!
        for obj in (self.quiz, self.card, self.practice):
            obj.slug = obj.slug + "-origin"
            obj.save(update_fields=("slug",))

        # Verify integrity rejections on tampered v2 uploads
        tampered_checksum = copy.deepcopy(bundle)
        tampered_checksum["items"][0]["fields"]["prompt"] = "Tampered silently"
        bad_art = self.upload_raw(json.dumps(tampered_checksum).encode(), kind="learning_json", validate=False)
        res_bad = self.ok(self.post(self.client, f"artifacts/{bad_art.pk}/validate/", {}, etag=f'"{bad_art.version}"'))["artifact"]
        self.assertEqual((res_bad["state"], res_bad["validation_code"]), ("rejected", "ARTIFACT_INVALID"))
        self.code(self.post(self.client, TRANSFER + "import/", {
            "artifact_id": str(bad_art.pk), "request_key": str(uuid.uuid4()),
        }), "ARTIFACT_NOT_READY", status=409)

        # Verify direct import without staging fails closed
        clean_art = self.upload_raw(bundle_bytes, kind="learning_json", validate=True)
        self.code(self.post(self.client, TRANSFER + "import/", {
            "artifact_id": str(clean_art.pk), "request_key": str(uuid.uuid4()),
        }), "TRANSFER_V2_STAGE_REQUIRED", status=409)

        # --- Stage v2 upload -> test candidate ambiguity & conflict detection ---
        # Create an exact DOI duplicate + identity-conflicting PMID source + advisory-only title match
        dup_source = SourceReference.objects.create(
            title="Duplicate DOI without rights", doi="https://doi.org/10.1000/v2-manual-001", pmid="",
        )
        # Re-create destination rights ONLY on self.source (since we revoked src_gov earlier)
        dest_source = SourceReference.objects.create(
            title="Destination Verified CBT Manual",
            organization="Synthetic Institute",
            url="https://example.org/manual",
            publication_year=2024,
            authors=["A. Author", "B. Researcher"],
            doi="10.1000/v2-manual-001",
            pmid="12345678",
        )
        # Temporarily remove dup_source after checking ambiguity, or keep dup_source to test exact ambiguity!
        stage_req = str(uuid.uuid4())
        stage_res = self.ok(self.post(self.client, V2_STAGES, {
            "artifact_id": str(clean_art.pk), "request_key": stage_req,
        }), 201)
        stage = stage_res["stage"]
        self.assertEqual(stage["status"], "pending_mapping")
        cand_info = stage["manifest_summary"][0]
        # Multiple sources share DOI 10.1000/v2-manual-001 -> ambiguous_doi! No auto-resolution!
        self.assertEqual(cand_info["match_state"], "ambiguous_doi")
        self.assertEqual(len(cand_info["candidates"]), 3)

        # Idempotent retry same actor -> 200; cross-actor same request_key -> 409 IDEMPOTENCY_CONFLICT
        replay = self.ok(self.post(self.client, V2_STAGES, {
            "artifact_id": str(clean_art.pk), "request_key": stage_req,
        }), 200)
        self.assertEqual(replay["stage"]["id"], stage["id"])
        self.code(self.post(self.learning_only_client, V2_STAGES, {
            "artifact_id": str(clean_art.pk), "request_key": stage_req,
        }), "FORBIDDEN" if False else "PERMISSION_DENIED", status=403)
        dup_editor = self.user("v2-editor-2", staff=True, caps=(
            "cms_enter", "cms_learning_view", "cms_learning_create", "cms_learning_edit", "cms_source_view",
        ))
        self.code(self.post(self.sign_in(dup_editor), V2_STAGES, {
            "artifact_id": str(clean_art.pk), "request_key": stage_req,
        }), "IDEMPOTENCY_CONFLICT", status=409)

        # Unresolved stage cannot enqueue import
        self.code(self.post(self.client, TRANSFER + "import/", {
            "artifact_id": str(clean_art.pk), "stage_id": stage["id"], "request_key": str(uuid.uuid4()),
        }), "TRANSFER_V2_STAGE_NOT_RESOLVED", status=409)

        # Resolve attempt without MFA -> 403; to unapproved source (dup_source) -> 409 LEARNING_REDISTRIBUTION_DENIED
        stage_get = self.client.get(BASE + f"{V2_STAGES}{stage['id']}/")
        stage_etag = stage_get.headers["ETag"]
        resolve_payload_bad = {
            "decision": "resolve",
            "mappings": [{"source_key": src_entry["source_key"], "target_source_id": dup_source.pk}],
            "reason": "LEARNING_TRANSFER",
        }
        self.assertEqual(self.post(self.client, f"{V2_STAGES}{stage['id']}/resolve/", resolve_payload_bad, etag=stage_etag).status_code, 403)
        self.step_up(self.client, self.editor, "learning_transfer_v2_resolve", stage["id"], resolve_payload_bad)
        self.code(self.post(self.client, f"{V2_STAGES}{stage['id']}/resolve/", resolve_payload_bad, etag=stage_etag),
                  "LEARNING_REDISTRIBUTION_DENIED", status=409)

        # Conflict source (different DOI) -> 409 SOURCE_IDENTITY_CONFLICT
        conflict_src = SourceReference.objects.create(title="Wrong DOI", doi="10.9999/conflict")
        self.approve_redistribution("source_reference", conflict_src.pk, material="text")
        resolve_payload_conflict = {
            "decision": "resolve",
            "mappings": [{"source_key": src_entry["source_key"], "target_source_id": conflict_src.pk}],
            "reason": "LEARNING_TRANSFER",
        }
        self.step_up(self.client, self.editor, "learning_transfer_v2_resolve", stage["id"], resolve_payload_conflict)
        self.code(self.post(self.client, f"{V2_STAGES}{stage['id']}/resolve/", resolve_payload_conflict, etag=stage_etag),
                  "SOURCE_IDENTITY_CONFLICT", status=409)

        # Approve destination rights on dest_source and resolve explicitly with fresh MFA
        self.approve_redistribution("source_reference", dest_source.pk, material="text")
        resolve_payload = {
            "decision": "resolve",
            "mappings": [{"source_key": src_entry["source_key"], "target_source_id": dest_source.pk}],
            "reason": "LEARNING_TRANSFER",
        }
        self.step_up(self.client, self.editor, "learning_transfer_v2_resolve", stage["id"], resolve_payload)
        resolved = self.ok(self.post(self.client, f"{V2_STAGES}{stage['id']}/resolve/", resolve_payload, etag=stage_etag))["stage"]
        self.assertEqual(resolved["status"], "resolved")

        # Enqueue and run staged v2 import
        imp = self.ok(self.post(self.client, TRANSFER + "import/", {
            "artifact_id": str(clean_art.pk), "stage_id": stage["id"], "request_key": str(uuid.uuid4()),
        }), 202)["job"]
        imp_done = run_once()
        self.assertEqual(imp_done.status, "succeeded", imp_done.error_code)
        self.assertEqual(imp_done.result["items"], 4)
        self.assertEqual(imp_done.result["evidence_revisions"], 4)
        self.assertEqual(imp_done.result["scientific_review"], "unreviewed")

        # Verify all 4 items exist as inactive unseeded drafts with fresh claim-context-v2 evidence bound to dest_source
        imported_quiz = Quiz.objects.get(slug="v2-draft-quiz")
        self.assertFalse(imported_quiz.is_active or imported_quiz.seed_managed)
        iq = imported_quiz.questions.get()
        iq_ev = self.ok(self.client.get(BASE + f"learning/evidence/quiz-question/{iq.pk}/"))
        self.assertEqual(iq_ev["status"], "source_attached_unreviewed")
        self.assertEqual(iq_ev["scientific_review"], "unreviewed")
        self.assertEqual(iq_ev["revision"], 1)
        self.assertEqual(iq_ev["links"][0]["status"], "linked")
        self.assertEqual(iq_ev["links"][0]["source_id"], dest_source.pk)
        self.assertEqual(iq_ev["links"][0]["locator"], "Section 4.2, p. 42")

        imported_card = Flashcard.objects.get(slug="v2-draft-card")
        self.assertFalse(imported_card.is_active)
        self.assertEqual(self.ok(self.client.get(BASE + f"learning/evidence/flashcard/{imported_card.pk}/"))["links"][0]["source_id"], dest_source.pk)

        imported_practice = CognitiveDistortionPracticeItem.objects.get(slug="v2-draft-practice")
        self.assertFalse(imported_practice.is_active)
        self.assertEqual(self.ok(self.client.get(BASE + f"learning/evidence/distortions/{imported_practice.pk}/"))["links"][0]["source_id"], dest_source.pk)

        created_daily = next(row for row in imp_done.result["created"] if row["kind"] == "daily")
        imported_daily = DailyChallenge.objects.get(pk=created_daily["resource_id"])
        self.assertFalse(imported_daily.is_active)
        self.assertEqual(self.ok(self.client.get(BASE + f"learning/evidence/daily/{imported_daily.pk}/"))["links"][0]["source_id"], dest_source.pk)

        # Verify historical learner data is completely untouched!
        self.assertEqual(self.history_snapshot(), self.before_history)

        # Verify stage is marked imported & append-only decisions cannot be mutated or deleted
        from .cms_learning_lifecycle_models import LearningTransferMappingDecision
        decision = LearningTransferMappingDecision.objects.get(stage_id=stage["id"])
        self.assertEqual(decision.decision, "resolved")
        with self.assertRaises(Exception):
            LearningTransferMappingDecision.objects.filter(pk=decision.pk).update(decision="rejected")
        with self.assertRaises(Exception):
            decision.delete()

    def test_v2_candidate_matching_reject_late_revocation_and_worker_concurrency(self):
        self.approve_all_redistribution()
        self.bind_all_four()
        self.ok(self.post(self.client, TRANSFER + "export/", {
            "format": "v2",
            "items": [{"kind": "flashcard", "resource_id": self.card.pk, "etag": self.etag_for("flashcard", self.card.pk)}],
            "request_key": str(uuid.uuid4()),
        }), 202)
        job = run_once()
        bundle_bytes = self.client.get(BASE + f"artifacts/{job.output_artifact_id}/download/?purpose=learning_authoring").content
        bundle = json.loads(bundle_bytes.decode("utf-8"))

        # Validate tampered claim_digest and raw PK rejection in v2 uploads
        for mutator in (
            lambda b: b["claim_bindings"][0].__setitem__("claim_digest", "0" * 64),
            lambda b: b["source_manifest"][0].__setitem__("id", self.source.pk),
            lambda b: b["claim_bindings"][0].__setitem__("review_state", "reviewed"),
        ):
            bad_bundle = copy.deepcopy(bundle)
            mutator(bad_bundle)
            bad_art = self.upload_raw(json.dumps(bad_bundle).encode(), kind="learning_json", validate=False)
            res_bad = self.ok(self.post(self.client, f"artifacts/{bad_art.pk}/validate/", {}, etag=f'"{bad_art.version}"'))["artifact"]
            self.assertEqual((res_bad["state"], res_bad["validation_code"]), ("rejected", "ARTIFACT_INVALID"))

        # Change original slug to allow re-import and test exact DOI single match + reject stage
        self.card.slug = "v2-origin-card-1"
        self.card.save(update_fields=("slug",))
        clean_art = self.upload_raw(bundle_bytes, kind="learning_json", validate=True)

        # Reject stage flow
        st_reject = self.ok(self.post(self.client, V2_STAGES, {
            "artifact_id": str(clean_art.pk), "request_key": str(uuid.uuid4()),
        }), 201)["stage"]
        self.assertEqual(st_reject["manifest_summary"][0]["match_state"], "exact_doi")
        st_etag = self.client.get(BASE + f"{V2_STAGES}{st_reject['id']}/").headers["ETag"]
        reject_body = {"decision": "reject", "mappings": [], "reason": "LEARNING_TRANSFER"}
        self.step_up(self.client, self.editor, "learning_transfer_v2_resolve", st_reject["id"], reject_body)
        rejected = self.ok(self.post(self.client, f"{V2_STAGES}{st_reject['id']}/resolve/", reject_body, etag=st_etag))["stage"]
        self.assertEqual(rejected["status"], "rejected")
        self.code(self.post(self.client, TRANSFER + "import/", {
            "artifact_id": str(clean_art.pk), "stage_id": st_reject["id"], "request_key": str(uuid.uuid4()),
        }), "TRANSFER_V2_STAGE_NOT_RESOLVED", status=409)

        # Late revocation between resolve and worker execution
        st_late = self.ok(self.post(self.client, V2_STAGES, {
            "artifact_id": str(clean_art.pk), "request_key": str(uuid.uuid4()),
        }), 201)["stage"]
        src_key = bundle["source_manifest"][0]["source_key"]
        st_late_etag = self.client.get(BASE + f"{V2_STAGES}{st_late['id']}/").headers["ETag"]
        resolve_body = {"decision": "resolve", "mappings": [{"source_key": src_key, "target_source_id": self.source.pk}], "reason": "LEARNING_TRANSFER"}
        self.step_up(self.client, self.editor, "learning_transfer_v2_resolve", st_late["id"], resolve_body)
        self.ok(self.post(self.client, f"{V2_STAGES}{st_late['id']}/resolve/", resolve_body, etag=st_late_etag))
        self.ok(self.post(self.client, TRANSFER + "import/", {
            "artifact_id": str(clean_art.pk), "stage_id": st_late["id"], "request_key": str(uuid.uuid4()),
        }), 202)
        from .cms_governance_models import GovernanceRecord
        gov = GovernanceRecord.objects.get(resource_type="source_reference", resource_id=self.source.pk, intended_use="redistribution", status="approved")
        self.ok(self.post(self.rev_client, f"governance/rights/{gov.pk}/revoke/", {
            "reason": "CORRECTION_REQUIRED",
        }, etag=f'"{gov.version}"'))
        failed_imp = run_once()
        self.assertEqual((failed_imp.status, failed_imp.error_code), ("failed", "LEARNING_REDISTRIBUTION_DENIED"))
        self.assertFalse(Flashcard.objects.filter(slug="v2-draft-card").exists())

        # Create clean destination source with approved redistribution rights and test concurrent two-worker import
        conc_src = SourceReference.objects.create(
            title=self.source.title, authors=self.source.authors,
            doi=self.source.doi, pmid=self.source.pmid, url=self.source.url, publication_year=2024,
        )
        self.approve_redistribution("source_reference", conc_src.pk, material="text")
        conc_body = {"decision": "resolve", "mappings": [{"source_key": src_key, "target_source_id": conc_src.pk}], "reason": "LEARNING_TRANSFER"}
        st_conc = self.ok(self.post(self.client, V2_STAGES, {
            "artifact_id": str(clean_art.pk), "request_key": str(uuid.uuid4()),
        }), 201)["stage"]
        st_conc_etag = self.client.get(BASE + f"{V2_STAGES}{st_conc['id']}/").headers["ETag"]
        self.step_up(self.client, self.editor, "learning_transfer_v2_resolve", st_conc["id"], conc_body)
        self.ok(self.post(self.client, f"{V2_STAGES}{st_conc['id']}/resolve/", conc_body, etag=st_conc_etag))
        self.ok(self.post(self.client, TRANSFER + "import/", {
            "artifact_id": str(clean_art.pk), "stage_id": st_conc["id"], "request_key": str(uuid.uuid4()),
        }), 202)
        from concurrent.futures import ThreadPoolExecutor
        from django.db import connections
        def worker(_):
            connections.close_all()
            try:
                j = run_once()
                return j.status if j else None
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(pool.map(worker, range(2)))
        self.assertEqual(statuses.count("succeeded"), 1)
        self.assertEqual(Flashcard.objects.filter(slug="v2-draft-card").count(), 1)
        self.assertEqual(self.history_snapshot(), self.before_history)


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class PortableCitationTransferV2SecurityRegressionTests(PortableTransferV2Fixture, TransactionTestCase):
    def _export_v2_items(self, items_payload):
        job_data = self.ok(self.post(self.client, TRANSFER + "export/", {
            "items": items_payload, "format": "v2", "request_key": str(uuid.uuid4()),
        }), 202)["job"]
        job = run_once()
        self.assertIsNotNone(job)
        self.assertEqual((job.pk, job.status), (uuid.UUID(job_data["id"]), "succeeded"))
        return job, job.output_artifact_id

    def _stage_and_resolve(self, bundle_bytes, mappings_fn):
        art = self.upload_raw(bundle_bytes, kind="learning_json", validate=True)
        stage = self.ok(self.post(self.client, V2_STAGES, {
            "artifact_id": str(art.pk), "request_key": str(uuid.uuid4()),
        }), 201)["stage"]
        etag = self.client.get(BASE + f"{V2_STAGES}{stage['id']}/").headers["ETag"]
        body = {"decision": "resolve", "mappings": mappings_fn(stage), "reason": "LEARNING_TRANSFER"}
        self.step_up(self.client, self.editor, "learning_transfer_v2_resolve", stage["id"], body)
        resolved = self.ok(self.post(self.client, f"{V2_STAGES}{stage['id']}/resolve/", body, etag=etag))["stage"]
        return art, resolved

    def test_download_rights_and_content_binding_reject_every_post_export_mutation(self):
        from .cms_governance_models import GovernanceRecord
        from .cms_source_models import SourcePlan, SourceSuccessor

        # Use clean per-failure-mode drafts & sources so SQLite/PG behavior is 100% deterministic
        src_a = SourceReference.objects.create(
            title="Binding Guard Source A", doi="10.1000/bind-a", pmid="800001", url="https://example.org/bind-a", publication_year=2025,
        )
        src_b = SourceReference.objects.create(
            title="Binding Guard Source B", doi="10.1000/bind-b", pmid="800002", url="https://example.org/bind-b", publication_year=2025,
        )
        self.approve_redistribution("source_reference", src_a.pk, material="text")
        self.approve_redistribution("source_reference", src_b.pk, material="text")
        self.approve_all_redistribution()
        self.bind_all_four()

        # 1) Detaching evidence on card after export blocks download of the previously exported artifact
        card_detach = Flashcard.objects.create(
            slug="v2-detach-card", front="DF", back="Detach claim", concept=self.concept, is_active=False, seed_managed=False,
        )
        self.approve_redistribution("learning_flashcard_revision", card_detach.pk, material="item")
        self.bind_evidence("flashcard", card_detach.pk, source=src_a, locator="Detach sec 1")
        _, out_detach = self._export_v2_items([
            {"kind": "flashcard", "resource_id": card_detach.pk, "etag": self.etag_for("flashcard", card_detach.pk)},
        ])
        ev_get = self.client.get(BASE + f"learning/evidence/flashcard/{card_detach.pk}/")
        self.ok(self.post(self.client, f"learning/evidence/flashcard/{card_detach.pk}/", {
            "sources": [], "change_reason": "Detach after export",
        }, etag=ev_get.headers["ETag"]), 200)
        self.code(self.client.get(BASE + f"artifacts/{out_detach}/download/?purpose=learning_authoring"), "LEARNING_REDISTRIBUTION_DENIED", status=409)

        # 2) Replacing evidence with a DIFFERENT approved source after export blocks download of stale artifact
        card_replace = Flashcard.objects.create(
            slug="v2-replace-card", front="RF", back="Replace claim", concept=self.concept, is_active=False, seed_managed=False,
        )
        self.approve_redistribution("learning_flashcard_revision", card_replace.pk, material="item")
        self.bind_evidence("flashcard", card_replace.pk, source=src_a, locator="Replace sec 1")
        _, out_replace = self._export_v2_items([
            {"kind": "flashcard", "resource_id": card_replace.pk, "etag": self.etag_for("flashcard", card_replace.pk)},
        ])
        ev_rep = self.client.get(BASE + f"learning/evidence/flashcard/{card_replace.pk}/")
        self.ok(self.post(self.client, f"learning/evidence/flashcard/{card_replace.pk}/", {
            "sources": [{"source_id": src_b.pk, "locator": "Replace sec 2"}], "change_reason": "Swap source after export",
        }, etag=ev_rep.headers["ETag"]), 200)
        self.code(self.client.get(BASE + f"artifacts/{out_replace}/download/?purpose=learning_authoring"), "LEARNING_REDISTRIBUTION_DENIED", status=409)

        # 3) Attaching restricted evidence to previously un-evidenced quiz question after export blocks download
        quiz_attach = Quiz.objects.create(
            slug="v2-attach-quiz", title="Attach Guard Quiz", disorder=self.disorder, is_active=False, seed_managed=False,
        )
        q_ev = QuizQuestion.objects.create(quiz=quiz_attach, prompt="First Q?", explanation="Bound claim", sort_order=0, is_active=True)
        QuizChoice.objects.create(question=q_ev, text="Q1 OK", is_correct=True, sort_order=0, is_active=True)
        QuizChoice.objects.create(question=q_ev, text="Q1 No", is_correct=False, sort_order=1, is_active=True)
        q_extra = QuizQuestion.objects.create(quiz=quiz_attach, prompt="Second Q?", explanation="Extra claim", sort_order=1, is_active=True)
        QuizChoice.objects.create(question=q_extra, text="Q2 OK", is_correct=True, sort_order=0, is_active=True)
        QuizChoice.objects.create(question=q_extra, text="Q2 No", is_correct=False, sort_order=1, is_active=True)
        self.bind_evidence("quiz-question", q_ev.pk, source=src_a, locator="Quiz sec 1")
        self.approve_redistribution("learning_quiz_revision", quiz_attach.pk, material="item")
        _, out_quiz = self._export_v2_items([
            {"kind": "quiz", "resource_id": quiz_attach.pk, "etag": self.etag_for("quiz", quiz_attach.pk)},
        ])
        restricted_src = SourceReference.objects.create(title="Restricted Post-Export", url="https://example.org/rest")
        self.bind_evidence("quiz-question", q_extra.pk, source=restricted_src, locator="Post-export bind")
        self.code(self.client.get(BASE + f"artifacts/{out_quiz}/download/?purpose=learning_authoring"), "LEARNING_REDISTRIBUTION_DENIED", status=409)

        # 4) Content change on exported item after export fails download
        card_edit = Flashcard.objects.create(
            slug="v2-edit-card", front="EF", back="Original back", concept=self.concept, is_active=False, seed_managed=False,
        )
        self.approve_redistribution("learning_flashcard_revision", card_edit.pk, material="item")
        self.bind_evidence("flashcard", card_edit.pk, source=src_a, locator="Edit sec")
        _, out_edit = self._export_v2_items([
            {"kind": "flashcard", "resource_id": card_edit.pk, "etag": self.etag_for("flashcard", card_edit.pk)},
        ])
        Flashcard.objects.filter(pk=card_edit.pk).update(back="Mutated back", updated_at=timezone.now() + timedelta(seconds=10))
        self.code(self.client.get(BASE + f"artifacts/{out_edit}/download/?purpose=learning_authoring"), "RESOURCE_VERSION_CHANGED", status=409)

        # 5) Publication (is_active=True) or Archival after export blocks download
        card_pub = Flashcard.objects.create(
            slug="v2-pub-card", front="PF", back="Pub claim", concept=self.concept, is_active=False, seed_managed=False,
        )
        self.approve_redistribution("learning_flashcard_revision", card_pub.pk, material="item")
        self.bind_evidence("flashcard", card_pub.pk, source=src_a, locator="Pub sec")
        _, out_pub = self._export_v2_items([
            {"kind": "flashcard", "resource_id": card_pub.pk, "etag": self.etag_for("flashcard", card_pub.pk)},
        ])
        Flashcard.objects.filter(pk=card_pub.pk).update(is_active=True)
        self.code(self.client.get(BASE + f"artifacts/{out_pub}/download/?purpose=learning_authoring"), "LEARNING_EXPORT_PROTECTED", status=409)
        Flashcard.objects.filter(pk=card_pub.pk).update(is_active=False, archived_at=timezone.now())
        self.code(self.client.get(BASE + f"artifacts/{out_pub}/download/?purpose=learning_authoring"), "LEARNING_EXPORT_PROTECTED", status=409)

        # 6) Rights revocation and SourceSuccessor merge/replacement after export block download
        card_merge = Flashcard.objects.create(
            slug="v2-merge-card", front="MF", back="Merge claim", concept=self.concept, is_active=False, seed_managed=False,
        )
        self.approve_redistribution("learning_flashcard_revision", card_merge.pk, material="item")
        self.bind_evidence("flashcard", card_merge.pk, source=src_a, locator="Merge sec")
        _, out_merge = self._export_v2_items([
            {"kind": "flashcard", "resource_id": card_merge.pk, "etag": self.etag_for("flashcard", card_merge.pk)},
        ])
        plan = SourcePlan.objects.create(
            operation="merge", source_ids=[src_a.pk, src_b.pk], request={},
            fingerprint="a" * 64, preview={"target": src_b.pk}, actor=self.editor, actor_ref="user:" + str(self.editor.pk),
        )
        SourceSuccessor.objects.create(source_pk=src_a.pk, successor_pk=src_b.pk, plan=plan, operation="merge")
        self.code(self.client.get(BASE + f"artifacts/{out_merge}/download/?purpose=learning_authoring"), "SOURCE_ARCHIVED", status=409)

        src_rev = SourceReference.objects.create(
            title="Revoke Guard Source", doi="10.1000/bind-rev", pmid="800004", url="https://example.org/bind-rev", publication_year=2025,
        )
        self.approve_redistribution("source_reference", src_rev.pk, material="text")
        card_revoke = Flashcard.objects.create(
            slug="v2-rev-card", front="RVF", back="Revoke claim", concept=self.concept, is_active=False, seed_managed=False,
        )
        self.approve_redistribution("learning_flashcard_revision", card_revoke.pk, material="item")
        self.bind_evidence("flashcard", card_revoke.pk, source=src_rev, locator="Revoke sec")
        _, out_rev = self._export_v2_items([
            {"kind": "flashcard", "resource_id": card_revoke.pk, "etag": self.etag_for("flashcard", card_revoke.pk)},
        ])
        gov_src_rev = GovernanceRecord.objects.get(resource_type="source_reference", resource_id=src_rev.pk, intended_use="redistribution", status="approved")
        self.ok(self.post(self.rev_client, f"governance/rights/{gov_src_rev.pk}/revoke/", {
            "reason": "CORRECTION_REQUIRED",
        }, etag=f'"{gov_src_rev.version}"'))
        self.code(self.client.get(BASE + f"artifacts/{out_rev}/download/?purpose=learning_authoring"), "LEARNING_REDISTRIBUTION_DENIED", status=409)

        # 7) Drift between enqueue_export and worker execution aborts export cleanly
        src_c = SourceReference.objects.create(
            title="Async Export Guard", doi="10.1000/bind-c", pmid="800003", url="https://example.org/bind-c", publication_year=2025,
        )
        self.approve_redistribution("source_reference", src_c.pk, material="text")
        card_async = Flashcard.objects.create(
            slug="v2-async-card", front="AF", back="Async claim", concept=self.concept, is_active=False, seed_managed=False,
        )
        self.approve_redistribution("learning_flashcard_revision", card_async.pk, material="item")
        self.bind_evidence("flashcard", card_async.pk, source=src_c, locator="Async sec")
        self.ok(self.post(self.client, TRANSFER + "export/", {
            "items": [{"kind": "flashcard", "resource_id": card_async.pk, "etag": self.etag_for("flashcard", card_async.pk)}],
            "format": "v2",
            "request_key": str(uuid.uuid4()),
        }), 202)
        ev_async = self.client.get(BASE + f"learning/evidence/flashcard/{card_async.pk}/")
        self.ok(self.post(self.client, f"learning/evidence/flashcard/{card_async.pk}/", {
            "sources": [], "change_reason": "Detach before worker",
        }, etag=ev_async.headers["ETag"]), 200)
        failed_exp = run_once()
        self.assertEqual((failed_exp.status, failed_exp.error_code), ("failed", "RESOURCE_VERSION_CHANGED"))

    def test_source_drift_identity_guards_four_families_provenance_and_non_publication(self):
        from .cms_learning_transfer_v2 import _portable_claim_context, _reconstruct_item_row

        self.approve_all_redistribution()
        self.bind_all_four()
        _, out_id = self._export_v2_items(self.selected_items_payload())
        dl = self.client.get(BASE + f"artifacts/{out_id}/download/?purpose=learning_authoring")
        self.assertEqual(dl.status_code, 200)
        bundle_bytes = dl.content
        bundle = json.loads(bundle_bytes.decode("utf-8"))

        # Rename original slugs to import all 4 families cleanly into destination
        self.quiz.slug = "v2-orig-quiz-99"
        self.quiz.save(update_fields=("slug",))
        self.card.slug = "v2-orig-card-99"
        self.card.save(update_fields=("slug",))
        self.practice.slug = "v2-orig-prac-99"
        self.practice.save(update_fields=("slug",))

        # Verify manual mapping rejects DOI-to-blank-DOI AND unrelated DOI-less targets
        blank_doi_src = SourceReference.objects.create(
            title=self.source.title, authors=self.source.authors, url=self.source.url, publication_year=2024,
        )
        self.approve_redistribution("source_reference", blank_doi_src.pk, material="text")
        clean_art = self.upload_raw(bundle_bytes, kind="learning_json", validate=True)
        st_bad = self.ok(self.post(self.client, V2_STAGES, {
            "artifact_id": str(clean_art.pk), "request_key": str(uuid.uuid4()),
        }), 201)["stage"]
        bad_etag = self.client.get(BASE + f"{V2_STAGES}{st_bad['id']}/").headers["ETag"]
        skey = bundle["source_manifest"][0]["source_key"]
        bad_body = {"decision": "resolve", "mappings": [{"source_key": skey, "target_source_id": blank_doi_src.pk}], "reason": "LEARNING_TRANSFER"}
        self.step_up(self.client, self.editor, "learning_transfer_v2_resolve", st_bad["id"], bad_body)
        self.code(self.post(self.client, f"{V2_STAGES}{st_bad['id']}/resolve/", bad_body, etag=bad_etag), "SOURCE_IDENTITY_CONFLICT", status=409)

        # DOI-less bundle rejects unrelated target even when no conflicting DOI/PMID exists
        dl_src = SourceReference.objects.create(
            title="Advisory Title Only Source", url="https://example.org/advisory-only", publication_year=2023, authors=["C. Scholar"],
        )
        unrelated_src = SourceReference.objects.create(
            title="Completely Unrelated Topic", url="https://example.org/other", publication_year=2023, authors=["Z. Nobody"],
        )
        self.approve_redistribution("source_reference", dl_src.pk, material="text")
        self.approve_redistribution("source_reference", unrelated_src.pk, material="text")
        dl_card = Flashcard.objects.create(slug="v2-dl-card", front="DF", back="DL Claim", concept=self.concept, is_active=False, seed_managed=False)
        self.approve_redistribution("learning_flashcard_revision", dl_card.pk, material="item")
        self.bind_evidence("flashcard", dl_card.pk, source=dl_src, locator="Advisory sec 3")
        _, out_dl = self._export_v2_items([
            {"kind": "flashcard", "resource_id": dl_card.pk, "etag": self.etag_for("flashcard", dl_card.pk)},
        ])
        dl_bundle = self.client.get(BASE + f"artifacts/{out_dl}/download/?purpose=learning_authoring").content
        dl_art = self.upload_raw(dl_bundle, kind="learning_json", validate=True)
        st_dl = self.ok(self.post(self.client, V2_STAGES, {
            "artifact_id": str(dl_art.pk), "request_key": str(uuid.uuid4()),
        }), 201)["stage"]
        dl_etag = self.client.get(BASE + f"{V2_STAGES}{st_dl['id']}/").headers["ETag"]
        dl_skey = json.loads(dl_bundle.decode("utf-8"))["source_manifest"][0]["source_key"]
        bad_unrel = {"decision": "resolve", "mappings": [{"source_key": dl_skey, "target_source_id": unrelated_src.pk}], "reason": "LEARNING_TRANSFER"}
        self.step_up(self.client, self.editor, "learning_transfer_v2_resolve", st_dl["id"], bad_unrel)
        self.code(self.post(self.client, f"{V2_STAGES}{st_dl['id']}/resolve/", bad_unrel, etag=dl_etag), "SOURCE_IDENTITY_CONFLICT", status=409)

        # Source version drift between resolve_stage -> enqueue_import AND enqueue -> worker (even when new version has rights!)
        from .cms_governance_models import GovernanceRecord
        from .cms_source_models import SourceState
        def bump_source_and_reapprove(ver, rver):
            SourceState.objects.update_or_create(
                source_pk=self.source.pk,
                defaults={"version": ver, "resource_version": rver},
            )
            gov = GovernanceRecord.objects.get(resource_type="source_reference", resource_id=self.source.pk, intended_use="redistribution")
            reopened = self.ok(self.post(self.client, f"governance/rights/{gov.pk}/reopen/", {}, etag=f'"{gov.version}"'))["record"]
            assigned = self.ok(self.post(self.client, f"governance/rights/{gov.pk}/assign/", {"reviewer_id": self.reviewer.pk}, etag=f'"{reopened["version"]}"'))["record"]
            self.ok(self.post(self.rev_client, f"governance/rights/{gov.pk}/decide/", {
                "outcome": "approve", "reason": "RIGHTS_SCOPE_VERIFIED", "self_review_ack": True,
            }, etag=f'"{assigned["version"]}"'))

        _, st_drift = self._stage_and_resolve(
            bundle_bytes,
            lambda st: [{"source_key": st["manifest_summary"][0]["source_key"], "target_source_id": self.source.pk}],
        )
        bump_source_and_reapprove(1, "source-v2-drift-1")
        self.code(self.post(self.client, TRANSFER + "import/", {
            "artifact_id": str(st_drift["artifact_id"]), "stage_id": st_drift["id"], "request_key": str(uuid.uuid4()),
        }), "RESOURCE_VERSION_CHANGED", status=409)

        # Resolve against current version, enqueue, THEN drift source version before worker executes
        art_wdrift, st_wdrift = self._stage_and_resolve(
            bundle_bytes,
            lambda st: [{"source_key": st["manifest_summary"][0]["source_key"], "target_source_id": self.source.pk}],
        )
        self.ok(self.post(self.client, TRANSFER + "import/", {
            "artifact_id": str(art_wdrift.pk), "stage_id": st_wdrift["id"], "request_key": str(uuid.uuid4()),
        }), 202)
        bump_source_and_reapprove(2, "source-v2-drift-2")
        wdrift_job = run_once()
        self.assertEqual((wdrift_job.status, wdrift_job.error_code), ("failed", "RESOURCE_VERSION_CHANGED"))
        self.assertFalse(Flashcard.objects.filter(slug="v2-draft-card").exists())

        # Full 4-family import succeeds when source version matches resolution
        art_ok, st_ok = self._stage_and_resolve(
            bundle_bytes,
            lambda st: [{"source_key": st["manifest_summary"][0]["source_key"], "target_source_id": self.source.pk}],
        )
        imp_res = self.ok(self.post(self.client, TRANSFER + "import/", {
            "artifact_id": str(art_ok.pk), "stage_id": st_ok["id"], "request_key": str(uuid.uuid4()),
        }), 202)["job"]
        imp_job = run_once()
        self.assertEqual((imp_job.pk, imp_job.status), (uuid.UUID(imp_res["id"]), "succeeded"))
        self.assertEqual((imp_job.result["items"], imp_job.result["evidence_revisions"]), (4, 4))

        # Reconstructed target portable fingerprints & provenance traceability for all 4 families
        by_kind = {row["kind"]: row["resource_id"] for row in imp_job.result["created"]}
        imp_quiz = Quiz.objects.get(pk=by_kind["quiz"])
        imp_card = Flashcard.objects.get(pk=by_kind["flashcard"])
        imp_daily = DailyChallenge.objects.get(pk=by_kind["daily"])
        imp_prac = CognitiveDistortionPracticeItem.objects.get(pk=by_kind["distortions"])
        self.assertTrue(all(not x.is_active for x in (imp_quiz, imp_card, imp_daily, imp_prac)))

        imp_q = imp_quiz.questions.order_by("sort_order", "pk").first()
        self.assertEqual([(c.text, c.is_correct) for c in imp_q.choices.order_by("sort_order", "pk")],
                         [("Correct option", True), ("Distractor option", False)])
        self.assertEqual([(c.text, c.is_correct) for c in imp_daily.choices.order_by("sort_order", "pk")],
                         [("Daily right", True), ("Daily wrong", False)])
        self.assertEqual([(c.text, c.is_correct, c.concept_id) for c in imp_prac.choices.order_by("sort_order", "pk")],
                         [("Catastrophizing choice", True, self.dist_a.pk), ("Black and white choice", False, self.dist_b.pk)])

        bindings_by_kind = {b["item_kind"]: b for b in bundle["claim_bindings"]}
        for kind_key, obj_target, obj_parent in (
            ("quiz", imp_q, imp_quiz),
            ("flashcard", imp_card, imp_card),
            ("daily", imp_daily, imp_daily),
            ("distortions", imp_prac, imp_prac),
        ):
            item_key = bindings_by_kind[kind_key]["claim_path"].split("/", 1)[0]
            reconstructed = _reconstruct_item_row(kind_key, item_key, obj_parent)
            self.assertEqual(
                _portable_claim_context(reconstructed, bindings_by_kind[kind_key]["claim_path"]),
                bindings_by_kind[kind_key]["claim_digest"],
            )
            ev_kind = "quiz-question" if kind_key == "quiz" else kind_key
            ev_rev = LearningEvidenceRevision.objects.get(kind=ev_kind, target_pk=obj_target.pk, sequence=1)
            self.assertEqual(ev_rev.fingerprint_version, CLAIM_CONTEXT_VERSION)
            self.assertEqual(ev_rev.content_digest, _claim_context(ev_kind, obj_target))
            self.assertEqual(ev_rev.change_reason, f"LEARNING_TRANSFER_V2_IMPORT:{st_ok['id']}:{bindings_by_kind[kind_key]['claim_path']}")

        # Tampered choice order / answer key in bundle fails claim_digest verification fail-closed
        tampered = copy.deepcopy(bundle)
        quiz_tamper = next(row for row in tampered["items"] if row["kind"] == "quiz")
        quiz_tamper["fields"]["questions"][0]["choices"].reverse()
        tampered_raw = json.dumps(tampered, separators=(",", ":"), sort_keys=True).encode("utf-8")
        tamp_art = self.upload_raw(tampered_raw, kind="learning_json", validate=False)
        tamp_val = self.ok(self.post(self.client, f"artifacts/{tamp_art.pk}/validate/", {}, etag=f'"{tamp_art.version}"'), 200)["artifact"]
        self.assertEqual((tamp_val["state"], tamp_val["validation_code"]), ("rejected", "ARTIFACT_INVALID"))

        # Imported draft + verified mapped source stays scientifically unreviewed & cannot gain publication visibility
        from .cms_learning_evidence import _latest, _state
        from .cms_learning_lifecycle_models import LearningPublicationBinding
        from .cms_learning_publication import binding_visible
        self.approve_redistribution("learning_flashcard_revision", imp_card.pk, material="item")
        ev_view = self.ok(self.client.get(BASE + f"learning/evidence/flashcard/{imp_card.pk}/"), 200)
        st_info, _ = _state("flashcard", imp_card, "back", _latest("flashcard", imp_card.pk))
        self.assertEqual((ev_view["status"], st_info["status"]), ("source_attached_unreviewed", "source_attached_unreviewed"))
        self.assertFalse(LearningPublicationBinding.objects.filter(kind="flashcard", resource_id=imp_card.pk).exists())
        self.assertFalse(binding_visible("flashcard", imp_card.pk, {}))
        self.assertEqual(imp_card.is_active, False)
        self.assertNotIn("v2-draft-card", str(self.client.get("/api/flashcards/").content))

    def test_cross_operator_isolation_delegated_caps_concurrency_crash_recovery_and_purged_stage_listing(self):
        self.approve_all_redistribution()
        self.bind_all_four()
        _, out_id = self._export_v2_items([
            {"kind": "flashcard", "resource_id": self.card.pk, "etag": self.etag_for("flashcard", self.card.pk)},
        ])
        bundle_bytes = self.client.get(BASE + f"artifacts/{out_id}/download/?purpose=learning_authoring").content
        self.card.slug = "v2-orig-card-iso"
        self.card.save(update_fields=("slug",))
        art = self.upload_raw(bundle_bytes, kind="learning_json", validate=True)

        # Operator B with equal learning+source+artifact caps (not cms_owner) is isolated across every endpoint
        editor_b = self.user("v2-editor-b", staff=True, caps=(
            "cms_enter", "cms_learning_view", "cms_learning_create", "cms_learning_edit",
            "cms_source_view", "cms_artifact_upload",
        ))
        client_b = self.sign_in(editor_b)
        self.code(self.post(client_b, V2_STAGES, {"artifact_id": str(art.pk), "request_key": str(uuid.uuid4())}), "NOT_FOUND", status=404)
        self.code(self.post(client_b, TRANSFER + "import/", {"artifact_id": str(art.pk), "request_key": str(uuid.uuid4())}), "NOT_FOUND", status=404)

        stage = self.ok(self.post(self.client, V2_STAGES, {"artifact_id": str(art.pk), "request_key": str(uuid.uuid4())}), 201)["stage"]
        self.assertEqual(self.ok(client_b.get(BASE + V2_STAGES))["results"], [])
        self.code(client_b.get(BASE + f"{V2_STAGES}{stage['id']}/"), "NOT_FOUND", status=404)
        resolve_body = {"decision": "resolve", "mappings": [{"source_key": stage["manifest_summary"][0]["source_key"], "target_source_id": self.source.pk}], "reason": "LEARNING_TRANSFER"}
        self.code(self.post(client_b, "auth/step-up/", {
            "action": "learning_transfer_v2_resolve", "target_id": stage["id"], "payload": resolve_body,
            "method": "recovery", "token": self.backup(editor_b),
        }), "NOT_FOUND", status=404)
        self.code(self.post(client_b, f"{V2_STAGES}{stage['id']}/resolve/", resolve_body, etag='"1"'), "NOT_FOUND", status=404)

        # Delegated viewer (missing cms_learning_create / cms_learning_edit) denied
        viewer = self.user("v2-viewer", staff=True, caps=("cms_enter", "cms_learning_view", "cms_source_view"))
        v_client = self.sign_in(viewer)
        self.code(v_client.get(BASE + V2_STAGES), "PERMISSION_DENIED", status=403)
        self.code(v_client.get(BASE + f"{V2_STAGES}{stage['id']}/"), "PERMISSION_DENIED", status=403)

        # Resolve, enqueue import, then block concurrent resolve_stage & step-up once import job is attached
        st_etag = self.client.get(BASE + f"{V2_STAGES}{stage['id']}/").headers["ETag"]
        self.step_up(self.client, self.editor, "learning_transfer_v2_resolve", stage["id"], resolve_body)
        resolved = self.ok(self.post(self.client, f"{V2_STAGES}{stage['id']}/resolve/", resolve_body, etag=st_etag))["stage"]
        req_imp = str(uuid.uuid4())
        job_data = self.ok(self.post(self.client, TRANSFER + "import/", {
            "artifact_id": str(art.pk), "stage_id": stage["id"], "request_key": req_imp,
        }), 202)["job"]

        # Concurrent resolution attempt while import job exists is blocked + wrong stage_id on idempotency key conflicts
        self.code(self.post(self.client, "auth/step-up/", {
            "action": "learning_transfer_v2_resolve", "target_id": stage["id"], "payload": {"decision": "reject", "mappings": [], "reason": "LEARNING_TRANSFER"},
            "method": "recovery", "token": self.backup(self.editor),
        }), "INVALID_TRANSITION", status=409)
        self.code(self.post(self.client, TRANSFER + "import/", {
            "artifact_id": str(art.pk), "stage_id": str(uuid.uuid4()), "request_key": req_imp,
        }), "IDEMPOTENCY_CONFLICT", status=409)

        # Run import while dropping final job.succeeded audit to simulate post-commit crash, then reconcile via run_once
        from .cms_jobs import audit as orig_audit
        def lose_final_status(job_row, action, *args, **kwargs):
            if action == "job.succeeded":
                raise RuntimeError("Synthetic post-commit worker crash")
            return orig_audit(job_row, action, *args, **kwargs)
        with patch("atlas.cms_jobs.audit", side_effect=lose_final_status):
            committed = run_once()
        self.assertTrue(committed.checkpoint.get("complete"))
        self.assertEqual(committed.status, "running")
        AdminJob.objects.filter(pk=committed.pk).update(lease_expires_at=timezone.now() - timedelta(seconds=1))
        reconciled = run_once()
        self.assertIsNotNone(reconciled)
        self.assertEqual((reconciled.pk, reconciled.status), (uuid.UUID(job_data["id"]), "succeeded"))
        self.assertEqual(Flashcard.objects.filter(slug="v2-draft-card").count(), 1)
        self.assertEqual(LearningEvidenceRevision.objects.filter(change_reason__startswith=f"LEARNING_TRANSFER_V2_IMPORT:{stage['id']}:").count(), 1)

        # Artifact expiration & cleanup purge after import: stage listing & detail must still return 200 cleanly.
        # Physical handle cleanup is only implemented on win32; POSIX fails closed with 503 CLEANUP_PLATFORM_UNAVAILABLE.
        AdminArtifact.objects.filter(pk=art.pk).update(expires_at=timezone.now() - timedelta(days=1))
        from .cms_learning_lifecycle_models import LearningTransferStage
        st_obj = LearningTransferStage.objects.get(pk=stage["id"])
        st_obj.artifact.refresh_from_db()
        if sys.platform == "win32":
            cleanup_res = self.ok(self.post(self.client, f"artifacts/{art.pk}/cleanup/", {}, etag=f'"{st_obj.artifact.version}"'), 202)["job"]
            cl_job = run_once()
            self.assertEqual((cl_job.pk, cl_job.status), (uuid.UUID(cleanup_res["id"]), "succeeded"))
        else:
            self.code(
                self.post(self.client, f"artifacts/{art.pk}/cleanup/", {}, etag=f'"{st_obj.artifact.version}"'),
                "CLEANUP_PLATFORM_UNAVAILABLE",
                status=503,
            )
            AdminArtifact.objects.filter(pk=art.pk).update(purged_at=timezone.now())
        self.assertEqual(self.ok(self.client.get(BASE + V2_STAGES))["results"][0]["id"], stage["id"])
        listed = self.ok(self.client.get(BASE + f"{V2_STAGES}{stage['id']}/"))["stage"]
        self.assertEqual((listed["status"], listed["items_count"], listed["claim_bindings_count"]), ("imported", 1, 1))

    def test_v2_export_download_succeeds_and_stays_rights_gated_after_input_manifest_cleanup(self):
        self.approve_all_redistribution()
        self.bind_all_four()
        _, out_id = self._export_v2_items([
            {"kind": "flashcard", "resource_id": self.card.pk, "etag": self.etag_for("flashcard", self.card.pk)},
        ])
        export_job = AdminJob.objects.select_related("artifact", "output_artifact").get(
            output_artifact_id=out_id, kind="learning_export", status="succeeded",
        )
        manifest = export_job.artifact
        self.assertGreater(export_job.output_artifact.expires_at, timezone.now())

        # Simulate input selection manifest expiring before the exported output bundle and being purged.
        AdminArtifact.objects.filter(pk=manifest.pk).update(expires_at=timezone.now() - timedelta(days=1))
        manifest.refresh_from_db()
        if sys.platform == "win32":
            cleanup_res = self.ok(self.post(self.client, f"artifacts/{manifest.pk}/cleanup/", {}, etag=f'"{manifest.version}"'), 202)["job"]
            cl_job = run_once()
            self.assertEqual((cl_job.pk, cl_job.status), (uuid.UUID(cleanup_res["id"]), "succeeded"))
        else:
            self.code(
                self.post(self.client, f"artifacts/{manifest.pk}/cleanup/", {}, etag=f'"{manifest.version}"'),
                "CLEANUP_PLATFORM_UNAVAILABLE",
                status=503,
            )
            from .cms_artifacts import _path
            _path(manifest).unlink(missing_ok=True)
            AdminArtifact.objects.filter(pk=manifest.pk).update(purged_at=timezone.now())

        ok_resp = self.client.get(BASE + f"artifacts/{out_id}/download/?purpose=learning_authoring")
        self.assertEqual(ok_resp.status_code, 200, ok_resp.content[:400])
        downloaded = json.loads(ok_resp.content)
        self.assertEqual(downloaded["items"][0]["fields"]["slug"], self.card.slug)

        # Live download-time redistribution enforcement still fails closed without the input manifest.
        self.approve_redistribution("source_reference", self.source.pk, status="restricted", use_artifact=False)
        self.code(
            self.client.get(BASE + f"artifacts/{out_id}/download/?purpose=learning_authoring"),
            "LEARNING_REDISTRIBUTION_DENIED",
            status=409,
        )
