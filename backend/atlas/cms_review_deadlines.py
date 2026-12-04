"""Advisory editorial timing. Never modifies scientific validity or publication."""
from datetime import timedelta

from django.contrib.auth.models import User
from django.db.models import Count, Exists, OuterRef, Q, Subquery, Value
from django.utils import timezone

from .cms_audit import POLICY_REASONS
from .cms_content_models import ContentRevision, ContentState
from .cms_models import AdminAuditEvent
from .cms_policy import CMSFailure, policy_lock, require
from .cms_review_models import ReviewDeadlinePolicy, ReviewDeadlineRevision, ReviewTask
from .cms_sessions import consume_step_up, current_session


ACTIVE = ("submitted", "in_review")
PENDING_TASKS = ("queued", "assigned")
MIN_DAYS, MAX_DAYS, WARNING_HOURS = 1, 90, 24
FIELDS = {"days", "reason", "expected_version", "restores_version"}


def current_deadline_policy(lock=False):
    rows = ReviewDeadlinePolicy.objects
    if lock:
        rows = rows.select_for_update()
    # An absent row means explicitly disabled; reads never create settings.
    return rows.filter(pk=1).first() or ReviewDeadlinePolicy()


def policy_snapshot(policy):
    return {"days": policy.days, "version": policy.version, "min_days": MIN_DAYS,
            "max_days": MAX_DAYS, "warning_hours": WARNING_HOURS,
            "default_days": None, "scope": "editorial_queue_only",
            "scientific_policy_changed": False, "public_write": False}


def deadline_for(state, tasks, policy, now):
    result = {"policy_version": policy.version, "status": "not_applicable",
              "submitted_at": None, "due_at": None}
    if (state.current_revision is None or state.current_revision.status not in ACTIVE
            or not any(task.status in PENDING_TASKS for task in tasks)):
        return result
    if policy.days is None:
        return {**result, "status": "disabled"}
    subject = tasks[0].subject
    submitted = ContentRevision.objects.filter(state=state, sequence=subject.sequence + 1,
        base_version=subject.sequence, status="submitted").values_list("created_at", flat=True).first()
    if submitted is None:
        return {**result, "status": "unknown"}
    due = submitted + timedelta(days=policy.days)
    status = "overdue" if due <= now else ("due_soon" if due <= now + timedelta(hours=WARNING_HOURS) else "on_track")
    return {**result, "status": status, "submitted_at": submitted, "due_at": due}


def deadline_counts(days, now):
    # Same exact subject/submission relationship as deadline_for(), in one
    # aggregate query. No per-record materialization or cross-scope payloads.
    latest = ReviewTask.objects.filter(subject__state_id=OuterRef("pk")).order_by(
        "-subject__sequence").values("subject__sequence")[:1]
    states = ContentState.objects.filter(current_revision__status__in=ACTIVE).annotate(
        latest_subject_sequence=Subquery(latest))
    pending = ReviewTask.objects.filter(subject__state_id=OuterRef("pk"),
        subject__sequence=OuterRef("latest_subject_sequence"), status__in=PENDING_TASKS)
    submitted = ContentRevision.objects.filter(state_id=OuterRef("pk"),
        sequence=OuterRef("latest_subject_sequence") + Value(1),
        base_version=OuterRef("latest_subject_sequence"), status="submitted").values("created_at")[:1]
    states = states.filter(Exists(pending)).annotate(submitted_at=Subquery(submitted))
    if days is None:
        return {"active": states.count(), "overdue": 0, "due_soon": 0, "on_track": 0,
                "unknown": 0, "disabled": states.count()}
    cutoff = now - timedelta(days=days)
    warning = cutoff + timedelta(hours=WARNING_HOURS)
    return {**states.aggregate(active=Count("pk"),
        overdue=Count("pk", filter=Q(submitted_at__lte=cutoff)),
        due_soon=Count("pk", filter=Q(submitted_at__gt=cutoff, submitted_at__lte=warning)),
        on_track=Count("pk", filter=Q(submitted_at__gt=warning)),
        unknown=Count("pk", filter=Q(submitted_at__isnull=True))), "disabled": 0}


def validate_change(policy, expected, data):
    if (type(data) is not dict or set(data) - FIELDS
            or not {"days", "reason", "expected_version"} <= set(data)
            or type(data["expected_version"]) is not int
            or not 0 <= data["expected_version"] < 2**63
            or (data["days"] is not None and
                (type(data["days"]) is not int or not MIN_DAYS <= data["days"] <= MAX_DAYS))
            or type(data["reason"]) is not str or data["reason"] not in POLICY_REASONS):
        raise CMSFailure("INVALID_POLICY", 400)
    if expected != policy.version or data["expected_version"] != expected:
        raise CMSFailure("STALE_REVISION", 412)
    if "restores_version" in data:
        version = data["restores_version"]
        if type(version) is not int or not 0 <= version < policy.version:
            raise CMSFailure("INVALID_POLICY", 400)
        historical = ReviewDeadlineRevision.objects.filter(version=version).first() if version else None
        if (version and historical is None) or data["days"] != (historical.days if historical else None):
            raise CMSFailure("INVALID_POLICY", 400)
    if data["days"] == policy.days:
        raise CMSFailure("POLICY_UNCHANGED", 409)


def authorize_step_up(actor, data):
    require(actor, "cms_owner")
    require(actor, "cms_settings_edit")
    validate_change(current_deadline_policy(), data.get("expected_version"), data)


def preview_change(actor_id, session_id, expected, data):
    with policy_lock():
        actor = User.objects.get(pk=actor_id)
        current_session(session_id, actor)
        require(actor, "cms_owner")
        require(actor, "cms_settings_edit")
        policy = current_deadline_policy(lock=True)
        validate_change(policy, expected, data)
        now = timezone.now()
        return {"current_version": policy.version, "as_of": now,
                "current": deadline_counts(policy.days, now),
                "proposed": deadline_counts(data["days"], now),
                "scientific_policy_changed": False, "public_write": False}


def change_deadline_policy(actor_id, session_id, expected, data, request_id):
    with policy_lock() as role_policy:
        actor = User.objects.get(pk=actor_id)
        current_session(session_id, actor)
        require(actor, "cms_owner")
        require(actor, "cms_settings_edit")
        policy = current_deadline_policy(lock=True)
        validate_change(policy, expected, data)
        consume_step_up(session_id, actor, "review_deadline_policy", 1, data)
        ReviewDeadlineRevision.objects.create(version=policy.version + 1,
            previous_days=policy.days, days=data["days"], actor=actor,
            reason=data["reason"], restores_version=data.get("restores_version"))
        AdminAuditEvent.objects.create(actor=actor, action="review.deadline_policy", outcome="success",
            target_kind="", target_key="1", base_revision=policy.version, new_revision=policy.version + 1,
            diff=["days"], reason=data["reason"], policy_version=role_policy.version, request_id=request_id)
        policy.days, policy.version = data["days"], policy.version + 1
        if policy._state.adding:
            policy.save(force_insert=True)
        else:
            policy.save(update_fields=("days", "version"))
        return policy
