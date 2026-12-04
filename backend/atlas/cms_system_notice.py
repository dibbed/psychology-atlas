"""Owner-managed notice only; never toggles service or publication state."""
from django.contrib.auth.models import User

from .cms_audit import POLICY_REASONS
from .cms_models import AdminAuditEvent
from .cms_policy import CMSFailure, policy_lock, require
from .cms_sessions import consume_step_up, current_session
from .cms_settings_models import MAX_NOTICE_LENGTH, NOTICE_KINDS, SystemNotice, SystemNoticeRevision


FIELDS = {"kind", "message", "reason", "expected_version", "restores_version"}


def current_notice(lock=False):
    rows = SystemNotice.objects.select_for_update() if lock else SystemNotice.objects
    return rows.filter(pk=1).first() or SystemNotice()


def public_data(notice):
    return {"kind": notice.kind, "message": notice.message}


def snapshot(notice):
    return {**public_data(notice), "version": notice.version,
            "max_message_length": MAX_NOTICE_LENGTH, "scope": "public_shell",
            "service_state_changed": False}


def validate_change(notice, expected, data):
    if (type(data) is not dict or set(data) - FIELDS
            or not {"kind", "message", "reason", "expected_version"} <= set(data)
            or type(data["expected_version"]) is not int
            or not 0 <= data["expected_version"] < 2**63
            or type(data["kind"]) is not str or data["kind"] not in dict(NOTICE_KINDS)
            or type(data["message"]) is not str
            or len(data["message"]) > MAX_NOTICE_LENGTH
            or data["message"] != data["message"].strip()
            or any(ord(c) < 32 or 127 <= ord(c) < 160 for c in data["message"])
            or (data["kind"] == "none") != (data["message"] == "")
            or type(data["reason"]) is not str or data["reason"] not in POLICY_REASONS):
        raise CMSFailure("INVALID_POLICY", 400)
    if expected != notice.version or data["expected_version"] != expected:
        raise CMSFailure("STALE_REVISION", 412)
    if "restores_version" in data:
        version = data["restores_version"]
        if type(version) is not int or not 0 <= version < notice.version:
            raise CMSFailure("INVALID_POLICY", 400)
        historical = SystemNoticeRevision.objects.filter(version=version).first() if version else SystemNotice()
        if historical is None or public_data(historical) != {key: data[key] for key in ("kind", "message")}:
            raise CMSFailure("INVALID_POLICY", 400)
    if public_data(notice) == {key: data[key] for key in ("kind", "message")}:
        raise CMSFailure("POLICY_UNCHANGED", 409)


def authorize_step_up(actor, data):
    require(actor, "cms_owner")
    require(actor, "cms_settings_edit")
    validate_change(current_notice(), data.get("expected_version") if isinstance(data, dict) else None, data)


def preview_change(actor_id, session_id, expected, data):
    with policy_lock():
        actor = User.objects.get(pk=actor_id)
        current_session(session_id, actor)
        require(actor, "cms_owner")
        require(actor, "cms_settings_edit")
        notice = current_notice(lock=True)
        validate_change(notice, expected, data)
        return {"current_version": notice.version, "current": public_data(notice),
                "proposed": {key: data[key] for key in ("kind", "message")},
                "public_write": False, "service_state_changed": False}


def change_notice(actor_id, session_id, expected, data, request_id):
    with policy_lock() as role_policy:
        actor = User.objects.get(pk=actor_id)
        current_session(session_id, actor)
        require(actor, "cms_owner")
        require(actor, "cms_settings_edit")
        notice = current_notice(lock=True)
        validate_change(notice, expected, data)
        consume_step_up(session_id, actor, "system_notice", 1, data)
        SystemNoticeRevision.objects.create(version=notice.version + 1,
            previous_kind=notice.kind, previous_message=notice.message,
            kind=data["kind"], message=data["message"], actor=actor,
            reason=data["reason"], restores_version=data.get("restores_version"))
        AdminAuditEvent.objects.create(actor=actor, action="settings.system_notice", outcome="success",
            target_kind="", target_key="1", base_revision=notice.version, new_revision=notice.version + 1,
            diff=[key for key in ("kind", "message") if getattr(notice, key) != data[key]],
            reason=data["reason"], policy_version=role_policy.version, request_id=request_id)
        notice.kind, notice.message, notice.version = data["kind"], data["message"], notice.version + 1
        if notice._state.adding:
            notice.save(force_insert=True)
        else:
            notice.save(update_fields=("kind", "message", "version"))
        return notice
