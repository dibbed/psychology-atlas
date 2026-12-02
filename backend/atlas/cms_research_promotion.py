"""Bind an explicit staged research identity to an exact private editorial draft.

No canonical write happens here. The existing publication transaction owns
the only promotion effect, including the retained record's lineage pointer.
"""
import hashlib

from django.contrib.auth.models import User

from .cms_artifacts import get_record, _mapping, bounded_json, MAX_BYTES
from .cms_audit import attribution
from .cms_content import capability, digest, resolve
from .cms_job_models import ResearchPromotionBinding
from .cms_policy import CMSFailure, policy_lock, require
from .cms_publication_selection import _uuid
from .cms_sessions import current_session
from .models import ResearchRecord


# Explicit identity-bearing kinds only. Complex rows and relationships need
# their own mapping contract; never infer a destination from arbitrary JSON.
KINDS = {"categories": "category", "disorders": "disorder", "symptoms": "symptom",
         "concepts": "concept", "therapies": "therapy", "techniques": "technique",
         "psychologists": "psychologist", "theories": "theory", "timeline_events": "timeline-event"}


def _snapshot(record, stage, draft):
    return {"record_id": record.pk, "dataset_id": record.dataset_id,
        "archive_sha256": record.dataset.source_sha256, "section": record.section,
        "external_id": record.external_id, "stage_id": stage.pk, "stage_sequence": stage.sequence,
        "mapping": stage.mapping, "payload_digest": digest(record.payload),
        "draft_id": draft.pk, "draft_digest": draft.payload_digest,
        "kind": draft.state.kind}


def _check_mapping(record, stage, draft):
    data = draft.payload
    mapping = stage.mapping
    kind = KINDS.get(record.section)
    if kind is None or draft.state.kind != kind:
        raise CMSFailure("PROMOTION_KIND_UNSUPPORTED", 409)
    name = "title" if kind == "timeline-event" else "name"
    # Timeline titles have an explicit field contract, not fuzzy matches.
    if (not data.get("slug") or mapping.get("canonical_key") != kind + ":" + data["slug"]
            or not mapping.get("name_en") or data.get(name + "_en") != mapping["name_en"]
            or (data.get(name + "_fa") or "") != (mapping.get("name_fa") or "")
            or not mapping.get("source_ids")):
        raise CMSFailure("PROMOTION_MAPPING_MISMATCH", 409)
    if (stage.payload_digest != digest(record.payload)
            or draft.payload_digest != digest(data)):
        raise CMSFailure("ARCHIVE_INTEGRITY", 409)
    dataset = record.dataset
    if dataset.records.count() != dataset.ingestion_audit.get("list_record_total", dataset.records.count()):
        raise CMSFailure("INTAKE_INCOMPLETE", 409)


def _verify_archive(record):
    """Check original bytes and exact selected row; never auto-map identities."""
    from .management.commands.import_research_datasets import Command
    dataset = record.dataset
    raw = dataset.raw_text.encode("utf-8")
    if len(raw) > MAX_BYTES or hashlib.sha256(raw).hexdigest() != dataset.source_sha256:
        raise CMSFailure("ARCHIVE_INTEGRITY", 409)
    _, document = bounded_json(raw)
    if document != dataset.raw_document:
        raise CMSFailure("ARCHIVE_INTEGRITY", 409)
    rows = document.get(record.section)
    if not isinstance(rows, list):
        raise CMSFailure("ARCHIVE_INTEGRITY", 409)
    importer = Command()
    matches = [item for index, item in enumerate(rows) if isinstance(item, dict)
        and importer._external_id(record.section, item, index)[:300] == record.external_id]
    if len(matches) != 1 or matches[0] != record.payload:
        raise CMSFailure("ARCHIVE_INTEGRITY", 409)


def _data(binding, recovered=False):
    return {"id": binding.pk, "state_id": str(binding.state_id),
        "draft_id": binding.draft_id, "stage_sequence": binding.stage.sequence,
        "digest": binding.snapshot_digest, "kind": binding.snapshot["kind"],
        "status": "private_binding_only", "recovered": recovered}


def bind(actor_id, session_id, record_id, expected, data, request_id):
    if (type(data) is not dict or set(data) != {"state_id", "revision_id", "request_key"}
            or type(data["revision_id"]) is not int or data["revision_id"] <= 0):
        raise CMSFailure("INVALID_INPUT", 400)
    key = _uuid(data["request_key"])
    state_id = _uuid(data["state_id"])
    with policy_lock() as policy:
        actor = User.objects.get(pk=actor_id)
        current_session(session_id, actor)
        for permission in ("cms_research_view", "cms_research_promote", "cms_source_view"):
            require(actor, permission)
        record = get_record(actor, record_id, lock=True)
        kind = KINDS.get(record.section)
        if kind is None:
            raise CMSFailure("PROMOTION_KIND_UNSUPPORTED", 409)
        require(actor, capability(kind, "edit"))
        state, _ = resolve(actor, kind, str(state_id), lock=True)
        old = ResearchPromotionBinding.objects.filter(request_key=key).first()
        if old:
            if (old.actor_id, old.record_id, old.state_id, old.draft_id, old.stage.sequence) != (
                    actor.pk, record.pk, state.pk, data["revision_id"], expected):
                raise CMSFailure("IDEMPOTENCY_CONFLICT", 409)
            return _data(old, True), False
        stage = record.cms_decisions.order_by("-sequence").first()
        if expected != (stage.sequence if stage else 0):
            raise CMSFailure("STALE_REVISION", 412)
        if stage is None or stage.action != "stage":
            raise CMSFailure("MAPPING_REQUIRED", 409)
        draft = state.current_revision
        if state.canonical_pk is not None or record.promoted_pk is not None or record.promoted_model:
            raise CMSFailure("PROMOTION_ALREADY_LINKED", 409)
        if (draft.pk != data["revision_id"] or draft.status != "draft" or draft.actor_id != actor.pk
                or draft.intent != "edit"):
            raise CMSFailure("PROMOTION_DRAFT_REQUIRED", 409)
        if (ResearchPromotionBinding.objects.filter(record=record).exclude(state=state).exists()
                or ResearchPromotionBinding.objects.filter(state=state).exclude(record=record).exists()):
            raise CMSFailure("PROMOTION_BINDING_CONFLICT", 409)
        _check_mapping(record, stage, draft)
        _verify_archive(record)
        if _mapping(actor, record, stage.mapping) != stage.mapping:
            raise CMSFailure("STALE_MAPPING", 409)
        snapshot = _snapshot(record, stage, draft)
        same = ResearchPromotionBinding.objects.filter(record=record, state=state).order_by("-pk").first()
        if same and same.snapshot == snapshot and same.actor_id == actor.pk:
            return _data(same, True), False
        binding = ResearchPromotionBinding.objects.create(record=record, state=state,
            draft=draft, stage=stage, actor=actor, actor_ref=attribution(actor.pk), request_key=key,
            snapshot=snapshot, snapshot_digest=digest(snapshot))
        from .cms_artifacts import audit
        audit(actor, "research.promotion_bound", "RESEARCH_STAGE", request_id, record=record, policy=policy)
        return _data(binding), True


def pending_context(state, *, subject=None, evidence=None, actor=None, lock=False):
    if state.canonical_pk is not None:
        return None
    binding = ResearchPromotionBinding.objects.filter(state=state).select_related("draft", "stage").order_by("-pk").first()
    if binding is None:
        return None
    if actor is not None:
        require(actor, "cms_research_view")
        record = get_record(actor, binding.record_id, lock=lock)
    else:
        rows = ResearchRecord.objects
        if lock:
            rows = rows.select_for_update()
        record = rows.get(pk=binding.record_id)
    stage = record.cms_decisions.order_by("-sequence").first()
    subject = subject or state.current_revision
    if (stage is None or stage.pk != binding.stage_id or stage.action != "stage"
            or record.promoted_pk is not None or record.promoted_model
            or binding.draft.state_id != state.pk
            or subject.payload_digest != binding.draft.payload_digest
            or subject.payload != binding.draft.payload
            or (subject.status == "draft" and subject.pk != binding.draft_id)):
        raise CMSFailure("PROMOTION_BINDING_STALE", 409)
    _check_mapping(record, stage, binding.draft)
    if lock:
        _verify_archive(record)
    snapshot = _snapshot(record, stage, binding.draft)
    if snapshot != binding.snapshot or digest(snapshot) != binding.snapshot_digest:
        raise CMSFailure("PROMOTION_BINDING_STALE", 409)
    if evidence is not None and not set(stage.mapping["source_ids"]) <= {item["source_id"] for item in evidence}:
        raise CMSFailure("PROMOTION_SOURCE_REVIEW_REQUIRED", 409)
    return {"binding_id": binding.pk, "digest": binding.snapshot_digest}


def check_bound_access(actor, context):
    require(actor, "cms_research_view")
    binding = ResearchPromotionBinding.objects.get(pk=context["binding_id"])
    get_record(actor, binding.record_id)


def apply_lineage(state, effect, context):
    """Called under the canonical publication lock and receipt transaction."""
    binding = ResearchPromotionBinding.objects.get(pk=context["binding_id"], state=state)
    if (context["digest"] != binding.snapshot_digest or effect["action"] != "create"):
        raise CMSFailure("PROMOTION_BINDING_STALE", 409)
    from .cms_domains import DOMAIN_SPECS
    model = DOMAIN_SPECS[state.kind]["model"]
    if ResearchRecord.objects.filter(pk=binding.record_id, promoted_pk__isnull=True,
            promoted_model="").update(promoted_model=model._meta.label_lower,
                promoted_pk=effect["canonical_id"]) != 1:
        raise CMSFailure("PROMOTION_ALREADY_LINKED", 409)
    effect["research_promotion"] = {"record_id": binding.record_id,
        "binding_id": binding.pk, "binding_digest": binding.snapshot_digest,
        "dataset_id": binding.snapshot["dataset_id"], "archive_sha256": binding.snapshot["archive_sha256"],
        "stage_id": binding.stage_id, "draft_id": binding.draft_id}
