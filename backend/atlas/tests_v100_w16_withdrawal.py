"""Receipt-bound withdrawal, distinct from approval or scientific authority."""
from unittest.mock import patch
from django.test import TestCase, override_settings
from .cms_content_models import ContentState
from .cms_policy import CMSFailure
from .cms_publication_plan_models import PublicationApproval, PublicationReceipt
from .models import Concept
from .tests_v100_p01 import BASE
from .tests_v100_p07_publication import PublicationFixture


EDITORIAL_CASES = (
    ("therapy", "technique", {"slug": "w16-therapy", "name_en": "W16 therapy",
     "limitations": "Synthetic limitation"}, "techniques", ("metadata", "text")),
    ("history", "timeline-event", {"slug": "w16-history", "title_en": "W16 history",
     "date_precision": "year", "year_start": 1950, "event_type": "publication"},
     "timeline", ("metadata",)),
    ("brain", "brain-anatomical-entity", {"slug": "w16-brain", "name_en": "W16 brain",
     "kind": "region", "laterality": "bilateral"}, "brain-anatomy", ("metadata",)),
    ("assessment", "assessment-instrument", {"slug": "w16-assessment", "name_en": "W16 assessment"},
     "assessments", ("metadata",)),
)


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

    def test_receipt_bound_withdrawal_across_editorial_domains(self):
        from .cms_domains import DOMAIN_SPECS
        from .cms_public_cache import graph_generation

        for domain, kind, payload, route, materials in EDITORIAL_CASES:
            with self.subTest(domain=domain):
                slug = payload["slug"]
                state = self.draft(kind, payload)
                self.review(state)
                for material in materials:
                    self.rights(state, domain, material)
                plan = self.freeze(domain, state)
                path = f"/api/{route}/{slug}/"
                self.assertEqual(self.client.get(path).status_code, 404)
                search = self.ok(self.client.get("/api/search/", {"q": slug}))
                self.assertEqual(search.pop("query"), slug)
                self.assertNotIn(slug, str(search))
                self.ok(self.act(plan, "approve", proof=True), 201)
                receipt = self.ok(self.act(plan, "apply", proof=True), 201)
                self.assertContains(self.client.get(path), slug)
                search = self.ok(self.client.get("/api/search/", {"q": slug}))
                self.assertEqual(search.pop("query"), slug)
                key = {"therapy": "techniques", "history": "timeline_events",
                       "brain": "brain_entities", "assessment": "assessments"}[domain]
                self.assertIn(slug, {row["slug"] for row in search[key]})
                self.assertContains(self.client.get("/api/concept-map/"), slug)
                model = DOMAIN_SPECS[kind]["model"]
                state.refresh_from_db()
                before = model.objects.filter(pk=state.canonical_pk).values().get()
                revisions = list(state.revisions.order_by("pk").values())
                token = graph_generation()
                data = self.request_data(plan, receipt_id=receipt["id"], reason="PUBLICATION_SAFETY")
                self.code(self.act(plan, "emergency_withdraw", data), "STEP_UP_REQUIRED")
                self.step_up(self.editor, self.owner, "publication_emergency_withdraw", plan["id"], data)
                with patch("atlas.cms_editorial_publication._audit", side_effect=CMSFailure("TEST_ATOMIC_ROLLBACK", 503)):
                    self.code(self.act(plan, "emergency_withdraw", data), "TEST_ATOMIC_ROLLBACK", 503)
                self.assertEqual(graph_generation(), token)
                self.assertContains(self.client.get(path), slug)
                result = self.ok(self.act(plan, "emergency_withdraw", data, proof=True), 201)
                self.assertEqual(result["supersedes_receipt_id"], receipt["id"])
                self.assertTrue(self.ok(self.act(plan, "emergency_withdraw", data))["recovered"])
                self.assertNotEqual(graph_generation(), token)
                self.assertEqual(self.client.get(path).status_code, 404)
                search = self.ok(self.client.get("/api/search/", {"q": slug}))
                self.assertEqual(search.pop("query"), slug)
                self.assertNotIn(slug, str(search))
                self.assertNotContains(self.client.get("/api/concept-map/"), slug)
                self.assertEqual(model.objects.filter(pk=state.canonical_pk).values().get(), before)
                self.assertEqual(list(state.revisions.order_by("pk").values()), revisions)
                self.assertTrue(PublicationReceipt.objects.filter(pk=receipt["id"]).exists())

    def test_withdrawal_restore_requires_fresh_revision_rights_and_receipt_across_domains(self):
        from .cms_domains import DOMAIN_SPECS
        from rest_framework.test import APIClient

        public = APIClient()
        for domain, kind, payload, route, materials in EDITORIAL_CASES:
            with self.subTest(domain=domain):
                slug = payload["slug"]
                path = f"/api/{route}/{slug}/"
                state = self.draft(kind, payload)
                self.review(state)
                for material in materials:
                    self.rights(state, domain, material)
                first = self.freeze(domain, state)
                self.ok(self.act(first, "approve", proof=True), 201)
                receipt = self.ok(self.act(first, "apply", proof=True), 201)
                state.refresh_from_db()
                model = DOMAIN_SPECS[kind]["model"]
                canonical_id = state.canonical_pk
                old_revision = state.current_revision_id
                original = PublicationReceipt.objects.filter(pk=receipt["id"]).values().get()

                def visible(expected):
                    self.assertEqual(public.get(path).status_code, 200 if expected else 404)
                    result = self.ok(public.get("/api/search/", {"q": slug}))
                    result.pop("query")
                    self.assertEqual(slug in str(result), expected)
                    self.assertEqual(slug in str(public.get("/api/concept-map/").data), expected)

                visible(True)
                self.ok(self.act(first, "withdraw", self.request_data(first,
                    receipt_id=receipt["id"], reason="PUBLICATION_SAFETY"), proof=True), 201)
                visible(False)
                self.code(self.act(first, "apply"), "PUBLICATION_ALREADY_APPLIED", 409)
                state.refresh_from_db()
                self.ok(self.post(self.editor, f"reviews/{kind}/{state.pk}/reopen/", etag=f'"{state.version}"'))
                state.refresh_from_db()
                self.assertNotEqual(state.current_revision_id, old_revision)
                visible(False)
                self.review(state)
                # Scientific re-review does not transfer an old rights decision.
                denied = self.freeze(domain, state)
                self.assertEqual(denied["actions"][0]["action"], "restore")
                self.code(self.act(denied, "approve"), "PUBLICATION_RIGHTS_REQUIRED", 409)
                for material in materials:
                    self.rights(state, domain, material)
                fresh = self.freeze(domain, state)
                self.assertNotEqual(fresh["manifest_digest"], first["manifest_digest"])
                self.assertEqual(fresh["actions"][0]["action"], "restore")
                self.ok(self.act(fresh, "approve", proof=True), 201)
                visible(False)
                apply = self.request_data(fresh)
                self.step_up(self.editor, self.owner, "publication_apply", fresh["id"], apply)
                with patch("atlas.cms_editorial_publication._audit", side_effect=CMSFailure("TEST_ATOMIC_ROLLBACK", 503)):
                    self.code(self.act(fresh, "apply", apply), "TEST_ATOMIC_ROLLBACK", 503)
                visible(False)
                self.assertFalse(PublicationReceipt.objects.filter(plan_id=fresh["id"]).exists())
                restored = self.ok(self.act(fresh, "apply", apply), 201)
                self.assertEqual(restored["effects"][0]["canonical_id"], canonical_id)
                self.assertEqual(restored["effects"][0]["action"], "restore")
                self.assertTrue(self.ok(self.act(fresh, "apply", apply))["recovered"])
                visible(True)
                state.refresh_from_db()
                self.assertEqual(state.publication_receipt_id, restored["id"])
                self.assertEqual(model.objects.filter(pk=canonical_id).count(), 1)
                self.assertEqual(PublicationReceipt.objects.filter(pk=receipt["id"]).values().get(), original)
                self.assertTrue(state.revisions.filter(pk=old_revision).exists())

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

    def test_core_adapters_and_dsm_corpus_withdrawal_and_fresh_restore(self):
        from rest_framework.test import APIClient
        from .cms_domains import DOMAIN_SPECS
        from .models import Category, Disorder, DisorderSymptom, DSMCorpus, DSMRecord, Symptom

        public = APIClient()
        base_cat = Category.objects.create(slug="w16-core-base-cat", name_en="W16 Core Base")
        base_dis = Disorder.objects.create(slug="w16-core-base-dis", category=base_cat, name_en="W16 Core Base Disorder")
        core_cases = (
            ("core", "category", {"slug": "w16-core-cat", "name_en": "W16 Core Category"}, "/api/categories/", ("metadata",)),
            ("core", "disorder", {"slug": "w16-core-dis", "category": base_cat.pk, "name_en": "W16 Core Disorder"}, "/api/disorders/w16-core-dis/", ("metadata",)),
            ("core", "symptom", {"slug": "w16-core-sym", "name_en": "W16 Core Symptom"}, "/api/search/", ("metadata",)),
            ("core", "concept", {"slug": "w16-core-con", "name_en": "W16 Core Concept", "simple_definition": "Synthetic concept"}, "/api/concepts/w16-core-con/", ("metadata", "text")),
        )
        for domain, kind, payload, check_path, materials in core_cases:
            with self.subTest(kind=kind):
                slug = payload["slug"]
                state = self.draft(kind, payload)
                self.review(state)
                for m in materials:
                    self.rights(state, domain, m)
                first = self.freeze(domain, state)
                self.ok(self.act(first, "approve", proof=True), 201)
                receipt = self.ok(self.act(first, "apply", proof=True), 201)
                state.refresh_from_db()
                canonical_id = state.canonical_pk
                if kind == "category":
                    Disorder.objects.create(slug="w16-cat-child-dis", category_id=canonical_id, name_en="Child Disorder", is_active=True)
                elif kind == "symptom":
                    DisorderSymptom.objects.create(disorder=base_dis, symptom_id=canonical_id)

                def is_visible():
                    if check_path.endswith(f"{slug}/"):
                        return public.get(check_path).status_code == 200
                    if check_path == "/api/categories/":
                        return slug in str(public.get(check_path).json())
                    return slug in str(public.get("/api/search/", {"q": payload["name_en"]}).json()) and f"symptom:{slug}" in str(public.get("/api/concept-map/").json())

                self.assertTrue(is_visible())
                self.ok(self.act(first, "withdraw", self.request_data(first, receipt_id=receipt["id"], reason="PUBLICATION_SAFETY"), proof=True), 201)
                self.assertFalse(is_visible())
                state.refresh_from_db()
                self.ok(self.post(self.editor, f"reviews/{kind}/{state.pk}/reopen/", etag=f'"{state.version}"'))
                state.refresh_from_db()
                self.review(state)
                denied = self.freeze(domain, state)
                self.assertEqual(denied["actions"][0]["action"], "restore")
                self.code(self.act(denied, "approve"), "PUBLICATION_RIGHTS_REQUIRED", 409)
                for m in materials:
                    self.rights(state, domain, m)
                fresh = self.freeze(domain, state)
                self.assertEqual(fresh["actions"][0]["action"], "restore")
                self.ok(self.act(fresh, "approve", proof=True), 201)
                restored = self.ok(self.act(fresh, "apply", proof=True), 201)
                self.assertEqual(restored["effects"][0]["canonical_id"], canonical_id)
                self.assertTrue(is_visible())
                self.assertTrue(PublicationReceipt.objects.filter(pk=receipt["id"]).exists())
                self.assertEqual(DOMAIN_SPECS[kind]["model"].objects.filter(pk=canonical_id).count(), 1)

        corpus = DSMCorpus.objects.create(
            key="w16-dsm-withdraw", title="W16 DSM Withdraw", source_sha256="b" * 64,
            is_active=False, raw_document={"dsm": "Synthetic archive"},
            source_registry={"k1": {"title": "Synthetic DSM source"}},
        )
        dsm_rec = DSMRecord.objects.create(
            corpus=corpus, master_id="W16-DSM-01", name_en="W16 DSM Record",
            source_keys=["k1"], search_text="w16-dsm-withdraw-marker",
        )
        dsm_state = self.draft("dsm-corpus", {"title": corpus.title}, canonical=corpus)
        self.review(dsm_state, "dsm-source:k1")
        for m in ("metadata", "text", "translation"):
            self.rights(dsm_state, "dsm", m)
        dsm_plan = self.freeze("dsm", dsm_state)
        self.ok(self.act(dsm_plan, "approve", proof=True), 201)
        dsm_receipt = self.ok(self.act(dsm_plan, "apply", proof=True), 201)
        self.assertEqual(public.get(f"/api/dsm/records/{dsm_rec.master_id}/").status_code, 200)
        self.ok(self.act(dsm_plan, "withdraw", self.request_data(dsm_plan, receipt_id=dsm_receipt["id"], reason="PUBLICATION_INTEGRITY"), proof=True), 201)
        self.assertEqual(public.get(f"/api/dsm/records/{dsm_rec.master_id}/").status_code, 404)
        self.assertEqual(public.get("/api/dsm/overview/").status_code, 404)
        dsm_state.refresh_from_db()
        self.ok(self.post(self.editor, f"reviews/dsm-corpus/{dsm_state.pk}/reopen/", etag=f'"{dsm_state.version}"'))
        dsm_state.refresh_from_db()
        self.review(dsm_state, "dsm-source:k1")
        for m in ("metadata", "text", "translation"):
            self.rights(dsm_state, "dsm", m)
        dsm_restore = self.freeze("dsm", dsm_state)
        self.assertEqual(dsm_restore["actions"][0]["action"], "activate")
        self.ok(self.act(dsm_restore, "approve", proof=True), 201)
        dsm_restored = self.ok(self.act(dsm_restore, "apply", proof=True), 201)
        self.assertEqual(dsm_restored["effects"][0]["canonical_id"], corpus.pk)
        self.assertEqual(public.get(f"/api/dsm/records/{dsm_rec.master_id}/").status_code, 200)

    def test_learning_four_kind_withdraw_and_emergency_withdraw_hide_public_and_preserve_history(self):
        from .cms_review_models import ReviewPolicy
        from .models import (
            Category, CognitiveDistortionPracticeAttempt, CognitiveDistortionPracticeChoice,
            CognitiveDistortionPracticeItem, Concept, DailyChallenge, DailyChallengeAttempt,
            DailyChallengeChoice, Disorder, Flashcard, Quiz, QuizAttempt, QuizChoice, QuizQuestion,
            StudyActivity, UserFlashcardProgress,
        )
        from .tests_v100_p13_publication import LearningPublicationTests

        ReviewPolicy.objects.filter(pk=1).update(mode="two_person")
        lt = LearningPublicationTests()
        lt.owner = self.owner
        lt.editor = self.editor
        lt.normal = self.normal
        lt.source = self.source
        lt.reviewer = self.user("w16-learn-reviewer", staff=True, caps=("cms_owner",))
        lt.applier = self.user("w16-learn-applier", staff=True, caps=("cms_owner",))
        lt.reader = self.sign_in(lt.reviewer)
        lt.apply_client = self.sign_in(lt.applier)

        category = Category.objects.create(slug="w16-learn-cat", name_en="W16 Learn Cat")
        disorder = Disorder.objects.create(category=category, slug="w16-learn-dis", name_en="W16 Learn Dis")
        concept = Concept.objects.create(slug="w16-learn-target", name_en="W16 Learn Target", subtype=Concept.Subtype.COGNITIVE_DISTORTION)
        other = Concept.objects.create(slug="w16-learn-other", name_en="W16 Learn Other", subtype=Concept.Subtype.COGNITIVE_DISTORTION)
        lt.quiz = Quiz.objects.create(slug="p13-release-quiz", title="W16 quiz", disorder=disorder, is_active=False)
        lt.question = QuizQuestion.objects.create(quiz=lt.quiz, prompt="W16 Q", explanation="PRIVATE-Q")
        lt.answer = QuizChoice.objects.create(question=lt.question, text="Opt A", is_correct=True)
        QuizChoice.objects.create(question=lt.question, text="Opt B", is_correct=False)
        lt.card = Flashcard.objects.create(slug="p13-release-card", concept=concept, front="F", back="B", is_active=False)
        lt.daily = DailyChallenge.objects.create(prompt="W16 daily", concept=concept, explanation="PRIVATE-D", is_active=False)
        lt.daily_answer = DailyChallengeChoice.objects.create(challenge=lt.daily, text="D A", is_correct=True)
        DailyChallengeChoice.objects.create(challenge=lt.daily, text="D B", is_correct=False)
        lt.practice = CognitiveDistortionPracticeItem.objects.create(
            slug="p13-release-practice", target_concept=concept, prompt="W16 practice", explanation="PRIVATE-P", is_active=False,
        )
        lt.practice_answer = CognitiveDistortionPracticeChoice.objects.create(item=lt.practice, concept=concept, text="P A", is_correct=True)
        CognitiveDistortionPracticeChoice.objects.create(item=lt.practice, concept=other, text="P B")
        lt.items = (("quiz", lt.quiz), ("flashcard", lt.card), ("daily_challenge", lt.daily), ("distortion_practice", lt.practice))
        lt.prepare_items()
        quiz_plan = lt.freeze_items((("quiz", lt.quiz), ("flashcard", lt.card)))
        daily_plan = lt.freeze_items((("daily_challenge", lt.daily), ("distortion_practice", lt.practice)))
        for p in (quiz_plan, daily_plan):
            for kind in ("source", "scientific", "rights"):
                lt.ok(lt.attest(p, kind), 201)
            lt.ok(lt.approve(p, proof=True), 201)
        q_receipt = lt.ok(lt.apply(quiz_plan, proof=True), 201)
        d_receipt = lt.ok(lt.apply(daily_plan, proof=True), 201)

        learner = lt.learner()
        lt.public_present(learner, True)
        lt.ok(learner.post("/api/quizzes/p13-release-quiz/submit/", {"answers": [{"question_id": lt.question.pk, "choice_id": lt.answer.pk}]}, content_type="application/json"))
        lt.ok(learner.post("/api/flashcards/p13-release-card/review/", {"rating": "good"}, content_type="application/json"))
        lt.ok(learner.post("/api/daily-challenge/", {"choice_id": lt.daily_answer.pk}, content_type="application/json"))
        lt.ok(learner.post("/api/cognitive-distortions/practice/p13-release-practice/submit/", {"choice_id": lt.practice_answer.pk}, content_type="application/json"), 201)

        history_before = [list(m.objects.values()) for m in (QuizAttempt, UserFlashcardProgress, DailyChallengeAttempt, CognitiveDistortionPracticeAttempt, StudyActivity)]
        w1 = lt.ok(lt.act(quiz_plan, "withdraw", lt.request_data(quiz_plan, receipt_id=q_receipt["id"], reason="PUBLICATION_SAFETY"), client=lt.editor, user=lt.owner, proof=True), 201)
        self.assertFalse(w1["emergency"])
        self.assertEqual(w1["supersedes_receipt_id"], q_receipt["id"])
        w2 = lt.ok(lt.act(daily_plan, "emergency_withdraw", lt.request_data(daily_plan, receipt_id=d_receipt["id"], reason="PUBLICATION_RIGHTS"), client=lt.editor, user=lt.owner, proof=True), 201)
        self.assertTrue(w2["emergency"])
        self.assertEqual(w2["supersedes_receipt_id"], d_receipt["id"])

        lt.public_present(learner, False)
        self.assertEqual(learner.post("/api/quizzes/p13-release-quiz/submit/", {"answers": []}, content_type="application/json").status_code, 404)
        self.assertEqual(learner.post("/api/daily-challenge/", {"choice_id": lt.daily_answer.pk}, content_type="application/json").status_code, 404)
        self.assertEqual(history_before, [list(m.objects.values()) for m in (QuizAttempt, UserFlashcardProgress, DailyChallengeAttempt, CognitiveDistortionPracticeAttempt, StudyActivity)])
        self.assertEqual(PublicationReceipt.objects.filter(pk__in=(q_receipt["id"], d_receipt["id"])).count(), 2)
