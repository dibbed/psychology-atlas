"""P14 W14-02 versioned privacy retention, legal hold, erasure receipt, and restore suppression models."""
import uuid

from django.conf import settings
from django.db import models

from .cms_models import AppendOnlyModel

PRIVACY_RETENTION_LIMITS = {
    "note_retention_days": (30, 3650),
    "activity_retention_days": (30, 3650),
    "erased_suppression_days": (90, 3650),
}

PRIVACY_RETENTION_DEFAULTS = {
    "note_retention_days": 1095,
    "activity_retention_days": 1095,
    "erased_suppression_days": 1825,
}

PRIVACY_HOLD_SCOPES = (
    "legal_preservation",
    "security_investigation",
    "dispute_resolution",
)


def _retention_bounds(prefix=""):
    q = models.Q()
    for field, (low, high) in PRIVACY_RETENTION_LIMITS.items():
        q &= models.Q(**{f"{prefix}{field}__gte": low, f"{prefix}{field}__lte": high})
    return q


class PrivacyRetentionPolicy(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    note_retention_days = models.PositiveIntegerField(default=PRIVACY_RETENTION_DEFAULTS["note_retention_days"])
    activity_retention_days = models.PositiveIntegerField(default=PRIVACY_RETENTION_DEFAULTS["activity_retention_days"])
    erased_suppression_days = models.PositiveIntegerField(default=PRIVACY_RETENTION_DEFAULTS["erased_suppression_days"])
    version = models.PositiveBigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(id=1), name="cms_privacy_retention_singleton"),
            models.CheckConstraint(condition=_retention_bounds(), name="cms_privacy_retention_bounds"),
        ]


class PrivacyRetentionRevision(AppendOnlyModel):
    version = models.PositiveBigIntegerField(unique=True)
    previous_note_retention_days = models.PositiveIntegerField()
    previous_activity_retention_days = models.PositiveIntegerField()
    previous_erased_suppression_days = models.PositiveIntegerField()
    note_retention_days = models.PositiveIntegerField()
    activity_retention_days = models.PositiveIntegerField()
    erased_suppression_days = models.PositiveIntegerField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    reason = models.CharField(max_length=160)
    restores_version = models.PositiveBigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-version",)
        constraints = [
            models.CheckConstraint(
                condition=_retention_bounds("previous_") & _retention_bounds(""),
                name="cms_privacy_retention_revision_bounds",
            ),
        ]


class PrivacyLegalHold(models.Model):
    HOLD_STATUSES = (("active", "active"), ("released", "released"))
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    subject = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="privacy_legal_holds")
    status = models.CharField(max_length=16, choices=HOLD_STATUSES, default="active")
    hold_scope = models.CharField(max_length=32, choices=tuple((item, item) for item in PRIVACY_HOLD_SCOPES))
    case_ref_digest = models.CharField(max_length=64)
    request_key = models.CharField(max_length=64, unique=True)
    placed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    placed_at = models.DateTimeField(auto_now_add=True)
    released_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    released_at = models.DateTimeField(null=True, blank=True)
    release_case_ref_digest = models.CharField(max_length=64, blank=True, default="")
    release_request_key = models.CharField(max_length=64, null=True, blank=True, unique=True)

    class Meta:
        ordering = ("-placed_at", "-pk")
        constraints = [
            models.UniqueConstraint(
                fields=("subject",),
                condition=models.Q(status="active"),
                name="uq_privacy_active_legal_hold_subject",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(status="active", released_at__isnull=True)
                    | models.Q(status="released", released_at__isnull=False)
                ),
                name="ck_privacy_legal_hold_state",
            ),
            models.CheckConstraint(
                condition=models.Q(hold_scope__in=PRIVACY_HOLD_SCOPES),
                name="ck_privacy_legal_hold_scope",
            ),
        ]


class PrivacyEraseReceipt(AppendOnlyModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    subject = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="privacy_erase_receipts")
    subject_ref = models.CharField(max_length=64, unique=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    actor_attribution = models.CharField(max_length=64)
    request_key = models.CharField(max_length=64, unique=True)
    job = models.ForeignKey("atlas.AdminJob", on_delete=models.PROTECT, related_name="+")
    request_artifact = models.ForeignKey("atlas.AdminArtifact", on_delete=models.PROTECT, related_name="+")
    case_ref_digest = models.CharField(max_length=64)
    erased_username_digest = models.CharField(max_length=64)
    erased_email_digest = models.CharField(max_length=64, blank=True, default="")
    deleted_counts = models.JSONField(default=dict)
    preserved_counts = models.JSONField(default=dict)
    retention_days = models.PositiveIntegerField()
    suppress_until = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-pk")


class PrivacyRestoreSuppression(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    subject = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="privacy_restore_suppression")
    subject_ref = models.CharField(max_length=64, unique=True)
    erased_username = models.CharField(max_length=150, unique=True)
    username_digest = models.CharField(max_length=64, db_index=True)
    email_digest = models.CharField(max_length=64, blank=True, default="", db_index=True)
    receipt = models.OneToOneField(PrivacyEraseReceipt, on_delete=models.PROTECT, related_name="suppression")
    suppress_until = models.DateTimeField()
    active = models.BooleanField(default=True)
    reconcile_count = models.PositiveIntegerField(default=0)
    last_reconciled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-pk")
