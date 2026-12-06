import csv
import re

from django.http import HttpResponse
from rest_framework.response import Response
from django.utils import timezone

from .cms_content import (REGISTRY, archive_impact, archive_proposal, capability, discard, duplicate_candidates,
    inspect_proposal, kind_entry, propose, resolve, revision_data, safe_payload, scoped_states, scoped_revisions,
    immutable_metadata)
from .cms_domains import domain_for, schema_data
from .cms_content_models import ContentState, ContentRevision
from .cms_models import AdminAuditEvent
from .cms_policy import CMSFailure, effective_permissions, policy_lock, require
from .search_utils import icontains_any
from .cms_views import AdminAPIView, expected_version, page, payload, versioned


class ContentCreateView(AdminAPIView):
    capability = "cms_core_create"

    def get(self, request, kind):
        with policy_lock():
            kind_entry(kind)
            require(request.user, capability(kind, "view"))
            rows = scoped_states(request.user, ContentState.objects.filter(kind=kind)).select_related("current_revision")
            query = request.query_params.get("q", "").strip()
            status = request.query_params.get("status", "")
            ordering = request.query_params.get("sort", "newest")
            if len(query) > 200 or status not in {"", *ContentRevision.Status.values} or ordering not in {"newest", "oldest"}:
                raise CMSFailure("INVALID_QUERY", 400)
            if query:
                rows = rows.filter(icontains_any(("current_revision__payload__name_en", "current_revision__payload__name_fa"), query))
            if status:
                rows = rows.filter(current_revision__status=status)
            rows = rows.order_by("-created_at", "-pk") if ordering == "newest" else rows.order_by("created_at", "pk")
            meta, items = page(request, rows, extra=("q", "status", "sort"))
            return Response({**meta, "results": [revision_data(item) for item in items]})

    def get_permissions(self):
        # Collection reads and draft creation have distinct existing capabilities; resolve unknown kinds after auth.
        kind = self.kwargs.get("kind")
        if kind in REGISTRY:
            self.capability = capability(kind, "view" if self.request.method in {"GET", "HEAD"} else "create")
        else:
            self.capability = "cms_enter"
        return super().get_permissions()

    def post(self, request, kind):
        data = payload(request, {"payload", "reason"})
        state = propose(request.user.pk, request.cms_session.pk, kind, None, data.get("payload"), None, None,
            data.get("reason", "DRAFT_CREATION"), self.request_id)
        response = versioned(revision_data(state), state.version)
        response.status_code = 201
        return response


class ContentDetailView(AdminAPIView):
    capability = "cms_enter"

    def get(self, request, kind, target_id):
        with policy_lock():
            state, obj = resolve(request.user, kind, target_id)
            return versioned(revision_data(state, obj), state.version)


class ContentRevisionView(AdminAPIView):
    capability = "cms_enter"

    def get(self, request, kind, target_id):
        with policy_lock():
            state, obj = resolve(request.user, kind, target_id)
            meta, rows = page(request, scoped_revisions(request.user, kind, state.revisions.order_by("-sequence")))
            return versioned({**meta, "domain": domain_for(kind), "immutable_fields": immutable_metadata(kind, obj),
                "results": [{"id": row.pk, "sequence": row.sequence, "status": row.status,
                "base_version": row.base_version, "payload": safe_payload(kind, row.payload), "payload_digest": row.payload_digest,
                "domain": domain_for(kind), "intent": row.intent,
                "dependency_digest": row.dependency_digest, "created_at": row.created_at} for row in rows]}, state.version)

    def post(self, request, kind, target_id):
        data = payload(request, {"payload", "base_digest", "reason"})
        state = propose(request.user.pk, request.cms_session.pk, kind, target_id, data.get("payload"),
            expected_version(request), data.get("base_digest"), data.get("reason", "CONTENT_UPDATE"), self.request_id)
        return versioned(revision_data(state), state.version)


class ContentDiscardView(AdminAPIView):
    capability = "cms_enter"

    def post(self, request, kind, target_id):
        data = payload(request, {"base_digest"})
        state = discard(request.user.pk, request.cms_session.pk, kind, target_id, expected_version(request),
            data.get("base_digest"), self.request_id)
        return versioned(revision_data(state), state.version)


def audit_data(event):
    return {"id": event.pk, "created_at": event.created_at, "actor_ref": event.actor_ref, "actor_type": event.actor_type,
        "action": event.action, "outcome": event.outcome, "target_kind": event.target_kind,
        "target_key": event.target_key, "target_id": event.target_id, "base_revision": event.base_revision,
        "new_revision": event.new_revision, "diff": event.diff, "reason": event.reason,
        "request_id": str(event.request_id), "policy_version": event.policy_version, "error_code": event.error_code}


class DashboardView(AdminAPIView):
    capability = "cms_dashboard"

    def get(self, request):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        with policy_lock():
            require(request.user, "cms_dashboard")
            held = effective_permissions(request.user)
            content = None
            if any(capability(kind, "view") in held for kind in REGISTRY):
                scoped = scoped_states(request.user, ContentState.objects.all())
                content = [{"kind": kind, "total": scoped.filter(kind=kind).count(),
                    "drafts": scoped.filter(kind=kind, current_revision__status="draft").count()}
                    for kind in REGISTRY if capability(kind, "view") in held]
            audit = None
            if "cms_audit_view" in held:
                rows = AdminAuditEvent.objects.order_by("-created_at", "-pk")
                audit = {"count": rows.count(), "latest": [audit_data(row) for row in rows[:5]]}
            return Response({"measured_at": timezone.now(), "scope": "authorized_cms_anchors",
                "content": content, "audit": audit, "unavailable": ["publication", "jobs", "rights", "search_telemetry"]})


class AuditView(AdminAPIView):
    capability = "cms_audit_view"

    def get(self, request, event_id=None):
        if event_id is not None:
            event = AdminAuditEvent.objects.filter(pk=event_id).first()
            if event is None:
                raise CMSFailure("NOT_FOUND", 404)
            return Response(audit_data(event))
        meta, rows = page(request, AdminAuditEvent.objects.order_by("-id"))
        return Response({**meta, "results": [audit_data(row) for row in rows]})



class AuditExportView(AdminAPIView):
    """Export an exact bounded set of already-visible audit metadata.

    No dynamic field selectors or unbounded dumps. Persist a digest of the
    selection, not the contents of the report.
    """
    capability = "cms_audit_export"
    http_method_names = ["get", "options"]
    columns = ("id", "created_at", "actor_ref", "actor_type", "action", "outcome",
               "target_kind", "target_key", "target_id", "base_revision", "new_revision",
               "changed_fields", "reason", "request_id", "policy_version", "error_code")

    def get(self, request):
        from .cms_audit import ACTIONS, REASONS, SAFE_FIELDS, TARGET_KINDS
        from .cms_content import digest
        from .cms_sessions import current_session

        if set(request.query_params) != {"ids"} or len(request.query_params.getlist("ids")) != 1:
            raise CMSFailure("INVALID_QUERY", 400)
        raw = request.query_params["ids"]
        if len(raw) > 2000:
            raise CMSFailure("INVALID_QUERY", 400)
        parts = raw.split(",")
        if (not 1 <= len(parts) <= 100
                or any(not re.fullmatch(r"[1-9][0-9]{0,18}", part) for part in parts)):
            raise CMSFailure("INVALID_QUERY", 400)
        ids = [int(part) for part in parts]
        if len(set(ids)) != len(ids) or any(pk >= 2**63 for pk in ids):
            raise CMSFailure("INVALID_QUERY", 400)

        def token(value, allowed):
            return value if isinstance(value, str) and value in allowed else ""

        def pattern(value, regex):
            return value if isinstance(value, str) and re.fullmatch(regex, value) else ""

        with policy_lock() as policy:
            current_session(request.cms_session.pk, request.user)
            require(request.user, "cms_audit_view")
            require(request.user, self.capability)
            rows = AdminAuditEvent.objects.in_bulk(ids)
            if set(rows) != set(ids):
                raise CMSFailure("NOT_FOUND", 404)
            response = HttpResponse(content_type="text/csv; charset=utf-8")
            response["Content-Disposition"] = 'attachment; filename="cms-audit-snapshot.csv"'
            response["X-Content-Type-Options"] = "nosniff"
            writer = csv.writer(response, lineterminator="\r\n")
            writer.writerow(self.columns)
            for identifier in ids:
                event = rows[identifier]
                fields = event.diff if isinstance(event.diff, list) else []
                writer.writerow((
                    event.pk, event.created_at.isoformat(),
                    pattern(event.actor_ref, r"[a-f0-9]{64}"),
                    token(event.actor_type, {"user", "system", "anonymous"}),
                    token(event.action, ACTIONS), token(event.outcome, {"success", "denied", "failed"}),
                    token(event.target_kind, TARGET_KINDS), pattern(event.target_key, r"[a-f0-9][a-f0-9-]{0,63}"),
                    event.target_id, event.base_revision, event.new_revision,
                    "|".join(sorted({field for field in fields if isinstance(field, str) and field in SAFE_FIELDS})),
                    token(event.reason, REASONS), str(event.request_id), event.policy_version,
                    pattern(event.error_code, r"[A-Z][A-Z0-9_]{0,47}"),
                ))
            AdminAuditEvent.objects.create(actor=request.user, action="audit.exported", outcome="success",
                target_kind="audit-export", target_key=digest(ids), reason="OWNER_OPERATION",
                request_id=self.request_id, policy_version=policy.version)
            return response


class ContentSchemaView(AdminAPIView):
    capability = "cms_enter"

    def get(self, request):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        with policy_lock():
            held = effective_permissions(request.user)
            return Response({"kinds": [schema_data(kind) for kind in REGISTRY
                if capability(kind, "view") in held]})


class ContentValidateView(AdminAPIView):
    capability = "cms_enter"
    action = "validate"

    def post(self, request, kind, target_id):
        kind_entry(kind)
        payload(request, set())
        state, data = inspect_proposal(request.user.pk, request.cms_session.pk, kind, target_id,
            expected_version(request), self.action)
        return versioned(data, state.version)


class ContentPreviewView(ContentValidateView):
    action = "preview"


class ContentArchiveView(AdminAPIView):
    capability = "cms_enter"

    def post(self, request, kind, target_id):
        kind_entry(kind)
        payload(request, set())
        state = archive_proposal(request.user.pk, request.cms_session.pk, kind, target_id,
            expected_version(request), self.request_id)
        return versioned(revision_data(state), state.version)


class ContentDuplicatesView(AdminAPIView):
    capability = "cms_enter"

    def get(self, request, kind, target_id):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        with policy_lock():
            kind_entry(kind)
            require(request.user, capability(kind, "view"))
            require(request.user, capability(kind, "preview"))
            return Response(duplicate_candidates(request.user, kind, target_id))


class ContentArchiveImpactView(AdminAPIView):
    capability = "cms_enter"

    def get(self, request, kind, target_id):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        with policy_lock():
            kind_entry(kind)
            require(request.user, capability(kind, "view"))
            require(request.user, capability(kind, "preview"))
            return Response(archive_impact(request.user, kind, target_id))
