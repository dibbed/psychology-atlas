"""Append-only learning archive evidence; canonical learner rows are retained."""
import uuid

from django.conf import settings
from django.db import models

from .cms_content_models import AppendOnlyModel


class LearningArchiveReceipt(AppendOnlyModel):
    kind = models.CharField(max_length=16, choices=(
        ("quiz", "Quiz"), ("flashcard", "Flashcard"),
        ("daily", "Daily"), ("distortions", "Distortions"),
    ))
    resource_id = models.PositiveBigIntegerField()
    original_etag = models.PositiveBigIntegerField()
    request_digest = models.CharField(max_length=64)
    idempotency_key = models.UUIDField(unique=True)
    archived_at = models.DateTimeField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    actor_ref = models.CharField(max_length=64)

    class Meta(AppendOnlyModel.Meta):
        abstract = False
        constraints = [
            models.UniqueConstraint(fields=("kind", "resource_id"), name="uq_learning_archive_resource"),
            models.CheckConstraint(condition=models.Q(kind__in=("quiz", "flashcard", "daily", "distortions")),
                                   name="ck_learning_archive_kind"),
        ]


class LearningPublicationBinding(AppendOnlyModel):
    """One immutable released identity, tied to the atomic publication receipt."""

    kind = models.CharField(max_length=24)
    resource_id = models.PositiveBigIntegerField()
    receipt = models.ForeignKey("atlas.PublicationReceipt", on_delete=models.PROTECT,
                                related_name="learning_bindings")
    content_digest = models.CharField(max_length=64)

    class Meta(AppendOnlyModel.Meta):
        abstract = False
        constraints = [
            models.UniqueConstraint(fields=("kind", "resource_id"), name="uq_learning_publication_identity"),
            models.CheckConstraint(
                condition=models.Q(kind__in=("quiz", "flashcard", "daily_challenge", "distortion_practice")),
                name="ck_learning_publication_kind"),
        ]


class LearningTransferStage(models.Model):
    """Explicit destination staging & rights-resolution state for Portable Citation Transfer v2."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request_key = models.UUIDField(unique=True, editable=False)
    artifact = models.ForeignKey("atlas.AdminArtifact", on_delete=models.PROTECT, related_name="transfer_v2_stages")
    artifact_sha256 = models.CharField(max_length=64)
    checksum = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    actor_ref = models.CharField(max_length=64, blank=True)
    status = models.CharField(max_length=24, default="pending_mapping")
    version = models.PositiveBigIntegerField(default=1)
    manifest_summary = models.JSONField(default=list)
    resolution = models.JSONField(default=dict)
    resolution_digest = models.CharField(max_length=64, blank=True)
    import_job = models.ForeignKey("atlas.AdminJob", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        default_permissions = ()
        ordering = ("-created_at", "-id")
        indexes = [models.Index(fields=("artifact", "status"), name="cms_tx_v2_stage_art_st")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=("pending_mapping", "resolved", "rejected", "imported")),
                name="ck_transfer_v2_stage_status"),
        ]


class LearningTransferMappingDecision(AppendOnlyModel):
    """Append-only human source-mapping & destination-rights decision record for Transfer v2."""

    stage = models.ForeignKey(LearningTransferStage, on_delete=models.PROTECT, related_name="decisions")
    sequence = models.PositiveBigIntegerField()
    decision = models.CharField(max_length=16)
    mapping = models.JSONField(default=dict)
    resolution_digest = models.CharField(max_length=64)
    reason = models.CharField(max_length=32)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    actor_ref = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta(AppendOnlyModel.Meta):
        abstract = False
        ordering = ("sequence", "id")
        constraints = [
            models.UniqueConstraint(fields=("stage", "sequence"), name="uq_transfer_stage_decision_seq"),
            models.CheckConstraint(condition=models.Q(decision__in=("resolved", "rejected")),
                                   name="ck_transfer_stage_decision"),
        ]
