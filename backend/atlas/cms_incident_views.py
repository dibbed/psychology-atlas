from .cms_incident import apply_control, snapshot
from .cms_policy import CMSFailure, policy_lock, require
from .cms_sessions import current_session
from .cms_views import AdminAPIView, expected_version, payload, versioned


class IncidentControlView(AdminAPIView):
    capability = "cms_owner"

    def get(self, request):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        with policy_lock():
            require(request.user, self.capability)
            current_session(request.cms_session.pk, request.user)
            state = snapshot()
            return versioned(state, state["version"])

    def post(self, request):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        data = payload(request, {"action", "reason", "request_key", "version"})
        receipt = apply_control(request.user.pk, request.cms_session.pk, data, expected_version(request), self.request_id)
        response = versioned(receipt, receipt["version"])
        response.status_code = 200 if receipt["replayed"] else 201
        return response
