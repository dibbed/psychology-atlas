"""Owner-controlled admission limits, never retroactive artifact restrictions."""
from django.contrib.auth.models import User

from .cms_audit import POLICY_REASONS
from .cms_models import AdminAuditEvent
from .cms_policy import CMSFailure, policy_lock, require
from .cms_sessions import consume_step_up, current_session
from .cms_settings_models import TRANSFER_LIMIT_CEILINGS, TransferLimitPolicy, TransferLimitRevision

KEYS = tuple(TRANSFER_LIMIT_CEILINGS)
FIELDS = set(KEYS) | {"reason", "expected_version", "restores_version"}


def current_limits(lock=False):
    rows = TransferLimitPolicy.objects.select_for_update() if lock else TransferLimitPolicy.objects
    return rows.filter(pk=1).first() or TransferLimitPolicy()


def values(row):
    return {key: getattr(row, key) for key in KEYS}


def snapshot(row):
    return {"version": row.version, "limits": values(row), "ceilings": dict(TRANSFER_LIMIT_CEILINGS),
            "existing_artifacts_affected": False, "accepted_jobs_affected": False}


def validate_change(row, expected, data):
    if (type(data) is not dict or set(data) - FIELDS
            or not (set(KEYS) | {"reason", "expected_version"}) <= set(data)
            or type(data["expected_version"]) is not int
            or not 0 <= data["expected_version"] < 2**63
            or type(data["reason"]) is not str or data["reason"] not in POLICY_REASONS
            or any(type(data[key]) is not int or not 1 <= data[key] <= TRANSFER_LIMIT_CEILINGS[key]
                   for key in KEYS)):
        raise CMSFailure("INVALID_POLICY", 400)
    if expected != row.version or data["expected_version"] != expected:
        raise CMSFailure("STALE_REVISION", 412)
    proposed = {key: data[key] for key in KEYS}
    if "restores_version" in data:
        version = data["restores_version"]
        if type(version) is not int or not 0 <= version < row.version:
            raise CMSFailure("INVALID_POLICY", 400)
        historical = TransferLimitRevision.objects.filter(version=version).first() if version else TransferLimitPolicy()
        if historical is None or values(historical) != proposed:
            raise CMSFailure("INVALID_POLICY", 400)
    if values(row) == proposed:
        raise CMSFailure("POLICY_UNCHANGED", 409)
    return proposed


def authorize_step_up(actor, data):
    require(actor, "cms_owner")
    require(actor, "cms_settings_edit")
    validate_change(current_limits(), data.get("expected_version") if isinstance(data, dict) else None, data)


def preview_change(actor_id, session_id, expected, data):
    with policy_lock():
        actor = User.objects.get(pk=actor_id)
        current_session(session_id, actor)
        require(actor, "cms_owner")
        require(actor, "cms_settings_edit")
        row = current_limits(lock=True)
        proposed = validate_change(row, expected, data)
        return {"current_version": row.version, "current": values(row), "proposed": proposed,
                "existing_artifacts_affected": False, "accepted_jobs_affected": False}


def change_limits(actor_id, session_id, expected, data, request_id):
    with policy_lock() as role_policy:
        actor = User.objects.get(pk=actor_id)
        current_session(session_id, actor)
        require(actor, "cms_owner")
        require(actor, "cms_settings_edit")
        row = current_limits(lock=True)
        proposed = validate_change(row, expected, data)
        consume_step_up(session_id, actor, "transfer_limits", 1, data)
        TransferLimitRevision.objects.create(version=row.version + 1, **proposed, actor=actor,
            reason=data["reason"], restores_version=data.get("restores_version"))
        AdminAuditEvent.objects.create(actor=actor, action="settings.transfer_limits", outcome="success",
            target_kind="", target_key="1", base_revision=row.version, new_revision=row.version + 1,
            diff=[key for key in KEYS if getattr(row, key) != proposed[key]],
            reason=data["reason"], policy_version=role_policy.version, request_id=request_id)
        for key, value in proposed.items():
            setattr(row, key, value)
        row.version += 1
        if row._state.adding:
            row.save(force_insert=True)
        else:
            row.save(update_fields=(*KEYS, "version"))
        return row
