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
