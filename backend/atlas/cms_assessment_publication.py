"""Exact, metadata-only assessment publication; never publish protected items."""
from functools import partial

from . import cms_brain_publication as reviewed
from .cms_assessment_domains import SOURCE_LINKS
from .models import AssessmentPsychometricEvidence


def source_bindings(candidate, obj, tasks, action):
    additional = set()
    if getattr(candidate, "authorization_source_id", None):
        additional.add(candidate.authorization_source_id)
    if isinstance(candidate, AssessmentPsychometricEvidence):
        additional.add(candidate.study.source_id)
    return reviewed.source_bindings(candidate, obj, tasks, action, source_links=SOURCE_LINKS,
        additional_sources=additional, error_code="ASSESSMENT_SOURCE_REVIEW_REQUIRED")


write_reviewed = partial(reviewed.write_reviewed, source_links=SOURCE_LINKS)
source_link_snapshot = partial(reviewed.source_link_snapshot, source_links=SOURCE_LINKS)
