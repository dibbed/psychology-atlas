from django.core.cache import cache
from django.db.models import Count, Prefetch, Q
from django.db import connection
from django.utils import timezone
from .cms_public_cache import graph_generation
from django.shortcuts import get_object_or_404
from rest_framework import generics, serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .dsm_serializers import DSMRecordBriefSerializer as BaseDSMRecordBriefSerializer, DSMRecordDetailSerializer as BaseDSMRecordDetailSerializer
from .cms_content_models import ContentState
from .cms_public_rights import managed_publication, public_cache_safe, public_resources, public_rights, public_summary, public_visible, scope_visible
from .serializers import DisorderListSerializer, PublicModelSerializer, PublicListSerializer, public_text
from .models import DSMCorpus, DSMRecord, DSMRecordRelation, Disorder, SourceReference
from .pagination import AtlasPagination
from .search_utils import bound_search_query, icontains_any


DSM_TEXT_FIELDS = {
    "summary", "key_features", "assessment", "differential", "comorbidity", "course", "management",
    "assessment_tools", "context_considerations", "red_flags", "pitfalls", "exam_tip", "self_test", "source_payload",
}


def _public_source_registry(corpus):
    if not managed_publication("dsm_corpus", corpus.pk):
        return corpus.source_registry or {}
    evidence = ContentState.objects.filter(kind="dsm-corpus", canonical_pk=corpus.pk).values_list(
        "publication_receipt__approval__evidence", flat=True,
    ).first() or []
    bindings = next((item["activation"]["source_bindings"] for item in evidence
                     if item.get("activation", {}).get("corpus_id") == corpus.pk), {})
    sources = public_resources(SourceReference).in_bulk(set(bindings.values()))
    return {key: {"عنوان": sources[pk].title, "نشانی": sources[pk].url,
                  "کاربرد": sources[pk].citation if public_visible(sources[pk], "text") else ""}
            for key, pk in bindings.items() if pk in sources}


class DSMRecordBriefSerializer(PublicModelSerializer, BaseDSMRecordBriefSerializer):
    linked_disorder = serializers.SerializerMethodField()

    class Meta(BaseDSMRecordBriefSerializer.Meta):
        list_serializer_class = PublicListSerializer

    def get_linked_disorder(self, obj):
        disorder = obj.linked_disorder
        if disorder and disorder.is_active and public_visible(disorder):
            return DisorderListSerializer(disorder).data
        return None

    def to_representation(self, instance):
        data = public_text(instance, super().to_representation(instance), DSM_TEXT_FIELDS)
        if managed_publication("dsm_corpus", instance.corpus_id) or managed_publication("dsm_record", instance.pk):
            data.pop("source_payload", None)
        return data


class DSMRecordDetailSerializer(DSMRecordBriefSerializer, BaseDSMRecordDetailSerializer):
    class Meta(BaseDSMRecordDetailSerializer.Meta):
        list_serializer_class = PublicListSerializer

    def get_parent(self, obj):
        return DSMRecordBriefSerializer(obj.parent).data if obj.parent_id and public_visible(obj.parent) else None

    def get_sources(self, obj):
        if not managed_publication("dsm_corpus", obj.corpus_id):
            return super().get_sources(obj)
        registry = _public_source_registry(obj.corpus)
        return [{"key": key, **registry[key]} for key in obj.source_keys if key in registry]

    def get_children(self, obj):
        rows = public_rights(obj.children.filter(is_active=True), "dsm_record").select_related("linked_disorder").order_by("sort_index")
        return DSMRecordBriefSerializer(rows, many=True).data

    def get_relations(self, obj):
        rows = []
        seen = set()
        for direction, relations, field in (("out", obj.outgoing_dsm_relations.all(), "target"),
                                             ("in", obj.incoming_dsm_relations.all(), "source")):
            for relation in relations:
                target = getattr(relation, field)
                key = (target.pk, relation.relationship_type, direction)
                if not target.is_active or target.corpus_id != obj.corpus_id or not public_visible(relation) or not public_visible(target) or key in seen:
                    continue
                seen.add(key)
                rows.append({"direction": direction, "relationship_type": relation.relationship_type,
                             "explanation": public_summary(relation, relation.explanation), "record": DSMRecordBriefSerializer(target).data})
        return rows


def public_dsm_records(corpus):
    return public_rights(corpus.records.all(), "dsm_record")


def _active_corpus():
    return public_resources(DSMCorpus).filter(is_active=True).order_by("-version_date", "-id").first()


@api_view(["GET"])
def dsm_overview(request):
    corpus = _active_corpus()
    if not corpus:
        return Response({"detail": "DSM MASTER هنوز وارد نشده است."}, status=404)

    records = public_dsm_records(corpus).filter(is_active=True)
    type_counts = {
        row["display_type"]: row["count"]
        for row in records.values("display_type").annotate(count=Count("id")).order_by("display_type")
    }
    root_counts = {
        row["root_section"]: row["count"]
        for row in records.values("root_section").annotate(count=Count("id")).order_by("root_section")
    }
    chapters = list(
        records.filter(chapter_number__isnull=False)
        .values("chapter_number", "chapter_name_fa", "chapter_name_en")
        .annotate(
            record_count=Count("id"),
            diagnosis_count=Count("id", filter=Q(display_type=DSMRecord.DisplayType.DIAGNOSIS)),
        )
        .order_by("chapter_number")
    )

    return Response({
        "corpus": {
            "key": corpus.key,
            "title": corpus.title,
            "version_name": corpus.version_name,
            "version_date": corpus.version_date,
            "language": corpus.language,
            "purpose": corpus.purpose,
            "copyright_note": corpus.copyright_note,
            "clinical_note": corpus.clinical_note,
            "source_filename": corpus.source_filename,
            "source_sha256": corpus.source_sha256,
        },
        "counts": {
            "records": records.count(),
            "linked_atlas_disorders": records.filter(linked_disorder__isnull=False).count(),
            "types": type_counts,
            "roots": root_counts,
        },
        "chapters": chapters,
        "stats": corpus.stats,
        "official_status": corpus.official_status,
        "source_registry": _public_source_registry(corpus),
        "quality_audit": corpus.quality_audit,
        "study_guide": corpus.study_guide,
        "urgent_warnings": corpus.urgent_warnings,
        "cultural_note": corpus.cultural_note,
        "periodic_review": corpus.periodic_review,
        "release_updates": corpus.release_updates,
        "health_check": corpus.health_check,
    })


@api_view(["GET"])
def dsm_metadata(request):
    corpus = _active_corpus()
    if not corpus:
        return Response({"detail": "DSM MASTER هنوز وارد نشده است."}, status=404)
    metadata = corpus.metadata
    if managed_publication("dsm_corpus", corpus.pk):
        metadata = {"نسخه": corpus.version_name, "آمار": corpus.stats, "ممیزی کیفیت": corpus.quality_audit}
    return Response({
        "key": corpus.key,
        "metadata": metadata,
    })


class DSMRecordListView(generics.ListAPIView):
    serializer_class = DSMRecordBriefSerializer
    pagination_class = AtlasPagination

    def get_queryset(self):
        q = bound_search_query(self.request.query_params.get("q", ""))
        corpus = _active_corpus()
        if not corpus:
            return DSMRecord.objects.none()

        qs = public_dsm_records(corpus).filter(is_active=True).select_related("linked_disorder", "linked_disorder__category")
        display_type = self.request.query_params.get("type", "").strip()
        root = self.request.query_params.get("root", "").strip()
        chapter = self.request.query_params.get("chapter", "").strip()
        linked = self.request.query_params.get("linked", "").strip().lower()

        if q:
            qs = qs.filter(icontains_any(
                (
                    "master_id",
                    "name_fa",
                    "name_en",
                    "classification_status",
                    "chapter_name_fa",
                    "chapter_name_en",
                    "group_name",
                    "summary",
                    "search_text",
                ),
                q,
            ))
        if display_type and display_type in DSMRecord.DisplayType.values:
            qs = qs.filter(display_type=display_type)
        if root:
            qs = qs.filter(root_section=root)
        if chapter:
            try:
                qs = qs.filter(chapter_number=int(chapter))
            except ValueError:
                pass
        if linked == "true":
            qs = qs.filter(linked_disorder__isnull=False)
        elif linked == "false":
            qs = qs.filter(linked_disorder__isnull=True)

        ordering = self.request.query_params.get("ordering", "structure")
        if ordering == "name":
            return qs.order_by("name_fa", "name_en", "sort_index")
        return qs.order_by("sort_index", "master_id")


class DSMRecordDetailView(generics.RetrieveAPIView):
    serializer_class = DSMRecordDetailSerializer
    lookup_field = "master_id"
    lookup_url_kwarg = "master_id"

    def get_queryset(self):
        corpus = _active_corpus()
        if not corpus:
            return DSMRecord.objects.none()
        return (
            public_dsm_records(corpus).filter(is_active=True)
            .select_related("corpus", "parent", "linked_disorder", "linked_disorder__category")
            .prefetch_related(
                "children__linked_disorder__category",
                "outgoing_dsm_relations__target__linked_disorder__category",
                "incoming_dsm_relations__source__linked_disorder__category",
            )
        )


@api_view(["GET"])
def dsm_record_by_disorder(request, slug):
    corpus = _active_corpus()
    if not corpus:
        return Response({"detail": "DSM MASTER هنوز وارد نشده است."}, status=404)
    record = get_object_or_404(
        public_dsm_records(corpus).select_related("corpus", "parent", "linked_disorder", "linked_disorder__category"),
        linked_disorder__in=public_resources(Disorder).filter(slug=slug, is_active=True),
        is_active=True,
    )
    detailed = request.query_params.get("detail", "").strip().lower() in {"1", "true", "yes"}
    if detailed:
        record = (
            public_dsm_records(corpus).filter(pk=record.pk)
            .select_related("corpus", "parent", "linked_disorder", "linked_disorder__category")
            .prefetch_related(
                "children__linked_disorder__category",
                "outgoing_dsm_relations__target__linked_disorder__category",
                "incoming_dsm_relations__source__linked_disorder__category",
            )
            .get()
        )
        return Response(DSMRecordDetailSerializer(record).data)
    return Response(DSMRecordBriefSerializer(record).data)


@api_view(["GET"])
def dsm_study_kit(request):
    corpus = _active_corpus()
    if not corpus:
        return Response({"detail": "DSM MASTER هنوز وارد نشده است."}, status=404)
    records = list(
        public_dsm_records(corpus)
        .filter(is_active=True)
        .values("self_test", "exam_tip", "display_type")
    )
    glossary = corpus.metadata.get("واژه‌نامه_مطالعاتی", {})
    return Response({
        "glossary": glossary if isinstance(glossary, dict) else {},
        "study_guide": corpus.study_guide,
        "cultural_note": corpus.cultural_note,
        "urgent_warnings": corpus.urgent_warnings,
        "stats": {
            "records": len(records),
            "diagnoses": sum(1 for row in records if row["display_type"] == DSMRecord.DisplayType.DIAGNOSIS),
            "self_test_questions": sum(len(row["self_test"]) for row in records if isinstance(row["self_test"], list)),
            "exam_tips": sum(1 for row in records if row["exam_tip"]),
            "glossary_terms": len(glossary) if isinstance(glossary, dict) else 0,
        },
    })


@api_view(["GET"])
def dsm_graph(request):
    corpus = _active_corpus()
    if not corpus:
        return Response({"detail": "DSM MASTER هنوز وارد نشده است."}, status=404)

    revision = None if connection.in_atomic_block else graph_generation(connection.alias)
    cache_key = f"dsm_graph_v3:{corpus.id}:{int(corpus.updated_at.timestamp())}:{revision}:{timezone.localdate()}"
    payload = cache.get(cache_key) if revision is not None and public_cache_safe() else None
    if payload is None:
        records = list(
            public_dsm_records(corpus).filter(is_active=True)
            .values(
                "id",
                "master_id",
                "parent_id",
                "name_fa",
                "name_en",
                "display_type",
                "classification_status",
                "chapter_number",
                "chapter_name_fa",
                "group_name",
                "summary",
                "linked_disorder__slug",
                "linked_disorder__is_active",
                "linked_disorder_id",
            )
            .order_by("sort_index", "master_id")
        )
        record_ids = {row["id"] for row in records}
        master_by_id = {row["id"]: row["master_id"] for row in records}
        relations = list(
            public_resources(DSMRecordRelation).filter(source_id__in=record_ids, target_id__in=record_ids)
            .values_list("pk", "source_id", "target_id", "relationship_type", "explanation")
            .order_by("source_id", "target_id", "relationship_type")
        )
        degree = {row["master_id"]: 0 for row in records}
        edges = []
        for row in records:
            parent_master_id = master_by_id.get(row["parent_id"])
            if parent_master_id:
                edges.append({
                    "source": parent_master_id,
                    "target": row["master_id"],
                    "kind": "hierarchy",
                    "explanation": "رابطه ساختاری parent/child در MASTER.",
                })
                degree[parent_master_id] += 1
                degree[row["master_id"]] += 1
        for relation_id, source_id, target_id, relationship_type, explanation in relations:
            source_master_id = master_by_id.get(source_id)
            target_master_id = master_by_id.get(target_id)
            if not source_master_id or not target_master_id:
                continue
            edges.append({
                "source": source_master_id,
                "target": target_master_id,
                "kind": relationship_type,
                "explanation": explanation if scope_visible("dsm_record_relation", relation_id, "text") else "",
            })
            degree[source_master_id] += 1
            degree[target_master_id] += 1

        relation_counts = {"hierarchy": 0, "nearby": 0, "differential": 0}
        for edge in edges:
            if edge["kind"] in relation_counts:
                relation_counts[edge["kind"]] += 1

        payload = {
            "meta": {
                "node_count": len(records),
                "edge_count": len(edges),
                "relation_counts": relation_counts,
            },
            "nodes": [
                {
                    "id": row["master_id"],
                    "label": row["name_fa"] or row["name_en"] or row["master_id"],
                    "name_en": row["name_en"],
                    "display_type": row["display_type"],
                    "classification_status": row["classification_status"],
                    "chapter_number": row["chapter_number"],
                    "chapter_name_fa": row["chapter_name_fa"],
                    "group_name": row["group_name"],
                    "summary": row["summary"] if scope_visible("dsm_record", row["id"], "text") else "",
                    "degree": degree[row["master_id"]],
                    "href": f"/dsm/{row['master_id']}",
                    "linked_disorder_slug": row["linked_disorder__slug"] if row["linked_disorder__is_active"]
                        and scope_visible("disorder", row["linked_disorder_id"]) else None,
                }
                for row in records
            ],
            "edges": edges,
        }
        if not connection.in_atomic_block and revision is not None and graph_generation(connection.alias) == revision:
            cache.set(cache_key, payload, timeout=300)

    return Response(payload)
