"""P14 W14-02 privacy legal holds, fail-closed erasure job execution, and restore suppression."""
import hashlib
import uuid
from datetime import timedelta

from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils import timezone
from django.utils.crypto import salted_hmac
from rest_framework.response import Response

from .cms_artifacts import PRIVACY_ERASE_REQUEST_FILENAME, artifact_bytes, bounded_json, store_generated
from .cms_audit import attribution
from .cms_job_models import AdminArtifact, AdminJob
from .cms_jobs import _authority, audit as job_audit, checkpoint_job, enqueue_job, job_scope
from .cms_models import AccountSecurityState, AdminAuditEvent, RolePolicy
from .cms_policy import CMSFailure, effective_permissions, owners, policy_lock, require
from .cms_privacy import PrivacyParser, require_privacy
from .cms_account_recovery import identifier
from .cms_privacy_io import artifact_binding, encoded, make_artifact, subject_version
from .cms_privacy_models import (
    PRIVACY_HOLD_SCOPES,
    PrivacyEraseReceipt,
    PrivacyLegalHold,
    PrivacyRestoreSuppression,
)
from .cms_privacy_retention import _audit_request_uuid, current_policy
from .cms_sessions import consume_step_up, current_session, revoke_account
from .cms_views import AdminAPIView, page, payload

ERASURE_PURPOSE = "DATA_SUBJECT_ERASURE"
MANIFEST_SCHEMA = 1

PERSONAL_CHILD_DELETE_SPECS = (
    ("atlas.QuizAttemptAnswer", "attempt__user_id"),
    ("atlas.CaseAttemptEvent", "attempt__user_id"),
    ("atlas.CaseAttemptAnswer", "attempt__user_id"),
    ("atlas.StudyBlock", "plan__user_id"),
    ("atlas.StudyPlanAvailability", "plan__user_id"),
    ("atlas.StudyPlanScope", "plan__user_id"),
)

PERSONAL_DELETE_SPECS = (
    ("atlas.QuizAttempt", "user_id"),
    ("atlas.CaseAttempt", "user_id"),
    ("atlas.StudySession", "user_id"),
    ("atlas.StudyPlan", "user_id"),
    ("atlas.StudyActivity", "user_id"),
    ("atlas.UserStudySettings", "user_id"),
    ("atlas.RecommendationFeedback", "user_id"),
    ("atlas.UserProgress", "user_id"),
    ("atlas.UserConceptProgress", "user_id"),
    ("atlas.UserFlashcardProgress", "user_id"),
    ("atlas.DailyChallengeAttempt", "user_id"),
    ("atlas.CognitiveDistortionPracticeAttempt", "user_id"),
    ("atlas.Bookmark", "user_id"),
    ("atlas.ConceptBookmark", "user_id"),
    ("atlas.TherapyBookmark", "user_id"),
    ("atlas.UserNote", "user_id"),
    ("atlas.ConceptNote", "user_id"),
    ("atlas.TherapyNote", "user_id"),
)

AUTH_CHILD_DELETE_SPECS = (
    ("token_blacklist.BlacklistedToken", "token__user_id"),
    ("otp_static.StaticToken", "device__user_id"),
)

AUTH_DELETE_SPECS = (
    ("token_blacklist.OutstandingToken", "user_id"),
    ("otp_static.StaticDevice", "user_id"),
    ("otp_totp.TOTPDevice", "user_id"),
    ("atlas.AccountRecoveryChallenge", "subject_id"),
    ("atlas.AdminListPreference", "user_id"),
    ("atlas.AdminSession", "user_id"),
    ("admin.LogEntry", "user_id"),
)

PRESERVED_LINEAGE_SPECS = (
    ("atlas.AccountSecurityState", "user_id"),
    ("atlas.AccountRecoveryChallenge", "issued_by_id"),
    ("atlas.ContentRevision", "actor_id"),
    ("atlas.AdminAuditEvent", "actor_id"),
    ("atlas.ReviewPolicyRevision", "actor_id"),
    ("atlas.ReviewDeadlineRevision", "actor_id"),
    ("atlas.ReviewTask", "assignee_id"),
    ("atlas.ReviewDecision", "actor_id"),
    ("atlas.SystemNoticeRevision", "actor_id"),
    ("atlas.TransferLimitRevision", "actor_id"),
    ("atlas.GovernanceRecord", "assignee_id"),
    ("atlas.GovernanceRevision", "actor_id"),
    ("atlas.GovernanceDecision", "actor_id"),
    ("atlas.SourcePlan", "actor_id"),
    ("atlas.SourcePlanReceipt", "actor_id"),
    ("atlas.SourceHistory", "actor_id"),
    ("atlas.AdminArtifact", "owner_id"),
    ("atlas.AdminJob", "actor_id"),
    ("atlas.ResearchPromotionBinding", "actor_id"),
    ("atlas.ResearchRecordDecision", "actor_id"),
    ("atlas.CasePublicationReview", "actor_id"),
    ("atlas.CasePublicationReceipt", "actor_id"),
    ("atlas.LearningArchiveReceipt", "actor_id"),
    ("atlas.LearningEvidenceRevision", "actor_id"),
    ("atlas.StudyOperationReceipt", "actor_id"),
    ("atlas.PrivacyRetentionRevision", "actor_id"),
    ("atlas.PrivacyLegalHold", "subject_id"),
    ("atlas.PrivacyEraseReceipt", "subject_id"),
    ("atlas.PrivacyRestoreSuppression", "subject_id"),
    ("atlas.PublicationCandidateSelection", "actor_id"),
    ("atlas.PublicationApproval", "actor_id"),
    ("atlas.PublicationReceipt", "actor_id"),
    ("atlas.IncidentControlReceipt", "actor_id"),
)

CLASSIFIED_USER_RELATIONS = frozenset({
    *((label, field[:-3]) for label, field in PERSONAL_DELETE_SPECS),
    *((label, field[:-3]) for label, field in AUTH_DELETE_SPECS),
    *((label, field[:-3]) for label, field in PRESERVED_LINEAGE_SPECS),
})
CLASSIFIED_CHILD_RELATIONS = frozenset({
    *((label, lookup.split("__", 1)[0]) for label, lookup in PERSONAL_CHILD_DELETE_SPECS),
    *((label, lookup.split("__", 1)[0]) for label, lookup in AUTH_CHILD_DELETE_SPECS),
    *((label, field[:-3]) for label, field in PERSONAL_DELETE_SPECS),
    *((label, field[:-3]) for label, field in AUTH_DELETE_SPECS),
    ("atlas.StudySession", "plan"),
    ("atlas.StudySession", "primary_block"),
    ("atlas.AdminJob", "session"),
})
NON_FK_SUBJECT_DISPOSITIONS = {
    "sessions.Session": "delete_via_admin_session",
    "atlas.AdminArtifact": "revoke_personal_data_exports",
    "atlas.AdminJob": "cancel_queued_personal_exports_and_preserve_receipt_ref",
}


def verify_erasure_disposition_coverage():
    User = get_user_model()
    missing = []
    for rel in User._meta.related_objects:
        pair = (rel.related_model._meta.label, rel.field.name)
        if pair not in CLASSIFIED_USER_RELATIONS:
            missing.append(f"{pair[0]}.{pair[1]}")
    # Also audit 2-hop child relations attached to deleted personal/auth parent models
    for parent_label, _ in (*PERSONAL_DELETE_SPECS, *AUTH_DELETE_SPECS):
        parent_model = apps.get_model(parent_label)
        for rel in parent_model._meta.related_objects:
            child_label = rel.related_model._meta.label
            if (child_label, rel.field.name) not in CLASSIFIED_CHILD_RELATIONS:
                missing.append(f"{child_label}.{rel.field.name}")
    # Also verify declared non-FK subject storages resolve cleanly
    for label in NON_FK_SUBJECT_DISPOSITIONS:
        apps.get_model(label)
    return sorted(missing)


def case_digest(case_ref):
    return salted_hmac("cms-privacy-case-v1", case_ref, algorithm="sha256").hexdigest()


def subject_ref_digest(subject_id):
    return salted_hmac("cms-privacy-erased-subject-v1", str(subject_id), algorithm="sha256").hexdigest()


def identity_digest(value):
    normalized = (value or "").strip().lower()
    if not normalized:
        return ""
    return salted_hmac("cms-privacy-erased-identity-v1", normalized, algorithm="sha256").hexdigest()


def erased_username_for(subject_id):
    return "erased-" + subject_ref_digest(subject_id)[:20]


def is_user_suppressed(user):
    if user is None or not getattr(user, "pk", None):
        return False
    if PrivacyRestoreSuppression.objects.filter(subject_id=user.pk, active=True).exists():
        return True
    u_dig = identity_digest(getattr(user, "username", ""))
    e_dig = identity_digest(getattr(user, "email", ""))
    filters = Q(pk__isnull=True)
    if u_dig:
        filters |= Q(username_digest=u_dig) | Q(email_digest=u_dig)
    if e_dig:
        filters |= Q(username_digest=e_dig) | Q(email_digest=e_dig)
    return PrivacyRestoreSuppression.objects.filter(active=True).filter(filters).exists()


def is_identity_suppressed(value):
    dig = identity_digest(value)
    if not dig:
        return False
    return PrivacyRestoreSuppression.objects.filter(active=True).filter(
        Q(username_digest=dig) | Q(email_digest=dig)
    ).exists()


def active_hold_for(subject_id):
    return PrivacyLegalHold.objects.filter(subject_id=subject_id, status="active").first()


def _serialize_hold(row):
    if row is None:
        return None
    return {
        "id": str(row.pk),
        "status": row.status,
        "hold_scope": row.hold_scope,
        "case_ref_digest": row.case_ref_digest,
        "placed_by_id": row.placed_by_id,
        "placed_at": row.placed_at.isoformat(),
        "released_by_id": row.released_by_id,
        "released_at": row.released_at.isoformat() if row.released_at else None,
        "release_case_ref_digest": row.release_case_ref_digest,
    }


def _serialize_suppression(suppression):
    if suppression is None:
        return None
    return {
        "receipt_id": str(suppression.receipt_id),
        "erased_username": suppression.erased_username,
        "suppress_until": suppression.suppress_until.isoformat(),
        "active": suppression.active,
        "reconcile_count": suppression.reconcile_count,
        "last_reconciled_at": suppression.last_reconciled_at.isoformat() if suppression.last_reconciled_at else None,
    }


def hold_request(data):
    if type(data) is not dict:
        raise CMSFailure("INVALID_INPUT", 400)
    action = data.get("action")
    if action == "place":
        if set(data) != {"action", "hold_scope", "case_ref", "request_key"} or data.get("hold_scope") not in PRIVACY_HOLD_SCOPES:
            raise CMSFailure("INVALID_INPUT", 400)
        identifier(data["case_ref"])
        identifier(data["request_key"])
        return data
    if action == "release":
        if set(data) != {"action", "hold_id", "case_ref", "request_key"}:
            raise CMSFailure("INVALID_INPUT", 400)
        identifier(data["hold_id"])
        identifier(data["case_ref"])
        identifier(data["request_key"])
        return data
    raise CMSFailure("INVALID_INPUT", 400)


def erase_request(data):
    if type(data) is not dict or set(data) != {"purpose", "case_ref", "request_key"} or data.get("purpose") != ERASURE_PURPOSE:
        raise CMSFailure("INVALID_INPUT", 400)
    identifier(data["case_ref"])
    identifier(data["request_key"])
    return data


def _subject_or_404(subject_id, lock=False):
    User = get_user_model()
    qs = User.objects.select_for_update() if lock else User.objects
    row = qs.filter(pk=subject_id).first()
    if row is None:
        raise CMSFailure("NOT_FOUND", 404)
    return row


def _erasure_block_reason(actor, subject):
    if PrivacyRestoreSuppression.objects.filter(subject_id=subject.pk).exists():
        return "PRIVACY_ALREADY_ERASED"
    if actor is not None and subject.pk == actor.pk:
        return "PRIVACY_ERASE_FORBIDDEN"
    if (
        subject.is_superuser
        or owners().filter(pk=subject.pk).exists()
        or "cms_enter" in effective_permissions(subject)
    ):
        return "PRIVILEGED_ACCOUNT_PROTECTED"
    if active_hold_for(subject.pk) is not None:
        return "PRIVACY_LEGAL_HOLD_ACTIVE"
    return ""


def _disposition_counts(subject_id):
    will_delete = {}
    for spec_group in (PERSONAL_CHILD_DELETE_SPECS, PERSONAL_DELETE_SPECS, AUTH_CHILD_DELETE_SPECS, AUTH_DELETE_SPECS):
        for model_label, lookup in spec_group:
            model = apps.get_model(model_label)
            will_delete[model._meta.object_name] = (
                will_delete.get(model._meta.object_name, 0) + model.objects.filter(**{lookup: subject_id}).count()
            )
    will_preserve = {}
    for model_label, lookup in PRESERVED_LINEAGE_SPECS:
        model = apps.get_model(model_label)
        will_preserve[model._meta.object_name] = (
            will_preserve.get(model._meta.object_name, 0) + model.objects.filter(**{lookup: subject_id}).count()
        )
    return will_delete, will_preserve


def hold_state(actor, subject_id, request=None):
    require_privacy(actor, "erase")
    subject = _subject_or_404(subject_id, lock=False)
    active = active_hold_for(subject.pk)
    suppression = PrivacyRestoreSuppression.objects.select_related("receipt").filter(subject_id=subject.pk).first()
    qs = PrivacyLegalHold.objects.filter(subject_id=subject.pk)
    if request is not None:
        meta, rows = page(request, qs)
        history = {**meta, "results": [_serialize_hold(item) for item in rows]}
    else:
        history = {
            "count": qs.count(),
            "page": 1,
            "page_size": 30,
            "results": [_serialize_hold(item) for item in qs[:30]],
        }
    return {
        "subject_id": subject.pk,
        "active_hold": _serialize_hold(active),
        "erased": suppression is not None,
        "suppression": _serialize_suppression(suppression),
        "history": history,
    }


def mutate_hold(actor, session_id, subject_id, data, request_id):
    data = hold_request(data)
    action = data["action"]
    req_key = str(identifier(data["request_key"]))
    c_digest = case_digest(data["case_ref"])
    with policy_lock():
        require_privacy(actor, "erase")
        subject = _subject_or_404(subject_id, lock=True)
        if action == "place":
            existing = PrivacyLegalHold.objects.select_for_update().filter(request_key=req_key).first()
            if existing is not None:
                if (
                    existing.subject_id != subject.pk
                    or existing.hold_scope != data["hold_scope"]
                    or existing.case_ref_digest != c_digest
                ):
                    raise CMSFailure("IDEMPOTENCY_CONFLICT", 409)
                return hold_state(actor, subject.pk), False
            if PrivacyRestoreSuppression.objects.filter(subject_id=subject.pk).exists():
                raise CMSFailure("PRIVACY_ALREADY_ERASED", 409)
            if active_hold_for(subject.pk) is not None:
                raise CMSFailure("PRIVACY_LEGAL_HOLD_ACTIVE", 409)
            consume_step_up(session_id, actor, "privacy_legal_hold", subject.pk, data)
            PrivacyLegalHold.objects.create(
                subject=subject,
                status="active",
                hold_scope=data["hold_scope"],
                case_ref_digest=c_digest,
                request_key=req_key,
                placed_by=actor,
            )
            AdminAuditEvent.objects.create(
                actor=actor,
                actor_ref=attribution(actor.pk),
                target_kind="privacy-legal-hold",
                target_id=subject.pk,
                target_key=c_digest,
                action="privacy.legal_hold_placed",
                outcome="success",
                reason="PRIVACY_LEGAL_HOLD",
                diff=["legal_hold"],
                request_id=request_id,
            )
            return hold_state(actor, subject.pk), True

        hold_id = identifier(data["hold_id"])
        existing_rel = PrivacyLegalHold.objects.select_for_update().filter(release_request_key=req_key).first()
        if existing_rel is not None:
            if (
                existing_rel.pk != hold_id
                or existing_rel.subject_id != subject.pk
                or existing_rel.release_case_ref_digest != c_digest
            ):
                raise CMSFailure("IDEMPOTENCY_CONFLICT", 409)
            return hold_state(actor, subject.pk), False
        hold = PrivacyLegalHold.objects.select_for_update().filter(pk=hold_id, subject_id=subject.pk).first()
        if hold is None:
            raise CMSFailure("NOT_FOUND", 404)
        if hold.status != "active":
            raise CMSFailure("PRIVACY_LEGAL_HOLD_NOT_ACTIVE", 409)
        consume_step_up(session_id, actor, "privacy_legal_hold", subject.pk, data)
        hold.status = "released"
        hold.released_by = actor
        hold.released_at = timezone.now()
        hold.release_case_ref_digest = c_digest
        hold.release_request_key = req_key
        hold.save(update_fields=("status", "released_by", "released_at", "release_case_ref_digest", "release_request_key"))
        AdminAuditEvent.objects.create(
            actor=actor,
            actor_ref=attribution(actor.pk),
            target_kind="privacy-legal-hold",
            target_id=subject.pk,
            target_key=c_digest,
            action="privacy.legal_hold_released",
            outcome="success",
            reason="PRIVACY_LEGAL_HOLD",
            diff=["legal_hold"],
            request_id=request_id,
        )
        return hold_state(actor, subject.pk), False


def erase_preview(actor, subject_id):
    require_privacy(actor, "erase")
    subject = _subject_or_404(subject_id, lock=False)
    policy = current_policy(lock=False)
    will_delete, will_preserve = _disposition_counts(subject.pk)
    active_hold = active_hold_for(subject.pk)
    suppression = PrivacyRestoreSuppression.objects.select_related("receipt").filter(subject_id=subject.pk).first()
    protected_reason = _erasure_block_reason(actor, subject)
    return {
        "enabled": bool(getattr(settings, "CMS_PRIVACY_ERASE_ENABLED", False)),
        "subject_id": subject.pk,
        "username": subject.username,
        "is_active": subject.is_active,
        "is_staff": subject.is_staff,
        "is_superuser": subject.is_superuser,
        "legal_hold_active": active_hold is not None,
        "active_hold": _serialize_hold(active_hold),
        "erased": suppression is not None,
        "suppression": _serialize_suppression(suppression),
        "protected_reason": protected_reason,
        "retention": {
            "note_retention_days": policy.note_retention_days,
            "activity_retention_days": policy.activity_retention_days,
            "erased_suppression_days": policy.erased_suppression_days,
        },
        "will_delete": will_delete,
        "will_preserve": will_preserve,
        "deleted_total_estimate": sum(will_delete.values()),
        "preserved_total_estimate": sum(will_preserve.values()),
    }


def enqueue_erase(actor_id, session_id, subject_id, data, request_id):
    if not getattr(settings, "CMS_PRIVACY_ERASE_ENABLED", False):
        raise CMSFailure("PRIVACY_ERASE_DISABLED", 503)
    data = erase_request(data)
    key = uuid.UUID(data["request_key"])
    User = get_user_model()
    with policy_lock() as policy:
        actor = User.objects.get(pk=actor_id)
        current_session(session_id, actor)
        require_privacy(actor, "erase")
        subject = _subject_or_404(subject_id, lock=True)
        old = AdminJob.objects.filter(request_key=key).first()
        if old is not None:
            if (
                old.kind != "privacy_erase"
                or old.actor_ref != attribution(actor.pk)
                or old.artifact.resource_id != subject.pk
            ):
                raise CMSFailure("IDEMPOTENCY_CONFLICT", 409)
            old_doc = bounded_json(artifact_bytes(old.artifact), protect_assessment=False)[1]
            if (
                not isinstance(old_doc, dict)
                or old_doc.get("purpose") != data["purpose"]
                or old_doc.get("case_ref") != data["case_ref"]
                or old_doc.get("subject_id") != subject.pk
            ):
                raise CMSFailure("IDEMPOTENCY_CONFLICT", 409)
            job_scope(actor, old)
            return old
        version = subject_version(subject.pk)
        raw = encoded({"schema_version": MANIFEST_SCHEMA, "subject_id": subject.pk, "security_version": version, **data})
        checksum = hashlib.sha256(raw).hexdigest()
        block_reason = _erasure_block_reason(actor, subject)
        if block_reason:
            raise CMSFailure(block_reason, 409)
        req_id = uuid.uuid5(key, attribution(actor.pk) + ":privacy-erase-request")
        artifact = AdminArtifact.objects.select_for_update().filter(pk=req_id).first()
        if artifact is None:
            consume_step_up(session_id, actor, "privacy_erase", subject.pk, data)
            artifact = make_artifact(
                actor, req_id, raw, "privacy_request_json", subject.pk, version,
                filename=PRIVACY_ERASE_REQUEST_FILENAME,
            )
            artifact.save(force_insert=True)
            AdminAuditEvent.objects.create(
                actor=actor,
                actor_ref=attribution(actor.pk),
                target_kind="privacy-erase",
                target_id=subject.pk,
                target_key=case_digest(data["case_ref"]),
                action="privacy.erase_requested",
                outcome="success",
                reason="PRIVACY_ERASURE",
                policy_version=policy.version,
                request_id=_audit_request_uuid(request_id),
            )
        elif (
            artifact.owner_id != actor.pk
            or artifact.kind != "privacy_request_json"
            or artifact.filename != PRIVACY_ERASE_REQUEST_FILENAME
            or artifact.sha256 != checksum
        ):
            raise CMSFailure("IDEMPOTENCY_CONFLICT", 409)

    with policy_lock():
        actor = User.objects.get(pk=actor_id)
        current_session(session_id, actor)
        require_privacy(actor, "erase")
        artifact = AdminArtifact.objects.select_for_update().get(pk=req_id)
        artifact_binding(artifact)
        if artifact.state not in {"quarantine", "ready"} or artifact.expires_at <= timezone.now():
            raise CMSFailure("ARTIFACT_NOT_READY", 409)
        store_generated(artifact, raw)
        artifact.state, artifact.validation_code = "ready", "PRIVACY_ERASE_REQUEST"
        artifact.save(update_fields=["state", "validation_code"])
    return enqueue_job(actor_id, session_id, req_id, key, request_id, kind="privacy_erase")


def _erase_manifest(job):
    document = bounded_json(artifact_bytes(job.artifact), protect_assessment=False)[1]
    if (
        type(document) is not dict
        or set(document) != {"schema_version", "subject_id", "security_version", "purpose", "case_ref", "request_key"}
        or document["schema_version"] != MANIFEST_SCHEMA
        or document["subject_id"] != job.artifact.resource_id
        or str(document["security_version"]) != job.artifact.resource_version
        or document["purpose"] != ERASURE_PURPOSE
        or document["request_key"] != str(job.request_key)
    ):
        raise CMSFailure("CHECKPOINT_INTEGRITY", 409)
    identifier(document["case_ref"])
    identifier(document["request_key"])
    return document


def _wipe_user_identity(subject, erased_name):
    User = get_user_model()
    User.objects.filter(pk=subject.pk).update(
        username=erased_name,
        email="",
        first_name="",
        last_name="",
        is_active=False,
        is_staff=False,
        is_superuser=False,
    )
    subject.refresh_from_db()
    subject.set_unusable_password()
    subject.save(update_fields=("password",))
    subject.groups.clear()
    subject.user_permissions.clear()
    AccountSecurityState.objects.get_or_create(user=subject)
    revoke_account(subject)


def _delete_subject_records(subject_id, *, exclude_request_artifact_id=None, cancel_exports=True):
    from django.contrib.sessions.models import Session
    from .cms_models import AdminSession

    deleted_counts = {}
    session_keys = [
        key for key in AdminSession.objects.filter(user_id=subject_id).values_list("django_session_id", flat=True)
        if key
    ]
    if session_keys:
        sess_qs = Session.objects.filter(pk__in=session_keys)
        sess_count = sess_qs.count()
        if sess_count:
            sess_qs.delete()
        deleted_counts["Session"] = sess_count

    for spec_group in (PERSONAL_CHILD_DELETE_SPECS, PERSONAL_DELETE_SPECS, AUTH_CHILD_DELETE_SPECS, AUTH_DELETE_SPECS):
        for model_label, lookup in spec_group:
            model = apps.get_model(model_label)
            qs = model.objects.filter(**{lookup: subject_id})
            count = qs.count()
            if count:
                qs.delete()
            key = model._meta.object_name
            deleted_counts[key] = deleted_counts.get(key, 0) + count

    # Revoke any previously issued private export/request artifacts referencing the subject
    art_qs = AdminArtifact.objects.select_for_update().filter(
        domain="privacy", resource_type="personal_data", resource_id=subject_id,
    )
    if exclude_request_artifact_id is not None:
        art_qs = art_qs.exclude(pk=exclude_request_artifact_id)
    art_qs.exclude(state__in=("revoked", "expired")).update(state="revoked")
    if cancel_exports:
        AdminJob.objects.select_for_update().filter(
            kind="privacy_export", status="queued", artifact__resource_id=subject_id,
        ).update(status="cancelled", error_code="PRIVACY_ALREADY_ERASED", lease_token=None, lease_expires_at=None)
    return deleted_counts


def process_erase(job_id, token):
    if not getattr(settings, "CMS_PRIVACY_ERASE_ENABLED", False):
        raise CMSFailure("PRIVACY_ERASE_DISABLED", 503)
    outcome = {}

    def _erase_effect(job):
        if job.kind != "privacy_erase":
            raise CMSFailure("NOT_FOUND", 404)
        actor = job.actor
        if actor is None:
            raise CMSFailure("PERMISSION_DENIED", 403)
        require_privacy(actor, "erase")
        doc = _erase_manifest(job)
        subject_id = doc["subject_id"]
        subject = _subject_or_404(subject_id, lock=True)
        existing_receipt = PrivacyEraseReceipt.objects.filter(job_id=job.pk).first()
        if existing_receipt is not None:
            res = _receipt_result(existing_receipt)
            job.checkpoint = {
                **job.checkpoint,
                "complete": True,
                "input_sha256": job.artifact.sha256,
                "receipt_id": str(existing_receipt.pk),
                "result": res,
            }
            job.progress_done = job.progress_total = 1
            job.result = res
            job.status = "succeeded"
            job.error_code = ""
            job_audit(job, "job.succeeded")
            outcome["result"] = res
            return
        _authority(job, RolePolicy.objects.get(pk=1))
        block_reason = _erasure_block_reason(actor, subject)
        if block_reason:
            raise CMSFailure(block_reason, 409)

        policy = current_policy(lock=True)
        suppress_until = timezone.now() + timedelta(days=policy.erased_suppression_days)
        orig_u_dig = identity_digest(subject.username)
        orig_e_dig = identity_digest(subject.email)
        erased_name = erased_username_for(subject.pk)
        _, preserved_counts = _disposition_counts(subject.pk)

        deleted_counts = _delete_subject_records(
            subject.pk, exclude_request_artifact_id=job.artifact_id, cancel_exports=True,
        )
        _wipe_user_identity(subject, erased_name)

        receipt = PrivacyEraseReceipt.objects.create(
            subject=subject,
            subject_ref=subject_ref_digest(subject.pk),
            actor=actor,
            actor_attribution=job.actor_ref,
            request_key=str(job.request_key),
            job=job,
            request_artifact=job.artifact,
            case_ref_digest=case_digest(doc["case_ref"]),
            erased_username_digest=orig_u_dig,
            erased_email_digest=orig_e_dig,
            deleted_counts=deleted_counts,
            preserved_counts=preserved_counts,
            retention_days=policy.erased_suppression_days,
            suppress_until=suppress_until,
        )
        PrivacyRestoreSuppression.objects.create(
            subject=subject,
            subject_ref=receipt.subject_ref,
            erased_username=erased_name,
            username_digest=orig_u_dig,
            email_digest=orig_e_dig,
            receipt=receipt,
            suppress_until=suppress_until,
            active=True,
        )
        AdminAuditEvent.objects.create(
            actor=actor,
            actor_ref=job.actor_ref,
            target_kind="privacy-erase",
            target_id=subject.pk,
            target_key=receipt.case_ref_digest,
            action="privacy.erased",
            outcome="success",
            reason="PRIVACY_ERASURE",
            diff=["suppressed"],
            request_id=_audit_request_uuid(job.request_key),
        )
        res = _receipt_result(receipt)
        # Finalize durable completion atomically with erasure & receipt so security_version increment cannot fail post-effect authority.
        job.progress_done = job.progress_total = 1
        job.checkpoint = {
            **job.checkpoint,
            "complete": True,
            "input_sha256": job.artifact.sha256,
            "receipt_id": str(receipt.pk),
            "result": res,
        }
        job.result = res
        job.status = "succeeded"
        job.error_code = ""
        job_audit(job, "job.succeeded")
        outcome["result"] = res

    checkpoint_job(job_id, token, _erase_effect)
    return outcome.get("result") or {}


def _receipt_result(receipt):
    return {
        "receipt_id": str(receipt.pk),
        "deleted_total": sum(receipt.deleted_counts.values()),
        "preserved_total": sum(receipt.preserved_counts.values()),
        "suppress_until": receipt.suppress_until.isoformat(),
    }


def reconcile_erase(job):
    receipt = PrivacyEraseReceipt.objects.filter(
        job_id=job.pk, request_artifact_id=job.artifact_id, subject_id=job.artifact.resource_id,
    ).first()
    if receipt is None:
        return None
    checkpoint = job.checkpoint if isinstance(job.checkpoint, dict) else {}
    if (checkpoint.get("complete") is not True
            or checkpoint.get("input_sha256") != job.artifact.sha256
            or checkpoint.get("receipt_id") != str(receipt.pk)):
        raise CMSFailure("CHECKPOINT_INTEGRITY", 409)
    if not PrivacyRestoreSuppression.objects.filter(receipt=receipt, subject_id=receipt.subject_id).exists():
        raise CMSFailure("CHECKPOINT_INTEGRITY", 409)
    return _receipt_result(receipt)


def export_suppression_manifest():
    """Return a zero-PII cryptographic suppression manifest suitable for out-of-backup storage."""
    rows = PrivacyRestoreSuppression.objects.select_related("receipt").filter(active=True).order_by("created_at", "pk")
    return {
        "schema_version": "psychology-atlas-suppression-manifest-v1",
        "generated_at": timezone.now().isoformat(),
        "entries": [
            {
                "subject_id": row.subject_id,
                "subject_ref": row.subject_ref,
                "erased_username": row.erased_username,
                "username_digest": row.username_digest,
                "email_digest": row.email_digest,
                "suppress_until": row.suppress_until.isoformat(),
                "receipt_id": str(row.receipt_id),
                "case_ref_digest": row.receipt.case_ref_digest,
            }
            for row in rows
        ],
    }


def _subject_has_residual_records(subject_id):
    from django.contrib.sessions.models import Session
    from .cms_models import AdminSession

    for model_label, lookup in (*PERSONAL_CHILD_DELETE_SPECS, *PERSONAL_DELETE_SPECS, *AUTH_CHILD_DELETE_SPECS, *AUTH_DELETE_SPECS):
        if apps.get_model(model_label).objects.filter(**{lookup: subject_id}).exists():
            return True
    sids = [k for k in AdminSession.objects.filter(user_id=subject_id).values_list("django_session_id", flat=True) if k]
    if sids and Session.objects.filter(pk__in=sids).exists():
        return True
    return AdminArtifact.objects.filter(
        domain="privacy", resource_type="personal_data", resource_id=subject_id, kind="privacy_export_json",
    ).exclude(state__in=("revoked", "expired")).exists()


def _parse_suppression_manifest(manifest):
    if manifest is None:
        return []
    if (not isinstance(manifest, dict)
            or manifest.get("schema_version") != "psychology-atlas-suppression-manifest-v1"
            or not isinstance(manifest.get("entries"), list)):
        raise CMSFailure("INVALID_INPUT", 400)
    parsed = []
    for entry in manifest["entries"]:
        if (not isinstance(entry, dict) or type(entry.get("subject_id")) is not int
                or type(entry.get("erased_username")) is not str
                or type(entry.get("username_digest")) is not str
                or type(entry.get("email_digest")) is not str):
            raise CMSFailure("INVALID_INPUT", 400)
        parsed.append(entry)
    return parsed


def reconcile_restore_suppressions(actor=None, request_id="system:restore_reconcile", *, manifest=None):
    User = get_user_model()
    reconciled = 0
    now = timezone.now()
    audit_req_id = _audit_request_uuid(request_id)
    ext_entries = _parse_suppression_manifest(manifest)

    with policy_lock():
        db_suppressions = list(PrivacyRestoreSuppression.objects.select_for_update().filter(active=True))
        entries = [
            {
                "row": row,
                "subject_id": row.subject_id,
                "subject_ref": row.subject_ref,
                "erased_username": row.erased_username,
                "username_digest": row.username_digest,
                "email_digest": row.email_digest,
            }
            for row in db_suppressions
        ]
        known_ids = {row.subject_id for row in db_suppressions}
        for ext in ext_entries:
            if ext["subject_id"] not in known_ids:
                entries.append({
                    "row": None,
                    "subject_id": ext["subject_id"],
                    "subject_ref": ext.get("subject_ref") or subject_ref_digest(ext["subject_id"]),
                    "erased_username": ext["erased_username"],
                    "username_digest": ext["username_digest"],
                    "email_digest": ext["email_digest"],
                })

        all_users = list(User.objects.select_for_update().only("id", "username", "email", "is_active", "is_staff", "is_superuser", "password"))
        for item in entries:
            matched_users = {}
            for u in all_users:
                if u.pk == item["subject_id"]:
                    matched_users[u.pk] = u
                    continue
                if u.username.startswith("erased-") and not u.is_active:
                    continue
                u_dig = identity_digest(u.username)
                e_dig = identity_digest(u.email)
                if (item["username_digest"] and (u_dig == item["username_digest"] or e_dig == item["username_digest"])) or (
                    item["email_digest"] and (u_dig == item["email_digest"] or e_dig == item["email_digest"])
                ):
                    matched_users[u.pk] = u

            entry_reconciled = False
            for subject in matched_users.values():
                if subject.is_superuser or owners().filter(pk=subject.pk).exists() or "cms_enter" in effective_permissions(subject):
                    if subject.pk != item["subject_id"]:
                        continue
                target_username = (
                    item["erased_username"]
                    if subject.pk == item["subject_id"]
                    and not User.objects.filter(username=item["erased_username"]).exclude(pk=subject.pk).exists()
                    else erased_username_for(subject.pk)
                )
                needs_wipe = (
                    subject.is_active
                    or subject.is_staff
                    or subject.is_superuser
                    or subject.username != target_username
                    or bool(subject.email)
                    or subject.has_usable_password()
                    or subject.groups.exists()
                    or subject.user_permissions.exists()
                    or _subject_has_residual_records(subject.pk)
                )
                if not needs_wipe:
                    continue
                _delete_subject_records(subject.pk, cancel_exports=True)
                _wipe_user_identity(subject, target_username)
                AdminAuditEvent.objects.create(
                    actor=actor,
                    actor_type="user" if actor else "system",
                    actor_ref=attribution(actor.pk) if actor else "",
                    target_kind="privacy-erase",
                    target_id=subject.pk,
                    target_key=item["subject_ref"],
                    action="privacy.restore_reconciled",
                    outcome="success",
                    reason="PRIVACY_ERASURE",
                    diff=["suppressed"],
                    request_id=audit_req_id,
                )
                entry_reconciled = True
            if entry_reconciled:
                row = item["row"]
                if row is not None:
                    row.reconcile_count += 1
                    row.last_reconciled_at = now
                    row.save(update_fields=("reconcile_count", "last_reconciled_at"))
                reconciled += 1
    return reconciled


class PrivacyLegalHoldView(AdminAPIView):
    capability = "cms_privacy_erase"
    parser_classes = (PrivacyParser,)

    def get(self, request, user_id):
        if set(request.query_params) - {"page", "page_size"}:
            raise CMSFailure("INVALID_QUERY", 400)
        return Response(hold_state(request.user, user_id, request=request))

    def post(self, request, user_id):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        body = payload(request, {"action", "hold_scope", "hold_id", "case_ref", "request_key"})
        state, created = mutate_hold(request.user, request.cms_session.pk, user_id, body, self.request_id)
        return Response(state, status=201 if created else 200)


class PrivacyEraseView(AdminAPIView):
    capability = "cms_privacy_erase"
    parser_classes = (PrivacyParser,)

    def get(self, request, user_id):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        return Response(erase_preview(request.user, user_id))

    def post(self, request, user_id):
        from .cms_learning_io_views import queued
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        body = payload(request, {"purpose", "case_ref", "request_key"})
        return queued(enqueue_erase(request.user.pk, request.cms_session.pk, user_id, body, self.request_id))
