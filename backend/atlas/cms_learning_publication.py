"""W16-09: exact, independently reviewed activation of Learning identities.

No content copy, key rewrite, synthetic approval or learner-side mutation.
Withdrawal hides the released identity without making historical material editable.
"""
from .brain_publication import source_is_resolved
from .cms_governance import LEARNING_RIGHTS_TYPES, source_snapshot
from .cms_learning_fingerprint import KIND_MODELS, MAX_QUESTIONS, draft_fingerprint
from .cms_learning_lifecycle_models import LearningPublicationBinding
from .cms_policy import CMSFailure
from .models import SourceReference, StudyActivity, QuizAttempt, UserFlashcardProgress

MATERIALS = ("metadata", "text", "translation", "item")


def _history(kind, item):
    if kind == "quiz":
        return (QuizAttempt.objects.filter(quiz=item).exists()
                or StudyActivity.objects.filter(quiz=item).exists())
    if kind == "flashcard":
        return (UserFlashcardProgress.objects.filter(flashcard=item).exists()
                or StudyActivity.objects.filter(flashcard=item).exists())
    return item.attempts.exists()


def _claims(kind, item):
    from .cms_learning_evidence import _latest, _state

    targets = list(item.questions.order_by("pk")[:MAX_QUESTIONS + 1]) if kind == "quiz" else [item]
    if not targets or len(targets) > MAX_QUESTIONS:
        raise CMSFailure("PUBLICATION_CONTENT_INVALID", 409)
    evidence_kind, field = {
        "quiz": ("quiz-question", "explanation"), "flashcard": ("flashcard", "back"),
        "daily_challenge": ("daily", "explanation"), "distortion_practice": ("distortions", "explanation"),
    }[kind]
    sources, revisions = set(), []
    for target in targets:
        revision = _latest(evidence_kind, target.pk)
        active = kind != "quiz" or target.is_active
        if not revision:
            if active:
                raise CMSFailure("LEARNING_CLAIM_EVIDENCE_REQUIRED", 409)
            continue
        state, _ = _state(evidence_kind, target, field, revision)
        if len(state["links"]) > 10:
            raise CMSFailure("DEPENDENCY_UNVERIFIABLE", 409)
        if state["status"] != "source_attached_unreviewed":
            if active or state["links"]:
                raise CMSFailure("LEARNING_CLAIM_EVIDENCE_REQUIRED", 409)
            continue
        sources.update(link["source_id"] for link in state["links"])
        revisions.append(revision.pk)
    if not sources:
        raise CMSFailure("LEARNING_CLAIM_EVIDENCE_REQUIRED", 409)
    return sorted(sources), revisions


def _evidence(kind, item, *, lock=True):
    from .cms_editorial_publication import _scoped_rights_evidence
    content = draft_fingerprint(kind, item, normalize_activation=True, lock=lock)
    if content["content_issues"]:
        raise CMSFailure("PUBLICATION_CONTENT_INVALID", 409)
    source_ids, revisions = _claims(kind, item)
    sources = source_snapshot(source_ids, lock=lock)
    if (sources["missing_source_ids"] or sources["unavailable_source_ids"]
            or not all(source_is_resolved(row) for row in SourceReference.objects.filter(pk__in=source_ids))):
        raise CMSFailure("SOURCE_UNAVAILABLE", 409)
    rights = _scoped_rights_evidence(LEARNING_RIGHTS_TYPES[kind], item.pk, MATERIALS)
    source_rights = [{"source_id": pk, "rights": _scoped_rights_evidence("source_reference", pk, ("metadata",))}
                     for pk in source_ids]
    return {"kind": kind, "resource_id": item.pk, "content_digest": content["content_digest"],
            "claim_revisions": revisions, "source_ids": source_ids, "sources": sources["source_digest"],
            "rights": rights, "source_rights": source_rights, "materials": list(MATERIALS)}


def _attestations(plan, source_ids):
    from .cms_publication_attestations import KINDS, _latest_states
    latest, eligible = _latest_states(plan)
    if (not all(eligible.get(kind) for kind in KINDS)
            or any(latest[kind].evidence_source_ids != source_ids for kind in KINDS)
            or not set(MATERIALS) <= set(latest["rights"].rights_scope)):
        raise CMSFailure("LEARNING_ATTESTATIONS_REQUIRED", 409)
    return {kind: latest[kind].pk for kind in KINDS}


def check_items(actor, plan):
    from .cms_publication_selection import MAX_RIGHTS_SOURCES, _resolve

    budget = {"remaining": MAX_RIGHTS_SOURCES}
    items, evidence, sources = [], [], set()
    for action, bound in zip(plan.manifest["actions"], plan.dossier.selection.selection["items"]):
        kind, pk = action["kind"], action["resource_id"]
        if action["action"] != "activate" or kind not in KIND_MODELS:
            raise CMSFailure("PUBLICATION_ACTION_MISMATCH", 409)
        current = _resolve(actor, "learning", {**action, "expected_digest": action["fingerprint"]},
                           enforce_digest=False, include_rights=True, rights_budget=budget)
        if current != bound:
            raise CMSFailure("PUBLICATION_MANIFEST_STALE", 409)
        if current["content_issues"] or current["learning_evidence"]["issues"]:
            raise CMSFailure("PUBLICATION_CONTENT_INVALID", 409)
        item = KIND_MODELS[kind].objects.select_for_update().get(pk=pk)
        if (item.seed_managed or item.is_active or item.archived_at is not None or _history(kind, item)
                or LearningPublicationBinding.objects.filter(kind=kind, resource_id=pk).exists()):
            raise CMSFailure("LEARNING_HISTORY_OR_PUBLIC", 409)
        bound_evidence = _evidence(kind, item)
        evidence.append(bound_evidence)
        sources.update(bound_evidence["source_ids"])
        items.append((kind, item))
    if not evidence or len(sources) > MAX_RIGHTS_SOURCES:
        raise CMSFailure("LEARNING_CLAIM_EVIDENCE_REQUIRED", 409)
    attestations = _attestations(plan, sorted(sources))
    for row in evidence:
        row["attestations"] = attestations
    return items, evidence


def activate(items, evidence):
    effects = []
    for (kind, item), row in zip(items, evidence):
        before = draft_fingerprint(kind, item)["content_digest"]
        item.is_active = True
        item.save(update_fields=["is_active", "updated_at"])
        after = draft_fingerprint(kind, item, normalize_activation=True)["content_digest"]
        if after != row["content_digest"]:
            raise CMSFailure("PUBLICATION_CANONICAL_CONFLICT", 409)
        effects.append({"kind": kind, "canonical_id": item.pk, "revision": None,
                        "action": "activate", "before_digest": before, "after_digest": after})
    return effects


def bind_receipt(receipt):
    for effect in receipt.effects:
        LearningPublicationBinding.objects.create(
            kind=effect["kind"], resource_id=effect["canonical_id"], receipt=receipt,
            content_digest=effect["after_digest"])


def receipt_current(receipt):
    """Verify *all* evidence and identities of one atomic release."""
    from .cms_publication_manifest import _validated_manifest
    _validated_manifest(receipt.plan)
    sources = sorted({pk for row in receipt.approval.evidence for pk in row["source_ids"]})
    attestations = _attestations(receipt.plan, sources)
    bindings = {(row.kind, row.resource_id): row for row in receipt.learning_bindings.all()}
    if not bindings or len(bindings) != len(receipt.approval.evidence) or len(bindings) != len(receipt.effects):
        return False
    effects = {(row["kind"], row["canonical_id"]): row for row in receipt.effects}
    for row in receipt.approval.evidence:
        kind, pk = row["kind"], row["resource_id"]
        binding, effect = bindings.get((kind, pk)), effects.get((kind, pk))
        item = KIND_MODELS[kind].objects.select_for_update().filter(pk=pk).first()
        if (not binding or not effect or item is None or item.seed_managed
                or binding.content_digest != effect["after_digest"]
                or binding.content_digest != row["content_digest"]):
            return False
        # Archive is a lifecycle operation, not a change to reviewed material.
        # Preserve readable history only while its exact evidence remains valid.
        if not item.is_active and item.archived_at is None:
            return False
        current = _evidence(kind, item)
        if {**current, "attestations": attestations} != row:
            return False
    return True


def binding_visible(kind, pk, receipts):
    from .cms_editorial_publication import publication_receipt_current
    binding = LearningPublicationBinding.objects.filter(kind=kind, resource_id=pk).first()
    if binding is None:
        return False
    if binding.receipt_id not in receipts:
        receipts[binding.receipt_id] = publication_receipt_current(binding.receipt_id)
    return receipts[binding.receipt_id]
