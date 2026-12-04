"""Validated Brain adapter for exact editorial release, not the pinned publisher."""
from django.db import connection

from .cms_brain_domains import SOURCE_LINKS
from .cms_policy import CMSFailure
from .models import ScientificReviewStatus, lock_brain_curation


def source_bindings(candidate, obj, tasks, action, *, source_links=SOURCE_LINKS,
                    additional_sources=(), error_code="BRAIN_SOURCE_REVIEW_REQUIRED"):
    """Derive canonical evidence only from the approved field-level source task.

    Existing evidence is retained and must be included in the new review; a
    private locator is never copied into public notes. Direct source fields
    must themselves be covered by the exact source decision.
    """
    if action == "archive":
        return []
    source_task = next(task for task in tasks if task.review_type == "source")
    approved = {item["source_id"] for item in source_task.evidence}
    direct = getattr(candidate, "source_id", None)
    required = set(additional_sources)
    if direct is not None:
        required.add(direct)
    if not required <= approved:
        raise CMSFailure(error_code, 409)
    bindings = []
    for model, fk in source_links.get(type(candidate), ()):
        existing = set(model.objects.filter(**{fk: obj.pk}).values_list("source_id", flat=True)) if obj else set()
        if not existing <= approved:
            raise CMSFailure(error_code, 409)
        bindings.extend(sorted(approved))
    return sorted(set(bindings))


def write_reviewed(candidate, obj, payload, action, source_ids, *, source_links=SOURCE_LINKS):
    """Retain model validators and the curation lock throughout the transition."""
    lock_brain_curation(connection.alias)
    model = type(candidate)
    if obj is None:
        obj = candidate
        obj.review_status = ScientificReviewStatus.UNREVIEWED
        obj.save(force_insert=True)
    else:
        obj.review_status = ScientificReviewStatus.UNREVIEWED
        obj.save(update_fields=["review_status"])
        for name in payload:
            field = model._meta.get_field(name)
            setattr(obj, field.attname, getattr(candidate, field.attname))
        fields = list(payload)
        if hasattr(obj, "updated_at"):
            fields.append("updated_at")
        if action == "restore" and hasattr(obj, "is_active"):
            obj.is_active = True
            fields.append("is_active")
        if fields:
            obj.save(update_fields=fields)
    for link_model, fk in source_links.get(model, ()):
        for source_id in source_ids:
            link_model.objects.get_or_create(
                **{fk + "_id": obj.pk, "source_id": source_id},
                defaults={"note": "Source evidence reviewed for this exact editorial revision."},
            )
    obj.review_status = ScientificReviewStatus.REVIEWED
    obj.save(update_fields=["review_status"])
    obj.refresh_from_db()
    return obj


def source_link_snapshot(obj, *, source_links=SOURCE_LINKS):
    """Bind the committed provenance inventory without changing old digests."""
    return [
        {"model": model._meta.label_lower, "rows": list(model.objects.filter(
            **{fk: obj.pk}).order_by("pk").values("pk", "source_id", "note"))}
        for model, fk in source_links.get(type(obj), ())
    ]
