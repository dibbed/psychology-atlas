"""Intersect public selectors with explicit scoped reviews; legacy is no grant."""
from contextvars import ContextVar
from django.core.cache import cache
from django.db import connection
from django.db.models import CharField, Q, Value


RESOURCE_TYPES = {
    "SourceReference": "source_reference", "Category": "category", "Disorder": "disorder",
    "Symptom": "symptom", "Concept": "concept", "DSMRecord": "dsm_record",
    "Therapy": "therapy", "Technique": "technique", "Psychologist": "psychologist",
    "Theory": "theory", "TimelineEvent": "timeline_event", "ClinicalCase": "clinical_case",
    "Flashcard": "flashcard", "Quiz": "quiz", "DailyChallenge": "daily_challenge",
    "CognitiveDistortionPracticeItem": "distortion_practice", "BrainAnatomicalEntity": "brain_anatomical_entity",
    "BrainNetwork": "brain_network", "AssessmentInstrument": "assessment_instrument",
    "AssessmentVersion": "assessment_version", "AssessmentLanguageForm": "assessment_language_form",
    "AssessmentValidationStudy": "assessment_validation_study",
    "AssessmentPsychometricEvidence": "assessment_psychometric_evidence",
    "AssessmentAlias": "assessment_alias", "AssessmentAccess": "assessment_access",
    "AssessmentSource": "assessment_source", "AssessmentRelation": "assessment_relation",
    "DSMCorpus": "dsm_corpus", "DSMRecordRelation": "dsm_record_relation",
    "DisorderSymptom": "disorder_symptom", "DifferentialRelationship": "differential_relationship",
    "DisorderSource": "disorder_source", "DisorderConcept": "disorder_concept",
    "ConceptAlias": "concept_alias", "ConceptRelationship": "concept_relationship",
    "ConceptRelationshipSource": "concept_relationship_source", "ConceptSymptom": "concept_symptom",
    "ConceptSymptomSource": "concept_symptom_source", "ConceptSource": "concept_source",
    "TherapyFamily": "therapy_family", "TherapyClassification": "therapy_classification",
    "TherapyClassificationLink": "therapy_classification_link", "TherapyDisorder": "therapy_disorder",
    "TherapyTechnique": "therapy_technique", "TherapyConcept": "therapy_concept", "TechniqueConcept": "technique_concept",
    "TherapyAlias": "therapy_alias", "TechniqueAlias": "technique_alias", "TherapySource": "therapy_source",
    "TechniqueSource": "technique_source", "TherapyTechniqueSource": "therapy_technique_source",
    "TherapyDisorderSource": "therapy_disorder_source", "TherapyConceptSource": "therapy_concept_source",
    "TechniqueConceptSource": "technique_concept_source",
}

from .cms_history_domains import FIELDS as HISTORY_FIELDS
from .cms_brain_domains import FIELDS as BRAIN_FIELDS

RESOURCE_TYPES.update({model.__name__: kind.replace("-", "_") for kind, (model, _, _, _) in BRAIN_FIELDS.items()})

RESOURCE_TYPES.update({model.__name__: kind.replace("-", "_") for kind, (model, _, _) in HISTORY_FIELDS.items()})

_request_index = ContextVar("atlas_public_rights_index", default=None)


class PublicRightsContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = _request_index.set({})
        try:
            return self.get_response(request)
        finally:
            _request_index.reset(token)


def _public_index():
    from .cms_governance import EXACT_RIGHTS_TYPES
    from .cms_governance_models import GovernanceRecord
    from .cms_content_models import ContentState
    from .cms_source_models import SourceState
    from .cms_learning_lifecycle_models import LearningArchiveReceipt, LearningPublicationBinding
    holder = _request_index.get()
    token = (connection.atomic_blocks[-1] if connection.in_atomic_block else None, cache.get("atlas_public_rights_revision"))
    if holder is not None and holder.get("token") == token:
        return holder["index"]
    if holder is None and connection.in_atomic_block:
        local = getattr(connection, "_atlas_public_rights_index", None)
        if local and local[0] == token:
            return local[1]
    # A process-local cache cannot observe another worker's rights revocation.
    scopes = GovernanceRecord.objects.filter(kind="rights").exclude(
        resource_type__in=EXACT_RIGHTS_TYPES,
    ).order_by().values_list(
        "resource_type", "resource_id", "material", "intended_use")
    inactive = SourceState.objects.filter(Q(archived=True) | Q(deleted=True)).order_by().annotate(
        kind=Value("source_reference", output_field=CharField()),
        material=Value("__lifecycle__", output_field=CharField()),
        use=Value("public_display", output_field=CharField()),
    ).values_list("kind", "source_pk", "material", "use")
    archived = LearningArchiveReceipt.objects.order_by().annotate(
        material=Value("__archive__", output_field=CharField()),
        use=Value("public_display", output_field=CharField()),
    ).values_list("kind", "resource_id", "material", "use")
    publications = ContentState.objects.filter(publication_receipt__isnull=False).order_by().annotate(
        material=Value("__publication__", output_field=CharField()),
        receipt_key=Value("", output_field=CharField()),
    ).values_list("kind", "canonical_pk", "material", "receipt_key")
    learning_publications = LearningPublicationBinding.objects.order_by().annotate(
        material=Value("__publication__", output_field=CharField()),
        receipt_key=Value("", output_field=CharField()),
    ).values_list("kind", "resource_id", "material", "receipt_key")
    rows = list(scopes.union(inactive, archived, publications, learning_publications))
    index = {"scopes": {row for row in rows if row[2] not in {"__lifecycle__", "__archive__", "__publication__"}},
             "inactive_sources": {row[1] for row in rows if row[2] == "__lifecycle__"},
             "learning_archives": {(row[0], row[1]) for row in rows if row[2] == "__archive__"},
             "publications": {(row[0].replace("-", "_"), row[1]) for row in rows if row[2] == "__publication__"},
             "publication_checks": {}, "receipt_checks": {}}
    if holder is not None:
        holder.update(token=token, index=index)
    elif connection.in_atomic_block:
        connection._atlas_public_rights_index = (token, index)
    return index


def registered_scopes():
    return _public_index()["scopes"]


def public_cache_safe():
    index = _public_index()
    return not any(index[key] for key in ("scopes", "inactive_sources", "learning_archives", "publications"))


def _publication_visible(resource_type, pk):
    index = _public_index()
    key = (resource_type, pk)
    if key not in index["publications"]:
        return True
    checks = index["publication_checks"]
    if key not in checks:
        if resource_type in {"quiz", "flashcard", "daily_challenge", "distortion_practice"}:
            from .cms_learning_publication import binding_visible
            checks[key] = binding_visible(resource_type, pk, index["receipt_checks"])
            return checks[key]
        from .cms_content import canonical_snapshot, digest
        from .cms_content_models import ContentState
        from .cms_domains import DOMAIN_SPECS
        from .cms_editorial_publication import publication_receipt_current, REVIEWED_ADAPTERS
        kind = resource_type.replace("_", "-")
        state = ContentState.objects.filter(kind=kind, canonical_pk=pk).first()
        obj = DOMAIN_SPECS[kind]["model"].objects.filter(pk=pk).first()
        visible = bool(state and state.publication_receipt_id and state.publication != ContentState.Publication.WITHDRAWN
                       and obj and state.canonical_digest == digest(canonical_snapshot(kind, obj)))
        domain = DOMAIN_SPECS[kind]["domain"]
        if visible and domain in REVIEWED_ADAPTERS:
            effect = next((row for row in state.publication_receipt.effects if row["state_id"] == str(state.pk)), {})
            visible = effect.get(domain + "_source_digest") == digest(REVIEWED_ADAPTERS[domain].source_link_snapshot(obj))
        if visible:
            receipts = index["receipt_checks"]
            if state.publication_receipt_id not in receipts:
                receipts[state.publication_receipt_id] = publication_receipt_current(state.publication_receipt_id)
            visible = receipts[state.publication_receipt_id]
        checks[key] = visible
    return checks[key]


def publication_visible(resource_type, pk):
    """Receipt-only gate, including for archived historical material."""
    return _publication_visible(resource_type, pk)


def managed_publication(resource_type, pk):
    return (resource_type, pk) in _public_index()["publications"]


def learning_archived(kind, pk):
    return (kind, pk) in _public_index()["learning_archives"]


def _eligible(resource_type, pk, material, intended_use):
    from .cms_governance import resource_binding, rights_eligibility
    from .cms_policy import CMSFailure
    try:
        version = resource_binding(resource_type, pk)["resource_version"]
        return rights_eligibility(resource_type, pk, version, material, intended_use)["eligible"]
    except CMSFailure:
        return False


def public_rights(queryset, resource_type, material="metadata", intended_use="public_display"):
    if queryset.model.__name__ in {"Quiz", "Flashcard", "DailyChallenge", "CognitiveDistortionPracticeItem"}:
        queryset = queryset.filter(archived_at__isnull=True)
    blocked = set(_public_index()["inactive_sources"]) if resource_type == "source_reference" else set()
    targets = {pk for kind, pk, content, use in registered_scopes()
               if (kind, content, use) == (resource_type, material, intended_use)}
    for pk in targets:
        if not _eligible(resource_type, pk, material, intended_use):
            blocked.add(pk)
    blocked.update(pk for kind, pk in _public_index()["publications"]
                   if kind == resource_type and not _publication_visible(kind, pk))
    return queryset.exclude(pk__in=blocked) if blocked else queryset


def public_resources(model):
    """Public read overlay; never replace the canonical/scientific managers."""
    kind = RESOURCE_TYPES[model.__name__]
    rows = model.objects.all()
    if kind == "dsm_record":
        from .models import DSMCorpus
        visible_corpus = public_rights(DSMCorpus.objects.filter(is_active=True), "dsm_corpus")
        rows = rows.filter(corpus__in=visible_corpus.order_by("-version_date", "-id").values("pk")[:1])
    elif kind == "therapy":
        from .models import TherapyFamily
        rows = rows.filter(family__in=public_resources(TherapyFamily).filter(is_active=True))
    return public_rights(rows, kind)


def public_items(queryset):
    kind = RESOURCE_TYPES[queryset.model.__name__]
    return public_rights(public_rights(queryset, kind), kind, "item")


def public_visible(obj, material="metadata", intended_use="public_display"):
    if obj is None:
        return False
    kind = RESOURCE_TYPES.get(type(obj).__name__)
    if kind is None:
        return True
    if kind in {"quiz", "flashcard", "daily_challenge", "distortion_practice"} and obj.archived_at is not None:
        return False
    if kind == "therapy" and not scope_visible("therapy_family", obj.family_id):
        return False
    return scope_visible(kind, obj.pk, material, intended_use)


def scope_visible(kind, pk, material="metadata", intended_use="public_display"):
    archive_kind = {"daily_challenge": "daily", "distortion_practice": "distortions"}.get(kind, kind)
    if learning_archived(archive_kind, pk) or not _publication_visible(kind, pk):
        return False
    if kind == "source_reference" and pk in _public_index()["inactive_sources"]:
        return False
    if (kind, pk, material, intended_use) not in registered_scopes():
        return True
    return _eligible(kind, pk, material, intended_use)


def public_summary(obj, english, translated=""):
    if not public_visible(obj, "text"):
        return ""
    return (translated if public_visible(obj, "translation") else "") or english


class PublicReadMixin:
    def get_queryset(self):
        queryset = super().get_queryset()
        kind = RESOURCE_TYPES.get(queryset.model.__name__)
        return public_rights(queryset, kind) if kind else queryset
