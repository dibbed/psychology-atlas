"""Actual isolated Learning publication, rights, receipts and learner boundaries."""
from uuid import uuid4
from unittest.mock import patch

from django.test import TestCase, Client, override_settings
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken

from .cms_governance import LEARNING_RIGHTS_TYPES, resource_binding
from .cms_learning_lifecycle_models import LearningPublicationBinding
from .cms_models import AdminAuditEvent
from .cms_policy import CMSFailure
from .cms_publication_plan_models import PublicationReceipt
from .cms_review_models import ReviewPolicy
from .models import (
    Category, Concept, Disorder, Quiz, QuizQuestion, QuizChoice, Flashcard,
    DailyChallenge, DailyChallengeChoice, CognitiveDistortionPracticeItem,
    CognitiveDistortionPracticeChoice, StudyActivity, QuizAttempt, QuizAttemptAnswer,
    DailyChallengeAttempt, CognitiveDistortionPracticeAttempt, UserFlashcardProgress,
)
from .tests_v100_p07_publication import PublicationFixture
from .tests_v100_p01 import BASE


@override_settings(CMS_PUBLICATION_TARGET="isolated-test",
                   PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class LearningPublicationTests(PublicationFixture, TestCase):
    def setUp(self):
        super().setUp()
        review = ReviewPolicy.objects.get(pk=1)
        review.mode = "two_person"
        review.save(update_fields=["mode"])
        self.reviewer = self.user("p13-independent", staff=True, caps=("cms_owner",))
        self.applier = self.user("p13-applier", staff=True, caps=("cms_owner",))
        self.reader = self.sign_in(self.reviewer)
        self.apply_client = self.sign_in(self.applier)
        category = Category.objects.create(slug="p13-release", name_en="Synthetic category")
        disorder = Disorder.objects.create(category=category, slug="p13-disorder", name_en="Synthetic disorder")
        concept = Concept.objects.create(slug="p13-distortion", name_en="Synthetic target",
                                         subtype=Concept.Subtype.COGNITIVE_DISTORTION)
        other = Concept.objects.create(slug="p13-other", name_en="Synthetic distractor",
                                       subtype=Concept.Subtype.COGNITIVE_DISTORTION)
        self.quiz = Quiz.objects.create(slug="p13-release-quiz", title="Synthetic quiz",
                                       disorder=disorder, is_active=False)
        self.question = QuizQuestion.objects.create(quiz=self.quiz, prompt="Synthetic question",
                                                   explanation="PRIVATE-QUIZ-EXPLANATION")
        self.answer = QuizChoice.objects.create(question=self.question, text="Option A", is_correct=True)
        QuizChoice.objects.create(question=self.question, text="Option B", is_correct=False)
        self.card = Flashcard.objects.create(slug="p13-release-card", concept=concept,
                                            front="Synthetic card", back="Synthetic back", is_active=False)
        self.daily = DailyChallenge.objects.create(prompt="Synthetic daily", concept=concept,
                                                  explanation="PRIVATE-DAILY-EXPLANATION", is_active=False)
        self.daily_answer = DailyChallengeChoice.objects.create(challenge=self.daily, text="Option A", is_correct=True)
        DailyChallengeChoice.objects.create(challenge=self.daily, text="Option B", is_correct=False)
        self.practice = CognitiveDistortionPracticeItem.objects.create(
            slug="p13-release-practice", target_concept=concept, prompt="Synthetic practice",
            explanation="PRIVATE-PRACTICE-EXPLANATION", is_active=False)
        self.practice_answer = CognitiveDistortionPracticeChoice.objects.create(
            item=self.practice, concept=concept, text="Option A", is_correct=True)
        CognitiveDistortionPracticeChoice.objects.create(item=self.practice, concept=other, text="Option B")
        self.items = (("quiz", self.quiz), ("flashcard", self.card),
                      ("daily_challenge", self.daily), ("distortion_practice", self.practice))

    def grant_right(self, resource_type, pk, material):
        binding = resource_binding(resource_type, pk)
        evidence = [{"source_id": self.source.pk, "locator": "Synthetic only"}]
        date = timezone.localdate().isoformat()
        result = self.ok(self.post(self.editor, "governance/rights/", {
            "resource_type": resource_type, "resource_id": pk,
            "resource_version": binding["resource_version"], "evidence": evidence,
            "reason": "CORRECTION_REQUIRED", "material": material, "intended_use": "public_display",
            "status": "allowed", "rightsholder": "Synthetic fixture holder",
            "holder_identification": "Test only", "holder_evidence": evidence,
            "public_access": "public", "reviewed_on": date, "effective_on": date,
            "limitations": "Disposable test fixture only",
        }), 201)["record"]
        url = f"governance/rights/{result['id']}/"
        assigned = self.ok(self.post(self.editor, url + "assign/", {"reviewer_id": self.reviewer.pk},
                                     etag=f'"{result["version"]}"'))["record"]
        return self.ok(self.post(self.reader, url + "decide/", {
            "outcome": "approve", "reason": "RIGHTS_SCOPE_VERIFIED", "self_review_ack": True,
        }, etag=f'"{assigned["version"]}"'))["record"]

    def bind_claim(self, kind, pk, client=None):
        client = client or self.editor
        path = f"learning/evidence/{kind}/{pk}/"
        previous = client.get(BASE + path)
        self.assertEqual(previous.status_code, 200, previous.content)
        return self.ok(self.post(client, path, {
            "sources": [{"source_id": self.source.pk, "locator": "Synthetic claim location"}],
        }, etag=previous["ETag"]))

    def prepare_items(self, *, grant=True):
        self.grant_right("source_reference", self.source.pk, "metadata")
        for kind, item in self.items:
            if grant:
                for material in ("metadata", "text", "translation", "item"):
                    self.grant_right(LEARNING_RIGHTS_TYPES[kind], item.pk, material)
            if kind == "quiz":
                self.bind_claim("quiz-question", self.question.pk)
            else:
                self.bind_claim({"flashcard": "flashcard", "daily_challenge": "daily",
                                 "distortion_practice": "distortions"}[kind], item.pk)

    def freeze_items(self, items=None):
        items = items or self.items
        inventory = self.ok(self.editor.get(BASE + "publication/preflight/?domain=learning"))
        selected = {(kind, item.pk) for kind, item in items}
        entries = [{"kind": row["kind"], "resource_id": row["resource_id"],
                    "expected_digest": row["content_digest"]} for row in inventory["results"]
                   if (row["kind"], row["resource_id"]) in selected]
        self.assertEqual(len(entries), len(items))
        selection = self.ok(self.post(self.editor, "publication/selections/", {
            "domain": "learning", "request_key": str(uuid4()), "entries": entries,
        }), 201)
        dossier = self.ok(self.post(self.editor, f"publication/selections/{selection['id']}/prepare/", {
            "request_key": str(uuid4()), "selection_digest": selection["selection_digest"],
        }), 201)
        path = f"publication/preparations/{dossier['id']}/"
        dry = self.ok(self.editor.get(BASE + path + "dry-run/"))
        return self.ok(self.post(self.editor, path + "freeze/", {
            "request_key": str(uuid4()), "dossier_digest": dossier["dossier_digest"],
            "manifest_digest": dry["manifest_digest"],
        }), 201)

    def attest(self, plan, kind, *, outcome="attested", client=None, user=None, scope=None, proof=True):
        client, user = client or self.reader, user or self.reviewer
        data = {"kind": kind, "outcome": outcome, "manifest_digest": plan["manifest_digest"],
                "request_key": str(uuid4()), "evidence_source_ids": [self.source.pk] if outcome=="attested" else [],
                "rights_scope": (scope or ["metadata","text","translation","item"]) if kind=="rights" and outcome=="attested" else [],
                "evidence_reference": "SYNTHETIC TEST ONLY" if outcome=="attested" else "",
                "self_review_ack": True}
        if proof:
            self.step_up(client, user, "publication_attestation", plan["id"], data)
        return self.post(client, f"publication/plans/{plan['id']}/attestations/", data)

    def approve(self, plan, **kwargs):
        return self.act(plan, "approve", client=self.reader, user=self.reviewer, **kwargs)

    def apply(self, plan, data=None, **kwargs):
        return self.act(plan, "apply", data, client=self.apply_client, user=self.applier, **kwargs)

    def learner(self):
        client = Client()
        client.defaults["HTTP_AUTHORIZATION"] = "Bearer " + str(RefreshToken.for_user(self.normal).access_token)
        return client

    def public_present(self, client, visible):
        self.assertEqual(client.get("/api/quizzes/p13-release-quiz/").status_code, 200 if visible else 404)
        for path, marker in (("/api/flashcards/", "p13-release-card"),
                             ("/api/cognitive-distortions/practice/", "p13-release-practice")):
            response = client.get(path)
            self.assertEqual(response.status_code, 200, response.content)
            self.assertEqual(marker in response.content.decode(), visible)
        self.assertEqual(client.get("/api/daily-challenge/").status_code, 200 if visible else 404)

    def test_four_kind_atomic_apply_retry_withdraw_preserves_history_and_no_answer_key(self):
        self.prepare_items()
        plan = self.freeze_items()
        learner = self.learner()
        self.public_present(learner, False)
        self.code(self.approve(plan), "LEARNING_ATTESTATIONS_REQUIRED", 409)
        for kind in ("source", "scientific", "rights"):
            self.ok(self.attest(plan, kind), 201)
        self.code(self.act(plan, "approve", client=self.editor, user=self.owner), "TWO_PERSON_REQUIRED", 409)
        self.ok(self.approve(plan, proof=True), 201)
        self.code(self.act(plan, "apply", client=self.reader, user=self.reviewer), "TWO_PERSON_REQUIRED", 409)
        data = self.request_data(plan)
        self.step_up(self.apply_client, self.applier, "publication_apply", plan["id"], data)
        with patch("atlas.cms_editorial_publication._audit", side_effect=CMSFailure("TEST_ROLLBACK", 503)):
            self.code(self.apply(plan, data), "TEST_ROLLBACK", 503)
        self.assertFalse(PublicationReceipt.objects.exists())
        self.assertFalse(LearningPublicationBinding.objects.exists())
        self.public_present(learner, False)
        result = self.ok(self.apply(plan, data), 201)
        self.assertEqual(self.ok(self.apply(plan, data))["id"], result["id"])
        self.assertEqual(LearningPublicationBinding.objects.count(), 4)
        self.assertFalse(StudyActivity.objects.exists())
        self.public_present(learner, True)
        for path in ("/api/quizzes/p13-release-quiz/", "/api/daily-challenge/",
                     "/api/cognitive-distortions/practice/"):
            response = learner.get(path)
            for forbidden in ("is_correct", "correct_choice", "PRIVATE-"):
                self.assertNotIn(forbidden, response.content.decode())
        def post(path, payload, status=200):
            return self.ok(learner.post(path, payload, content_type="application/json"), status)
        post("/api/quizzes/p13-release-quiz/submit/", {"answers": [
            {"question_id": self.question.pk, "choice_id": self.answer.pk}]})
        post("/api/flashcards/p13-release-card/review/", {"rating": "good"})
        post("/api/daily-challenge/", {"choice_id": self.daily_answer.pk})
        post("/api/cognitive-distortions/practice/p13-release-practice/submit/", {"choice_id": self.practice_answer.pk}, 201)
        before = [list(model.objects.values()) for model in (
            QuizAttempt, QuizAttemptAnswer, UserFlashcardProgress, DailyChallengeAttempt,
            CognitiveDistortionPracticeAttempt, StudyActivity)]
        self.ok(self.act(plan, "revoke", client=self.reader, user=self.reviewer, proof=True), 201)
        self.public_present(learner, False)
        self.assertEqual(before, [list(model.objects.values()) for model in (
            QuizAttempt, QuizAttemptAnswer, UserFlashcardProgress, DailyChallengeAttempt,
            CognitiveDistortionPracticeAttempt, StudyActivity)])
        self.assertEqual(learner.post("/api/quizzes/p13-release-quiz/submit/", {"answers":[]},
                                     content_type="application/json").status_code, 404)
        self.assertEqual(learner.post("/api/flashcards/p13-release-card/review/", {"rating":"good"},
                                     content_type="application/json").status_code, 404)

    def test_exact_rights_digest_covers_choices_and_activation_only_is_neutral(self):
        resource_type = LEARNING_RIGHTS_TYPES["quiz"]
        first = resource_binding(resource_type, self.quiz.pk)["resource_version"]
        self.quiz.is_active = True
        self.quiz.save(update_fields=["is_active", "updated_at"])
        self.assertEqual(first, resource_binding(resource_type, self.quiz.pk)["resource_version"])
        self.answer.text = "Changed option"
        self.answer.save(update_fields=["text"])
        self.assertNotEqual(first, resource_binding(resource_type, self.quiz.pk)["resource_version"])

    def test_real_author_cannot_attest_another_editors_frozen_plan(self):
        self.prepare_items()
        AdminAuditEvent.objects.create(actor=self.reviewer, action="quiz.draft_updated",
            target_kind="quiz", target_id=self.quiz.pk, outcome="success", reason="CONTENT_UPDATE")
        plan = self.freeze_items((("quiz", self.quiz),))
        self.code(self.attest(plan, "source", proof=False), "TWO_PERSON_REQUIRED", 409)

    def test_exact_material_right_and_item_attestation_are_required(self):
        self.items = (("quiz", self.quiz),)
        self.prepare_items(grant=False)
        plan = self.freeze_items()
        for kind in ("source", "scientific", "rights"):
            self.ok(self.attest(plan, kind, scope=["metadata", "text", "translation"]), 201)
        self.code(self.approve(plan), "PUBLICATION_RIGHTS_REQUIRED", 409)
        for material in ("metadata", "text", "translation", "item"):
            self.grant_right(LEARNING_RIGHTS_TYPES["quiz"], self.quiz.pk, material)
        self.code(self.approve(plan), "LEARNING_ATTESTATIONS_REQUIRED", 409)
        self.ok(self.attest(plan, "rights"), 201)
        self.ok(self.approve(plan, proof=True), 201)
        self.ok(self.apply(plan, proof=True), 201)
        self.assertEqual(self.learner().get("/api/quizzes/p13-release-quiz/").status_code, 200)
        # Replacing a reviewed answer key must immediately withdraw the content.
        self.answer.text = "Changed option"
        self.answer.save(update_fields=["text"])
        self.assertEqual(self.learner().get("/api/quizzes/p13-release-quiz/").status_code, 404)
        self.assertEqual(LearningPublicationBinding.objects.count(), 1)

    def test_attestation_revocation_closes_public_readers(self):
        self.items = (("quiz", self.quiz),)
        self.prepare_items()
        plan = self.freeze_items()
        for kind in ("source", "scientific", "rights"):
            self.ok(self.attest(plan, kind), 201)
        self.ok(self.approve(plan, proof=True), 201)
        self.ok(self.apply(plan, proof=True), 201)
        learner = self.learner()
        self.assertEqual(learner.get("/api/quizzes/p13-release-quiz/").status_code, 200)
        self.ok(self.attest(plan, "scientific", outcome="revoked"), 201)
        self.assertEqual(learner.get("/api/quizzes/p13-release-quiz/").status_code, 404)
        self.assertEqual(PublicationReceipt.objects.count(), 1)

    def test_archive_preserves_published_batch_and_receipt(self):
        self.prepare_items()
        plan = self.freeze_items()
        for kind in ("source", "scientific", "rights"):
            self.ok(self.attest(plan, kind), 201)
        self.ok(self.approve(plan, proof=True), 201)
        self.ok(self.apply(plan, proof=True), 201)
        learner = self.learner()
        self.public_present(learner, True)
        self.ok(learner.post("/api/quizzes/p13-release-quiz/submit/", {"answers": [
            {"question_id": self.question.pk, "choice_id": self.answer.pk}]}, content_type="application/json"))
        before = list(QuizAttemptAnswer.objects.values())
        tag = self.editor.get(BASE + f"learning/quizzes/{self.quiz.pk}/")["ETag"]
        body = {"reason": "CONTENT_ARCHIVE", "idempotency_key": str(uuid4())}
        self.step_up(self.editor, self.owner, "learning_archive", self.quiz.pk,
                     {"kind": "quiz", "etag": int(tag.strip('"')), **body})
        self.ok(self.post(self.editor, f"learning/archive/quiz/{self.quiz.pk}/", body, etag=tag))
        self.assertEqual(learner.get("/api/quizzes/p13-release-quiz/").status_code, 404)
        self.assertEqual(learner.get("/api/daily-challenge/").status_code, 200)
        self.assertEqual(before, list(QuizAttemptAnswer.objects.values()))
        self.assertEqual(LearningPublicationBinding.objects.count(), 4)
