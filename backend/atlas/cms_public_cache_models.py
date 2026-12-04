"""Committed public graph generation shared by all application workers."""
from django.db import models


class PublicGraphGeneration(models.Model):
    """The singleton token changes in the same transaction as graph writes."""
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    token = models.CharField(max_length=32)

    class Meta:
        default_permissions = ()
        constraints = [
            models.CheckConstraint(condition=models.Q(id=1), name="atlas_public_graph_generation_singleton"),
        ]
