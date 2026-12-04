from rest_framework.response import Response

from .cms_diagnostics import CATALOG, MAX_ROWS, MAX_SECONDS, run_diagnostic
from .cms_policy import CMSFailure, policy_lock, require
from .cms_sessions import current_session
from .cms_views import AdminAPIView, payload


class DiagnosticView(AdminAPIView):
    capability = "cms_owner"

    def get(self, request):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        with policy_lock():
            require(request.user, self.capability)
            current_session(request.cms_session.pk, request.user)
            return Response({"operations": [{"key": key, "scope": spec[0]} for key, spec in CATALOG.items()],
                             "max_rows": MAX_ROWS, "deadline_seconds": MAX_SECONDS,
                             "mode": "bounded_read_only", "raw_output_available": False})

    def post(self, request):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        return Response(run_diagnostic(request.user, request.cms_session.pk,
                    payload(request, {"operation", "target_id", "case_ref", "source_version"}), self.request_id))
