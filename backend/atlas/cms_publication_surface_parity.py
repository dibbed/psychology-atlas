"""Bounded, read-only public-root witness for sealed CMS candidate previews.

Never calls a public serializer with draft data, never edits canonical rows,
never grants scientific or rights permission and never predicts post-Apply
visibility. The source of *current* public root eligibility is exactly the
same Django queryset used by the corresponding public read API, Search and
Graph. Indirect roots are represented explicitly as unknown when unresolved.
"""

from .cms_domains import DOMAIN_SPECS
from .cms_policy import CMSFailure


# A root path navigates *typed* foreign keys from a selected proposal to an
# existing canonical public root. Empty path means the selected canonical
# itself would be the root. A relation edit may affect both its old and new
# roots; inspect both. Network-only records have no direct public network
# reader in the current atlas URL surface and therefore must stay unresolved.
_PUBLIC_ROOT_PATHS = {
    "brain-anatomical-entity": ((),),
    "brain-anatomical-alias": (("entity",),),
    "brain-anatomical-entity-source": (("entity",),),
    "brain-hierarchy-link": (("child",), ("parent",)),
    "brain-hierarchy-link-source": (
        ("relationship", "child"), ("relationship", "parent"),
    ),
    "brain-network": (),
    "brain-network-alias": (),
    "brain-network-source": (),
    "brain-external-identifier": (("entity",),),
    "brain-network-membership": (("entity",),),
    "brain-network-membership-source": (("relationship", "entity"),),
    "brain-functional-association": (("entity",),),
    "brain-functional-association-source": (("relationship", "entity"),),
    "assessment-instrument": ((),),
    "assessment-alias": (("instrument",), ("version", "instrument")),
    "assessment-version": (("instrument",),),
    "assessment-language-form": (("version", "instrument"),),
    "assessment-validation-study": (("version", "instrument"),),
    "assessment-psychometric-evidence": (("study", "version", "instrument"),),
    "assessment-access": (("version", "instrument"),),
    "assessment-relation": (("version", "instrument"),),
    "assessment-source": (
        ("instrument",), ("version", "instrument"),
        ("language_form", "version", "instrument"),
        ("relation", "version", "instrument"),
    ),
}

_EDITORIAL_ROOTS = {
    "category": ("category", ((),)),
    "disorder": ("disorder", ((),)),
    "symptom": ("symptom", ((),)),
    "disorder-symptom": ("disorder", (("disorder",),)),
    "differential-relationship": ("disorder", (("disorder",), ("related_disorder",))),
    "disorder-source": ("disorder", (("disorder",),)),
    "concept": ("concept", ((),)),
    "concept-relationship": ("concept", (("source_concept",), ("target_concept",))),
    "concept-alias": ("concept", (("concept",),)),
    "concept-relationship-source": (
        "concept", (("relationship", "source_concept"), ("relationship", "target_concept"))),
    "concept-symptom": ("concept", (("concept",),)),
    "concept-symptom-source": ("concept", (("relationship", "concept"),)),
    "disorder-concept": ("disorder", (("disorder",),)),
    "concept-source": ("concept", (("concept",),)),
    "dsm-corpus": ("dsm_corpus", ((),)),
    "dsm-record": ("dsm_record", ((),)),
    "dsm-record-relation": ("dsm_record", (("source",), ("target",))),
    "therapy-family": ("therapy_family", ((),)),
    "therapy-classification": ("therapy_classification", ((),)),
    "therapy": ("therapy", ((),)),
    "technique": ("technique", ((),)),
}
for kind, path in {
    "therapy-classification-link": ("therapy",), "therapy-disorder": ("therapy",),
    "therapy-technique": ("therapy",), "therapy-concept": ("therapy",),
    "therapy-alias": ("therapy",), "therapy-source": ("therapy",),
    "therapy-technique-source": ("relationship", "therapy"),
    "therapy-disorder-source": ("relationship", "therapy"),
    "therapy-concept-source": ("relationship", "therapy"),
    "technique-concept": ("technique",), "technique-alias": ("technique",),
    "technique-source": ("technique",), "technique-concept-source": ("relationship", "technique"),
}.items():
    _EDITORIAL_ROOTS[kind] = (path[-1], (path,))
from .cms_history_domains import FIELDS as HISTORY_FIELDS

for kind in HISTORY_FIELDS:
    root = ("timeline_event" if kind.startswith("timeline-") else kind.split("-")[0])
    parent = "event" if root == "timeline_event" else root
    if kind == root.replace("_", "-"):
        paths = ((),)
    elif kind in {"psychologist-psychologist", "theory-theory"}:
        paths = ((parent,), ("related_" + parent,))
    elif kind in {"psychologist-psychologist-source", "theory-theory-source"}:
        paths = (("relationship", parent), ("relationship", "related_" + parent))
    elif kind.endswith("-source") and kind not in {"psychologist-source", "theory-source", "timeline-event-source"}:
        paths = (("relationship", parent),)
    else:
        paths = ((parent,),)
    _EDITORIAL_ROOTS[kind] = (root, paths)
_PUBLIC_ROOT_PATHS.update({kind: paths for kind, (_, paths) in _EDITORIAL_ROOTS.items()})
_DEFAULT_ROOTS = {"brain": "brain_anatomical_entity", "assessment": "assessment_instrument"}
_SELECTOR_NAMES = {
    "brain_anatomical_entity": "public_anatomy",
    "assessment_instrument": "public_sets.instruments",
    "category": "public_categories",
    "disorder": "DisorderDetailView.get_queryset",
    "concept": "ConceptDetailView.get_queryset",
    "symptom": "public_search_symptoms",
    "dsm_corpus": "active_dsm_corpus",
    "dsm_record": "DSMRecordDetailView.get_queryset",
    "therapy": "_therapy_detail_queryset",
    "technique": "TechniqueDetailView.get_queryset",
    "therapy_family": "therapy_taxonomy",
    "therapy_classification": "therapy_taxonomy",
    "psychologist": "PsychologistDetailView.get_queryset",
    "theory": "TheoryDetailView.get_queryset",
    "timeline_event": "TimelineEventDetailView.get_queryset",
}


def _visible_roots(root, ids):
    if not ids:
        return set()
    if root == "brain_anatomical_entity":
        from .brain_publication import public_anatomy
        queryset = public_anatomy()
    elif root == "assessment_instrument":
        from .assessment_views import public_sets
        queryset = public_sets()["instruments"]
    elif root == "dsm_corpus":
        from .dsm_views import _active_corpus
        corpus = _active_corpus()
        return {corpus.pk} if corpus and corpus.pk in ids else set()
    elif root == "dsm_record":
        from .dsm_views import DSMRecordDetailView
        queryset = DSMRecordDetailView().get_queryset()
    elif root in {"psychologist", "theory", "timeline_event"}:
        from .cms_public_rights import public_resources
        from .models import Psychologist, Theory, TimelineEvent
        queryset = public_resources({"psychologist": Psychologist, "theory": Theory,
                                     "timeline_event": TimelineEvent}[root]).filter(is_active=True)
    elif root in {"therapy", "technique", "therapy_family", "therapy_classification"}:
        from .cms_public_rights import public_resources
        from .models import Technique, Therapy, TherapyClassification, TherapyFamily
        queryset = public_resources({"therapy": Therapy, "technique": Technique,
                                     "therapy_family": TherapyFamily,
                                     "therapy_classification": TherapyClassification}[root]).filter(is_active=True)
    else:
        from .views import ConceptDetailView, DisorderDetailView, public_categories, public_search_symptoms
        queryset = {
            "category": public_categories, "symptom": public_search_symptoms,
            "concept": ConceptDetailView().get_queryset,
            "disorder": DisorderDetailView().get_queryset,
        }[root]()
    return set(queryset.filter(pk__in=ids).values_list("pk", flat=True))


def _root_of_path(model, canonical, payload, path, *, projected):
    if not path:
        return canonical.pk if canonical is not None else None
    instance = canonical
    for index, field_name in enumerate(path):
        field = model._meta.get_field(field_name)
        if not field.is_relation or not field.many_to_one:
            raise CMSFailure("PUBLIC_ROOT_TYPE_UNVERIFIABLE", 409)
        if index == 0 and projected and field_name in payload:
            pk = payload[field_name]
        elif index == 0 and projected and field.attname in payload:
            pk = payload[field.attname]
        elif instance is not None:
            pk = getattr(instance, field.attname, None)
        else:
            return None
        # Even a valid proposal can have an optional parent. Don't infer an
        # ancestor from a hidden/invalid identifier.
        if type(pk) is not int or not 0 < pk < 2**63:
            return None
        model = field.remote_field.model
        if index + 1 < len(path):
            instance = model.objects.filter(pk=pk).first()
            if instance is None:
                return None
        else:
            return pk
    return None


def _root_candidates(kind, state):
    if kind not in _PUBLIC_ROOT_PATHS:
        raise CMSFailure("PUBLIC_ROOT_TYPE_UNVERIFIABLE", 409)
    paths = _PUBLIC_ROOT_PATHS[kind]
    if not paths:
        return (), "indirect_root_unmapped"
    model = DOMAIN_SPECS[kind]["model"]
    canonical = None
    if state.canonical_pk is not None:
        canonical = model.objects.select_for_update().filter(
            pk=state.canonical_pk,
        ).first()
        if canonical is None:
            raise CMSFailure("PUBLIC_ROOT_BASE_STALE", 409)
    payload = state.current_revision.payload
    ids = set()
    for path in paths:
        current = _root_of_path(model, canonical, payload, path, projected=True)
        if current is not None:
            ids.add(current)
        if canonical is not None:
            historical = _root_of_path(model, canonical, {}, path, projected=False)
            if historical is not None:
                ids.add(historical)
    if len(ids) > 8:
        raise CMSFailure("PUBLIC_ROOT_LIMIT_EXCEEDED", 409)
    if not ids:
        return (), "root_not_created" if paths == ((),) else "root_unresolved"
    return tuple(sorted(ids)), "resolved"


def public_root_witnesses(domain, items, states):
    """Check public root selectors once per domain and disclose aggregates only.

    Each item has the same revision/selection identity already rechecked by the
    caller. Return only bounded counts, never root IDs, public article data,
    draft names, aliases, source/evidence, or learner records.
    """
    if len(items) != len(states) or len(items) > 20:
        raise CMSFailure("PUBLIC_ROOT_LIMIT_EXCEEDED", 409)
    if domain == "learning":
        return [{
            "schema": "cms-current-public-root-v1",
            "status": "learning_candidate_inactive",
            "root_type": None,
            "root_count": 0,
            "visible_count": 0,
            "candidate_public": False,
            "post_apply_projection_available": False,
        } for _ in items]
    if domain not in {"brain", "assessment", "core", "dsm", "therapy", "history"}:
        raise CMSFailure("PUBLIC_ROOT_DOMAIN_UNVERIFIABLE", 409)

    roots = []
    candidates = {}
    for item, state in zip(items, states):
        if (state is None or item["kind"] != state.kind
                or DOMAIN_SPECS[state.kind]["domain"] != domain):
            raise CMSFailure("PUBLIC_ROOT_REVISION_UNVERIFIABLE", 409)
        ids, status = _root_candidates(item["kind"], state)
        root_type = _EDITORIAL_ROOTS[state.kind][0] if state.kind in _EDITORIAL_ROOTS else _DEFAULT_ROOTS[domain]
        roots.append((ids, status, root_type))
        candidates.setdefault(root_type, set()).update(ids)
    if sum(map(len, candidates.values())) > 160:
        raise CMSFailure("PUBLIC_ROOT_LIMIT_EXCEEDED", 409)

    visible = {root: _visible_roots(root, ids) for root, ids in candidates.items()}
    report = []
    for identifiers, reason, root_type in roots:
        count = len(identifiers)
        visible_count = len(visible[root_type].intersection(identifiers))
        status = reason
        if identifiers:
            status = ("visible_public_root" if visible_count == count
                      else "hidden_public_root" if visible_count == 0
                      else "mixed_public_roots")
        report.append({
            "schema": "cms-current-public-root-v1",
            "status": status,
            "root_type": root_type,
            "root_count": count,
            "visible_count": visible_count,
            "candidate_public": False,
            "post_apply_projection_available": False,
            "selector": _SELECTOR_NAMES[root_type],
            "scope": "current_public_canonical_only_not_draft_or_after_apply",
        })
    return report
