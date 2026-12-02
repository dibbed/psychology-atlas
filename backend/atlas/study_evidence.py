"""Effective learning evidence excludes audited compensatory invalidations.

Historical rows are retained and remain available to authorized historical readers.
A correction never fabricates an attempt, activity, answer, or completion.
"""
from django.db.models import Exists, OuterRef

from .cms_study_operation_models import StudyOperationReceipt


def eligible_evidence(rows, kind):
    invalidated = StudyOperationReceipt.objects.filter(
        kind=kind, action="invalidate", resource_id=OuterRef("pk"), subject_id=OuterRef("user_id"))
    return rows.filter(~Exists(invalidated))
