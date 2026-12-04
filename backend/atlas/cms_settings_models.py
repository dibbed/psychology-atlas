"""Versioned, advisory public system notices."""
from django.conf import settings
from django.db import models

from .cms_content_models import AppendOnlyModel


NOTICE_KINDS = (("none", "Disabled"), ("info", "Information"), ("maintenance", "Maintenance notice"))
MAX_NOTICE_LENGTH = 400


class SystemNotice(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    kind = models.CharField(max_length=16, choices=NOTICE_KINDS, default="none")
    message = models.CharField(max_length=MAX_NOTICE_LENGTH, blank=True, default="")
    version = models.PositiveBigIntegerField(default=0)

    class Meta:
        default_permissions = ()
        constraints = [
            models.CheckConstraint(condition=models.Q(id=1), name="cms_system_notice_singleton"),
            models.CheckConstraint(condition=models.Q(kind="none", message="") |
                (models.Q(kind__in=("info", "maintenance")) & ~models.Q(message="")),
                name="cms_system_notice_valid"),
        ]


class SystemNoticeRevision(AppendOnlyModel):
    version = models.PositiveBigIntegerField(unique=True)
    previous_kind = models.CharField(max_length=16, choices=NOTICE_KINDS)
    previous_message = models.CharField(max_length=MAX_NOTICE_LENGTH, blank=True)
    kind = models.CharField(max_length=16, choices=NOTICE_KINDS)
    message = models.CharField(max_length=MAX_NOTICE_LENGTH, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    reason = models.CharField(max_length=32)
    restores_version = models.PositiveBigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        default_permissions = ()
        base_manager_name = "retained"
        constraints = [
            models.CheckConstraint(condition=models.Q(kind="none", message="") |
                (models.Q(kind__in=("info", "maintenance")) & ~models.Q(message="")),
                name="cms_notice_revision_valid"),
            models.CheckConstraint(condition=models.Q(previous_kind="none", previous_message="") |
                (models.Q(previous_kind__in=("info", "maintenance")) & ~models.Q(previous_message="")),
                name="cms_notice_previous_valid"),
        ]


# Configurable admission ceilings; immutable byte readers and workers retain hard limits.
TRANSFER_LIMIT_CEILINGS = {
    "upload_max_bytes": 25 * 1024 * 1024,
    "research_export_max_records": 5000,
    "research_export_max_bytes": 1024 * 1024,
    "learning_export_max_items": 20,
}


def _transfer_bounds():
    return models.Q(**{key + "__gte": 1 for key in TRANSFER_LIMIT_CEILINGS},
                    **{key + "__lte": value for key, value in TRANSFER_LIMIT_CEILINGS.items()})


class TransferLimitFields(models.Model):
    upload_max_bytes = models.PositiveIntegerField(default=TRANSFER_LIMIT_CEILINGS["upload_max_bytes"])
    research_export_max_records = models.PositiveIntegerField(default=TRANSFER_LIMIT_CEILINGS["research_export_max_records"])
    research_export_max_bytes = models.PositiveIntegerField(default=TRANSFER_LIMIT_CEILINGS["research_export_max_bytes"])
    learning_export_max_items = models.PositiveIntegerField(default=TRANSFER_LIMIT_CEILINGS["learning_export_max_items"])

    class Meta:
        abstract = True


class TransferLimitPolicy(TransferLimitFields):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    version = models.PositiveBigIntegerField(default=0)

    class Meta:
        default_permissions = ()
        constraints = [
            models.CheckConstraint(condition=models.Q(id=1), name="cms_transfer_limit_singleton"),
            models.CheckConstraint(condition=_transfer_bounds(), name="cms_transfer_limit_bounds"),
        ]


class TransferLimitRevision(TransferLimitFields, AppendOnlyModel):
    version = models.PositiveBigIntegerField(unique=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    reason = models.CharField(max_length=32)
    restores_version = models.PositiveBigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        default_permissions = ()
        base_manager_name = "retained"
        constraints = [models.CheckConstraint(condition=_transfer_bounds(), name="cms_transfer_revision_bounds")]
