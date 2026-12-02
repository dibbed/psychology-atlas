"""Database-backed generation for worker-local or shared public graph caches."""
from uuid import uuid4

from .cms_public_cache_models import PublicGraphGeneration


def graph_generation(using="default"):
    # Read-only: absent row (e.g. after a test flush) disables caching.
    return PublicGraphGeneration.objects.using(using).filter(pk=1).values_list("token", flat=True).first()


def advance_graph_generation(using="default"):
    # Changes are visible to other workers only after commit. No callback is
    # needed to make the durable token current, so a crash after commit cannot
    # leave a second worker trusting an old cached graph.
    token = uuid4().hex
    PublicGraphGeneration.objects.using(using).update_or_create(pk=1, defaults={"token": token})
    return token
