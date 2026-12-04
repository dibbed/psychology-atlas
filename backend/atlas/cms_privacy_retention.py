"""P14 W14-02 owner-controlled privacy retention policy with live consumer execution and MFA."""
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.response import Response

from .cms_audit import REASONS, attribution, changed_fields
from .cms_models import AdminAuditEvent
from .cms_policy import CMSFailure, policy_lock, require
from .cms_privacy_models import (
    PRIVACY_RETENTION_DEFAULTS,
    PRIVACY_RETENTION_LIMITS,
    PrivacyLegalHold,
    PrivacyRestoreSuppression,
    PrivacyRetentionPolicy,
    PrivacyRetentionRevision,
)
from .cms_sessions import consume_step_up
from .cms_views import AdminAPIView, expected_version, page, payload, versioned
from .models import StudyActivity, UserNote, ConceptNote, TherapyNote

MAX_REASON = 160
POLICY_FIELDS = tuple(PRIVACY_RETENTION_LIMITS.keys())
FIELDS = (*POLICY_FIELDS, "reason", "restores_version")


def current_policy(lock=False):
    row = PrivacyRetentionPolicy.objects.select_for_update().filter(pk=1).first() if lock else PrivacyRetentionPolicy.objects.filter(pk=1).first()
    if row is not None:
        return row
    with transaction.atomic():
        row, _ = PrivacyRetentionPolicy.objects.get_or_create(pk=1, defaults=PRIVACY_RETENTION_DEFAULTS)
        return PrivacyRetentionPolicy.objects.select_for_update().get(pk=1) if lock else row


def values(row):
    return {field: getattr(row, field) for field in POLICY_FIELDS}


def consumer_impact(note_days, activity_days, suppression_days):
    now = timezone.now()
    held_subject_ids = PrivacyLegalHold.objects.filter(status="active").values_list("subject_id", flat=True)
    note_cutoff = now - timedelta(days=note_days)
    activity_cutoff = now - timedelta(days=activity_days)
    suppression_cutoff = now + timedelta(days=suppression_days)
    expired_notes = (
        UserNote.objects.filter(updated_at__lt=note_cutoff).exclude(user_id__in=held_subject_ids).count()
        + ConceptNote.objects.filter(updated_at__lt=note_cutoff).exclude(user_id__in=held_subject_ids).count()
        + TherapyNote.objects.filter(updated_at__lt=note_cutoff).exclude(user_id__in=held_subject_ids).count()
    )
    expired_activities = StudyActivity.objects.filter(occurred_at__lt=activity_cutoff).exclude(user_id__in=held_subject_ids).count()
    return {
        "expired_notes": expired_notes,
        "expired_activities": expired_activities,
        "held_accounts": PrivacyLegalHold.objects.filter(status="active").count(),
        "active_suppressions": PrivacyRestoreSuppression.objects.filter(active=True).count(),
        "next_suppression_until_preview": suppression_cutoff.isoformat(),
        "enforcement_enabled": bool(getattr(settings, "CMS_PRIVACY_RETENTION_ENFORCEMENT_ENABLED", False)),
    }


def _audit_request_uuid(value):
    if value is None:
        return uuid.uuid4()
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        return uuid.uuid5(uuid.NAMESPACE_DNS, f"psychology-atlas:{value}")


def enforce_privacy_retention(*, apply=False, batch_limit=500, actor=None, request_id=None):
    """Enforce bounded, legal-hold-safe deletion of notes and study activities beyond retention windows."""
    if type(batch_limit) is not int or not 1 <= batch_limit <= 5000:
        raise CMSFailure("INVALID_INPUT", 400)
    if apply and not getattr(settings, "CMS_PRIVACY_RETENTION_ENFORCEMENT_ENABLED", False):
        raise CMSFailure("PRIVACY_RETENTION_DISABLED", 503)

    now = timezone.now()
    note_models = (
        ("UserNote", UserNote),
        ("ConceptNote", ConceptNote),
        ("TherapyNote", TherapyNote),
    )

    with policy_lock():
        policy = current_policy(lock=True)
        held_ids = list(
            PrivacyLegalHold.objects.select_for_update().filter(status="active").values_list("subject_id", flat=True)
        )
        note_cutoff = now - timedelta(days=policy.note_retention_days)
        activity_cutoff = now - timedelta(days=policy.activity_retention_days)

        remaining = batch_limit
        counts = {"UserNote": 0, "ConceptNote": 0, "TherapyNote": 0, "StudyActivity": 0}
        for label, model in note_models:
            if remaining <= 0:
                break
            ids = list(
                model.objects.select_for_update().filter(updated_at__lt=note_cutoff)
                .exclude(user_id__in=held_ids)
                .order_by("updated_at", "pk")
                .values_list("pk", flat=True)[:remaining]
            )
            counts[label] = len(ids)
            if apply and ids:
                model.objects.filter(pk__in=ids).delete()
            remaining -= len(ids)

        if remaining > 0:
            act_ids = list(
                StudyActivity.objects.select_for_update().filter(occurred_at__lt=activity_cutoff)
                .exclude(user_id__in=held_ids)
                .order_by("occurred_at", "pk")
                .values_list("pk", flat=True)[:remaining]
            )
            counts["StudyActivity"] = len(act_ids)
            if apply and act_ids:
                StudyActivity.objects.filter(pk__in=act_ids).delete()

        if apply:
            AdminAuditEvent.objects.create(
                actor=actor,
                actor_type="user" if actor else "system",
                actor_ref=attribution(actor.pk) if actor else "",
                action="privacy.retention_applied",
                target_kind="privacy-retention",
                target_id=1,
                outcome="success",
                reason="PRIVACY_ERASURE",
                policy_version=policy.version,
                diff=["note_retention_days", "activity_retention_days"],
                request_id=_audit_request_uuid(request_id or "system:privacy_retention"),
            )
        return {
            "applied": bool(apply),
            "dry_run": not apply,
            "policy_version": policy.version,
            "batch_limit": batch_limit,
            "note_cutoff": note_cutoff.isoformat(),
            "activity_cutoff": activity_cutoff.isoformat(),
            "held_accounts": len(held_ids),
            "counts": counts,
            "total": sum(counts.values()),
        }


def snapshot(row):
    return {
        **values(row),
        "version": row.version,
        "updated_at": row.updated_at.isoformat(),
        "ceilings": {k: {"min": lo, "max": hi} for k, (lo, hi) in PRIVACY_RETENTION_LIMITS.items()},
        "consumer_summary": consumer_impact(
            row.note_retention_days,
            row.activity_retention_days,
            row.erased_suppression_days,
        ),
    }


def _validate_days(data):
    cleaned = {}
    for field, (low, high) in PRIVACY_RETENTION_LIMITS.items():
        val = data.get(field)
        if type(val) is not int or not low <= val <= high:
            raise CMSFailure("INVALID_INPUT", 400)
        cleaned[field] = val
    return cleaned


def validate_change(row, expected, data, require_reason=True):
    cleaned = _validate_days(data)
    restores = data.get("restores_version")
    reason = data.get("reason", "")
    if restores is not None and (type(restores) is not int or restores < 0):
        raise CMSFailure("INVALID_INPUT", 400)
    if require_reason and (type(reason) is not str or not 1 <= len(reason.strip()) <= MAX_REASON):
        raise CMSFailure("INVALID_INPUT", 400)
    if expected is not None and row.version != expected:
        raise CMSFailure("POLICY_CONFLICT", 409)
    if restores is not None:
        if restores == 0:
            target = PRIVACY_RETENTION_DEFAULTS
        else:
            rev = PrivacyRetentionRevision.objects.filter(version=restores).first()
            if rev is None:
                raise CMSFailure("NOT_FOUND", 404)
            target = values(rev)
        if cleaned != target:
            raise CMSFailure("INVALID_INPUT", 400)
    if cleaned == values(row):
        raise CMSFailure("INVALID_INPUT", 400)
    return {**cleaned, "reason": reason.strip() if isinstance(reason, str) else "", "restores_version": restores}


def authorize_step_up(actor, data):
    require(actor, "cms_owner")
    require(actor, "cms_settings_edit")
    if set(data) - set(FIELDS):
        raise CMSFailure("INVALID_INPUT", 400)
    row = current_policy(lock=False)
    validate_change(row, None, data, require_reason=True)


def preview_change(actor, data):
    require(actor, "cms_owner")
    require(actor, "cms_settings_edit")
    if not isinstance(data, dict) or set(data) - set(POLICY_FIELDS):
        raise CMSFailure("INVALID_INPUT", 400)
    row = current_policy(lock=False)
    cleaned = _validate_days(data)
    return {
        "valid": True,
        "version": row.version,
        "changed": cleaned != values(row),
        "current": consumer_impact(
            row.note_retention_days,
            row.activity_retention_days,
            row.erased_suppression_days,
        ),
        "proposed": consumer_impact(
            cleaned["note_retention_days"],
            cleaned["activity_retention_days"],
            cleaned["erased_suppression_days"],
        ),
    }


def _serialize_revision(row):
    return {
        "id": row.pk,
        "version": row.version,
        "previous": {
            "note_retention_days": row.previous_note_retention_days,
            "activity_retention_days": row.previous_activity_retention_days,
            "erased_suppression_days": row.previous_erased_suppression_days,
        },
        **values(row),
        "restores_version": row.restores_version,
        "actor_id": row.actor_id,
        "actor_username": row.actor.username if row.actor else "",
        "created_at": row.created_at.isoformat(),
    }


def change_retention(actor, session_id, expected, data, request_id):
    if set(data) - set(FIELDS):
        raise CMSFailure("INVALID_INPUT", 400)
    with policy_lock():
        require(actor, "cms_owner")
        require(actor, "cms_settings_edit")
        row = current_policy(lock=True)
        cleaned = validate_change(row, expected, data, require_reason=True)
        consume_step_up(session_id, actor, "privacy_retention", 1, data)
        before = values(row)
        after = {k: cleaned[k] for k in POLICY_FIELDS}
        previous_fields = {f"previous_{k}": before[k] for k in POLICY_FIELDS}
        new_version = row.version + 1
        PrivacyRetentionPolicy.objects.filter(pk=1).update(**after, version=new_version, updated_at=timezone.now())
        PrivacyRetentionRevision.objects.create(
            version=new_version,
            **previous_fields,
            **after,
            actor=actor,
            reason=cleaned["reason"],
            restores_version=cleaned["restores_version"],
        )
        AdminAuditEvent.objects.create(
            actor=actor,
            actor_ref=attribution(actor.pk),
            action="settings.privacy_retention",
            target_kind="privacy-retention",
            target_id=1,
            outcome="success",
            reason="OWNER_OPERATION" if "OWNER_OPERATION" in REASONS else "",
            policy_version=new_version,
            diff=changed_fields(before, after),
            request_id=request_id,
        )
        row.refresh_from_db()
        return row


class PrivacyRetentionView(AdminAPIView):
    capability = "cms_owner"

    def get(self, request):
        require(request.user, "cms_settings_edit")
        if set(request.query_params) - {"page", "page_size"}:
            raise CMSFailure("INVALID_QUERY", 400)
        row = current_policy(lock=False)
        qs = PrivacyRetentionRevision.objects.select_related("actor")
        meta, rows = page(request, qs)
        data = snapshot(row)
        data["history"] = {**meta, "results": [_serialize_revision(item) for item in rows]}
        return versioned(data, row.version)

    def post(self, request):
        require(request.user, "cms_settings_edit")
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        expected = expected_version(request)
        body = payload(request, set(FIELDS))
        row = change_retention(request.user, request.cms_session.pk, expected, body, self.request_id)
        qs = PrivacyRetentionRevision.objects.select_related("actor")
        meta, rows = page(request, qs)
        data = snapshot(row)
        data["history"] = {**meta, "results": [_serialize_revision(item) for item in rows]}
        return versioned(data, row.version)


class PrivacyRetentionPreviewView(AdminAPIView):
    capability = "cms_owner"

    def post(self, request):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        body = payload(request, set(POLICY_FIELDS))
        return Response(preview_change(request.user, body))
