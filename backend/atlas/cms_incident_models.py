"""Append-only owner operational decisions, separate from scientific approval."""
from django.conf import settings
from django.db import models

from .cms_content_models import AppendOnlyModel


class IncidentControlReceipt(AppendOnlyModel):
    version = models.PositiveBigIntegerField(unique=True)
    request_key = models.UUIDField(unique=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    actor_ref = models.CharField(max_length=64)
    action = models.CharField(max_length=24)
    reason = models.CharField(max_length=24)
    request_digest = models.CharField(max_length=64)
    import_paused = models.BooleanField()
    publication_paused = models.BooleanField()
    graph_generation = models.CharField(max_length=32, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta(AppendOnlyModel.Meta):
        constraints = [
            models.CheckConstraint(condition=models.Q(version__gt=0), name="ck_incident_version_positive"),
            models.CheckConstraint(condition=models.Q(action__in=("pause_import", "resume_import", "pause_publication", "resume_publication", "invalidate_graph")), name="ck_incident_action"),
            models.CheckConstraint(condition=models.Q(reason__in=("INCIDENT_SAFETY", "INCIDENT_INTEGRITY", "INCIDENT_MAINTENANCE")), name="ck_incident_reason"),
        ]
