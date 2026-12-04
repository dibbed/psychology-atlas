"""Purpose-bound support interventions use learner services without learning evidence."""
import uuid
from datetime import timedelta
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import DatabaseError
from django.test import TransactionTestCase, override_settings, skipUnlessDBFeature
from django.utils import timezone

from .cms_models import AdminAuditEvent
from .models import StudyPlan, StudyPlanScope, StudyBlock
from .study_planning import create_study_plan, transition_study_plan
from .study_sessions import start_session
from .tests_v100_p01 import BASE
from .tests_v100_p13_learning_io import LearningTransferFixture


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class StudySupportActionsTests(LearningTransferFixture, TransactionTestCase):
    def setUp(self):
        super().setUp()
        self.operator = self.user("study-support", staff=True, caps=("cms_enter", "cms_user_view",
            "cms_study_view", "cms_study_correct", "cms_privacy_sensitive_read"))
        self.client = self.sign_in(self.operator)
        self.plan = create_study_plan(self.normal, {"name": "Synthetic support plan"})
        self.scope = StudyPlanScope.objects.create(plan=self.plan, disorder=self.disorder)
        transition_study_plan(self.normal, self.plan.pk, "activate")
        self.plan.refresh_from_db()
        self.block = StudyBlock.objects.create(plan=self.plan, scope=self.scope,
            block_kind=StudyBlock.Kind.DISORDER_REVIEW, scheduled_date=timezone.localdate(), estimated_minutes=10,
            disorder=self.disorder, snapshot_title="Synthetic", locked_by_user=True)
        self.route = f"users/{self.normal.pk}/study/operate/"
        self.reference = str(uuid.uuid4())

    def inspect(self, kind, identifier):
        scope = {"plan": "study_plans", "block": "study_blocks", "session": "study_sessions", "settings": "study_settings", "disorder_progress": "disorder_progress", "concept_progress": "concept_progress", "flashcard_srs": "flashcard_srs", "activity": "activities", "quiz_attempt": "quiz_attempts", "case_attempt": "case_attempts", "feedback": "recommendation_feedback", "disorder_bookmark": "disorder_bookmarks", "concept_bookmark": "concept_bookmarks", "therapy_bookmark": "therapy_bookmarks"}[kind]
        body = {"purpose": "SUPPORT_REQUEST", "case_ref": self.reference, "scope": scope, "page": 1}
        self.step_up(self.client, self.operator, "privacy_read", self.normal.pk, body)
        response = self.post(self.client, f"users/{self.normal.pk}/privacy/read/", body)
        self.assertEqual(response.status_code, 200, response.content[:300])
        row = next(row for row in response.json()["results"] if row["id"] == identifier)
        self.assertIn("operations", row)
        return row["operations"]

    def intent(self, kind="plan", identifier=None, action="pause", **extra):
        identifier = identifier or self.plan.pk
        snapshot = self.inspect(kind, identifier)
        self.assertIn(action, snapshot["actions"])
        return {"kind": kind, "target_id": identifier, "action": action, "etag": snapshot["etag"],
            "purpose": "SUPPORT_REQUEST", "case_ref": self.reference, "reason": "STUDY_SUPPORT",
            "request_key": str(uuid.uuid4()), **extra}

    def authorize(self, body):
        self.step_up(self.client, self.operator, "study_correct", self.normal.pk, body)

    def apply(self, body, *, route=None):
        return self.post(self.client, route or self.route, body, etag=body["etag"])

    def guarded_success(self, body):
        """Actual per-kind/action admission, atomic rollback and idempotent retry."""
        from .cms_study_actions import MODELS
        from .cms_models import AdminSession
        from .cms_study_operation_models import StudyOperationReceipt
        from .models import StudyPlanAvailability, StudySession, UserStudySettings

        kind, action = body["kind"], body["action"]
        models = {MODELS[kind], StudyPlan, StudyPlanScope, StudyPlanAvailability,
                  StudyBlock, StudySession, UserStudySettings}
        def state():
            return ({model.__name__: list(model.objects.order_by("pk").values())
                     for model in models}, self.history(),
                    StudyOperationReceipt.objects.count(),
                    AdminAuditEvent.objects.filter(action="study.operated", outcome="success").count())
        before = state()
        self.assertEqual(self.apply(body).status_code, 403, (kind, action, "no proof"))
        self.authorize(body)
        self.assertEqual(self.apply(body, route=f"users/{self.scoped.pk}/study/operate/").status_code, 404)
        self.assertEqual(self.post(self.client, self.route, body, etag='"' + '0' * 64 + '"').status_code, 412)
        self.assertEqual(self.apply({**body, "case_ref": str(uuid.uuid4())}).status_code, 403)
        permission = self.operator.user_permissions.get(codename="cms_study_correct")
        self.operator.user_permissions.remove(permission)
        try:
            self.assertEqual(self.apply(body).status_code, 403)
        finally:
            self.operator.user_permissions.add(permission)
        proof = AdminSession.objects.get(user=self.operator).step_up
        with patch("atlas.cms_study_actions.AdminAuditEvent.objects.create",
                   side_effect=DatabaseError("synthetic per-action audit outage")):
            self.assertEqual(self.apply(body).status_code, 503, (kind, action, "rollback"))
        self.assertEqual(state(), before, (kind, action, "state rollback"))
        self.assertEqual(AdminSession.objects.get(user=self.operator).step_up, proof)
        response = self.apply(body)
        self.assertEqual(response.status_code, 200, response.content[:300])
        result = response.json()
        self.assertFalse(result["learning_evidence_created"])
        receipt = StudyOperationReceipt.objects.get(pk=result["receipt_id"])
        self.assertEqual((receipt.kind, receipt.action, receipt.subject_id, receipt.resource_id),
                         (kind, action, self.normal.pk, body["target_id"]))
        self.assertEqual(receipt.before_etag, body["etag"])
        self.assertEqual(receipt.after_etag, result["etag"])
        self.assertTrue(receipt.before_state, (kind, action))
        self.assertTrue(receipt.after_state, (kind, action))
        self.assertEqual(result["before_state"], receipt.before_state)
        self.assertEqual(result["after_state"], receipt.after_state)
        self.assertEqual(self.apply(body).json(), result)
        self.assertEqual(StudyOperationReceipt.objects.count(), before[2] + 1)
        self.assertEqual(AdminAuditEvent.objects.filter(action="study.operated", outcome="success").count(), before[3] + 1)
        print(f"P15_ACCEPTANCE {kind}/{action}", flush=True)
        return response

    def test_plan_block_session_and_configuration_receipts_record_actual_bounded_changes(self):
        from .cms_study_operation_models import StudyOperationReceipt
        from .models import UserStudySettings

        def execute(body):
            response = self.guarded_success(body)
            self.assertEqual(response.status_code, 200, response.content[:300])
            result = response.json()
            receipt = StudyOperationReceipt.objects.get(pk=result["receipt_id"])
            self.assertEqual(result["before_state"], receipt.before_state)
            self.assertEqual(result["after_state"], receipt.after_state)
            self.assertTrue(receipt.before_state)
            self.assertTrue(receipt.after_state)
            self.assertNotEqual(receipt.before_state, receipt.after_state)
            self.assertEqual(self.apply(body).json(), result)
            self.assertFalse(result["learning_evidence_created"])
            self.assertNotIn("Synthetic support plan", str(result))
            self.assertNotIn("metadata", str(receipt.before_state))
            return receipt

        paused = execute(self.intent(action="pause"))
        self.assertEqual((paused.before_state["status"], paused.after_state["status"]), ("active", "paused"))
        availability = execute(self.intent(action="availability", configuration={
            "availability": [{"weekday": day, "available_minutes": 30 + day} for day in range(7)]}))
        self.assertEqual(availability.after_state["availability"],
            [{"weekday": day, "available_minutes": 30 + day} for day in range(7)])
        scopes = execute(self.intent(action="scopes", configuration={"scopes": [
            {"target_type": "disorder", "target_slug": self.disorder.slug, "priority": 5,
             "include_practice": False, "sort_order": 0}]}))
        self.assertEqual(scopes.before_state["scope_count"], 1)
        self.assertEqual(scopes.after_state["scope_count"], 1)
        self.assertNotEqual(scopes.before_state["scope_digest"], scopes.after_state["scope_digest"])
        self.assertNotIn(self.disorder.slug, str(scopes.after_state))
        setting = UserStudySettings.objects.get(user=self.normal)
        changed = execute(self.intent("settings", setting.pk, "settings_update", configuration={
            "study_timezone": "UTC", "default_daily_minutes": 60,
            "default_session_minutes": 25, "week_starts_on": 1}))
        self.assertEqual(changed.after_state["default_daily_minutes"], 60)
        resumed = execute(self.intent(action="resume"))
        self.assertEqual((resumed.before_state["status"], resumed.after_state["status"]), ("paused", "active"))
        generated = execute(self.intent(action="generate"))
        self.assertEqual(generated.after_state["generation_version"], 1)
        date = (timezone.localdate() + timedelta(days=1)).isoformat()
        rescheduled = execute(self.intent("block", self.block.pk, "reschedule", scheduled_date=date))
        self.assertEqual(rescheduled.after_state["scheduled_date"], date)
        unlocked = execute(self.intent("block", self.block.pk, "unlock"))
        self.assertIs(unlocked.before_state["locked_by_user"], True)
        self.assertIs(unlocked.after_state["locked_by_user"], False)
        skipped = execute(self.intent("block", self.block.pk, "skip"))
        self.assertEqual(skipped.after_state["status"], "skipped")
        other = StudyBlock.objects.create(plan=self.plan, scope=self.scope,
            block_kind=StudyBlock.Kind.DISORDER_REVIEW, scheduled_date=timezone.localdate(),
            estimated_minutes=10, disorder=self.disorder, snapshot_title="Synthetic")
        session, _ = start_session(self.normal, other.pk, uuid.uuid4())
        abandoned = execute(self.intent("session", session.pk, "abandon"))
        self.assertEqual((abandoned.before_state["status"], abandoned.after_state["status"]), ("in_progress", "abandoned"))
        archived = execute(self.intent(action="archive"))
        self.assertEqual(archived.after_state["status"], "archived")
        self.assertEqual(StudyOperationReceipt.objects.count(), 11)
        self.assertEqual(self.history(), self.before)

    def test_all_six_services_preserve_evidence_and_receipts_reconcile(self):
        for action in ("pause", "resume"):
            body = self.intent(action=action)
            self.authorize(body)
            response = self.apply(body)
            self.assertEqual(response.status_code, 200, response.content[:300])
            self.assertEqual(self.apply(body).json(), response.json())
        for action in ("reschedule", "unlock", "skip"):
            extra = {"scheduled_date": (timezone.localdate()+timedelta(days=1)).isoformat()} if action == "reschedule" else {}
            body = self.intent("block", self.block.pk, action, **extra)
            self.authorize(body)
            response = self.apply(body)
            self.assertEqual(response.status_code, 200, response.content[:300])
            self.assertEqual(self.apply(body).json(), response.json())
        self.block.refresh_from_db()
        self.assertEqual(self.block.status, "skipped")
        self.assertIsNone(self.block.completed_at)
        other = StudyBlock.objects.create(plan=self.plan, scope=self.scope, block_kind=StudyBlock.Kind.DISORDER_REVIEW,
            scheduled_date=timezone.localdate(), estimated_minutes=10, disorder=self.disorder, snapshot_title="Synthetic")
        session, _ = start_session(self.normal, other.pk, uuid.uuid4())
        body = self.intent("session", session.pk, "abandon")
        self.authorize(body)
        response = self.apply(body)
        self.assertEqual(response.status_code, 200, response.content[:300])
        self.assertEqual(self.apply(body).json(), response.json())
        session.refresh_from_db()
        self.assertEqual(session.status, "abandoned")
        self.assertIsNone(session.completed_at)
        other.refresh_from_db()
        self.assertEqual(other.status, "pending")
        from .cms_study_operation_models import StudyOperationReceipt
        self.assertEqual(StudyOperationReceipt.objects.count(), 6)
        self.assertEqual(AdminAuditEvent.objects.filter(action="study.operated").count(), 6)
        self.assertEqual(self.history(), self.before)
        safe = str(list(AdminAuditEvent.objects.filter(action="study.operated").values()))
        self.assertNotIn(self.reference, safe)
        receipt = StudyOperationReceipt.objects.first()
        with self.assertRaises(ValidationError):
            receipt.delete()

    def test_plan_generate_and_archive_use_canonical_services(self):
        from .cms_study_operation_models import StudyOperationReceipt
        from .models import StudySession
        initial = self.block.pk
        body = self.intent(action="generate")
        self.authorize(body)
        response = self.apply(body)
        self.assertEqual(response.status_code, 200, response.content[:300])
        self.assertEqual(self.apply(body).json(), response.json())
        self.plan.refresh_from_db()
        self.assertEqual(self.plan.generation_version, 1)
        self.assertTrue(StudyBlock.objects.filter(pk=initial, locked_by_user=True).exists())
        self.assertEqual(StudySession.objects.filter(user=self.normal).count(), 0)
        body = self.intent(action="archive")
        self.authorize(body)
        response = self.apply(body)
        self.assertEqual(response.status_code, 200, response.content[:300])
        self.assertEqual(self.apply(body).json(), response.json())
        self.plan.refresh_from_db()
        self.assertEqual(self.plan.status, "archived")
        self.assertEqual(self.inspect("plan", self.plan.pk)["actions"], [])
        self.assertEqual(StudyOperationReceipt.objects.count(), 2)
        self.assertEqual(self.history(), self.before)

    def test_configuration_support_uses_canonical_validation_and_preserves_history(self):
        from .models import UserStudySettings
        from .cms_study_operation_models import StudyOperationReceipt
        settings = UserStudySettings.objects.get(user=self.normal)
        body = self.intent("settings", settings.pk, "settings_update", configuration={
            "study_timezone": "UTC", "default_daily_minutes": 60,
            "default_session_minutes": 25, "week_starts_on": 1})
        self.authorize(body)
        self.assertEqual(self.apply(body).status_code, 200)
        self.assertEqual(self.apply(body).status_code, 200)
        settings.refresh_from_db()
        self.assertEqual(settings.default_daily_minutes, 60)
        transition_study_plan(self.normal, self.plan.pk, "pause")
        body = self.intent(action="availability", configuration={"availability": [
            {"weekday": day, "available_minutes": 20 + day} for day in range(7)]})
        self.authorize(body)
        self.assertEqual(self.apply(body).status_code, 200)
        self.assertEqual(self.plan.availability.get(weekday=6).available_minutes, 26)
        body = self.intent(action="scopes", configuration={"scopes": [
            {"target_type": "disorder", "target_slug": self.disorder.slug, "priority": 5,
             "include_practice": False, "sort_order": 0}]})
        self.authorize(body)
        self.assertEqual(self.apply(body).status_code, 200)
        self.scope.refresh_from_db()
        self.block.refresh_from_db()
        self.assertEqual(self.scope.priority, 5)
        self.assertEqual(self.block.scope_id, self.scope.pk)
        body = self.intent(action="scopes", configuration={"scopes": []})
        self.authorize(body)
        self.assertEqual(self.apply(body).status_code, 409)
        self.assertTrue(StudyPlanScope.objects.filter(pk=self.scope.pk).exists())
        self.assertEqual(StudyOperationReceipt.objects.count(), 3)
        self.assertEqual(self.history(), self.before)

    def test_support_scope_payload_matches_canonical_200_scope_limit(self):
        import json
        from .models import Disorder
        from .cms_study_operation_models import StudyOperationReceipt

        transition_study_plan(self.normal, self.plan.pk, "pause")
        targets = Disorder.objects.bulk_create([
            Disorder(category=self.disorder.category, slug=f"synthetic-support-{index:03d}-" + "x" * 100,
                name_en=f"Synthetic target {index}")
            for index in range(199)
        ])
        scopes = [{"target_type": "disorder", "target_slug": target.slug, "priority": 3,
            "include_practice": True, "sort_order": index}
            for index, target in enumerate([self.disorder, *targets])]
        body = self.intent(action="scopes", configuration={"scopes": scopes})
        self.assertGreater(len(json.dumps(body).encode()), 8192)
        self.authorize(body)
        response = self.apply(body)
        self.assertEqual(response.status_code, 200, response.content[:300])
        self.assertEqual(self.apply(body).json(), response.json())
        self.assertEqual(self.plan.scopes.count(), 200)
        self.block.refresh_from_db()
        self.assertEqual(self.block.scope_id, self.scope.pk)
        self.assertEqual(StudyOperationReceipt.objects.count(), 1)
        self.assertEqual(self.history(), self.before)

        # The expanded transport is not a general-purpose large-body route.
        oversized = self.intent(action="availability", configuration={
            "availability": [{"weekday": 0, "available_minutes": "x" * 9000}]})
        self.assertEqual(self.apply(oversized).status_code, 400)
        self.assertEqual(StudyOperationReceipt.objects.count(), 1)
        self.assertEqual(self.plan.scopes.count(), 200)

        too_many = self.intent(action="scopes", configuration={"scopes": scopes + [scopes[0]]})
        self.assertEqual(self.apply(too_many).status_code, 400)
        too_many_proof = self.post(self.client, "auth/step-up/", {"method": "recovery",
            "token": self.backup(self.operator), "action": "study_correct",
            "target_id": self.normal.pk, "payload": too_many})
        self.assertEqual(too_many_proof.status_code, 400)
        over_wire = self.intent(action="scopes", configuration={"scopes": [
            {**scopes[0], "target_slug": "x" * (128 * 1024)}]})
        self.assertEqual(self.apply(over_wire).status_code, 400)
        duplicate = json.dumps(body).replace('"action": "scopes"', '"action": "scopes", "action": "scopes"')
        invalid = self.client.post(BASE + self.route, duplicate, content_type="application/json",
            HTTP_X_CSRFTOKEN=self.csrf(self.client), HTTP_IF_MATCH=body["etag"])
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(StudyOperationReceipt.objects.count(), 1)
        self.assertEqual(self.plan.scopes.count(), 200)
        self.assertEqual(self.history(), self.before)

    def test_stuck_block_repair_only_after_session_abandon_and_preserves_start_receipt(self):
        from .cms_study_operation_models import StudyOperationReceipt
        stamp = timezone.now() - timedelta(hours=2)
        self.block.status = "in_progress"
        self.block.started_at = stamp
        self.block.save(update_fields=("status", "started_at", "updated_at"))
        session, _ = start_session(self.normal, self.block.pk, uuid.uuid4())
        self.assertNotIn("repair_stuck", self.inspect("block", self.block.pk)["actions"])
        body = self.intent("session", session.pk, "abandon")
        self.authorize(body)
        self.assertEqual(self.apply(body).status_code, 200)
        body = self.intent("block", self.block.pk, "repair_stuck")
        response = self.guarded_success(body)
        self.assertEqual(response.status_code, 200, response.content[:300])
        self.assertEqual(self.apply(body).json(), response.json())
        self.block.refresh_from_db()
        session.refresh_from_db()
        self.assertEqual(self.block.status, "pending")
        self.assertIsNone(self.block.started_at)
        self.assertTrue(self.block.locked_by_user)
        self.assertEqual(session.status, "abandoned")
        receipt = StudyOperationReceipt.objects.get(pk=response.json()["receipt_id"])
        self.assertEqual(receipt.before_state, {"status": "in_progress", "started_at": stamp.isoformat()})
        self.assertEqual(receipt.after_state, {"status": "pending", "started_at": None})
        self.assertEqual(self.history(), self.before)

    def test_stuck_block_repair_rejects_real_quiz_evidence(self):
        from .models import QuizAttempt
        from .cms_study_operation_models import StudyOperationReceipt
        self.historical_quiz.is_active = True
        self.historical_quiz.save(update_fields=("is_active",))
        attempt = QuizAttempt.objects.get(user=self.normal, quiz=self.historical_quiz)
        block = StudyBlock.objects.create(plan=self.plan, block_kind=StudyBlock.Kind.QUIZ_PRACTICE,
            status="in_progress", started_at=attempt.completed_at-timedelta(seconds=1),
            scheduled_date=timezone.localdate(), estimated_minutes=10,
            quiz=self.historical_quiz, snapshot_title="Synthetic evidence")
        body = self.intent("block", block.pk, "repair_stuck")
        self.authorize(body)
        self.assertEqual(self.apply(body).status_code, 409)
        block.refresh_from_db()
        self.assertEqual(block.status, "in_progress")
        self.assertEqual(StudyOperationReceipt.objects.count(), 0)
        self.assertEqual(self.history(), self.before)

    def test_targeted_learning_corrections_preserve_original_evidence(self):
        from .models import UserProgress, UserConceptProgress, UserFlashcardProgress
        from .cms_study_operation_models import StudyOperationReceipt
        for kind, model in (("disorder_progress", UserProgress), ("concept_progress", UserConceptProgress)):
            row = model.objects.filter(user=self.normal, progress_percent__gt=0).first()
            original = row.progress_percent
            body = self.intent(kind, row.pk, "reduce_progress", configuration={"progress_percent": 0})
            response = self.guarded_success(body)
            self.assertEqual(response.status_code, 200, response.content[:300])
            self.assertEqual(self.apply(body).json(), response.json())
            row.refresh_from_db()
            self.assertEqual(row.progress_percent, 0)
            receipt = StudyOperationReceipt.objects.get(pk=response.json()["receipt_id"])
            self.assertEqual(receipt.before_state["progress_percent"], original)
            self.assertEqual(receipt.after_state["progress_percent"], 0)
            self.assertNotIn("reduce_progress", self.inspect(kind, row.pk)["actions"])
        row = UserFlashcardProgress.objects.filter(user=self.normal).first()
        body = self.intent("flashcard_srs", row.pk, "reset_srs")
        response = self.guarded_success(body)
        self.assertEqual(response.status_code, 200, response.content[:300])
        self.assertEqual(self.apply(body).json(), response.json())
        row.refresh_from_db()
        self.assertEqual((row.state, row.repetitions, row.interval_days), ("new", 0, 0))
        self.assertIsNone(row.last_reviewed_at)
        self.assertNotIn("reset_srs", self.inspect("flashcard_srs", row.pk)["actions"])
        for name, old in self.before.items():
            if name not in ("UserProgress", "UserConceptProgress", "UserFlashcardProgress"):
                self.assertEqual(self.history()[name], old)

    def test_activity_invalidation_is_compensatory_and_subject_bound(self):
        from .models import StudyActivity
        from .learning import activity_heatmap, record_activity
        from .cms_study_operation_models import StudyOperationReceipt
        stamp = timezone.now() - timedelta(days=5)
        row = StudyActivity.objects.create(user=self.normal, activity_type=StudyActivity.Kind.FLASHCARD_REVIEW,
            flashcard=self.historical_card, occurred_at=stamp)
        foreign = StudyActivity.objects.create(user=self.scoped, activity_type=StudyActivity.Kind.FLASHCARD_REVIEW,
            flashcard=self.historical_card, occurred_at=stamp)
        before = self.history()
        day = timezone.localtime(stamp).date().isoformat()
        def count(user):
            return next(item["count"] for item in activity_heatmap(user) if item["date"] == day)
        self.assertEqual(count(self.normal), 1)
        body = self.intent("activity", row.pk, "invalidate")
        response = self.guarded_success(body)
        self.assertEqual(response.status_code, 200, response.content[:300])
        self.assertEqual(self.apply(body).json(), response.json())
        self.assertEqual(count(self.normal), 0)
        self.assertEqual(count(self.scoped), 1)
        self.assertEqual(self.history(), before)
        snapshot = self.inspect("activity", row.pk)
        self.assertEqual(snapshot["actions"], [])
        self.assertEqual(snapshot["etag"], response.json()["etag"])
        self.assertEqual(StudyOperationReceipt.objects.filter(action="invalidate").count(), 1)
        stale = {**body, "request_key": str(uuid.uuid4())}
        self.authorize(stale)
        self.assertEqual(self.apply(stale).status_code, 412)
        fresh = {**stale, "etag": snapshot["etag"]}
        self.authorize(fresh)
        self.assertEqual(self.apply(fresh).status_code, 409)
        # A fresh real view cannot be deduplicated against an invalidated event.
        viewed = record_activity(self.normal, StudyActivity.Kind.DISORDER_VIEW, disorder=self.disorder)
        body = self.intent("activity", viewed.pk, "invalidate")
        self.authorize(body)
        self.assertEqual(self.apply(body).status_code, 200)
        self.assertNotEqual(record_activity(self.normal, StudyActivity.Kind.DISORDER_VIEW,
            disorder=self.disorder).pk, viewed.pk)

    def test_attempt_lineage_correction_preserves_answer_and_pinned_event_replay(self):
        from .models import QuizAttempt, ClinicalCase, CaseRevision, CaseStep, CaseAttempt, StudyActivity
        from .services import start_or_resume_case_attempt, advance_case_attempt, build_personal_case_analytics_overview
        from .study_evidence import eligible_evidence
        from .study_scheduler import _canonical_completion_evidence
        quiz = QuizAttempt.objects.get(user=self.normal, quiz=self.historical_quiz)
        answers = list(quiz.answers.values())
        case = ClinicalCase.objects.create(slug="support-case", title="Synthetic case", structure_mode="branching")
        revision = CaseRevision.objects.create(case=case, version=1, status="published", title="Synthetic")
        terminal = CaseStep.objects.create(case=case, revision=revision, stable_key="end", node_kind="terminal", title="Synthetic", narrative="Synthetic", sort_order=0)
        revision.entry_step = terminal
        revision.save(update_fields=["entry_step"])
        case.current_revision = revision
        case.save(update_fields=["current_revision"])
        attempt, _ = start_or_resume_case_attempt(user=self.normal, clinical_case=case)
        attempt, event, _ = advance_case_attempt(user=self.normal, attempt=attempt, step_id=terminal.pk, choice_id=None, state_version=0)
        events = list(attempt.events.values())
        before = self.history()
        for kind, row in (("quiz_attempt", quiz), ("case_attempt", attempt)):
            body = self.intent(kind, row.pk, "invalidate")
            response = self.guarded_success(body)
            self.assertEqual(response.status_code, 200, response.content[:300])
            self.assertEqual(self.apply(body).json(), response.json())
            self.assertFalse(eligible_evidence(type(row).objects.filter(pk=row.pk), kind).exists())
            self.assertEqual(self.inspect(kind, row.pk)["etag"], response.json()["etag"])
            self.assertEqual(self.inspect(kind, row.pk)["actions"], [])
        self.assertEqual(list(quiz.answers.values()), answers)
        self.assertEqual(list(attempt.events.values()), events)
        self.assertEqual(self.history(), before)
        self.assertFalse(eligible_evidence(StudyActivity.objects.filter(user=self.normal, clinical_case=case), "activity").exists())
        self.assertEqual(build_personal_case_analytics_overview(user=self.normal)["attempts"]["completed"], 0)
        replay, same, replayed = advance_case_attempt(user=self.normal, attempt=attempt, step_id=terminal.pk, choice_id=None, state_version=0)
        self.assertTrue(replayed)
        self.assertEqual((replay.revision_id, same.pk), (revision.pk, event.pk))
        block = StudyBlock.objects.create(plan=self.plan, block_kind=StudyBlock.Kind.QUIZ_PRACTICE, status="in_progress",
            scheduled_date=timezone.localdate(), estimated_minutes=10, quiz=self.historical_quiz,
            started_at=quiz.completed_at-timedelta(seconds=1), snapshot_title="Synthetic")
        self.assertIsNone(_canonical_completion_evidence(block, self.normal))

    def test_attempt_repair_is_cursor_only_with_valid_pinned_lineage(self):
        from .models import ClinicalCase, CaseRevision, CaseStep, CaseTransition, CaseAttempt, QuizAttempt
        from .services import start_or_resume_case_attempt, advance_case_attempt
        from .study_evidence import eligible_evidence
        case = ClinicalCase.objects.create(slug="support-repair-case", title="Synthetic", structure_mode="branching")
        revision = CaseRevision.objects.create(case=case, version=1, status="published", title="Synthetic")
        first = CaseStep.objects.create(case=case, revision=revision, stable_key="first", node_kind="information",
            title="Synthetic", narrative="Synthetic", sort_order=0)
        end = CaseStep.objects.create(case=case, revision=revision, stable_key="end", node_kind="terminal",
            title="Synthetic", narrative="Synthetic", sort_order=1)
        CaseTransition.objects.create(revision=revision, source_step=first, target_step=end, outcome="continue")
        revision.entry_step = first
        revision.save(update_fields=["entry_step"])
        case.current_revision = revision
        case.save(update_fields=["current_revision"])
        attempt, _ = start_or_resume_case_attempt(user=self.normal, clinical_case=case)
        self.assertEqual(self.inspect("case_attempt", attempt.pk)["actions"], [])
        attempt, event, _ = advance_case_attempt(user=self.normal, attempt=attempt, step_id=first.pk, choice_id=None, state_version=0)
        self.assertEqual(attempt.current_step_id, end.pk)
        CaseAttempt.objects.filter(pk=attempt.pk).update(current_step=None)
        events = list(attempt.events.values())
        answers = list(attempt.answers.values())
        body = self.intent("case_attempt", attempt.pk, "repair_cursor")
        response = self.guarded_success(body)
        self.assertEqual(response.status_code, 200, response.content[:300])
        self.assertEqual(response.json(), self.apply(body).json())
        attempt.refresh_from_db()
        self.assertEqual(attempt.current_step_id, end.pk)
        self.assertEqual(attempt.state_version, 1)
        self.assertEqual(attempt.revision_id, revision.pk)
        self.assertIsNone(attempt.completed_at)
        self.assertEqual(response.json()["before_state"]["current_step_id"], None)
        self.assertEqual(response.json()["after_state"]["current_step_id"], end.pk)
        self.assertEqual(list(attempt.events.values()), events)
        self.assertEqual(list(attempt.answers.values()), answers)
        self.assertEqual(start_or_resume_case_attempt(user=self.normal, clinical_case=case)[0].pk, attempt.pk)
        self.assertEqual(self.inspect("case_attempt", attempt.pk)["actions"], [])
        CaseAttempt.objects.filter(pk=attempt.pk).update(current_step=None, state_version=2)
        self.assertEqual(self.inspect("case_attempt", attempt.pk)["actions"], [])
        # An interrupted quiz has no resume workflow; retire its evidence without rewriting it.
        quiz = QuizAttempt.objects.create(user=self.normal, quiz=self.historical_quiz)
        before = list(QuizAttempt.objects.filter(pk=quiz.pk).values())
        body = self.intent("quiz_attempt", quiz.pk, "invalidate")
        self.authorize(body)
        self.assertEqual(self.apply(body).status_code, 200)
        self.assertFalse(eligible_evidence(QuizAttempt.objects.filter(pk=quiz.pk), "quiz_attempt").exists())
        self.assertEqual(list(QuizAttempt.objects.filter(pk=quiz.pk).values()), before)

    def test_feedback_moderation_and_orphan_cleanup_are_targeted(self):
        from .models import RecommendationFeedback, Bookmark
        from .recommendation_views import _latest_by_key, _record_feedback
        from .recommendations_v2 import build_candidates
        from .cms_study_operation_models import StudyOperationReceipt
        now = timezone.now()
        candidate = build_candidates(self.normal, now)[0][0]
        self.assertEqual(_record_feedback(self.normal, candidate["key"], "dismissed", uuid.uuid4(), now).status_code, 200)
        row = RecommendationFeedback.objects.get(user=self.normal)
        body = self.intent("feedback", row.pk, "invalidate")
        self.assertEqual(self.guarded_success(body).status_code, 200)
        self.assertNotIn(candidate["key"], _latest_by_key(self.normal, [candidate["key"]]))
        self.assertTrue(RecommendationFeedback.objects.filter(pk=row.pk, value="dismissed").exists())
        self.assertEqual(_record_feedback(self.normal, candidate["key"], "dismissed", uuid.uuid4(), now).status_code, 200)
        self.assertEqual(RecommendationFeedback.objects.filter(user=self.normal).count(), 2)
        bookmark = Bookmark.objects.create(user=self.normal, disorder=self.disorder)
        self.assertEqual(self.inspect("disorder_bookmark", bookmark.pk)["actions"], [])
        self.disorder.is_active = False
        self.disorder.save(update_fields=["is_active"])
        body = self.intent("disorder_bookmark", bookmark.pk, "remove_orphan")
        self.authorize(body)
        self.disorder.is_active = True
        self.disorder.save(update_fields=["is_active"])
        self.assertEqual(self.apply(body).status_code, 412)
        self.disorder.is_active = False
        self.disorder.save(update_fields=["is_active"])
        body = self.intent("disorder_bookmark", bookmark.pk, "remove_orphan")
        response = self.guarded_success(body)
        self.assertEqual(response.status_code, 200, response.content[:300])
        self.assertEqual(self.apply(body).json(), response.json())
        self.assertFalse(Bookmark.objects.filter(pk=bookmark.pk).exists())
        receipt = StudyOperationReceipt.objects.get(pk=response.json()["receipt_id"])
        self.assertEqual(receipt.before_state["disorder_id"], self.disorder.pk)
        self.assertEqual(receipt.after_state, {"removed": True})

    def test_other_orphan_bookmark_kinds_have_same_support_boundary(self):
        from .models import ConceptBookmark, Therapy, TherapyBookmark, TherapyFamily
        family = TherapyFamily.objects.create(slug="support-family", name_en="Synthetic family")
        therapy = Therapy.objects.create(family=family, slug="support-therapy", name_en="Synthetic therapy")
        for kind, model, field, target in (
            ("concept_bookmark", ConceptBookmark, "concept", self.concept),
            ("therapy_bookmark", TherapyBookmark, "therapy", therapy),
        ):
            with self.subTest(kind=kind):
                owned = model.objects.create(user=self.normal, **{field: target})
                foreign = model.objects.create(user=self.scoped, **{field: target})
                self.assertEqual(self.inspect(kind, owned.pk)["actions"], [])
                target.is_active = False
                target.save(update_fields=["is_active"])
                response = self.guarded_success(self.intent(kind, owned.pk, "remove_orphan"))
                self.assertEqual(response.json()["before_state"][field + "_id"], target.pk)
                self.assertEqual(response.json()["after_state"], {"removed": True})
                self.assertFalse(model.objects.filter(pk=owned.pk).exists())
                self.assertTrue(model.objects.filter(pk=foreign.pk).exists())
        self.assertEqual(self.history(), self.before)

    def test_generation_proof_stales_on_configuration_change(self):
        body = self.intent(action="generate")
        self.authorize(body)
        # A first-generation plan has no fingerprint to invalidate; child configuration still matters.
        self.plan.availability.filter(weekday=0).update(available_minutes=17)
        self.assertEqual(self.apply(body).status_code, 412)
        self.plan.refresh_from_db()
        self.assertEqual(self.plan.generation_version, 0)
        self.assertEqual(self.history(), self.before)

    def test_generation_proof_stales_on_settings_change(self):
        from .models import UserStudySettings
        body = self.intent(action="generate")
        self.authorize(body)
        UserStudySettings.objects.filter(user=self.normal).update(default_daily_minutes=35)
        self.assertEqual(self.apply(body).status_code, 412)
        self.plan.refresh_from_db()
        self.assertEqual(self.plan.generation_version, 0)
        self.assertEqual(self.history(), self.before)

    def test_no_proof_binding_conflict_stale_header_and_audit_rollback(self):
        body = self.intent()
        self.assertEqual(self.apply(body).status_code, 403)
        self.authorize(body)
        self.assertEqual(self.apply({**body, "case_ref": str(uuid.uuid4())}).status_code, 403)
        self.assertEqual(self.post(self.client, self.route, body).status_code, 428)
        with patch("atlas.cms_study_actions.AdminAuditEvent.objects.create", side_effect=DatabaseError("synthetic audit outage")):
            self.assertEqual(self.apply(body).status_code, 503)
        self.plan.refresh_from_db()
        self.assertEqual(self.plan.status, "active")
        self.assertEqual(self.apply(body).status_code, 200)
        self.assertEqual(self.apply({**body, "case_ref": str(uuid.uuid4())}).status_code, 409)
        stale = {**body, "request_key": str(uuid.uuid4())}
        self.authorize(stale)
        self.assertEqual(self.apply(stale).status_code, 412)
        self.assertEqual(self.history(), self.before)

    def test_current_permissions_ownership_and_closed_actions(self):
        body = self.intent()
        self.authorize(body)
        foreign = f"users/{self.scoped.pk}/study/operate/"
        self.assertEqual(self.apply(body, route=foreign).status_code, 404)
        for change in ({"action": "complete"}, {"kind": "activity"}, {"target_id": True},
                       {"reason": "free text"}, {"request_key": str(uuid.UUID(int=0))}, {"scheduled_date": "2020-01-01"}):
            self.assertEqual(self.apply({**body, **change}).status_code, 400, change)
        self.operator.user_permissions.remove(self.operator.user_permissions.get(codename="cms_study_correct"))
        self.assertEqual(self.apply(body).status_code, 403)
        self.assertNotIn("operations", self._read_without_operation())
        self.assertEqual(self.history(), self.before)

    def _read_without_operation(self):
        body = {"purpose": "SUPPORT_REQUEST", "case_ref": self.reference, "scope": "study_plans", "page": 1}
        self.step_up(self.client, self.operator, "privacy_read", self.normal.pk, body)
        return self.post(self.client, f"users/{self.normal.pk}/privacy/read/", body).json()["results"][0]

    def test_public_changes_stale_the_tag_and_resume_cannot_activate_a_draft(self):
        body = self.intent()
        self.authorize(body)
        transition_study_plan(self.normal, self.plan.pk, "pause")
        self.assertEqual(self.apply(body).status_code, 412)
        fresh = self.intent(action="resume")
        self.authorize(fresh)
        StudyPlan.objects.filter(pk=self.plan.pk).update(status="draft")
        self.assertEqual(self.apply(fresh).status_code, 412)
        draft = self.inspect("plan", self.plan.pk)
        self.assertEqual(set(draft["actions"]), {"generate", "archive", "availability", "scopes"})
        fresh = {**fresh, "etag": draft["etag"], "request_key": str(uuid.uuid4())}
        self.authorize(fresh)
        self.assertEqual(self.apply(fresh).status_code, 409)
        self.plan.refresh_from_db()
        self.assertEqual(self.plan.status, "draft")
        self.assertEqual(self.history(), self.before)

    def test_session_expiry_at_row_admission_blocks_effects(self):
        from . import cms_study_actions as service
        from .cms_models import AdminSession
        body = self.intent()
        self.authorize(body)
        original = service._locked_target
        def expire(*args):
            row = original(*args)
            AdminSession.objects.filter(user=self.operator).update(expires_at=timezone.now()-timedelta(seconds=1))
            return row
        with patch.object(service, "_locked_target", side_effect=expire):
            self.assertEqual(self.apply(body).status_code, 403)
        self.plan.refresh_from_db()
        self.assertEqual(self.plan.status, "active")
        self.assertEqual(self.history(), self.before)

    @skipUnlessDBFeature("has_select_for_update")
    def test_canonical_block_services_lock_only_supported_rows(self):
        from .study_scheduler import reschedule_study_block, unlock_study_block, skip_study_block
        rescheduled = reschedule_study_block(self.normal, self.block.pk,
            {"scheduled_date": timezone.localdate().isoformat()})
        self.assertTrue(rescheduled.locked_by_user)
        self.assertFalse(unlock_study_block(self.normal, self.block.pk).locked_by_user)
        self.assertEqual(skip_study_block(self.normal, self.block.pk).status, "skipped")

    @skipUnlessDBFeature("has_select_for_update")
    def test_two_connections_same_key_create_one_receipt(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from django.db import connections
        from .cms_study_actions import operate
        from .cms_study_operation_models import StudyOperationReceipt
        body = self.intent()
        self.authorize(body)
        sid = self.client.session["cms_session_id"]
        barrier = Barrier(2)
        def submit():
            try:
                barrier.wait(timeout=15)
                return operate(self.operator.pk, sid, self.normal.pk, body, body["etag"], uuid.uuid4())
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [future.result(timeout=25) for future in [pool.submit(submit), pool.submit(submit)]]
        self.assertEqual(results[0], results[1])
        self.assertEqual(StudyOperationReceipt.objects.count(), 1)

    @skipUnlessDBFeature("has_select_for_update")
    def test_public_writer_waits_for_the_same_plan_row_and_then_stales_the_operator(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        from time import monotonic, sleep
        from django.db import connection, connections, transaction
        from .cms_study_actions import operate
        from .cms_policy import CMSFailure
        body = self.intent()
        self.authorize(body)
        sid = self.client.session["cms_session_id"]
        admitted, backend_pid = Event(), []
        def submit():
            try:
                connection.ensure_connection()
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_backend_pid()")
                    backend_pid.append(cursor.fetchone()[0])
                admitted.set()
                return operate(self.operator.pk, sid, self.normal.pk, body, body["etag"], uuid.uuid4())
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=1) as pool:
            with transaction.atomic():
                StudyPlan.objects.select_for_update().get(pk=self.plan.pk)
                future = pool.submit(submit)
                self.assertTrue(admitted.wait(timeout=5))
                deadline, waiting = monotonic()+10, False
                while monotonic() < deadline and not waiting:
                    with connection.cursor() as cursor:
                        cursor.execute("SELECT wait_event_type FROM pg_stat_activity WHERE pid=%s", backend_pid)
                        waiting = cursor.fetchone() == ("Lock",)
                    if not waiting:
                        sleep(0.02)
                self.assertTrue(waiting, "Operator must actually wait on PostgreSQL before the public commit")
                # Exercise the real public service while the operator waits on this row.
                transition_study_plan(self.normal, self.plan.pk, "pause")
                self.assertFalse(future.done())
            with self.assertRaises(CMSFailure) as stale:
                future.result(timeout=20)
        self.assertEqual(stale.exception.status_code, 412)
        self.assertEqual(self.history(), self.before)
