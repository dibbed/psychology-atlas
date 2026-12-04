"""Independent private W16-02 plan endpoints. No public writes."""
from rest_framework.response import Response

from .cms_policy import CMSFailure
from .cms_publication_manifest import dry_run_manifest, freeze_manifest, read_manifest, _receipt
from .cms_views import AdminAPIView


class ManifestDryRunView(AdminAPIView):
    capability = "cms_enter"

    def get(self, request, dossier_id):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        return Response(dry_run_manifest(
            request.user.pk, request.cms_session.pk, dossier_id,
        ))


class ManifestFreezeView(AdminAPIView):
    capability = "cms_enter"

    def post(self, request, dossier_id):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        plan, created = freeze_manifest(
            request.user.pk, request.cms_session.pk, dossier_id,
            request.data, self.request_id,
        )
        return Response(_receipt(plan, recovered=not created),
                        status=201 if created else 200)


class ManifestReadView(AdminAPIView):
    capability = "cms_enter"

    def get(self, request, plan_id):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        return Response(read_manifest(
            request.user.pk, request.cms_session.pk, plan_id,
        ))


class EditorialPublicationView(AdminAPIView):
    capability = "cms_enter"

    def get(self, request, plan_id):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        from .cms_editorial_publication import publication_status
        return Response(publication_status(request.user.pk, request.cms_session.pk, plan_id))


class EditorialPublicationActionView(AdminAPIView):
    capability = "cms_enter"
    operation = None

    def post(self, request, plan_id):
        if request.query_params:
            raise CMSFailure("INVALID_QUERY", 400)
        from .cms_editorial_publication import apply_publication, publication_decision, withdraw_publication, WITHDRAWALS
        args = (request.user.pk, request.cms_session.pk, plan_id)
        if self.operation == "apply":
            data, created = apply_publication(*args, request.data, self.request_id)
        elif self.operation in WITHDRAWALS:
            data, created = withdraw_publication(*args, self.operation, request.data, self.request_id)
        else:
            data, created = publication_decision(*args, self.operation, request.data, self.request_id)
        return Response(data, status=201 if created else 200)
