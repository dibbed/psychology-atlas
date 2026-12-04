"""Portable Citation Transfer v2: portable provenance, fail-closed redistribution rights, and staged mapping."""
import hashlib
import json
import re
import uuid
from datetime import date, datetime

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.db.models import Max
from django.utils import timezone

from .brain_source_resolution import canonical_url, normalized_doi, normalized_text
from .cms_artifacts import artifact_bytes, artifact_scope, get_artifact
from .cms_audit import attribution
from .cms_case_editor import revision_etag
from .cms_content import digest
from .cms_governance import (
    LEARNING_RIGHTS_TYPES,
    effective_record,
    resource_binding,
    rights_eligibility,
    source_snapshot as gov_source_snapshot,
)
from .cms_governance_models import GovernanceRecord
from .cms_job_models import AdminArtifact, AdminJob
from .cms_learning_evidence import CLAIM_CONTEXT_VERSION, _claim_context, _latest, _restricted_rights, _source_context_digest, _state
from .cms_learning_evidence_models import LearningEvidenceRevision, LearningEvidenceSource
from .cms_learning_lifecycle_models import LearningTransferMappingDecision, LearningTransferStage
from .cms_models import AdminAuditEvent
from .cms_policy import CMSFailure, effective_permissions, policy_lock, require
from .cms_sessions import consume_step_up, current_session
from .cms_source_models import SourceSuccessor
from .cms_sources import require_impact_scope, source_impact, source_snapshot
from .models import CognitiveDistortionPracticeItem, DailyChallenge, Flashcard, Quiz, SourceReference, lock_brain_curation

SCHEMA_V2 = "psychology-atlas-learning-authoring-v2"
MANIFEST_SCHEMA_V2 = "psychology-atlas-learning-selection-v2"
EXPORT_POLICY_VERSION = "transfer-v2-policy-1"
RIGHTS_KIND_MAP = {
    "quiz": LEARNING_RIGHTS_TYPES["quiz"],
    "flashcard": LEARNING_RIGHTS_TYPES["flashcard"],
    "daily": LEARNING_RIGHTS_TYPES["daily_challenge"],
    "distortions": LEARNING_RIGHTS_TYPES["distortion_practice"],
}
CLAIM_PATHS = {
    "flashcard": lambda key, q_idx=None: f"{key}/flashcard/back",
    "daily": lambda key, q_idx=None: f"{key}/daily/explanation",
    "distortions": lambda key, q_idx=None: f"{key}/distortions/explanation",
    "quiz": lambda key, q_idx: f"{key}/quiz-question/{q_idx}",
}
_FORBIDDEN_SOURCE_KEYS = frozenset({"id", "pk", "source_id"})
_KEY_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,199}$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
User = get_user_model()


def _origin_environment():
    value = getattr(settings, "CMS_INSTANCE_ID", "") or "local-cms"
    return str(value)[:120]


def _portable_claim_context(row, claim_path):
    """Recompute deterministic claim-context-v2 digest without database primary keys."""
    kind, key, fields = row["kind"], row["key"], row["fields"]
    if kind == "quiz":
        prefix = f"{key}/quiz-question/"
        if not claim_path.startswith(prefix):
            raise CMSFailure("ARTIFACT_INVALID", 409)
        raw_index = claim_path[len(prefix):]
        if not raw_index.isascii() or not raw_index.isdigit():
            raise CMSFailure("ARTIFACT_INVALID", 409)
        q_idx = int(raw_index)
        questions = fields.get("questions", [])
        if not 0 <= q_idx < len(questions):
            raise CMSFailure("ARTIFACT_INVALID", 409)
        q = questions[q_idx]
        payload = {
            "schema": CLAIM_CONTEXT_VERSION,
            "portable": True,
            "item_kind": "quiz",
            "claim_path": claim_path,
            "quiz": {
                "slug": fields["slug"],
                "title": fields["title"],
                "disorder_slug": fields["disorder_slug"],
            },
            "question": {
                "order": q_idx,
                "prompt": q["prompt"],
                "explanation": q["explanation"],
                "choices": [
                    {"order": c_idx, "text": c["text"], "is_correct": bool(c["is_correct"])}
                    for c_idx, c in enumerate(q["choices"])
                ],
            },
        }
        return digest(payload)
    expected_path = CLAIM_PATHS[kind](key)
    if claim_path != expected_path:
        raise CMSFailure("ARTIFACT_INVALID", 409)
    if kind == "flashcard":
        content = {
            "slug": fields["slug"],
            "front": fields["front"],
            "back": fields["back"],
            "hint": fields["hint"],
            "difficulty": fields["difficulty"],
            "concept_slug": fields["concept_slug"],
            "disorder_slug": fields["disorder_slug"],
        }
    elif kind == "daily":
        content = {
            "prompt": fields["prompt"],
            "explanation": fields["explanation"],
            "concept_slug": fields["concept_slug"],
            "disorder_slug": fields["disorder_slug"],
            "choices": [
                {"order": c_idx, "text": c["text"], "is_correct": bool(c["is_correct"])}
                for c_idx, c in enumerate(fields["choices"])
            ],
        }
    else:
        content = {
            "slug": fields["slug"],
            "prompt": fields["prompt"],
            "explanation": fields["explanation"],
            "difficulty": fields["difficulty"],
            "target_concept_slug": fields["target_concept_slug"],
            "choices": [
                {
                    "order": c_idx,
                    "text": c["text"],
                    "is_correct": bool(c["is_correct"]),
                    "concept_slug": c["concept_slug"],
                }
                for c_idx, c in enumerate(fields["choices"])
            ],
        }
    return digest({"schema": CLAIM_CONTEXT_VERSION, "portable": True, "item_kind": kind, "claim_path": claim_path, "fields": content})


def _bibliographic_digest(entry):
    return digest({
        "title": normalized_text(entry["title"]),
        "organization": normalized_text(entry["organization"]),
        "citation": entry["citation"].strip(),
        "canonical_url": entry["canonical_url"],
        "publication_year": entry["publication_year"],
        "source_type": entry["source_type"].strip(),
        "authors": [normalized_text(a) for a in entry["authors"]],
        "normalized_doi": entry["normalized_doi"],
        "pmid": entry["pmid"],
        "resource_version": entry["resource_version"],
    })


def _rights_record_bindings(record_ids):
    bindings = []
    for rec in GovernanceRecord.objects.filter(pk__in=record_ids).select_related("current_revision").order_by("pk"):
        eff = effective_record(rec)
        if eff is None or eff.current_revision_id is None:
            continue
        bindings.append({
            "record_id": str(rec.pk),
            "revision_id": eff.current_revision_id,
            "payload_digest": eff.current_revision.payload_digest,
        })
    return bindings


def _redistribution_gate(resource_type, resource_id, material, *, lock=False):
    binding = resource_binding(resource_type, resource_id, lock=lock)
    gate = rights_eligibility(resource_type, resource_id, binding["resource_version"], material, "redistribution", lock=lock)
    if not gate["permitted"]:
        return False, None, {"status": gate["status"], "blockers": gate["blockers"], "records": []}
    record = GovernanceRecord.objects.filter(pk__in=gate["record_ids"]).select_related("current_revision").order_by("pk").first()
    effective = effective_record(record) if record is not None else None
    rev_payload = effective.current_revision.payload if effective and effective.current_revision_id else {}
    return True, {
        "status": "allowed",
        "intended_use": "redistribution",
        "material": material,
        "resource_version": binding["resource_version"],
        "effective_on": rev_payload.get("effective_on"),
        "expires_on": rev_payload.get("expires_on"),
        "territory": rev_payload.get("territory", ""),
        "limitations": rev_payload.get("limitations", ""),
        "rightsholder": rev_payload.get("rightsholder", ""),
    }, {"records": _rights_record_bindings(gate["record_ids"])}


def _source_superseded(source_id):
    return SourceSuccessor.objects.filter(source_pk=source_id).exists()


def _source_manifest_entry(source, *, lock=False):
    snap = source_snapshot(source)
    if snap["archived"] or snap["deleted"] or _source_superseded(source.pk):
        raise CMSFailure("SOURCE_ARCHIVED", 409)
    if _restricted_rights(source):
        raise CMSFailure("LEARNING_REDISTRIBUTION_DENIED", 409)
    permitted, rights_summary, _ = _redistribution_gate("source_reference", source.pk, "text", lock=lock)
    if not permitted:
        raise CMSFailure("LEARNING_REDISTRIBUTION_DENIED", 409)
    base = {
        "title": snap["title"],
        "organization": snap["organization"],
        "citation": snap["citation"],
        "url": snap["url"],
        "canonical_url": canonical_url(snap["url"]),
        "publication_year": snap["publication_year"],
        "source_type": snap["source_type"],
        "authors": list(snap["authors"] or []),
        "doi": snap["doi"],
        "normalized_doi": normalized_doi(snap["doi"]),
        "pmid": (snap["pmid"] or "").strip(),
        "verification_status": snap["verification_status"],
        "resource_version": str(snap["resource_version"]),
        "provenance_versions": dict(snap["provenance_versions"] or {}),
        "lifecycle_state": "active",
        "source_context_digest": _source_context_digest(source),
        "redistribution_rights": rights_summary,
    }
    base["bibliographic_digest"] = _bibliographic_digest(base)
    base["source_key"] = "src-" + digest({
        "bib": base["bibliographic_digest"],
        "ctx": base["source_context_digest"],
    })[:16]
    return base


def _evidence_targets(kind, item, *, key=None):
    if kind == "quiz":
        return [
            ("quiz-question", question, CLAIM_PATHS["quiz"](key, idx) if key is not None else None, idx)
            for idx, question in enumerate(item.questions.order_by("sort_order", "pk"))
        ]
    return [(kind, item, CLAIM_PATHS[kind](key) if key is not None else None, None)]


def _item_evidence_rows(kind, item):
    targets = []
    for ev_kind, target_obj, _, idx in _evidence_targets(kind, item):
        rev = _latest(ev_kind, target_obj.pk)
        if rev is not None and rev.links.exists():
            targets.append((ev_kind, target_obj, idx, rev))
    return targets


def _target_evidence_snapshot(kind, item):
    snapshot = []
    for ev_kind, target_obj, _, _ in _evidence_targets(kind, item):
        rev = _latest(ev_kind, target_obj.pk)
        links = list(rev.links.order_by("source_id")) if rev is not None else []
        snapshot.append({
            "evidence_kind": ev_kind,
            "target_pk": target_obj.pk,
            "revision_id": rev.pk if rev is not None else None,
            "sequence": rev.sequence if rev is not None else None,
            "content_digest": rev.content_digest if rev is not None else None,
            "source_ids": [link.source_id for link in links] if links else [],
        })
    return snapshot


def v2_selection_metadata(kind, rows, *, actor=None):
    """Compute safe v2 selection status per candidate without leaking restricted citation text."""
    result = {}
    for item in rows:
        bound_targets = _item_evidence_rows(kind, item)
        if not bound_targets:
            # Check no restrictive/non-permitted redistribution record blocks an unlinked draft
            has_gov = GovernanceRecord.objects.filter(
                kind="rights", resource_type=RIGHTS_KIND_MAP[kind], resource_id=item.pk, intended_use="redistribution",
            ).exists()
            item_ok = True
            blockers = []
            if has_gov:
                item_ok, _, err = _redistribution_gate(RIGHTS_KIND_MAP[kind], item.pk, "item", lock=False)
                if not item_ok:
                    blockers.extend(err["blockers"] or [err["status"].upper()])
            result[item.pk] = {"has_evidence": False, "redistribution_ready": item_ok, "blockers": sorted(set(blockers))}
            continue

        blockers = []
        item_ok, _, err = _redistribution_gate(RIGHTS_KIND_MAP[kind], item.pk, "item", lock=False)
        if not item_ok:
            blockers.extend(err["blockers"] or ["ITEM_REDISTRIBUTION_REQUIRED"])
        for ev_kind, target_obj, _, rev in bound_targets:
            state, _ = _state(ev_kind, target_obj, None, rev)
            if state["status"] != "source_attached_unreviewed":
                blockers.append("EVIDENCE_REQUIRES_REVIEW")
            for link in rev.links.select_related("source").all():
                if actor is not None:
                    try:
                        require_impact_scope(actor, source_impact(link.source))
                    except CMSFailure:
                        blockers.append("SOURCE_SCOPE_DENIED")
                        continue
                snap = source_snapshot(link.source)
                if snap["archived"] or snap["deleted"] or _source_superseded(link.source_id):
                    blockers.append("SOURCE_ARCHIVED")
                elif _restricted_rights(link.source):
                    blockers.append("SOURCE_RESTRICTED")
                else:
                    s_ok, _, s_err = _redistribution_gate("source_reference", link.source.pk, "text", lock=False)
                    if not s_ok:
                        blockers.extend(s_err["blockers"] or ["SOURCE_REDISTRIBUTION_REQUIRED"])
        result[item.pk] = {
            "has_evidence": True,
            "redistribution_ready": not blockers,
            "blockers": sorted(set(blockers)),
        }
    return result


def _validate_claim_and_sources(actor, item_kind, item, bound_claims, *, lock=True):
    """Shared fail-closed check for scope, archive, redistribution rights, and evidence freshness."""
    has_gov = GovernanceRecord.objects.filter(
        kind="rights", resource_type=RIGHTS_KIND_MAP[item_kind], resource_id=item.pk, intended_use="redistribution",
    ).exists()
    item_rights_summary = None
    item_rights_records = []
    if bound_claims or has_gov:
        permitted, item_rights_summary, gate_info = _redistribution_gate(RIGHTS_KIND_MAP[item_kind], item.pk, "item", lock=lock)
        if not permitted:
            raise CMSFailure("LEARNING_REDISTRIBUTION_DENIED", 409)
        item_rights_records = gate_info["records"]

    locked_sources = {}
    source_rights_records = {}
    claim_sources = []
    for ev_kind, target_obj, claim_path, rev in bound_claims:
        links = list(rev.links.select_related("source").order_by("source_id"))
        for link in links:
            src = SourceReference.objects.select_for_update().get(pk=link.source_id) if lock else link.source
            require_impact_scope(actor, source_impact(src))
            snap = source_snapshot(src)
            if snap["archived"] or snap["deleted"] or _source_superseded(src.pk):
                raise CMSFailure("SOURCE_ARCHIVED", 409)
            if _restricted_rights(src):
                raise CMSFailure("LEARNING_REDISTRIBUTION_DENIED", 409)
            s_ok, _, s_info = _redistribution_gate("source_reference", src.pk, "text", lock=lock)
            if not s_ok:
                raise CMSFailure("LEARNING_REDISTRIBUTION_DENIED", 409)
            locked_sources[src.pk] = src
            source_rights_records[src.pk] = s_info["records"]
        state, _ = _state(ev_kind, target_obj, None, rev)
        if state["status"] != "source_attached_unreviewed":
            raise CMSFailure("LEARNING_EVIDENCE_REQUIRES_REVIEW", 409)
        claim_sources.append((ev_kind, claim_path, links, rev))
    return item_rights_summary, item_rights_records, locked_sources, source_rights_records, claim_sources


def build_export_v2_package(rows, items, loaded, actor, exported_at=None):
    """Validate live evidence, impact scope, and redistribution rights and return (raw, binding_meta)."""
    require(actor, "cms_learning_view")
    require(actor, "cms_learning_export")
    require(actor, "cms_source_view")
    lock_brain_curation(connection.alias)

    source_entries = {}
    source_bindings = {}
    claim_bindings = []
    item_bindings = []

    for index, (kind, selected) in enumerate(rows):
        item_entry = items[index]
        key = item_entry["key"]
        item = loaded[(kind, selected.pk)]

        targets = [
            (ev_kind, target_obj, claim_path)
            for ev_kind, target_obj, claim_path, _ in _evidence_targets(kind, item, key=key)
        ]

        bound_claims = []
        for ev_kind, target_obj, claim_path in targets:
            rev = _latest(ev_kind, target_obj.pk)
            if rev is not None and rev.links.exists():
                bound_claims.append((ev_kind, target_obj, claim_path, rev))

        item_rights_summary, item_rights_records, locked_sources, source_rights_records, claim_sources = _validate_claim_and_sources(
            actor, kind, item, bound_claims, lock=True,
        )
        live_item_binding = resource_binding(RIGHTS_KIND_MAP[kind], item.pk, lock=True)
        for src in locked_sources.values():
            if src.pk not in source_entries:
                entry_meta = _source_manifest_entry(src, lock=True)
                source_entries[src.pk] = entry_meta
                source_bindings[entry_meta["source_key"]] = {
                    "source_id": src.pk,
                    "source_key": entry_meta["source_key"],
                    "resource_version": entry_meta["resource_version"],
                    "source_context_digest": entry_meta["source_context_digest"],
                    "bibliographic_digest": entry_meta["bibliographic_digest"],
                    "rights_records": source_rights_records[src.pk],
                }
        claim_records = []
        for ev_kind, claim_path, links, rev in claim_sources:
            binding_sources = [
                {"source_key": source_entries[link.source_id]["source_key"], "locator": link.locator}
                for link in links
            ]
            c_digest = _portable_claim_context(item_entry, claim_path)
            claim_bindings.append({
                "claim_path": claim_path,
                "item_kind": kind,
                "evidence_kind": ev_kind,
                "claim_context_version": CLAIM_CONTEXT_VERSION,
                "claim_digest": c_digest,
                "review_state": "requires_review",
                "redistribution_rights": item_rights_summary,
                "sources": sorted(binding_sources, key=lambda s: (s["source_key"], s["locator"])),
            })
            claim_records.append({
                "claim_path": claim_path,
                "evidence_kind": ev_kind,
                "target_pk": rev.target_pk,
                "revision_id": rev.pk,
                "sequence": rev.sequence,
                "content_digest": rev.content_digest,
                "claim_digest": c_digest,
                "source_ids": [link.source_id for link in links],
            })
        item_bindings.append({
            "key": key,
            "kind": kind,
            "resource_id": item.pk,
            "etag": str(revision_etag(item)),
            "resource_version": live_item_binding["resource_version"],
            "resource_digest": live_item_binding["resource_digest"],
            "item_digest": digest(item_entry),
            "rights_records": item_rights_records,
            "targets": _target_evidence_snapshot(kind, item),
            "claims": sorted(claim_records, key=lambda c: c["claim_path"]),
        })

    source_manifest = sorted(source_entries.values(), key=lambda entry: entry["source_key"])
    claim_bindings.sort(key=lambda entry: entry["claim_path"])
    if exported_at is None:
        exported_at = timezone.now().replace(microsecond=0).isoformat()
    checksum = digest({
        "schema_version": SCHEMA_V2,
        "export_policy_version": EXPORT_POLICY_VERSION,
        "items": items,
        "source_manifest": source_manifest,
        "claim_bindings": claim_bindings,
    })
    document = {
        "schema_version": SCHEMA_V2,
        "export_policy_version": EXPORT_POLICY_VERSION,
        "origin_environment": _origin_environment(),
        "exported_at": exported_at,
        "content_checksum": checksum,
        "items": items,
        "source_manifest": source_manifest,
        "claim_bindings": claim_bindings,
    }
    raw = json.dumps(document, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    if len(raw) > 1024 * 1024:
        raise CMSFailure("JSON_LIMIT", 400)
    parse_bundle_v2(raw, lock_references=True)
    export_binding = {
        "content_checksum": checksum,
        "items": item_bindings,
        "sources": dict(sorted(source_bindings.items())),
    }
    return raw, export_binding


def build_export_v2_document(rows, items, loaded, actor, exported_at=None):
    """Validate live evidence, impact scope, and redistribution rights and build v2 JSON bytes."""
    raw, _ = build_export_v2_package(rows, items, loaded, actor, exported_at=exported_at)
    return raw


def _validate_redistribution_meta(meta, *, expected_material):
    if (not isinstance(meta, dict)
            or meta.get("status") != "allowed"
            or meta.get("intended_use") != "redistribution"
            or meta.get("material") != expected_material
            or not isinstance(meta.get("resource_version"), str)
            or not meta["resource_version"].strip()):
        raise CMSFailure("ARTIFACT_INVALID", 409)


def parse_bundle_v2(raw, *, lock_references=False):
    """Fail-closed validation of a Portable Citation Transfer v2 JSON payload."""
    from .cms_learning_io import _json, parse_bundle_items

    document = _json(raw)
    expected_keys = {
        "schema_version", "export_policy_version", "origin_environment",
        "exported_at", "content_checksum", "items", "source_manifest", "claim_bindings",
    }
    if not isinstance(document, dict) or set(document) != expected_keys or document.get("schema_version") != SCHEMA_V2:
        raise CMSFailure("UNSUPPORTED_SCHEMA", 400)
    if (document["export_policy_version"] != EXPORT_POLICY_VERSION
            or not isinstance(document["origin_environment"], str) or not document["origin_environment"].strip()
            or not isinstance(document["exported_at"], str)
            or not isinstance(document["content_checksum"], str)
            or not _HEX64_RE.fullmatch(document["content_checksum"])
            or not isinstance(document["source_manifest"], list)
            or not isinstance(document["claim_bindings"], list)):
        raise CMSFailure("ARTIFACT_INVALID", 409)

    try:
        datetime.fromisoformat(document["exported_at"])
    except ValueError:
        raise CMSFailure("ARTIFACT_INVALID", 409) from None

    entries = parse_bundle_items(document["items"], lock_references=lock_references)

    seen_source_keys = set()
    by_source_key = {}
    for src in document["source_manifest"]:
        if not isinstance(src, dict) or _FORBIDDEN_SOURCE_KEYS & set(src):
            raise CMSFailure("ARTIFACT_INVALID", 409)
        required_src = {
            "source_key", "title", "organization", "citation", "url", "canonical_url",
            "publication_year", "source_type", "authors", "doi", "normalized_doi", "pmid",
            "verification_status", "resource_version", "provenance_versions", "lifecycle_state",
            "source_context_digest", "bibliographic_digest", "redistribution_rights",
        }
        if set(src) != required_src:
            raise CMSFailure("ARTIFACT_INVALID", 409)
        skey = src["source_key"]
        if (not isinstance(skey, str) or not _KEY_RE.fullmatch(skey) or skey in seen_source_keys
                or not isinstance(src["title"], str) or not src["title"].strip()
                or not isinstance(src["authors"], list)
                or src["lifecycle_state"] != "active"):
            raise CMSFailure("ARTIFACT_INVALID", 409)
        if src["bibliographic_digest"] != _bibliographic_digest(src):
            raise CMSFailure("ARTIFACT_INVALID", 409)
        _validate_redistribution_meta(src["redistribution_rights"], expected_material="text")
        seen_source_keys.add(skey)
        by_source_key[skey] = src

    items_by_key = {row["key"]: row for row in document["items"]}
    seen_claim_paths = set()
    for binding in document["claim_bindings"]:
        required_b = {
            "claim_path", "item_kind", "evidence_kind", "claim_context_version",
            "claim_digest", "review_state", "redistribution_rights", "sources",
        }
        if not isinstance(binding, dict) or set(binding) != required_b:
            raise CMSFailure("ARTIFACT_INVALID", 409)
        cpath = binding["claim_path"]
        if (not isinstance(cpath, str) or cpath in seen_claim_paths
                or binding["claim_context_version"] != CLAIM_CONTEXT_VERSION
                or binding["review_state"] != "requires_review"
                or not isinstance(binding["sources"], list) or not binding["sources"]):
            raise CMSFailure("ARTIFACT_INVALID", 409)
        item_key = cpath.split("/", 1)[0]
        item_row = items_by_key.get(item_key)
        if item_row is None or item_row["kind"] != binding["item_kind"]:
            raise CMSFailure("ARTIFACT_INVALID", 409)
        expected_ev_kind = "quiz-question" if item_row["kind"] == "quiz" else item_row["kind"]
        if binding["evidence_kind"] != expected_ev_kind:
            raise CMSFailure("ARTIFACT_INVALID", 409)
        _validate_redistribution_meta(binding["redistribution_rights"], expected_material="item")
        if binding["claim_digest"] != _portable_claim_context(item_row, cpath):
            raise CMSFailure("ARTIFACT_INVALID", 409)
        for ref in binding["sources"]:
            if (not isinstance(ref, dict) or set(ref) != {"source_key", "locator"}
                    or ref["source_key"] not in by_source_key
                    or not isinstance(ref["locator"], str) or not ref["locator"].strip() or len(ref["locator"]) > 1000):
                raise CMSFailure("ARTIFACT_INVALID", 409)
        seen_claim_paths.add(cpath)

    expected_checksum = digest({
        "schema_version": SCHEMA_V2,
        "export_policy_version": EXPORT_POLICY_VERSION,
        "items": document["items"],
        "source_manifest": document["source_manifest"],
        "claim_bindings": document["claim_bindings"],
    })
    if document["content_checksum"] != expected_checksum:
        raise CMSFailure("ARTIFACT_INVALID", 409)

    return document, entries


def _candidate_view(actor, source, *, advisory_only=False):
    snap = source_snapshot(source)
    archived = bool(snap["archived"] or snap["deleted"] or _source_superseded(source.pk))
    try:
        require_impact_scope(actor, source_impact(source))
        impact_allowed = True
    except CMSFailure:
        impact_allowed = False
    rights_permitted = False
    rights_status = "restricted"
    if impact_allowed and not archived and not _restricted_rights(source):
        rights_permitted, _, err = _redistribution_gate("source_reference", source.pk, "text", lock=False)
        rights_status = "allowed" if rights_permitted else err["status"]
    return {
        "source_id": source.pk,
        "title": snap["title"] if impact_allowed else None,
        "doi": snap["doi"] if impact_allowed else None,
        "pmid": snap["pmid"] if impact_allowed else None,
        "canonical_url": canonical_url(snap["url"]) if impact_allowed else None,
        "publication_year": snap["publication_year"] if impact_allowed else None,
        "impact_allowed": impact_allowed,
        "archived_or_deleted": archived,
        "rights_permitted": rights_permitted,
        "rights_status": "archived" if archived else rights_status,
        "advisory_only": advisory_only,
    }


def _match_source_manifest_entry(actor, entry):
    doi = entry["normalized_doi"]
    pmid = entry["pmid"]
    all_sources = list(SourceReference.objects.order_by("pk"))

    def active_of(rows):
        return [
            s for s in rows
            if not (source_snapshot(s)["archived"] or source_snapshot(s)["deleted"] or _source_superseded(s.pk))
        ]

    if doi:
        doi_matches = [s for s in all_sources if normalized_doi(s.doi) == doi]
        active_doi = active_of(doi_matches)
        if len(active_doi) == 1:
            row = active_doi[0]
            if pmid and row.pmid.strip() and row.pmid.strip() != pmid:
                state = "identity_conflict"
            elif (normalized_text(row.title) != normalized_text(entry["title"])
                    or [normalized_text(a) for a in (row.authors or [])] != [normalized_text(a) for a in entry["authors"]]):
                state = "bibliographic_conflict"
            else:
                state = "exact_doi"
            return state, [_candidate_view(actor, s) for s in doi_matches[:20]]
        if len(active_doi) > 1:
            return "ambiguous_doi", [_candidate_view(actor, s) for s in active_doi[:20]]

    if pmid:
        pmid_matches = [s for s in all_sources if s.pmid.strip() == pmid]
        active_pmid = active_of(pmid_matches)
        if len(active_pmid) == 1:
            row = active_pmid[0]
            if doi and normalized_doi(row.doi) and normalized_doi(row.doi) != doi:
                state = "identity_conflict"
            else:
                state = "exact_pmid"
            return state, [_candidate_view(actor, s) for s in pmid_matches[:20]]
        if len(active_pmid) > 1:
            return "ambiguous_pmid", [_candidate_view(actor, s) for s in active_pmid[:20]]

    # Advisory matches only: title or canonical URL must never auto-resolve identity
    title_norm = normalized_text(entry["title"])
    url_norm = entry["canonical_url"]
    advisory = [
        s for s in active_of(all_sources)
        if (title_norm and normalized_text(s.title) == title_norm)
        or (url_norm and canonical_url(s.url) == url_norm)
    ]
    if advisory:
        return "advisory_only", [_candidate_view(actor, s, advisory_only=True) for s in advisory[:20]]
    return "unmatched", []


def build_stage_summary(actor, document):
    summary = []
    for src in document["source_manifest"]:
        match_state, candidates = _match_source_manifest_entry(actor, src)
        summary.append({
            "source_key": src["source_key"],
            "title": src["title"],
            "normalized_doi": src["normalized_doi"],
            "pmid": src["pmid"],
            "canonical_url": src["canonical_url"],
            "publication_year": src["publication_year"],
            "match_state": match_state,
            "candidates": candidates,
        })
    return summary


def stage_scope(actor, stage):
    """Fail-closed actor, capability, and artifact ownership verification for v2 stages."""
    for cap in ("cms_enter", "cms_learning_view", "cms_learning_create", "cms_learning_edit", "cms_source_view"):
        require(actor, cap)
    held = effective_permissions(actor)
    if stage.actor_id != actor.pk and "cms_owner" not in held:
        raise CMSFailure("NOT_FOUND", 404)
    artifact_scope(actor, stage.artifact)


def scoped_stages(actor):
    """Return LearningTransferStage queryset scoped to the authorized operator (or cms_owner)."""
    for cap in ("cms_enter", "cms_learning_view", "cms_learning_create", "cms_learning_edit", "cms_source_view"):
        require(actor, cap)
    held = effective_permissions(actor)
    qs = LearningTransferStage.objects.select_related("artifact", "import_job").filter(
        artifact__domain="learning", artifact__kind="learning_json", artifact__resource_type="",
    )
    if "cms_owner" not in held:
        qs = qs.filter(actor=actor, artifact__owner=actor)
    return qs.order_by("-created_at", "-pk")


def _live_candidate_summary(actor, stored_summary):
    if not isinstance(stored_summary, list):
        return []
    candidate_ids = [
        cand["source_id"]
        for row in stored_summary
        if isinstance(row, dict)
        for cand in (row.get("candidates") or [])
        if isinstance(cand, dict) and type(cand.get("source_id")) is int
    ]
    sources_by_id = {s.pk: s for s in SourceReference.objects.filter(pk__in=candidate_ids)}
    refreshed = []
    for row in stored_summary:
        if not isinstance(row, dict):
            continue
        candidates = []
        for cand in row.get("candidates") or []:
            src = sources_by_id.get(cand.get("source_id")) if isinstance(cand, dict) else None
            if src is not None:
                candidates.append(_candidate_view(actor, src, advisory_only=bool(cand.get("advisory_only"))))
        refreshed.append({**row, "candidates": candidates})
    return refreshed


def stage_data(actor, stage):
    stage_scope(actor, stage)
    document = None
    if stage.artifact.purged_at is None:
        document, _ = parse_bundle_v2(artifact_bytes(stage.artifact), lock_references=False)
        live_summary = build_stage_summary(actor, document)
    else:
        live_summary = _live_candidate_summary(actor, stage.manifest_summary)
    job_ckpt = stage.import_job.checkpoint if stage.import_job_id and isinstance(stage.import_job.checkpoint, dict) else {}
    job_res = stage.import_job.result if stage.import_job_id and isinstance(stage.import_job.result, dict) else {}
    decisions = [
        {
            "sequence": d.sequence,
            "decision": d.decision,
            "mapping": d.mapping,
            "reason": d.reason,
            "created_at": d.created_at,
        }
        for d in stage.decisions.order_by("sequence")
    ]
    return {
        "id": str(stage.pk),
        "artifact_id": str(stage.artifact_id),
        "artifact_sha256": stage.artifact_sha256,
        "checksum": stage.checksum,
        "status": stage.status,
        "version": stage.version,
        "origin_environment": document["origin_environment"] if document else job_ckpt.get("origin_environment", _origin_environment()),
        "export_policy_version": document["export_policy_version"] if document else job_ckpt.get("export_policy_version", EXPORT_POLICY_VERSION),
        "manifest_summary": live_summary,
        "claim_bindings_count": len(document["claim_bindings"]) if document else job_res.get("evidence_revisions", 0),
        "items_count": len(document["items"]) if document else job_res.get("items", 0),
        "resolution": stage.resolution,
        "resolution_digest": stage.resolution_digest,
        "import_job_id": str(stage.import_job_id) if stage.import_job_id else None,
        "decisions": decisions,
        "created_at": stage.created_at,
        "updated_at": stage.updated_at,
    }


def _stage_artifact_ready(artifact):
    if (artifact.domain != "learning" or artifact.kind != "learning_json"
            or artifact.resource_type != "" or artifact.purged_at is not None):
        raise CMSFailure("INVALID_JOB_INPUT", 409)
    if artifact.expires_at <= timezone.now():
        raise CMSFailure("ARTIFACT_EXPIRED", 409)
    if artifact.state != "ready":
        raise CMSFailure("ARTIFACT_NOT_READY", 409)


def create_stage(actor_id, session_id, data, request_id):
    if not isinstance(data, dict) or set(data) != {"artifact_id", "request_key"} or any(type(v) is not str for v in data.values()):
        raise CMSFailure("INVALID_FIELDS", 400)
    try:
        art_uuid = uuid.UUID(data["artifact_id"])
        req_key = uuid.UUID(data["request_key"])
    except ValueError:
        raise CMSFailure("INVALID_FIELDS", 400) from None

    with policy_lock():
        actor = User.objects.get(pk=actor_id)
        current_session(session_id, actor)
        for cap in ("cms_enter", "cms_learning_view", "cms_learning_create", "cms_learning_edit", "cms_source_view"):
            require(actor, cap)
        actor_ref = attribution(actor.pk)
        existing = LearningTransferStage.objects.filter(request_key=req_key).first()
        if existing:
            if (existing.actor_id != actor.pk or existing.actor_ref != actor_ref
                    or existing.artifact_id != art_uuid):
                raise CMSFailure("IDEMPOTENCY_CONFLICT", 409)
            stage_scope(actor, existing)
            return existing, False

        artifact = get_artifact(actor, art_uuid, lock=True)
        _stage_artifact_ready(artifact)
        raw = artifact_bytes(artifact)
        document, _ = parse_bundle_v2(raw, lock_references=True)
        summary = build_stage_summary(actor, document)
        stage = LearningTransferStage.objects.create(
            request_key=req_key,
            artifact=artifact,
            artifact_sha256=artifact.sha256,
            checksum=document["content_checksum"],
            actor=actor,
            actor_ref=actor_ref,
            status="pending_mapping",
            manifest_summary=summary,
        )
        AdminAuditEvent.objects.create(
            actor=actor, action="learning.transfer_v2_staged", outcome="success",
            target_kind="learning-transfer-stage", target_key=str(stage.pk),
            reason="LEARNING_TRANSFER", request_id=request_id, diff=["stage_status"],
        )
        return stage, True


def resolve_request(data):
    """Validate step-up and request schema for resolving a v2 transfer stage."""
    if not isinstance(data, dict) or set(data) != {"decision", "mappings", "reason"}:
        raise CMSFailure("INVALID_FIELDS", 400)
    if data["decision"] not in {"resolve", "reject"} or data["reason"] != "LEARNING_TRANSFER":
        raise CMSFailure("INVALID_FIELDS", 400)
    mappings = data["mappings"]
    if type(mappings) is not list:
        raise CMSFailure("INVALID_FIELDS", 400)
    if data["decision"] == "reject":
        if mappings:
            raise CMSFailure("INVALID_FIELDS", 400)
        return data
    seen = set()
    for row in mappings:
        if (not isinstance(row, dict) or set(row) != {"source_key", "target_source_id"}
                or type(row["source_key"]) is not str or not _KEY_RE.fullmatch(row["source_key"])
                or row["source_key"] in seen
                or type(row["target_source_id"]) is not int or not 0 < row["target_source_id"] < 2**63):
            raise CMSFailure("INVALID_FIELDS", 400)
        seen.add(row["source_key"])
    return data


def authorize_v2_resolve_step_up(actor, target_id, bound):
    """Fail-closed authorization for learning_transfer_v2_resolve MFA step-up challenges."""
    resolve_request(bound)
    try:
        stage_uuid = uuid.UUID(str(target_id))
    except ValueError:
        raise CMSFailure("NOT_FOUND", 404) from None
    stage = LearningTransferStage.objects.select_related("artifact", "import_job").filter(pk=stage_uuid).first()
    if stage is None:
        raise CMSFailure("NOT_FOUND", 404)
    stage_scope(actor, stage)
    if stage.status in {"rejected", "imported"} or stage.import_job_id is not None:
        raise CMSFailure("INVALID_TRANSITION", 409)
    _stage_artifact_ready(stage.artifact)
    if stage.artifact.sha256 != stage.artifact_sha256:
        raise CMSFailure("ARTIFACT_CHANGED", 409)
    return stage


def _verify_stage_mapping(actor, src_entry, target_id, *, expected_version=None, expected_context_digest=None):
    source = SourceReference.objects.select_for_update().filter(pk=target_id).first()
    if source is None:
        raise CMSFailure("NOT_FOUND", 404)
    snap = source_snapshot(source)
    if snap["archived"] or snap["deleted"] or _source_superseded(source.pk):
        raise CMSFailure("SOURCE_ARCHIVED", 409)
    require_impact_scope(actor, source_impact(source))
    # Never silently map incompatible or unrelated source identities
    bundle_doi = src_entry["normalized_doi"]
    src_doi = normalized_doi(source.doi)
    bundle_pmid = src_entry["pmid"]
    src_pmid = source.pmid.strip()
    title_match = bool(normalized_text(src_entry["title"]) and normalized_text(snap["title"]) == normalized_text(src_entry["title"]))
    bundle_url = src_entry["canonical_url"]
    src_url = canonical_url(snap["url"])
    url_match = bool(bundle_url and src_url and bundle_url == src_url)

    if bundle_doi:
        if src_doi != bundle_doi:
            raise CMSFailure("SOURCE_IDENTITY_CONFLICT", 409)
        if bundle_pmid and src_pmid and src_pmid != bundle_pmid:
            raise CMSFailure("SOURCE_IDENTITY_CONFLICT", 409)
    elif bundle_pmid:
        if src_pmid != bundle_pmid:
            raise CMSFailure("SOURCE_IDENTITY_CONFLICT", 409)
        if src_doi:
            raise CMSFailure("SOURCE_IDENTITY_CONFLICT", 409)
    else:
        if src_doi or src_pmid:
            raise CMSFailure("SOURCE_IDENTITY_CONFLICT", 409)
        if not (title_match or url_match):
            raise CMSFailure("SOURCE_IDENTITY_CONFLICT", 409)
        if bundle_url and src_url and bundle_url != src_url:
            raise CMSFailure("SOURCE_IDENTITY_CONFLICT", 409)
        if src_entry["publication_year"] and snap["publication_year"] and src_entry["publication_year"] != snap["publication_year"]:
            raise CMSFailure("SOURCE_IDENTITY_CONFLICT", 409)
        bundle_authors = {normalized_text(a) for a in (src_entry["authors"] or []) if normalized_text(a)}
        src_authors = {normalized_text(a) for a in (snap["authors"] or []) if normalized_text(a)}
        if not url_match and bundle_authors and src_authors and not (bundle_authors & src_authors):
            raise CMSFailure("SOURCE_IDENTITY_CONFLICT", 409)

    if _restricted_rights(source):
        raise CMSFailure("LEARNING_REDISTRIBUTION_DENIED", 409)
    permitted, rights_summary, _ = _redistribution_gate("source_reference", source.pk, "text", lock=True)
    if not permitted:
        raise CMSFailure("LEARNING_REDISTRIBUTION_DENIED", 409)
    if expected_version is not None and rights_summary["resource_version"] != expected_version:
        raise CMSFailure("RESOURCE_VERSION_CHANGED", 409)
    source_ctx_digest = _source_context_digest(source)
    if expected_context_digest is not None and source_ctx_digest != expected_context_digest:
        raise CMSFailure("RESOURCE_VERSION_CHANGED", 409)
    return source, rights_summary, source_ctx_digest


def resolve_stage(actor_id, session_id, stage_id, expected_version, data, request_id):
    resolve_request(data)
    try:
        stage_uuid = uuid.UUID(str(stage_id))
    except ValueError:
        raise CMSFailure("NOT_FOUND", 404) from None

    with policy_lock():
        lock_brain_curation(connection.alias)
        actor = User.objects.get(pk=actor_id)
        current_session(session_id, actor)
        stage = LearningTransferStage.objects.select_for_update().filter(pk=stage_uuid).first()
        if stage is None:
            raise CMSFailure("NOT_FOUND", 404)
        stage_scope(actor, stage)
        if stage.status in {"rejected", "imported"} or stage.import_job_id is not None:
            raise CMSFailure("INVALID_TRANSITION", 409)
        if type(expected_version) is not int or expected_version != stage.version:
            raise CMSFailure("STALE_REVISION", 412)
        artifact = AdminArtifact.objects.select_for_update().get(pk=stage.artifact_id)
        _stage_artifact_ready(artifact)
        if artifact.sha256 != stage.artifact_sha256:
            raise CMSFailure("ARTIFACT_CHANGED", 409)

        consume_step_up(session_id, actor, "learning_transfer_v2_resolve", str(stage.pk), data)

        next_seq = (stage.decisions.aggregate(Max("sequence"))["sequence__max"] or 0) + 1
        if data["decision"] == "reject":
            res_digest = digest({"stage_id": str(stage.pk), "decision": "rejected", "seq": next_seq})
            LearningTransferMappingDecision.objects.create(
                stage=stage, sequence=next_seq, decision="rejected", mapping={},
                resolution_digest=res_digest, reason=data["reason"], actor=actor, actor_ref=attribution(actor.pk),
            )
            stage.status = "rejected"
            stage.resolution = {}
            stage.resolution_digest = ""
            stage.version += 1
            stage.save(update_fields=("status", "resolution", "resolution_digest", "version", "updated_at"))
            AdminAuditEvent.objects.create(
                actor=actor, action="learning.transfer_v2_rejected", outcome="success",
                target_kind="learning-transfer-stage", target_key=str(stage.pk),
                base_revision=expected_version, new_revision=stage.version,
                reason="LEARNING_TRANSFER", request_id=request_id, diff=["stage_status"],
            )
            return stage

        document, _ = parse_bundle_v2(artifact_bytes(artifact), lock_references=True)
        manifest_by_key = {src["source_key"]: src for src in document["source_manifest"]}
        provided = {row["source_key"]: row["target_source_id"] for row in data["mappings"]}
        if set(provided) != set(manifest_by_key):
            raise CMSFailure("SOURCE_MAPPING_INCOMPLETE", 409)

        resolved_map = {}
        decision_map = {}
        for skey in sorted(manifest_by_key):
            src_entry = manifest_by_key[skey]
            source, rights_summary, source_ctx_digest = _verify_stage_mapping(actor, src_entry, provided[skey])
            resolved_map[skey] = {
                "target_source_id": source.pk,
                "source_version": rights_summary["resource_version"],
            }
            decision_map[skey] = {
                "target_source_id": source.pk,
                "source_version": rights_summary["resource_version"],
                "source_context_digest": source_ctx_digest,
                "origin_source_key": skey,
                "origin_bibliographic_digest": src_entry["bibliographic_digest"],
                "origin_source_context_digest": src_entry["source_context_digest"],
                "origin_doi": src_entry["normalized_doi"],
                "origin_pmid": src_entry["pmid"],
                "origin_title": src_entry["title"][:200],
            }

        res_digest = digest({
            "artifact_sha256": stage.artifact_sha256,
            "checksum": stage.checksum,
            "mappings": resolved_map,
        })
        LearningTransferMappingDecision.objects.create(
            stage=stage, sequence=next_seq, decision="resolved", mapping=decision_map,
            resolution_digest=res_digest, reason=data["reason"], actor=actor, actor_ref=attribution(actor.pk),
        )
        stage.status = "resolved"
        stage.resolution = resolved_map
        stage.resolution_digest = res_digest
        stage.version += 1
        stage.save(update_fields=("status", "resolution", "resolution_digest", "version", "updated_at"))
        AdminAuditEvent.objects.create(
            actor=actor, action="learning.transfer_v2_resolved", outcome="success",
            target_kind="learning-transfer-stage", target_key=str(stage.pk),
            base_revision=expected_version, new_revision=stage.version,
            reason="LEARNING_TRANSFER", request_id=request_id, diff=["source_mappings", "stage_status"],
        )
        return stage


def _stage_resolved_decision(stage):
    return stage.decisions.filter(
        decision="resolved", resolution_digest=stage.resolution_digest,
    ).order_by("-sequence").first()


def enqueue_import_v2(actor_id, session_id, data, request_id):
    """Validate resolved stage before delegating atomic job enqueue to cms_jobs."""
    from .cms_jobs import enqueue_job

    try:
        art_uuid = uuid.UUID(str(data["artifact_id"]))
        req_key = uuid.UUID(str(data["request_key"]))
    except (ValueError, TypeError, KeyError):
        raise CMSFailure("INVALID_FIELDS", 400) from None

    stage_id_raw = data.get("stage_id")

    with policy_lock():
        lock_brain_curation(connection.alias)
        actor = User.objects.get(pk=actor_id)
        current_session(session_id, actor)
        for cap in ("cms_enter", "cms_learning_view", "cms_learning_create", "cms_learning_edit", "cms_source_view", "cms_artifact_upload"):
            require(actor, cap)
        artifact = get_artifact(actor, art_uuid, lock=True)
        if stage_id_raw is None:
            raise CMSFailure("TRANSFER_V2_STAGE_REQUIRED", 409)
        try:
            stage_uuid = uuid.UUID(str(stage_id_raw))
        except ValueError:
            raise CMSFailure("INVALID_FIELDS", 400) from None

        # Allow idempotent replay on identical request_key even after stage status moved to imported
        actor_ref = attribution(actor.pk)
        existing_job = AdminJob.objects.filter(actor_ref=actor_ref, request_key=req_key).first()
        if existing_job is not None:
            if (existing_job.kind != "learning_import"
                    or existing_job.artifact_id != art_uuid
                    or existing_job.checkpoint.get("stage_id") != str(stage_uuid)):
                raise CMSFailure("IDEMPOTENCY_CONFLICT", 409)
            existing_stage = LearningTransferStage.objects.filter(pk=stage_uuid).first()
            if existing_stage is not None:
                stage_scope(actor, existing_stage)
            return enqueue_job(actor_id, session_id, str(art_uuid), str(req_key), request_id, kind="learning_import")

        stage = LearningTransferStage.objects.select_for_update().filter(pk=stage_uuid).first()
        if stage is None or stage.artifact_id != art_uuid:
            raise CMSFailure("NOT_FOUND", 404)
        stage_scope(actor, stage)
        if stage.status != "resolved":
            raise CMSFailure("TRANSFER_V2_STAGE_NOT_RESOLVED", 409)
        if stage.import_job_id is not None and stage.import_job.status in {"queued", "running", "reconciling", "succeeded"}:
            raise CMSFailure("IDEMPOTENCY_CONFLICT", 409)
        _stage_artifact_ready(artifact)
        if artifact.sha256 != stage.artifact_sha256:
            raise CMSFailure("ARTIFACT_CHANGED", 409)
        document, _ = parse_bundle_v2(artifact_bytes(artifact), lock_references=True)
        manifest_by_key = {src["source_key"]: src for src in document["source_manifest"]}
        if set(stage.resolution) != set(manifest_by_key):
            raise CMSFailure("SOURCE_MAPPING_INCOMPLETE", 409)
        decision = _stage_resolved_decision(stage)
        decision_map = decision.mapping if decision is not None and isinstance(decision.mapping, dict) else {}
        for skey, info in stage.resolution.items():
            dec_entry = decision_map.get(skey, {}) if isinstance(decision_map.get(skey), dict) else {}
            _verify_stage_mapping(
                actor,
                manifest_by_key[skey],
                info["target_source_id"],
                expected_version=info["source_version"],
                expected_context_digest=dec_entry.get("source_context_digest"),
            )

        job = enqueue_job(actor_id, session_id, str(art_uuid), str(req_key), request_id, kind="learning_import")
        job.checkpoint = {
            **job.checkpoint,
            "format": "v2",
            "stage_id": str(stage.pk),
            "resolution_digest": stage.resolution_digest,
            "origin_environment": document["origin_environment"],
            "export_policy_version": document["export_policy_version"],
        }
        job.save(update_fields=("checkpoint", "updated_at"))
        stage.import_job = job
        stage.save(update_fields=("import_job", "updated_at"))
        return job


def _reconstruct_item_row(kind, item_key, item):
    if kind == "quiz":
        fields = {
            "slug": item.slug,
            "title": item.title,
            "disorder_slug": item.disorder.slug if item.disorder_id else None,
            "questions": [
                {
                    "prompt": q.prompt,
                    "explanation": q.explanation,
                    "choices": [
                        {"text": c.text, "is_correct": bool(c.is_correct)}
                        for c in q.choices.order_by("sort_order", "pk")
                    ],
                }
                for q in item.questions.order_by("sort_order", "pk")
            ],
        }
    elif kind == "flashcard":
        fields = {
            "slug": item.slug,
            "front": item.front,
            "back": item.back,
            "hint": item.hint,
            "difficulty": item.difficulty,
            "concept_slug": item.concept.slug if item.concept_id else None,
            "disorder_slug": item.disorder.slug if item.disorder_id else None,
        }
    elif kind == "daily":
        fields = {
            "prompt": item.prompt,
            "explanation": item.explanation,
            "concept_slug": item.concept.slug if item.concept_id else None,
            "disorder_slug": item.disorder.slug if item.disorder_id else None,
            "choices": [
                {"text": c.text, "is_correct": bool(c.is_correct)}
                for c in item.choices.order_by("sort_order", "pk")
            ],
        }
    else:
        fields = {
            "slug": item.slug,
            "prompt": item.prompt,
            "explanation": item.explanation,
            "difficulty": item.difficulty,
            "target_concept_slug": item.target_concept.slug,
            "choices": [
                {"text": c.text, "is_correct": bool(c.is_correct), "concept_slug": c.concept.slug}
                for c in item.choices.select_related("concept").order_by("sort_order", "pk")
            ],
        }
    return {"kind": kind, "key": item_key, "fields": fields}


def execute_v2_import_job(job, raw, create_quiz, replace_questions, create_card, create_item, update_item, revision_etag):
    """Atomically create inactive drafts and bind claim-context-v2 evidence revisions from a resolved stage."""
    lock_brain_curation(connection.alias)
    stage_id = job.checkpoint.get("stage_id")
    if not stage_id:
        raise CMSFailure("TRANSFER_V2_STAGE_REQUIRED", 409)
    stage = LearningTransferStage.objects.select_for_update().filter(pk=stage_id).first()
    if (stage is None or stage.artifact_id != job.artifact_id
            or stage.artifact_sha256 != job.artifact.sha256
            or stage.status != "resolved"
            or stage.resolution_digest != job.checkpoint.get("resolution_digest")):
        raise CMSFailure("CHECKPOINT_INTEGRITY", 409)

    actor = User.objects.get(pk=job.actor_id)
    stage_scope(actor, stage)
    require(actor, "cms_artifact_upload")

    document, entries = parse_bundle_v2(raw, lock_references=True)
    manifest_by_key = {src["source_key"]: src for src in document["source_manifest"]}
    if set(stage.resolution) != set(manifest_by_key):
        raise CMSFailure("SOURCE_MAPPING_INCOMPLETE", 409)

    decision = _stage_resolved_decision(stage)
    decision_map = decision.mapping if decision is not None and isinstance(decision.mapping, dict) else {}
    mapped_sources = {}
    for skey, info in stage.resolution.items():
        dec_entry = decision_map.get(skey, {}) if isinstance(decision_map.get(skey), dict) else {}
        src, _, _ = _verify_stage_mapping(
            actor,
            manifest_by_key[skey],
            info["target_source_id"],
            expected_version=info["source_version"],
            expected_context_digest=dec_entry.get("source_context_digest"),
        )
        mapped_sources[skey] = src

    created = []
    created_items_by_key = {}
    for entry in entries:
        kind, data = entry["kind"], entry["creation"]
        args = (job.actor_id, job.session_id)
        if kind == "quiz":
            item = create_quiz(*args, data, uuid.uuid4())
            replace_questions(*args, item.pk, revision_etag(item), {"questions": entry["questions"]}, uuid.uuid4())
        elif kind == "flashcard":
            item = create_card(*args, data, uuid.uuid4())
        else:
            item = create_item(*args, kind, data, uuid.uuid4())
            update_item(*args, kind, item.pk, revision_etag(item), {
                "prompt": data["prompt"], "explanation": data["explanation"], "choices": entry["choices"],
            }, uuid.uuid4())
        created.append({"kind": kind, "resource_id": item.pk})
        created_items_by_key[entry["key"]] = (kind, item)

    ev_revisions = 0
    for binding in document["claim_bindings"]:
        item_key = binding["claim_path"].split("/", 1)[0]
        item_kind, item = created_items_by_key[item_key]
        reconstructed_row = _reconstruct_item_row(item_kind, item_key, item)
        if _portable_claim_context(reconstructed_row, binding["claim_path"]) != binding["claim_digest"]:
            raise CMSFailure("ARTIFACT_INVALID", 409)
        if item_kind == "quiz":
            q_idx = int(binding["claim_path"].rsplit("/", 1)[-1])
            target_obj = list(item.questions.order_by("sort_order", "pk"))[q_idx]
            ev_kind = "quiz-question"
        else:
            target_obj = item
            ev_kind = item_kind
        content_digest = _claim_context(ev_kind, target_obj)
        rev = LearningEvidenceRevision.objects.create(
            kind=ev_kind,
            target_pk=target_obj.pk,
            sequence=1,
            content_digest=content_digest,
            fingerprint_version=CLAIM_CONTEXT_VERSION,
            change_reason=f"LEARNING_TRANSFER_V2_IMPORT:{stage.pk}:{binding['claim_path']}"[:500],
            actor=actor,
        )
        for ref in binding["sources"]:
            src = mapped_sources[ref["source_key"]]
            LearningEvidenceSource.objects.create(
                revision=rev,
                source=src,
                locator=ref["locator"],
                source_digest=_source_context_digest(src),
            )
        AdminAuditEvent.objects.create(
            actor=actor, action="learning.evidence_revised", outcome="success",
            target_kind="learning-evidence", target_id=target_obj.pk, base_revision=0, new_revision=1,
            reason="LEARNING_TRANSFER", request_id=uuid.uuid4(), diff=["source"],
        )
        ev_revisions += 1

    stage.status = "imported"
    stage.import_job = job
    stage.version += 1
    stage.save(update_fields=("status", "import_job", "version", "updated_at"))
    return {
        "format": "v2",
        "stage_id": str(stage.pk),
        "items": len(created),
        "created": created,
        "evidence_revisions": ev_revisions,
        "scientific_review": "unreviewed",
    }


def verify_v2_download_rights(actor, artifact, raw):
    """Fail-closed re-evaluation of live content, evidence, source versions, and redistribution rights at download time."""
    if artifact.kind != "learning_export_json":
        return
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return
    if not isinstance(doc, dict) or doc.get("schema_version") != SCHEMA_V2:
        return
    require(actor, "cms_learning_view")
    require(actor, "cms_learning_export")
    require(actor, "cms_source_view")
    lock_brain_curation(connection.alias)

    document, _ = parse_bundle_v2(raw, lock_references=True)
    originating = AdminJob.objects.filter(
        output_artifact_id=artifact.pk, kind="learning_export", status="succeeded",
    ).first()
    if originating is None or originating.checkpoint.get("sha256") != hashlib.sha256(raw).hexdigest():
        raise CMSFailure("LEARNING_REDISTRIBUTION_DENIED", 409)
    export_binding = originating.checkpoint.get("v2_export_binding")
    if (not isinstance(export_binding, dict)
            or export_binding.get("content_checksum") != document["content_checksum"]
            or not isinstance(export_binding.get("items"), list)
            or not isinstance(export_binding.get("sources"), dict)):
        raise CMSFailure("LEARNING_REDISTRIBUTION_DENIED", 409)

    from .cms_learning_io import KINDS, _build_export_items, candidates, selection_items
    try:
        sel_items = selection_items([
            {"kind": row["kind"], "resource_id": row["resource_id"], "etag": '"' + str(row["etag"]) + '"'}
            for row in export_binding["items"]
        ])
    except (TypeError, KeyError, CMSFailure):
        raise CMSFailure("LEARNING_REDISTRIBUTION_DENIED", 409) from None
    if len(sel_items) != len(export_binding["items"]) or len(sel_items) != len(document["items"]):
        raise CMSFailure("LEARNING_REDISTRIBUTION_DENIED", 409)

    locked_rows = []
    for idx, entry in enumerate(sel_items):
        kind, pk = entry["kind"], entry["resource_id"]
        item_meta = export_binding["items"][idx]
        if (item_meta.get("kind") != kind or item_meta.get("resource_id") != pk
                or entry["etag"] != item_meta.get("etag")):
            raise CMSFailure("LEARNING_REDISTRIBUTION_DENIED", 409)
        obj = KINDS[kind].objects.select_for_update().filter(pk=pk).first()
        if obj is None or not candidates(kind).filter(pk=pk).exists():
            raise CMSFailure("LEARNING_EXPORT_PROTECTED", 409)
        if str(revision_etag(obj)) != item_meta["etag"]:
            raise CMSFailure("RESOURCE_VERSION_CHANGED", 409)
        live_binding = resource_binding(RIGHTS_KIND_MAP[kind], obj.pk, lock=True)
        if (live_binding["resource_version"] != item_meta["resource_version"]
                or live_binding["resource_digest"] != item_meta["resource_digest"]):
            raise CMSFailure("RESOURCE_VERSION_CHANGED", 409)
        locked_rows.append((kind, obj))

    live_items, _ = _build_export_items(locked_rows)
    for idx, (_, obj) in enumerate(locked_rows):
        kind = locked_rows[idx][0]
        item_meta = export_binding["items"][idx]
        if (digest(live_items[idx]) != item_meta["item_digest"]
                or live_items[idx]["fields"] != document["items"][idx]["fields"]):
            raise CMSFailure("RESOURCE_VERSION_CHANGED", 409)
        if _target_evidence_snapshot(kind, obj) != item_meta["targets"]:
            raise CMSFailure("LEARNING_REDISTRIBUTION_DENIED", 409)
        bound = [(ev_kind, target_obj, "", rev) for ev_kind, target_obj, _, rev in _item_evidence_rows(kind, obj)]
        _, live_item_rights, _, _, _ = _validate_claim_and_sources(actor, kind, obj, bound, lock=True)
        if live_item_rights != item_meta["rights_records"]:
            raise CMSFailure("LEARNING_REDISTRIBUTION_DENIED", 409)

    manifest_by_key = {src["source_key"]: src for src in document["source_manifest"]}
    if set(export_binding["sources"]) != set(manifest_by_key):
        raise CMSFailure("LEARNING_REDISTRIBUTION_DENIED", 409)
    for skey, src_meta in export_binding["sources"].items():
        src = SourceReference.objects.select_for_update().filter(pk=src_meta["source_id"]).first()
        if src is None:
            raise CMSFailure("SOURCE_ARCHIVED", 409)
        require_impact_scope(actor, source_impact(src))
        snap = source_snapshot(src)
        if snap["archived"] or snap["deleted"] or _source_superseded(src.pk):
            raise CMSFailure("SOURCE_ARCHIVED", 409)
        if _restricted_rights(src):
            raise CMSFailure("LEARNING_REDISTRIBUTION_DENIED", 409)
        s_ok, _, s_info = _redistribution_gate("source_reference", src.pk, "text", lock=True)
        if not s_ok or s_info["records"] != src_meta["rights_records"]:
            raise CMSFailure("LEARNING_REDISTRIBUTION_DENIED", 409)
        if (str(snap["resource_version"]) != src_meta["resource_version"]
                or _source_context_digest(src) != src_meta["source_context_digest"]):
            raise CMSFailure("RESOURCE_VERSION_CHANGED", 409)
        live_manifest_entry = _source_manifest_entry(src, lock=True)
        if (live_manifest_entry["bibliographic_digest"] != src_meta["bibliographic_digest"]
                or live_manifest_entry != manifest_by_key[skey]):
            raise CMSFailure("RESOURCE_VERSION_CHANGED", 409)
