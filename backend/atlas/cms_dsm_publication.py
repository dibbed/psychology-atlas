"""Version-specific DSM staging snapshots for the editorial release boundary."""
import re

from .cms_content import digest
from .cms_policy import CMSFailure
from .models import DSMCorpus, DSMRecord, DSMRecordRelation


_MAX_RECORDS = 10000
_MAX_RELATIONS = 50000


def activation_inventory(corpus_id, lock=False):
    corpus_rows = DSMCorpus.objects
    records = DSMRecord.objects.filter(corpus_id=corpus_id).order_by("pk")
    relations = DSMRecordRelation.objects.filter(source__corpus_id=corpus_id).order_by("pk")
    if lock:
        corpus_rows = corpus_rows.select_for_update()
        records = records.select_for_update()
        relations = relations.select_for_update(of=("self",))
    corpus = corpus_rows.filter(pk=corpus_id).first()
    if corpus is None or not re.fullmatch(r"[0-9a-f]{64}", corpus.source_sha256) or not isinstance(corpus.raw_document, dict) or not corpus.raw_document:
        raise CMSFailure("DSM_STAGED_CORPUS_REQUIRED", 409)
    rows = list(records.values()[:_MAX_RECORDS + 1])
    edges = list(relations.values()[:_MAX_RELATIONS + 1])
    for row in (*rows, *edges):
        row.pop("created_at", None)
        row.pop("updated_at", None)
    if not rows or len(rows) > _MAX_RECORDS or len(edges) > _MAX_RELATIONS:
        raise CMSFailure("DSM_INVENTORY_LIMIT", 409)
    ids = {row["id"] for row in rows}
    if (any(row["parent_id"] is not None and row["parent_id"] not in ids for row in rows)
            or any(edge["target_id"] not in ids for edge in edges)
            or DSMRecordRelation.objects.filter(target__corpus_id=corpus_id).exclude(source__corpus_id=corpus_id).exists()):
        raise CMSFailure("DSM_INVENTORY_RELATION_INVALID", 409)
    keys = set()
    for row in rows:
        used = row["source_keys"]
        if type(used) is not list or any(type(key) is not str or not key for key in used):
            raise CMSFailure("DSM_SOURCE_REGISTRY_INVALID", 409)
        keys.update(used)
    if not isinstance(corpus.source_registry, dict) or keys - corpus.source_registry.keys():
        raise CMSFailure("DSM_SOURCE_REGISTRY_INVALID", 409)
    # Activation toggles the corpus selector, while the imported domain payload stays immutable.
    values = {field.attname: getattr(corpus, field.attname) for field in corpus._meta.concrete_fields
              if field.name not in {"is_active", "created_at", "updated_at"}}
    return {"digest": digest({"corpus": values, "records": rows, "relations": edges}),
            "record_count": len(rows), "relation_count": len(edges), "source_keys": sorted(keys)}


def activation_snapshot(corpus_id):
    return {"inventory": activation_inventory(corpus_id, lock=True),
            "previous_active_ids": list(DSMCorpus.objects.select_for_update().filter(
                is_active=True).order_by("pk").values_list("pk", flat=True))}
