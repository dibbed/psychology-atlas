"""Purpose/MFA-bound interventions around the existing learner lifecycle services."""
import hashlib
import json
import re
import uuid

from django.contrib.auth.models import User
from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import Q
from django.utils.crypto import salted_hmac
from django.utils import timezone
from rest_framework.parsers import BaseParser
from rest_framework.response import Response

from .cms_artifacts import bounded_json

from .cms_audit import attribution
from .cms_models import AdminAuditEvent
from .cms_policy import CMSFailure, effective_permissions, policy_lock, require
from .cms_sessions import consume_step_up, current_session
from .cms_study_operation_models import StudyOperationReceipt
from .cms_views import AdminAPIView
from .models import StudyPlan, StudyBlock, StudySession, StudyPlanAvailability, StudyPlanScope, UserStudySettings
from .models import UserProgress, UserConceptProgress, UserFlashcardProgress, StudyActivity
from .models import QuizAttempt, CaseAttempt, RecommendationFeedback, Bookmark, ConceptBookmark, TherapyBookmark
from .models import Disorder, Concept, Therapy
from .study_evidence import eligible_evidence
from .services import case_cursor_repair_target, repair_case_attempt_cursor
from .study_planning import (MAX_PLAN_SCOPES, SCOPE_TARGETS, StudyPlanningError, transition_study_plan,
    update_study_settings, replace_plan_availability, replace_plan_scopes)
from .study_scheduler import (_generate_study_plan_once, reschedule_study_block, skip_study_block,
    unlock_study_block, repair_stuck_study_block)
from .study_sessions import StudySessionError, abandon_session

MODELS = {"plan": StudyPlan, "block": StudyBlock, "session": StudySession, "settings": UserStudySettings,
    "disorder_progress": UserProgress, "concept_progress": UserConceptProgress, "flashcard_srs": UserFlashcardProgress, "activity": StudyActivity,
    "quiz_attempt": QuizAttempt, "case_attempt": CaseAttempt, "feedback": RecommendationFeedback,
    "disorder_bookmark": Bookmark, "concept_bookmark": ConceptBookmark, "therapy_bookmark": TherapyBookmark}
ACTIONS = {"plan": {"pause", "resume", "archive", "generate", "availability", "scopes"},
    "block": {"reschedule", "skip", "unlock", "repair_stuck"}, "session": {"abandon"}, "settings": {"settings_update"},
    "disorder_progress": {"reduce_progress"}, "concept_progress": {"reduce_progress"}, "flashcard_srs": {"reset_srs"}, "activity": {"invalidate"},
    "quiz_attempt": {"invalidate"}, "case_attempt": {"invalidate", "repair_cursor"}, "feedback": {"invalidate"},
    "disorder_bookmark": {"remove_orphan"}, "concept_bookmark": {"remove_orphan"}, "therapy_bookmark": {"remove_orphan"}}
INVALIDATABLE = {"activity", "quiz_attempt", "case_attempt", "feedback"}
BOOKMARK_TARGETS = {"disorder_bookmark": ("disorder", Disorder), "concept_bookmark": ("concept", Concept), "therapy_bookmark": ("therapy", Therapy)}
CONFIG_FIELDS = {"settings_update": {"study_timezone", "default_daily_minutes", "default_session_minutes", "week_starts_on"},
    "availability": {"availability"}, "scopes": {"scopes"}, "reduce_progress": {"progress_percent"}}
SETTINGS_FIELDS = ("study_timezone", "default_daily_minutes", "default_session_minutes", "week_starts_on")
PLAN_FIELDS = ("status", "start_date", "target_date", "generation_version", "generation_fingerprint", "updated_at")
PROGRESS_FIELDS = ("status", "progress_percent", "completed_at")
SRS_FIELDS = ("state", "due_at", "interval_days", "ease_factor", "repetitions", "lapses", "last_rating", "last_reviewed_at")
FIELDS = {
    "quiz_attempt": ("id", "user_id", "quiz_id", "status", "score", "correct_count", "total_questions", "completed_at", "updated_at"),
    "case_attempt": ("id", "user_id", "case_id", "revision_id", "current_step_id", "state_version", "status", "score", "max_score", "completed_at", "updated_at"),
    "feedback": ("id", "user_id", "recommendation_key", "recommendation_type", "target_type", "target_id", "value", "created_at", "suppressed_until"),
    **{kind: ("id", "user_id", field + "_id", field + "__is_active", "created_at")
       for kind, (field, _) in BOOKMARK_TARGETS.items()},
    "activity": ("id", "user_id", "activity_type", "occurred_at", "disorder_id", "concept_id", "quiz_id", "clinical_case_id", "flashcard_id", "therapy_id"),
    "disorder_progress": ("id", "user_id", "disorder_id", *PROGRESS_FIELDS, "last_viewed_at", "updated_at"),
    "concept_progress": ("id", "user_id", "concept_id", *PROGRESS_FIELDS, "last_viewed_at", "last_reviewed_at", "updated_at"),
    "flashcard_srs": ("id", "user_id", "flashcard_id", *SRS_FIELDS, "updated_at"),
    "plan": ("id", "user_id", *PLAN_FIELDS),
    "settings": ("id", "user_id", *SETTINGS_FIELDS, "updated_at"),
    "block": ("id", "plan_id", "plan__user_id", "scope_id", "status", "origin", "block_kind", "scheduled_date", "sequence",
        "locked_by_user", "updated_at", "started_at", "completed_at", "skipped_at", "metadata", "disorder_id", "concept_id", "therapy_id", "theory_id",
        "psychologist_id", "timeline_event_id", "quiz_id", "clinical_case_id"),
    "session": ("id", "user_id", "plan_id", "primary_block_id", "status", "started_at", "completed_at",
        "abandoned_at", "actual_seconds", "planned_minutes", "updated_at"),
}
REQUIRED = {"cms_user_view", "cms_study_view", "cms_study_correct"}


def snapshots(kind, rows, *, invalidating=False):
    fields = FIELDS[kind] + (tuple("plan__"+field for field in PLAN_FIELDS) if kind in {"block", "session"} else ())
    result = {}
    states = list(rows.values(*fields))
    configuration = {}
    eligible_ids = set(eligible_evidence(rows, kind).values_list("pk", flat=True)) if kind in INVALIDATABLE and not invalidating else set()
    if kind == "plan":
        ids = [row["id"] for row in states]
        settings = {row["user_id"]: row for row in UserStudySettings.objects.filter(
            user_id__in={row["user_id"] for row in states}).values("user_id", "study_timezone",
            "default_daily_minutes", "default_session_minutes", "week_starts_on", "updated_at")}
        configuration = {row["id"]: {"settings": settings.get(row["user_id"]), "availability": [], "scopes": []}
                         for row in states}
        for entry in StudyPlanAvailability.objects.filter(plan_id__in=ids).order_by("plan_id", "weekday").values(
                "plan_id", "weekday", "available_minutes"):
            configuration[entry["plan_id"]]["availability"].append(entry)
        for entry in StudyPlanScope.objects.filter(plan_id__in=ids).order_by("plan_id", "id").values(
                "plan_id", "id", "priority", "include_practice", "sort_order", "disorder_id",
                "concept_id", "therapy_id", "theory_id", "psychologist_id", "timeline_event_id",
                "quiz_id", "clinical_case_id", *(field + "__slug" for field, _ in SCOPE_TARGETS.values())):
            configuration[entry["plan_id"]]["scopes"].append(entry)
    repairs = {}
    if kind == "case_attempt":
        repairs = {attempt.pk: case_cursor_repair_target(attempt) for attempt in rows.filter(
            pk__in=eligible_ids, status="in_progress").select_related("revision")}
    active_blocks = set()
    if kind == "block":
        ids = [row["id"] for row in states]
        owners = {row["id"]: row["plan__user_id"] for row in states}
        active = StudySession.objects.filter(status="in_progress", user_id__in=set(owners.values())).filter(
            Q(primary_block_id__in=ids) | Q(block_id_at_start__in=ids))
        for user_id, primary, original in active.values_list("user_id", "primary_block_id", "block_id_at_start"):
            active_blocks.update(identifier for identifier in (primary, original) if owners.get(identifier) == user_id)
    for state in states:
        if kind == "plan":
            state["configuration"] = configuration[state["id"]]
        elif kind == "block":
            state["active_session"] = state["id"] in active_blocks
        if kind in INVALIDATABLE:
            state["eligible"] = state["id"] in eligible_ids
        if kind == "case_attempt":
            state["repair_target"] = repairs.get(state["id"])
        raw = json.dumps(state, cls=DjangoJSONEncoder, sort_keys=True, separators=(",", ":"))
        tag = '"'+hashlib.sha256(raw.encode()).hexdigest()+'"'
        actions = []
        if kind == "plan":
            actions = ["pause"] if state["status"] == "active" else ["resume"] if state["status"] == "paused" else []
            if state["status"] in {"draft", "active", "paused"}:
                actions.append("generate")
            if state["status"] != "archived":
                actions.append("archive")
            if state["status"] in {"draft", "paused"}:
                actions.extend(("availability", "scopes"))
        elif kind == "settings":
            actions = ["settings_update"]
        elif kind == "block" and state["status"] == "pending" and state["plan__status"] == "active":
            actions = ["reschedule", "skip"]
            if state["origin"] == "generated" and state["locked_by_user"]:
                actions.append("unlock")
        elif (kind == "block" and state["status"] == "in_progress"
                and state["plan__status"] in {"active", "paused"} and not state["active_session"]
                and isinstance(state["metadata"], dict) and not state["metadata"].get("completion_evidence")):
            actions = ["repair_stuck"]
        elif kind == "session" and state["status"] == "in_progress":
            actions = ["abandon"]
        elif kind in {"disorder_progress", "concept_progress"} and state["progress_percent"] > 0:
            actions = ["reduce_progress"]
        elif kind == "flashcard_srs" and (state["state"] != "new" or state["last_reviewed_at"] is not None):
            actions = ["reset_srs"]
        elif kind in INVALIDATABLE and state["eligible"]:
            if (kind not in {"quiz_attempt", "case_attempt"} or state["status"] == "completed"
                    or (kind == "quiz_attempt" and state["status"] == "in_progress" and state["completed_at"] is None)):
                actions = ["invalidate"]
            elif kind == "case_attempt" and state["repair_target"] is not None:
                actions = ["repair_cursor"]
        elif kind in BOOKMARK_TARGETS and not state[BOOKMARK_TARGETS[kind][0] + "__is_active"]:
            actions = ["remove_orphan"]
        operation = {"kind": kind, "etag": tag, "actions": actions}
        if kind in INVALIDATABLE:
            operation["eligible"] = state["eligible"]
        if kind in {"disorder_progress", "concept_progress"}:
            operation["configuration"] = {"progress_percent": state["progress_percent"]}
        if kind == "settings":
            operation["configuration"] = {key: state[key] for key in SETTINGS_FIELDS}
        elif kind == "plan" and "scopes" in actions:
            config = state["configuration"]
            operation["configuration"] = {
                "availability": [{key: entry[key] for key in ("weekday", "available_minutes")}
                                 for entry in config["availability"]],
                "scopes": [
                    {"target_type": target_type, "target_slug": entry[field + "__slug"],
                     "priority": entry["priority"], "include_practice": entry["include_practice"], "sort_order": entry["sort_order"]}
                    for entry in config["scopes"] for target_type, (field, _) in SCOPE_TARGETS.items()
                    if entry[field + "_id"] is not None
                ],
            }
        result[state["id"]] = operation
    return result


def add_operations(actor, scope, selected, results):
    kind = {"study_plans": "plan", "study_blocks": "block", "study_sessions": "session", "study_settings": "settings", "disorder_progress": "disorder_progress",
        "concept_progress": "concept_progress", "flashcard_srs": "flashcard_srs", "activities": "activity", "quiz_attempts": "quiz_attempt", "case_attempts": "case_attempt",
        "recommendation_feedback": "feedback", "disorder_bookmarks": "disorder_bookmark", "concept_bookmarks": "concept_bookmark",
        "therapy_bookmarks": "therapy_bookmark"}.get(scope)
    if kind and REQUIRED <= effective_permissions(actor):
        operations = snapshots(kind, selected)
        for row in results:
            row["operations"] = operations[row["id"]]


# Only the canonical plan-scope replacement needs room for 200 slug records.
# Keep the existing 8 KiB privacy/ordinary intervention boundary unchanged.
MAX_OPERATION_BYTES = 8192
MAX_SCOPE_OPERATION_BYTES = 128 * 1024


def _operation_byte_limit(data):
    return MAX_SCOPE_OPERATION_BYTES if (
        data.get("kind") == "plan" and data.get("action") == "scopes"
    ) else MAX_OPERATION_BYTES


class StudyOperationParser(BaseParser):
    media_type = "application/json"

    def parse(self, stream, media_type=None, parser_context=None):
        raw = stream.read(MAX_SCOPE_OPERATION_BYTES + 1)
        if len(raw) > MAX_SCOPE_OPERATION_BYTES:
            raise CMSFailure("INVALID_INPUT", 400)
        data = bounded_json(raw)[1]
        if len(raw) > _operation_byte_limit(data):
            raise CMSFailure("INVALID_INPUT", 400)
        return data


def operation_request(data):
    fields = {"kind", "target_id", "action", "etag", "purpose", "case_ref", "reason", "request_key"}
    if (type(data) is not dict or type(data.get("kind")) is not str or data["kind"] not in MODELS
            or type(data.get("action")) is not str or data["action"] not in ACTIONS[data["kind"]]
            or set(data) != fields | ({"scheduled_date"} if data["action"] == "reschedule" else {"configuration"} if data["action"] in CONFIG_FIELDS else set())
            or type(data.get("target_id")) is not int or not 0 < data["target_id"] < 2**63
            or data.get("purpose") != "SUPPORT_REQUEST" or data.get("reason") != "STUDY_SUPPORT"
            or type(data.get("etag")) is not str or not re.fullmatch(r'"[0-9a-f]{64}"', data["etag"])):
        raise CMSFailure("INVALID_INPUT", 400)
    for field in ("case_ref", "request_key"):
        try:
            value = uuid.UUID(data[field]) if type(data[field]) is str else None
        except ValueError:
            value = None
        if value is None or not value.int or str(value) != data[field]:
            raise CMSFailure("INVALID_INPUT", 400)
    if data["action"] == "reschedule" and (type(data["scheduled_date"]) is not str
            or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", data["scheduled_date"])):
        raise CMSFailure("INVALID_INPUT", 400)
    if data["action"] in CONFIG_FIELDS:
        config = data["configuration"]
        if type(config) is not dict or set(config) != CONFIG_FIELDS[data["action"]]:
            raise CMSFailure("INVALID_INPUT", 400)
        if data["action"] == "scopes":
            scopes = config["scopes"]
            if type(scopes) is not list or len(scopes) > MAX_PLAN_SCOPES:
                raise CMSFailure("INVALID_INPUT", 400)
    # Enforce the same bounded intent at step-up and application. The canonical
    # planner still resolves targets, checks values, and preserves references.
    if len(json.dumps(data, ensure_ascii=True, separators=(",", ":")).encode("ascii")) > _operation_byte_limit(data):
        raise CMSFailure("INVALID_INPUT", 400)
    return data


def _locked_target(subject, kind, identifier):
    rows = MODELS[kind].objects
    if kind in BOOKMARK_TARGETS:
        field, target_model = BOOKMARK_TARGETS[kind]
        locator = rows.filter(pk=identifier, user=subject).values_list(field + "_id", flat=True).first()
        if locator is None or not target_model.objects.select_for_update().filter(pk=locator).exists():
            raise CMSFailure("NOT_FOUND", 404)
        row = rows.select_for_update().filter(pk=identifier, user=subject, **{field + "_id": locator}).first()
        if row is None:
            raise CMSFailure("NOT_FOUND", 404)
        return row
    if kind == "feedback":
        # Same owner lock as the learner feedback writer.
        User.objects.select_for_update().only("id").get(pk=subject.pk)
    if kind in {"settings", "disorder_progress", "concept_progress", "flashcard_srs"} | INVALIDATABLE:
        row = rows.select_for_update().filter(pk=identifier, user=subject).first()
        if row is None:
            raise CMSFailure("NOT_FOUND", 404)
        return row
    owner = "plan__user" if kind == "block" else "user"
    locator = rows.filter(pk=identifier, **{owner: subject}).values("pk", *(('plan_id',) if kind != "plan" else ())).first()
    if locator is None:
        raise CMSFailure("NOT_FOUND", 404)
    plan_id = identifier if kind == "plan" else locator["plan_id"]
    # Match learner order: plan before block/session; never lock a joined nullable relation.
    if not StudyPlan.objects.select_for_update().filter(pk=plan_id, user=subject).exists():
        raise CMSFailure("NOT_FOUND", 404)
    row = rows.select_for_update().filter(pk=identifier, **{owner: subject}).first()
    if row is None or kind != "plan" and row.plan_id != plan_id:
        raise CMSFailure("NOT_FOUND", 404)
    return row


def _correction_state(row, fields):
    return json.loads(json.dumps({field: getattr(row, field) for field in fields}, cls=DjangoJSONEncoder))


def _operational_receipt_state(kind, action, row):
    """Bounded facts about the actual operation, not a copy of learner content."""
    if kind == "plan":
        result = _correction_state(row, ("status", "generation_version"))
        if action == "availability":
            result["availability"] = list(StudyPlanAvailability.objects.filter(
                plan_id=row.pk).order_by("weekday").values("weekday", "available_minutes"))
        elif action == "scopes":
            fields = ("priority", "include_practice", "sort_order",
                      *(field + "_id" for field, _ in SCOPE_TARGETS.values()))
            scopes = list(StudyPlanScope.objects.filter(plan_id=row.pk).order_by(
                "sort_order", "pk").values(*fields))
            result.update(scope_count=len(scopes), scope_digest=salted_hmac(
                "cms-study-receipt-scope-v1", json.dumps(scopes, sort_keys=True),
                algorithm="sha256").hexdigest())
        return result
    if kind == "settings":
        return _correction_state(row, SETTINGS_FIELDS)
    if kind == "block" and action != "repair_stuck":
        return _correction_state(row, ("status", "scheduled_date", "locked_by_user"))
    if kind == "session":
        return _correction_state(row, ("status", "abandoned_at", "completed_at"))
    return {}


def _correct_progress(row, percent):
    if type(percent) is not int or not 0 <= percent < row.progress_percent:
        raise CMSFailure("INVALID_INPUT", 400)
    before = _correction_state(row, PROGRESS_FIELDS)
    row.progress_percent = percent
    if percent < 85:
        row.status = "in_progress"
        row.completed_at = None
    row.save(update_fields=(*PROGRESS_FIELDS, "updated_at"))
    return before, _correction_state(row, PROGRESS_FIELDS)


def _reset_srs(row):
    before = _correction_state(row, SRS_FIELDS)
    row.state = "new"
    row.due_at = timezone.now()
    row.interval_days = row.repetitions = row.lapses = 0
    row.ease_factor = 2.5
    row.last_rating = ""
    row.last_reviewed_at = None
    row.save(update_fields=(*SRS_FIELDS, "updated_at"))
    return before, _correction_state(row, SRS_FIELDS)


def _result(receipt):
    return {"receipt_id": receipt.pk, "kind": receipt.kind, "resource_id": receipt.resource_id,
        "action": receipt.action, "etag": receipt.after_etag, "learning_evidence_created": False,
        **({"before_state": receipt.before_state, "after_state": receipt.after_state} if receipt.before_state else {})}


def operate(actor_id, session_id, subject_id, data, expected, request_id):
    data = operation_request(data)
    if expected is None:
        raise CMSFailure("PRECONDITION_REQUIRED", 428)
    if expected != data["etag"]:
        raise CMSFailure("STALE_REVISION", 412)
    digest = salted_hmac("cms-study-intent-v1", json.dumps([subject_id, data], sort_keys=True), algorithm="sha256").hexdigest()
    with policy_lock() as policy:
        actor = User.objects.get(pk=actor_id)
        current_session(session_id, actor)
        for cap in REQUIRED:
            require(actor, cap)
        old = StudyOperationReceipt.objects.filter(request_key=data["request_key"]).first()
        if old:
            if old.actor_ref != attribution(actor.pk) or old.request_digest != digest:
                raise CMSFailure("IDEMPOTENCY_CONFLICT", 409)
            return _result(old)
        subject = User.objects.filter(pk=subject_id).first()
        if subject is None:
            raise CMSFailure("NOT_FOUND", 404)
        kind, identifier = data["kind"], data["target_id"]
        row = _locked_target(subject, kind, identifier)
        current_session(session_id, actor)
        for cap in REQUIRED:
            require(actor, cap)
        rows = MODELS[kind].objects.filter(pk=row.pk)
        if kind == "plan":
            # Keep timezone and other settings stable between the ETag check and scheduler execution.
            list(UserStudySettings.objects.select_for_update().filter(user=subject).values_list("pk", flat=True))
        snapshot = snapshots(kind, rows)[row.pk]
        if snapshot["etag"] != expected:
            raise CMSFailure("STALE_REVISION", 412)
        if data["action"] not in snapshot["actions"]:
            raise CMSFailure("STUDY_NOT_ACTIONABLE", 409)
        consume_step_up(session_id, actor, "study_correct", subject_id, data)
        before_state = _operational_receipt_state(kind, data["action"], row)
        after_state = {}
        try:
            if data["action"] == "invalidate":
                before_state, after_state = {"eligible": True}, {"eligible": False}
                if kind in {"quiz_attempt", "case_attempt"}:
                    lineage = _correction_state(row, ("quiz_id", "status", "score") if kind == "quiz_attempt" else
                        ("case_id", "revision_id", "state_version", "status", "score", "max_score"))
                    before_state.update(lineage)
                    after_state.update(lineage)
            elif data["action"] == "repair_cursor":
                fields = ("current_step_id", "revision_id", "state_version", "status", "score", "max_score")
                before_state = _correction_state(row, fields)
                repaired = repair_case_attempt_cursor(user=subject, attempt_id=identifier)
                after_state = _correction_state(repaired, fields)
            elif data["action"] == "remove_orphan":
                field, _ = BOOKMARK_TARGETS[kind]
                before_state = _correction_state(row, (field + "_id", "created_at"))
                after_state = {"removed": True}
                row.delete()
            elif data["action"] == "reduce_progress":
                before_state, after_state = _correct_progress(row, data["configuration"]["progress_percent"])
            elif data["action"] == "reset_srs":
                before_state, after_state = _reset_srs(row)
            elif kind == "settings":
                update_study_settings(subject, data["configuration"])
            elif kind == "plan":
                if data["action"] == "availability":
                    replace_plan_availability(subject, identifier, data["configuration"])
                elif data["action"] == "scopes":
                    replace_plan_scopes(subject, identifier, data["configuration"], preserve_referenced=True)
                elif data["action"] == "generate":
                    # The policy transaction already owns the plan row. Calling the
                    # public wrapper here would invert its process mutex -> row order.
                    _generate_study_plan_once(subject, identifier)
                else:
                    transition_study_plan(subject, identifier, "activate" if data["action"] == "resume" else data["action"])
            elif kind == "session":
                abandon_session(subject, identifier)
            elif data["action"] == "repair_stuck":
                before_state = {"status": row.status, "started_at": row.started_at.isoformat()}
                repaired = repair_stuck_study_block(subject, identifier)
                after_state = {"status": repaired.status, "started_at": None}
            elif data["action"] == "reschedule":
                reschedule_study_block(subject, identifier, {"scheduled_date": data["scheduled_date"]})
            else:
                (skip_study_block if data["action"] == "skip" else unlock_study_block)(subject, identifier)
        except (StudyPlanningError, StudySessionError) as exc:
            raise CMSFailure(exc.code.upper(), exc.status_code)
        if before_state and not after_state:
            # The canonical services can return a different ORM instance.
            # Refresh within the same locked transaction before writing a receipt.
            row.refresh_from_db()
            after_state = _operational_receipt_state(kind, data["action"], row)
        after = ('"' + hashlib.sha256(json.dumps([kind, identifier, subject_id, after_state], sort_keys=True).encode()).hexdigest() + '"'
                 if data["action"] == "remove_orphan" else snapshots(kind, rows, invalidating=data["action"] == "invalidate")[row.pk]["etag"])
        receipt = StudyOperationReceipt.objects.create(actor=actor, actor_ref=attribution(actor.pk), kind=kind,
            resource_id=identifier, subject_id=subject_id, action=data["action"], request_key=data["request_key"], request_digest=digest,
            before_etag=expected, after_etag=after, before_state=before_state, after_state=after_state)
        AdminAuditEvent.objects.create(actor=actor, action="study.operated", outcome="success", target_kind="user",
            target_id=subject_id, target_key=str(receipt.request_key), reason="STUDY_SUPPORT",
            request_id=request_id, policy_version=policy.version)
        return _result(receipt)


class StudyOperationView(AdminAPIView):
    capability = "cms_study_correct"
    parser_classes = (StudyOperationParser,)

    def post(self, request, user_id):
        if request.query_params or not 0 < user_id < 2**63:
            raise CMSFailure("INVALID_INPUT", 400)
        result = operate(request.user.pk, request.cms_session.pk, user_id, request.data,
            request.headers.get("If-Match"), self.request_id)
        return Response(result, headers={"ETag": result["etag"]})
