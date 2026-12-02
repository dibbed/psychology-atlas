"""Small self-only saved list filters and display columns; no URL or text storage."""
from .cms_content import REGISTRY, capability
from .cms_content_models import ContentRevision
from .cms_models import AdminAuditEvent, AdminListPreference
from .cms_policy import CMSFailure, effective_permissions, policy_lock, require
from .cms_sessions import current_session
from .cms_views import AdminAPIView, expected_version, payload, versioned


DEFAULTS = {
    "reviews": ({"kind": "", "status": "", "mine": False}, {"tasks": True, "public_eligibility": True}),
    "sources": ({"archived": False}, {"verification": True, "usage": True}),
}


def list_key(request):
    if set(request.query_params) != {"list"} or len(request.query_params.getlist("list")) != 1:
        raise CMSFailure("INVALID_QUERY", 400)
    key = request.query_params["list"]
    if key not in DEFAULTS:
        raise CMSFailure("INVALID_QUERY", 400)
    return key


def authorize(actor, key):
    require(actor, "cms_enter")
    if key == "sources":
        require(actor, "cms_source_view")
    elif not any(capability(kind, "view") in effective_permissions(actor) for kind in REGISTRY):
        raise CMSFailure("PERMISSION_DENIED")


def validate(actor, key, filters, columns):
    default_filters, default_columns = DEFAULTS[key]
    if (type(filters) is not dict or set(filters) != set(default_filters)
            or type(columns) is not dict or set(columns) != set(default_columns)
            or any(type(value) is not bool for value in columns.values())
            or any(type(filters[name]) is not type(value) for name, value in default_filters.items())):
        raise CMSFailure("INVALID_PREFERENCE", 400)
    if key == "reviews":
        kind, status = filters["kind"], filters["status"]
        if kind not in {"", *REGISTRY} or status not in {"", *ContentRevision.Status.values}:
            raise CMSFailure("INVALID_PREFERENCE", 400)
        if kind:
            require(actor, capability(kind, "view"))


def snapshot(actor, key, row):
    filters, columns = DEFAULTS[key]
    available = True
    if row:
        try:
            validate(actor, key, row.filters, row.columns)
        except CMSFailure:
            available = False
        else:
            filters, columns = row.filters, row.columns
    return {"list": key, "version": row.version if row else 0,
            "filters": filters, "columns": columns, "stored_scope_available": available}


class ListPreferenceView(AdminAPIView):
    capability = "cms_enter"

    def get(self, request):
        key = list_key(request)
        with policy_lock():
            current_session(request.cms_session.pk, request.user)
            authorize(request.user, key)
            row = AdminListPreference.objects.filter(user=request.user, list_key=key).first()
            data = snapshot(request.user, key, row)
            return versioned(data, data["version"])

    def post(self, request):
        key = list_key(request)
        expected = expected_version(request)
        data = payload(request, {"filters", "columns"})
        with policy_lock() as policy:
            current_session(request.cms_session.pk, request.user)
            authorize(request.user, key)
            validate(request.user, key, data.get("filters"), data.get("columns"))
            row = AdminListPreference.objects.select_for_update().filter(user=request.user, list_key=key).first()
            if expected != (row.version if row else 0):
                raise CMSFailure("STALE_REVISION", 412)
            if row and row.filters == data["filters"] and row.columns == data["columns"]:
                return versioned(snapshot(request.user, key, row), row.version)
            if row is None:
                row = AdminListPreference(user=request.user, list_key=key, version=1)
            else:
                row.version += 1
            row.filters, row.columns = data["filters"], data["columns"]
            row.save()
            AdminAuditEvent.objects.create(actor=request.user, action="preferences.saved", outcome="success",
                target_kind="user", target_id=request.user.pk, base_revision=expected, new_revision=row.version,
                policy_version=policy.version, request_id=self.request_id)
            return versioned(snapshot(request.user, key, row), row.version)
