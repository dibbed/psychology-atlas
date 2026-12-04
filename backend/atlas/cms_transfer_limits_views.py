from .cms_audit import POLICY_REASONS
from .cms_policy import CMSFailure, policy_lock, require
from .cms_settings_models import TransferLimitRevision
from .cms_transfer_limits import FIELDS, current_limits, values, snapshot, preview_change, change_limits
from .cms_views import AdminAPIView, expected_version, page, payload, versioned


class TransferLimitsView(AdminAPIView):
    capability = "cms_owner"

    def get(self, request):
        with policy_lock():
            require(request.user, "cms_owner")
            row = current_limits()
            meta, rows = page(request, TransferLimitRevision.objects.order_by("-version"))
            return versioned({**snapshot(row), "reason_codes": sorted(POLICY_REASONS),
                "history": {**meta, "results": [{"version": revision.version, "limits": values(revision),
                    "reason": revision.reason, "restores_version": revision.restores_version,
                    "created_at": revision.created_at} for revision in rows]}}, row.version)

    def post(self, request):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        row = change_limits(request.user.pk, request.cms_session.pk, expected_version(request),
                            payload(request, FIELDS), self.request_id)
        return versioned(snapshot(row), row.version)


class TransferLimitsPreviewView(AdminAPIView):
    capability = "cms_owner"

    def post(self, request):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        expected = expected_version(request)
        return versioned(preview_change(request.user.pk, request.cms_session.pk, expected,
                                       payload(request, FIELDS)), expected)
