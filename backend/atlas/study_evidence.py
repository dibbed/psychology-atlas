"""Effective learning evidence excludes audited compensatory invalidations.

Historical rows are retained and remain available to authorized historical readers.
A correction never fabricates an attempt, activity, answer, or completion.
"""
from django.db.models import CharField, Exists, OuterRef, Q
from django.db.models.fields.json import KeyTextTransform
from django.db.models.functions import Cast

from .cms_study_operation_models import StudyOperationReceipt


def eligible_evidence(rows, kind):
    invalidated = StudyOperationReceipt.objects.filter(
        kind=kind, action="invalidate", resource_id=OuterRef("pk"), subject_id=OuterRef("user_id"))
    rows = rows.filter(~Exists(invalidated))
    if kind == "activity":
        # Explicit attempt lineage only. Legacy activities without an attempt ID
        # are not guessed by timestamps or scores; they can be corrected separately.
        rows = rows.annotate(_attempt_lineage=Cast(KeyTextTransform("attempt_id", "metadata"), CharField()))
        for activity_kind, attempt_kind in (("quiz_completed", "quiz_attempt"), ("case_completed", "case_attempt")):
            linked = StudyOperationReceipt.objects.filter(
                kind=attempt_kind, action="invalidate", subject_id=OuterRef("user_id")
            ).annotate(_resource_text=Cast("resource_id", CharField())).filter(_resource_text=OuterRef("_attempt_lineage"))
            rows = rows.exclude(Q(activity_type=activity_kind) & Exists(linked))
    return rows
