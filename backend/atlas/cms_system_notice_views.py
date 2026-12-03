import os

from rest_framework.decorators import api_view, authentication_classes, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.throttling import AnonRateThrottle

from .cms_audit import POLICY_REASONS
from .cms_policy import CMSFailure, policy_lock, require
from .cms_settings_models import SystemNoticeRevision
from .cms_system_notice import FIELDS, current_notice, public_data, snapshot, preview_change, change_notice
from .cms_views import AdminAPIView, expected_version, page, payload, versioned


class NoticeRateThrottle(AnonRateThrottle):
    """Isolate per-navigation notice polling from the shared public API anon budget."""

    scope = "notice"

    def allow_request(self, request, view):
        if not api_settings.DEFAULT_THROTTLE_CLASSES:
            return True
        return super().allow_request(request, view)

    def get_rate(self):
        return (api_settings.DEFAULT_THROTTLE_RATES or {}).get(self.scope) or os.getenv("DRF_NOTICE_RATE", "600/min")


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([NoticeRateThrottle])
def public_system_notice(request):
    return Response(public_data(current_notice()), headers={"Cache-Control": "no-store"})


class SystemNoticeView(AdminAPIView):
    capability = "cms_owner"

    def get(self, request):
        with policy_lock():
            require(request.user, "cms_owner")
            notice = current_notice()
            meta, rows = page(request, SystemNoticeRevision.objects.order_by("-version"))
            return versioned({**snapshot(notice), "reason_codes": sorted(POLICY_REASONS),
                "history": {**meta, "results": [{"version": row.version, "kind": row.kind,
                    "message": row.message, "previous_kind": row.previous_kind,
                    "previous_message": row.previous_message, "reason": row.reason,
                    "restores_version": row.restores_version, "created_at": row.created_at}
                    for row in rows]}}, notice.version)

    def post(self, request):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        data = payload(request, FIELDS)
        notice = change_notice(request.user.pk, request.cms_session.pk,
            expected_version(request), data, self.request_id)
        return versioned(snapshot(notice), notice.version)


class SystemNoticePreviewView(AdminAPIView):
    capability = "cms_owner"

    def post(self, request):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        data = payload(request, FIELDS)
        expected = expected_version(request)
        return versioned(preview_change(request.user.pk, request.cms_session.pk, expected, data), expected)
