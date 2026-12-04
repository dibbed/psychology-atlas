"""Target-bound editorial release approvals and atomic publication receipts."""
import re

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ObjectDoesNotExist, ValidationError as ModelValidationError
from django.db import IntegrityError, connection
from django.db.models import F
from rest_framework.exceptions import ValidationError

from .brain_publication import source_is_resolved
from .cms_audit import attribution
from . import cms_brain_publication as brain_adapter
from . import cms_assessment_publication as assessment_adapter
from .cms_content import canonical_snapshot, digest, scoped_states
from .cms_content_models import ContentState
from .cms_domains import DOMAIN_SPECS, _candidate, validate_snapshot
from .cms_dsm_publication import activation_snapshot
from .cms_governance import (
    REVISION_RIGHTS_TYPES, resource_binding, rights_eligibility, source_snapshot,
)
from .cms_governance_models import GovernanceDecision
from .cms_models import AdminAuditEvent
from .cms_policy import CMSFailure, effective_permissions, policy_lock, require
from .cms_publication_attestations import _review_subject_authors
from .cms_publication_manifest import _validated_manifest
from .cms_publication_plan_models import PublicationApproval, PublicationFrozenManifest, PublicationReceipt
from .cms_publication_selection import MAX_RIGHTS_SOURCES, _resolve, _uuid
from .cms_review import approval_eligibility, current_policy, latest_tasks
from .cms_sessions import consume_step_up, current_session
from .dsm_import import dsm_search_text
from .models import DSMCorpus, ScientificReviewStatus, SourceReference, lock_brain_curation


STEP_UP_ACTIONS = {"publication_approve": "approve", "publication_revoke": "revoke", "publication_apply": "apply",
                   "publication_withdraw": "withdraw", "publication_emergency_withdraw": "emergency_withdraw"}
WITHDRAWALS = {"withdraw", "emergency_withdraw"}
WITHDRAWAL_REASONS = {"PUBLICATION_SAFETY", "PUBLICATION_RIGHTS", "PUBLICATION_INTEGRITY"}
DOMAINS = frozenset((*REVISION_RIGHTS_TYPES, "learning"))
DSM_ROWS = {"dsm-record", "dsm-record-relation"}
REVIEWED_ADAPTERS = {"brain": brain_adapter, "assessment": assessment_adapter}
_DIGEST = re.compile(r"[0-9a-f]{64}")
_TARGET = re.compile(r"[a-z0-9][a-z0-9-]{0,79}")


def _request(data):
    if (type(data) is not dict or set(data) != {"request_key", "manifest_digest", "target"}
            or type(data["manifest_digest"]) is not str or not _DIGEST.fullmatch(data["manifest_digest"])
            or type(data["target"]) is not str or not _TARGET.fullmatch(data["target"])):
        raise CMSFailure("INVALID_INPUT", 400)
    return _uuid(data["request_key"])


def _withdraw_request(data):
    if (type(data) is not dict or set(data) != {"request_key", "manifest_digest", "target", "receipt_id", "reason"}
            or type(data["receipt_id"]) is not int or data["receipt_id"] < 1
            or type(data["reason"]) is not str or data["reason"] not in WITHDRAWAL_REASONS):
        raise CMSFailure("INVALID_INPUT", 400)
    return _request({key: data[key] for key in ("request_key", "manifest_digest", "target")})


def _target(value):
    configured = settings.CMS_PUBLICATION_TARGET
    if not _TARGET.fullmatch(configured):
        raise CMSFailure("PUBLICATION_TARGET_UNCONFIGURED", 503)
    if value != configured:
        raise CMSFailure("PUBLICATION_TARGET_MISMATCH", 409)


def _plan(actor, session_id, plan_id, ability):
    current_session(session_id, actor)
    plan = PublicationFrozenManifest.objects.select_for_update().select_related(
        "dossier__selection",
    ).filter(pk=plan_id, dossier__selection__domain__in=DOMAINS).first()
    if plan is None:
        raise CMSFailure("NOT_FOUND", 404)
    domain = plan.dossier.selection.domain
    require(actor, f"cms_{domain}_view")
    require(actor, f"cms_publication_{ability}_{domain}")
    if domain == "learning":
        require(actor, "cms_learning_preview")
        return _validated_manifest(plan)
    if scoped_states(actor, ContentState.objects.filter(
            pk__in=[item["resource_id"] for item in _validated_manifest(plan).manifest["actions"]]
    )).count() != plan.manifest["item_count"]:
        raise CMSFailure("NOT_FOUND", 404)
    from .cms_research_promotion import check_bound_access
    for item in plan.dossier.selection.selection["items"]:
        promotion = item.get("live_dependencies", {}).get("research_promotion")
        if promotion is not None:
            check_bound_access(actor, promotion)
    return plan


def authorize_step_up(actor, session_id, plan_id, operation, data):
    (_withdraw_request if operation in WITHDRAWALS else _request)(data)
    _target(data["target"])
    if operation in WITHDRAWALS:
        plan = _withdraw_plan(actor, session_id, plan_id, operation)
    else:
        plan = _plan(actor, session_id, plan_id, "apply" if operation == "apply" else "approve")
    if data["manifest_digest"] != plan.manifest_digest:
        raise CMSFailure("MANIFEST_STALE", 412)


def _withdraw_plan(actor, session_id, plan_id, operation):
    plan = _plan(actor, session_id, plan_id, "withdraw")
    if operation == "emergency_withdraw":
        require(actor, "cms_owner")
        require(actor, "cms_emergency_withdraw")
    return plan


def _eligible_reviewer(actor, plan, policy):
    if actor.pk in _review_subject_authors(plan):
        if policy.mode == "two_person":
            raise CMSFailure("TWO_PERSON_REQUIRED", 409)
        require(actor, "cms_owner")


def _rights_evidence(domain, revision_id, materials):
    return _scoped_rights_evidence(REVISION_RIGHTS_TYPES[domain], revision_id, materials)


def _scoped_rights_evidence(resource, revision_id, materials):
    version = resource_binding(resource, revision_id, lock=True)["resource_version"]
    decision_ids = []
    for material in materials:
        gate = rights_eligibility(resource, revision_id, version, material, "public_display", lock=True)
        if not gate["permitted"]:
            raise CMSFailure("PUBLICATION_RIGHTS_REQUIRED", 409)
        for record_id in gate["record_ids"]:
            decision = GovernanceDecision.objects.filter(
                record_id=record_id, outcome__in=("approve", "revoked"),
            ).order_by("-id").first()
            if decision is None or decision.outcome != "approve":
                raise CMSFailure("PUBLICATION_RIGHTS_REQUIRED", 409)
            decision_ids.append(decision.pk)
    return sorted(decision_ids)


def _materials(kind, obj):
    fields = [obj._meta.get_field(name) for name in DOMAIN_SPECS[kind]["serializer"].Meta.fields]
    materials = ["metadata"]
    if any(field.get_internal_type() in {"TextField", "JSONField"} and getattr(obj, field.attname)
           for field in fields):
        materials.append("text")
    if getattr(obj, "language", "") == "fa" or any(
            field.name.endswith("_fa") and getattr(obj, field.attname) for field in fields):
        materials.append("translation")
    return materials


def _check_items(actor, plan, role_version, review_policy):
    lock_brain_curation(connection.alias)
    if (plan.manifest["policy_version"] != role_version or plan.manifest["review_policy"] !=
            {"version": review_policy.version, "mode": review_policy.mode}):
        raise CMSFailure("PUBLICATION_POLICY_STALE", 409)
    domain = plan.manifest["domain"]
    require(actor, "cms_source_view")
    if domain == "learning":
        from .cms_learning_publication import check_items
        return check_items(actor, plan)
    rights_budget = {"remaining": MAX_RIGHTS_SOURCES}
    evidence = []
    items = []
    for action, bound in zip(plan.manifest["actions"], plan.dossier.selection.selection["items"]):
        current = _resolve(
            actor, domain, {**action, "expected_digest": action["fingerprint"]}, enforce_digest=False,
            include_editorial_review=True, include_rights=True, rights_budget=rights_budget,
        )
        if current != bound or current["live_dependencies"]["issues"]:
            raise CMSFailure("PUBLICATION_MANIFEST_STALE", 409)
        state = ContentState.objects.select_for_update(of=("self",)).select_related("current_revision").get(
            pk=action["resource_id"],
        )
        model = DOMAIN_SPECS[state.kind]["model"]
        obj = model.objects.select_for_update().get(pk=state.canonical_pk) if state.canonical_pk else None
        if not approval_eligibility(state, obj, lock=True)["eligible"]:
            raise CMSFailure("SCIENTIFIC_APPROVAL_REQUIRED", 409)
        tasks = latest_tasks(state)
        source_ids = sorted({item["source_id"] for task in tasks for item in task.evidence})
        sources = source_snapshot(source_ids, lock=True)
        if (not source_ids or sources["missing_source_ids"] or sources["unavailable_source_ids"] or
                not all(source_is_resolved(row) for row in SourceReference.objects.filter(pk__in=source_ids))):
            raise CMSFailure("SOURCE_UNAVAILABLE", 409)
        try:
            payload = validate_snapshot(state.kind, state.current_revision.payload, obj)
            candidate = _candidate(state.kind, payload, obj)
            if obj is None:
                candidate.full_clean()
        except (ValidationError, ModelValidationError, ObjectDoesNotExist) as exc:
            raise CMSFailure("PUBLICATION_CONTENT_INVALID", 409) from exc
        expected_action = "archive" if state.current_revision.intent == "archive" else "update" if obj else "create"
        if state.kind == "dsm-corpus" and expected_action != "archive":
            if (obj is None or (obj.is_active and state.publication != ContentState.Publication.WITHDRAWN)
                    or plan.manifest["item_count"] != 1):
                raise CMSFailure("DSM_STAGED_CORPUS_REQUIRED", 409)
            if any(getattr(obj, name) != getattr(candidate, name) for name in payload):
                raise CMSFailure("DSM_STAGED_METADATA_MISMATCH", 409)
            activation = activation_snapshot(obj.pk)
            if action.get("activation", {}).get("digest") != digest(activation):
                raise CMSFailure("DSM_ACTIVATION_STALE", 409)
            source_task = next(task for task in tasks if task.review_type == "source")
            bindings = [(item["locator"].removeprefix("dsm-source:"), item["source_id"]) for item in source_task.evidence
                        if item["locator"].startswith("dsm-source:")]
            if len(dict(bindings)) != len(bindings) or dict(bindings).keys() != set(activation["inventory"]["source_keys"]):
                raise CMSFailure("DSM_SOURCE_MAPPING_REQUIRED", 409)
            expected_action = "activate"
        elif expected_action == "update" and state.publication == ContentState.Publication.WITHDRAWN:
            expected_action = "restore"
        if state.kind in DSM_ROWS and expected_action != "archive":
            if expected_action == "restore":
                if any(getattr(obj, name) != getattr(candidate, name) for name in payload):
                    raise CMSFailure("DSM_PUBLISHED_VERSION_IMMUTABLE", 409)
            else:
                corpus_id = candidate.corpus_id if state.kind == "dsm-record" else candidate.source.corpus_id
                previous_corpus_id = ((obj.corpus_id if state.kind == "dsm-record" else obj.source.corpus_id)
                                      if obj is not None else corpus_id)
                if ContentState.objects.filter(kind="dsm-corpus", canonical_pk__in=(corpus_id, previous_corpus_id),
                                               publication_receipt__isnull=False).exists():
                    raise CMSFailure("DSM_PUBLISHED_VERSION_IMMUTABLE", 409)
        if action["action"] != expected_action:
            raise CMSFailure("PUBLICATION_ACTION_MISMATCH", 409)
        materials = ["metadata", "text", "translation"] if expected_action == "activate" else _materials(state.kind, candidate)
        rights = _rights_evidence(domain, state.current_revision_id, materials)
        evidence.append({
            "revision": state.current_revision_id, "source_ids": source_ids, "sources": sources["source_digest"],
            "materials": materials, "rights": rights,
        })
        promotion = current["live_dependencies"].get("research_promotion")
        if promotion is not None:
            require(actor, "cms_research_promote")
            evidence[-1]["research_promotion"] = promotion
        if expected_action == "activate":
            evidence[-1]["activation"] = {"corpus_id": obj.pk, "source_bindings": dict(bindings), **activation}
        if domain in REVIEWED_ADAPTERS:
            evidence[-1][domain + "_source_ids"] = REVIEWED_ADAPTERS[domain].source_bindings(candidate, obj, tasks, expected_action)
        items.append((state, obj, candidate, payload, expected_action))
    return items, evidence


def _authority(row, plan, review_policy):
    if row is None or row.outcome != "approved":
        raise CMSFailure("PUBLICATION_APPROVAL_REQUIRED", 409)
    actor = row.actor
    domain = plan.manifest["domain"]
    if not {f"cms_publication_approve_{domain}", f"cms_{domain}_view", "cms_source_view", "cms_enter"} <= effective_permissions(actor):
        raise CMSFailure("PUBLICATION_APPROVER_UNAVAILABLE", 409)
    _eligible_reviewer(actor, plan, review_policy)
    for item in row.evidence:
        if "research_promotion" in item:
            from .cms_research_promotion import check_bound_access
            require(actor, "cms_research_promote")
            check_bound_access(actor, item["research_promotion"])


def publication_receipt_current(receipt_id):
    """Recheck committed evidence independently of subsequent private drafts."""
    with policy_lock():
        receipt = PublicationReceipt.objects.select_related("approval__actor", "plan__dossier__selection").get(pk=receipt_id)
        approval = receipt.approval
        domain = receipt.plan.dossier.selection.domain
        if (approval.outcome != "approved" or approval.plan_id != receipt.plan_id
                or approval.target != settings.CMS_PUBLICATION_TARGET
                or approval.manifest_digest != receipt.plan.manifest_digest
                or not {"cms_enter", f"cms_publication_approve_{domain}", f"cms_{domain}_view", "cms_source_view"}
                <= effective_permissions(approval.actor)
                or receipt.plan.approvals.filter(target=approval.target, id__gt=approval.pk, outcome="revoked").exists()):
            return False
        try:
            if domain == "learning":
                from .cms_learning_publication import receipt_current
                return receipt_current(receipt)
            for item in approval.evidence:
                sources = source_snapshot(item["source_ids"], lock=True)
                if (sources["source_digest"] != item["sources"] or sources["unavailable_source_ids"]
                        or _rights_evidence(domain, item["revision"], item["materials"]) != item["rights"]):
                    return False
        except CMSFailure:
            return False
        return bool(approval.evidence)


def _audit(actor, action, plan, request_id, policy, reason="CONTENT_UPDATE"):
    AdminAuditEvent.objects.create(actor=actor, action=action, outcome="success",
        target_kind="publication-frozen-manifest", target_key=str(plan.pk), request_id=request_id,
        reason=reason, policy_version=policy.version)


def _receipt_data(row, recovered=False):
    return {"id": row.pk, "plan_id": str(row.plan_id), "target": row.approval.target,
            "manifest_digest": row.approval.manifest_digest, "effects": row.effects,
            "request_key": str(row.request_key),
            "recovered": recovered}


def _approval_data(row, recovered=False):
    return {"id": row.pk, "target": row.target, "manifest_digest": row.manifest_digest,
            "outcome": row.outcome, "request_key": str(row.request_key), "recovered": recovered,
            "supersedes_receipt_id": row.supersedes_receipt_id, "withdrawal_reason": row.withdrawal_reason,
            "emergency": row.emergency}


def publication_status(actor_id, session_id, plan_id):
    with policy_lock():
        actor = get_user_model().objects.get(pk=actor_id)
        plan = _plan(actor, session_id, plan_id, "verify")
        target = settings.CMS_PUBLICATION_TARGET
        approval = plan.approvals.filter(target=target).order_by("-id").first()
        receipt = PublicationReceipt.objects.filter(plan=plan).select_related("approval").first()
        return {"target": target, "manifest_digest": plan.manifest_digest, "domain": plan.manifest["domain"],
                "actions": [{key: item[key] for key in ("kind", "resource_id", "revision_id", "action", "changed_public_fields")}
                            for item in plan.manifest["actions"]],
                "approval": _approval_data(approval) if approval else None,
                "receipt": _receipt_data(receipt) if receipt else None}


def publication_decision(actor_id, session_id, plan_id, operation, data, request_id):
    key = _request(data)
    _target(data["target"])
    with policy_lock() as role_policy:
        actor = get_user_model().objects.get(pk=actor_id)
        plan = _plan(actor, session_id, plan_id, "approve")
        if data["manifest_digest"] != plan.manifest_digest:
            raise CMSFailure("MANIFEST_STALE", 412)
        outcome = "approved" if operation == "approve" else "revoked"
        old = PublicationApproval.objects.filter(request_key=key).first()
        if old:
            if ((old.plan_id, old.actor_id, old.target, old.outcome) != (plan.pk, actor.pk, data["target"], outcome)
                    or old.supersedes_receipt_id is not None):
                raise CMSFailure("IDEMPOTENCY_CONFLICT", 409)
            return _approval_data(old, True), False
        latest = plan.approvals.filter(target=data["target"]).order_by("-id").first()
        policy = current_policy()
        _eligible_reviewer(actor, plan, policy)
        if operation == "approve":
            if PublicationReceipt.objects.filter(plan=plan).exists():
                raise CMSFailure("PUBLICATION_ALREADY_APPLIED", 409)
            _, evidence = _check_items(actor, plan, role_policy.version, policy)
        else:
            if latest is None or latest.outcome != "approved":
                raise CMSFailure("PUBLICATION_APPROVAL_REQUIRED", 409)
            evidence = latest.evidence
        consume_step_up(session_id, actor, "publication_" + operation, str(plan.pk), data)
        approval = PublicationApproval.objects.create(
            plan=plan, request_key=key, target=data["target"], manifest_digest=plan.manifest_digest,
            outcome=outcome, evidence=evidence, actor=actor, actor_ref=attribution(actor.pk),
        )
        if operation == "revoke":
            ContentState.objects.filter(publication_receipt__approval=latest).update(
                publication=ContentState.Publication.WITHDRAWN, version=F("version") + 1,
            )
        _audit(actor, "publication.approved" if operation == "approve" else "publication.approval_revoked",
               plan, request_id, role_policy)
        return _approval_data(approval), True


def withdraw_publication(actor_id, session_id, plan_id, operation, data, request_id):
    """Stop visibility of one exact applied receipt, without rewriting content."""
    key = _withdraw_request(data)
    _target(data["target"])
    emergency = operation == "emergency_withdraw"
    with policy_lock() as role_policy:
        actor = get_user_model().objects.get(pk=actor_id)
        plan = _withdraw_plan(actor, session_id, plan_id, operation)
        if data["manifest_digest"] != plan.manifest_digest:
            raise CMSFailure("MANIFEST_STALE", 412)
        old = PublicationApproval.objects.filter(request_key=key).first()
        if old:
            if (old.plan_id, old.actor_id, old.target, old.outcome, old.supersedes_receipt_id,
                    old.withdrawal_reason, old.emergency) != (plan.pk, actor.pk, data["target"],
                    "revoked", data["receipt_id"], data["reason"], emergency):
                raise CMSFailure("IDEMPOTENCY_CONFLICT", 409)
            return _approval_data(old, True), False
        receipt = PublicationReceipt.objects.select_related("approval").filter(
            pk=data["receipt_id"], plan=plan, approval__target=data["target"]).first()
        if receipt is None:
            raise CMSFailure("PUBLICATION_RECEIPT_MISMATCH", 409)
        latest = plan.approvals.filter(target=data["target"]).order_by("-id").first()
        if latest is None or latest.pk != receipt.approval_id or latest.outcome != "approved":
            raise CMSFailure("PUBLICATION_ALREADY_WITHDRAWN", 409)
        consume_step_up(session_id, actor, "publication_" + operation, str(plan.pk), data)
        row = PublicationApproval.objects.create(
            plan=plan, request_key=key, target=data["target"], manifest_digest=plan.manifest_digest,
            outcome="revoked", evidence=receipt.approval.evidence, actor=actor, actor_ref=attribution(actor.pk),
            supersedes_receipt=receipt, withdrawal_reason=data["reason"], emergency=emergency,
        )
        # Only states still bound to this receipt are affected; later publications are untouched.
        ContentState.objects.filter(publication_receipt=receipt).update(
            publication=ContentState.Publication.WITHDRAWN, version=F("version") + 1,
        )
        _audit(actor, "publication.emergency_withdrawn" if emergency else "publication.withdrawn",
               plan, request_id, role_policy, reason=data["reason"])
        return _approval_data(row), True


def _write_item(state, obj, candidate, payload, action, evidence=None):
    model = type(candidate)
    previous_digest = state.canonical_digest
    switched_off = []
    state.publication = (ContentState.Publication.WITHDRAWN if action == "archive"
                         else ContentState.Publication.CURRENT)
    if action == "activate":
        for previous in DSMCorpus.objects.filter(is_active=True).exclude(pk=obj.pk).order_by("pk"):
            before = digest(canonical_snapshot("dsm-corpus", previous))
            previous.is_active = False
            previous.save(update_fields=["is_active", "updated_at"])
            after = digest(canonical_snapshot("dsm-corpus", previous))
            ContentState.objects.filter(kind="dsm-corpus", canonical_pk=previous.pk).update(
                publication=ContentState.Publication.WITHDRAWN, canonical_digest=after, version=F("version") + 1,
            )
            switched_off.append({"canonical_id": previous.pk, "before_digest": before, "after_digest": after})
        obj.is_active = True
        obj.save(update_fields=["is_active", "updated_at"])
    elif action == "archive":
        if hasattr(obj, "is_active") and state.kind != "dsm-record":
            obj.is_active = False
            obj.save(update_fields=["is_active", "updated_at"])
    elif DOMAIN_SPECS[state.kind]["domain"] in REVIEWED_ADAPTERS and hasattr(candidate, "review_status"):
        domain = DOMAIN_SPECS[state.kind]["domain"]
        obj = REVIEWED_ADAPTERS[domain].write_reviewed(candidate, obj, payload, action, evidence[domain + "_source_ids"])
    elif action != "restore" or state.kind not in DSM_ROWS:
        if state.kind == "dsm-record":
            candidate.search_text = dsm_search_text(vars(candidate))
        marks_reviewed = DOMAIN_SPECS[state.kind]["domain"] in {"therapy", "history"} and hasattr(candidate, "review_status")
        if marks_reviewed:
            candidate.review_status = ScientificReviewStatus.REVIEWED
        if obj is None:
            obj = candidate
            obj.save(force_insert=True)
        else:
            for name in payload:
                field = model._meta.get_field(name)
                setattr(obj, field.attname, getattr(candidate, field.attname))
            update_fields = [*payload]
            if hasattr(obj, "updated_at"):
                update_fields.append("updated_at")
            if action == "restore" and hasattr(obj, "is_active"):
                obj.is_active = True
                update_fields.append("is_active")
            if state.kind == "dsm-record":
                obj.search_text = candidate.search_text
                update_fields.append("search_text")
            if marks_reviewed:
                obj.review_status = candidate.review_status
                update_fields.append("review_status")
            obj.save(update_fields=update_fields)
        obj.refresh_from_db()
    state.canonical_pk = obj.pk
    state.canonical_digest = digest(canonical_snapshot(state.kind, obj))
    effect = {"state_id": str(state.pk), "kind": state.kind, "canonical_id": obj.pk,
            "revision": state.current_revision_id, "action": action,
            "before_digest": previous_digest, "after_digest": state.canonical_digest}
    domain = DOMAIN_SPECS[state.kind]["domain"]
    if domain in REVIEWED_ADAPTERS:
        effect[domain + "_source_digest"] = digest(REVIEWED_ADAPTERS[domain].source_link_snapshot(obj))
    if switched_off:
        effect["previous_corpora"] = switched_off
    return effect


def apply_publication(actor_id, session_id, plan_id, data, request_id):
    key = _request(data)
    _target(data["target"])
    with policy_lock() as role_policy:
        actor = get_user_model().objects.get(pk=actor_id)
        plan = _plan(actor, session_id, plan_id, "apply")
        if data["manifest_digest"] != plan.manifest_digest:
            raise CMSFailure("MANIFEST_STALE", 412)
        old = PublicationReceipt.objects.filter(request_key=key).select_related("approval").first()
        if old:
            if (old.plan_id, old.actor_id, old.approval.target) != (plan.pk, actor.pk, data["target"]):
                raise CMSFailure("IDEMPOTENCY_CONFLICT", 409)
            return _receipt_data(old, True), False
        if PublicationReceipt.objects.filter(plan=plan).exists():
            raise CMSFailure("PUBLICATION_ALREADY_APPLIED", 409)
        from .cms_incident import require_publication_open
        require_publication_open()
        approval = plan.approvals.filter(target=data["target"]).select_related("actor").order_by("-id").first()
        policy = current_policy()
        _authority(approval, plan, policy)
        if policy.mode == "two_person" and (actor.pk == approval.actor_id or actor.pk in _review_subject_authors(plan)):
            raise CMSFailure("TWO_PERSON_REQUIRED", 409)
        items, evidence = _check_items(actor, plan, role_policy.version, policy)
        if evidence != approval.evidence:
            raise CMSFailure("PUBLICATION_APPROVAL_STALE", 409)
        consume_step_up(session_id, actor, "publication_apply", str(plan.pk), data)
        effects = []
        if plan.manifest["domain"] == "learning":
            from .cms_learning_publication import activate, bind_receipt
            try:
                effects = activate(items, evidence)
                receipt = PublicationReceipt.objects.create(plan=plan, approval=approval, request_key=key,
                    effects=effects, actor=actor, actor_ref=attribution(actor.pk))
                bind_receipt(receipt)
            except (IntegrityError, ValidationError, ModelValidationError) as exc:
                raise CMSFailure("PUBLICATION_CANONICAL_CONFLICT", 409) from exc
            _audit(actor, "publication.applied", plan, request_id, role_policy)
            return _receipt_data(receipt), True
        try:
            for (state, obj, candidate, payload, action), bound_evidence in zip(items, evidence):
                if effects and action in {"create", "update", "restore"}:
                    validate_snapshot(state.kind, payload, obj)
                effect = _write_item(state, obj, candidate, payload, action, bound_evidence)
                if "research_promotion" in bound_evidence:
                    from .cms_research_promotion import apply_lineage
                    apply_lineage(state, effect, bound_evidence["research_promotion"])
                effects.append(effect)
        except (IntegrityError, ValidationError, ModelValidationError) as exc:
            raise CMSFailure("PUBLICATION_CANONICAL_CONFLICT", 409) from exc
        receipt = PublicationReceipt.objects.create(plan=plan, approval=approval, request_key=key,
            effects=effects, actor=actor, actor_ref=attribution(actor.pk))
        for state, *_ in items:
            if ContentState.objects.filter(pk=state.pk, version=state.version).update(
                    canonical_pk=state.canonical_pk, canonical_digest=state.canonical_digest,
                    publication=state.publication, publication_receipt=receipt, version=F("version") + 1) != 1:
                raise CMSFailure("STALE_REVISION", 412)
        _audit(actor, "publication.applied", plan, request_id, role_policy)
        return _receipt_data(receipt), True
