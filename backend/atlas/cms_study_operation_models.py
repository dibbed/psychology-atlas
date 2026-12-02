"""Immutable support receipts; no learner evidence or private support text."""
from django.conf import settings
from django.db import models

from .cms_content_models import AppendOnlyModel


class StudyOperationReceipt(AppendOnlyModel):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    actor_ref = models.CharField(max_length=64)
    kind = models.CharField(max_length=24)
    resource_id = models.PositiveBigIntegerField()
    subject_id = models.PositiveBigIntegerField(null=True, blank=True)
    action = models.CharField(max_length=16)
    request_key = models.UUIDField(unique=True)
    request_digest = models.CharField(max_length=64)
    before_etag = models.CharField(max_length=66)
    after_etag = models.CharField(max_length=66)
    before_state = models.JSONField(default=dict, blank=True)
    after_state = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta(AppendOnlyModel.Meta):
        abstract = False
        constraints = [models.CheckConstraint(condition=(
            models.Q(kind="plan", action__in=("pause", "resume", "generate", "archive", "availability", "scopes"))
            | models.Q(kind="settings", action="settings_update")
            | models.Q(kind="block", action__in=("reschedule", "skip", "unlock", "repair_stuck"))
            | models.Q(kind="session", action="abandon")
            | models.Q(kind__in=("disorder_progress", "concept_progress"), action="reduce_progress")
            | models.Q(kind="flashcard_srs", action="reset_srs")
            | models.Q(kind__in=("activity", "quiz_attempt", "case_attempt", "feedback"), action="invalidate", subject_id__isnull=False)
            | models.Q(kind="case_attempt", action="repair_cursor")
            | models.Q(kind__in=("disorder_bookmark", "concept_bookmark", "therapy_bookmark"), action="remove_orphan")), name="ck_study_support_action"),
            models.UniqueConstraint(fields=("kind", "resource_id", "subject_id"), condition=models.Q(action="invalidate"), name="uq_study_evidence_invalidation")]
