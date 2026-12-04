"""Operational gates use the existing global policy transaction/lock."""
import uuid

from django.contrib.auth import get_user_model

from .cms_audit import attribution
from .cms_content import digest
from .cms_incident_models import IncidentControlReceipt
from .cms_models import AdminAuditEvent
from .cms_policy import CMSFailure, policy_lock, require
from .cms_sessions import consume_step_up, current_session


IMPORT_KINDS = frozenset({"research_intake", "learning_import"})
ACTIONS = frozenset({"pause_import", "resume_import", "pause_publication", "resume_publication", "invalidate_graph"})
REASONS = frozenset({"INCIDENT_SAFETY", "INCIDENT_INTEGRITY", "INCIDENT_MAINTENANCE"})


def snapshot():
    row = IncidentControlReceipt.objects.order_by("-version").first()
    return {"version": row.version if row else 0,
            "import_paused": row.import_paused if row else False,
            "publication_paused": row.publication_paused if row else False}


def require_publication_open():
    if snapshot()["publication_paused"]:
        raise CMSFailure("PUBLICATION_PAUSED", 409)


def import_paused(kind):
    return kind in IMPORT_KINDS and snapshot()["import_paused"]


def control_request(data):
    if (type(data) is not dict or set(data) != {"action", "reason", "request_key", "version"}
            or type(data["action"]) is not str or data["action"] not in ACTIONS
            or type(data["reason"]) is not str or data["reason"] not in REASONS
            or type(data["version"]) is not int or not 0 <= data["version"] < 2**63-1
            or type(data["request_key"]) is not str):
        raise CMSFailure("INVALID_INPUT", 400)
    try:
        key = uuid.UUID(data["request_key"])
    except (ValueError, AttributeError):
        raise CMSFailure("INVALID_IDEMPOTENCY_KEY", 400)
    if str(key) != data["request_key"]:
        raise CMSFailure("INVALID_IDEMPOTENCY_KEY", 400)
    return key


def authorize_control(actor, data):
    control_request(data)
    require(actor, "cms_owner")
    if data["action"].endswith("_import"):
        require(actor, "cms_emergency_lock_import")


def receipt_data(row, replayed):
    return {"id": row.pk, "version": row.version, "action": row.action, "reason": row.reason,
            "import_paused": row.import_paused, "publication_paused": row.publication_paused,
            "graph_generation": row.graph_generation or None, "created_at": row.created_at.isoformat(),
            "replayed": replayed}


def apply_control(actor_id, session_id, data, expected, request_id):
    key = control_request(data)
    if expected != data["version"]:
        raise CMSFailure("STALE_REVISION", 412)
    with policy_lock() as policy:
        actor = get_user_model().objects.get(pk=actor_id)
        current_session(session_id, actor)
        authorize_control(actor, data)
        fingerprint = digest(data)
        old = IncidentControlReceipt.objects.filter(request_key=key).first()
        if old:
            if old.actor_id != actor.pk or old.request_digest != fingerprint:
                raise CMSFailure("IDEMPOTENCY_CONFLICT", 409)
            return receipt_data(old, True)
        before = snapshot()
        if before["version"] != expected:
            raise CMSFailure("STALE_REVISION", 412)
        after = dict(before)
        action = data["action"]
        generation = ""
        if action != "invalidate_graph":
            name = "import_paused" if action.endswith("_import") else "publication_paused"
            after[name] = action.startswith("pause_")
            if after[name] == before[name]:
                raise CMSFailure("NO_CHANGE", 409)
        consume_step_up(session_id, actor, "operations_control", 1, data)
        if action == "invalidate_graph":
            from .signals import invalidate_graph_caches
            from .cms_public_cache import graph_generation
            invalidate_graph_caches()
            generation = graph_generation()
        row = IncidentControlReceipt.objects.create(version=expected+1, request_key=key,
            actor=actor, actor_ref=attribution(actor.pk), action=action, reason=data["reason"],
            request_digest=fingerprint, import_paused=after["import_paused"],
            publication_paused=after["publication_paused"], graph_generation=generation)
        AdminAuditEvent.objects.create(actor=actor, action="operations.control", outcome="success",
            target_kind="incident-control", target_key=str(key), base_revision=expected,
            new_revision=row.version, reason=data["reason"], request_id=request_id, policy_version=policy.version)
        return receipt_data(row, False)
