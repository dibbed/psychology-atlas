"""Scoped enqueue and bounded selection; no synchronous browser persistence."""
from django.urls import path
from rest_framework.parsers import BaseParser
from rest_framework.response import Response

from . import cms_learning_io as service
from . import cms_learning_transfer_v2 as v2
from .cms_jobs import job_data
from .cms_learning_lifecycle_models import LearningTransferStage
from .cms_policy import CMSFailure, policy_lock, require
from .cms_case_editor import revision_etag
from .cms_views import AdminAPIView, expected_version, page, payload, versioned


def queued(job):
    response = versioned({"job": job_data(job)}, job.version)
    response.status_code = 202
    response["Location"] = f"/api/admin/jobs/{job.pk}/"
    return response


class LearningTransferParser(BaseParser):
    media_type = "application/json"

    def parse(self, stream, media_type=None, parser_context=None):
        return service._json(stream.read(service.MAX_BYTES + 1))


class LearningTransferSelectionView(AdminAPIView):
    capability = "cms_learning_export"

    def get(self, request):
        if len(request.query_params.getlist("kind")) != 1:
            raise CMSFailure("INVALID_QUERY", 400)
        kind = request.query_params["kind"]
        fmt = request.query_params.get("transfer_format", "v1")
        if fmt not in {"v1", "v2"}:
            raise CMSFailure("INVALID_QUERY", 400)
        with policy_lock():
            service.require_transfer(request.user, "learning_export")
            if fmt == "v2":
                require(request.user, "cms_source_view")
            label = "title" if kind == "quiz" else "pk" if kind == "daily" else "slug"
            meta, rows = page(request, service.transfer_candidates(kind, fmt=fmt).only("pk", "updated_at", label).order_by("pk"),
                              extra=("kind", "transfer_format"))
            extra_map = v2.v2_selection_metadata(kind, rows, actor=request.user) if fmt == "v2" else {}
            return Response({**meta, "results": [{"kind": kind, "resource_id": row.pk,
                "label": getattr(row, "title", None) or getattr(row, "slug", None) or f"#{row.pk}",
                "etag": f'"{revision_etag(row)}"', **extra_map.get(row.pk, {})} for row in rows]})


class LearningImportView(AdminAPIView):
    capability = "cms_learning_create"
    parser_classes = (LearningTransferParser,)

    def post(self, request):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        data = payload(request, {"artifact_id", "request_key", "stage_id"})
        if (not ({"artifact_id", "request_key"} <= set(data) <= {"artifact_id", "request_key", "stage_id"})
                or any(type(value) is not str for value in data.values())):
            raise CMSFailure("INVALID_FIELDS", 400)
        job = service.enqueue_import(request.user.pk, request.cms_session.pk, data, self.request_id)
        return queued(job)


class LearningExportView(AdminAPIView):
    capability = "cms_learning_export"
    parser_classes = (LearningTransferParser,)

    def post(self, request):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        return queued(service.enqueue_export(request.user.pk, request.cms_session.pk,
            payload(request, {"items", "request_key", "format"}), self.request_id))


class LearningTransferV2StageListView(AdminAPIView):
    capability = "cms_learning_view"
    parser_classes = (LearningTransferParser,)

    def get(self, request):
        with policy_lock():
            meta, rows = page(request, v2.scoped_stages(request.user))
            return Response({**meta, "results": [v2.stage_data(request.user, row) for row in rows]})

    def post(self, request):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        stage, created = v2.create_stage(request.user.pk, request.cms_session.pk,
                                         payload(request, {"artifact_id", "request_key"}), self.request_id)
        with policy_lock():
            response = versioned({"stage": v2.stage_data(request.user, stage)}, stage.version)
            response.status_code = 201 if created else 200
            return response


class LearningTransferV2StageDetailView(AdminAPIView):
    capability = "cms_learning_view"

    def get(self, request, stage_id):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        with policy_lock():
            stage = LearningTransferStage.objects.select_related("artifact", "import_job").filter(pk=stage_id).first()
            if stage is None:
                raise CMSFailure("NOT_FOUND", 404)
            return versioned({"stage": v2.stage_data(request.user, stage)}, stage.version)


class LearningTransferV2ResolveView(AdminAPIView):
    capability = "cms_learning_edit"
    parser_classes = (LearningTransferParser,)

    def post(self, request, stage_id):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        stage = v2.resolve_stage(request.user.pk, request.cms_session.pk, stage_id,
                                 expected_version(request),
                                 payload(request, {"decision", "mappings", "reason"}), self.request_id)
        with policy_lock():
            return versioned({"stage": v2.stage_data(request.user, stage)}, stage.version)


urlpatterns = [path("selection/", LearningTransferSelectionView.as_view()),
               path("import/", LearningImportView.as_view()), path("export/", LearningExportView.as_view()),
               path("v2/stages/", LearningTransferV2StageListView.as_view()),
               path("v2/stages/<uuid:stage_id>/", LearningTransferV2StageDetailView.as_view()),
               path("v2/stages/<uuid:stage_id>/resolve/", LearningTransferV2ResolveView.as_view())]
