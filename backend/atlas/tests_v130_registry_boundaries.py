"""Registry-wide API boundary checks; not full model lifecycle acceptance.

All writes are negative checks against synthetic Django test data. These tests
cover every current content kind and governance resource, without granting
arbitrary hard-delete access or manufacturing publication approvals.
"""
import json
import uuid

from django.test import Client, TestCase, override_settings
from django_otp.plugins.otp_totp.models import TOTPDevice

from .cms_content import REGISTRY as CONTENT, capability
from .cms_content_models import ContentRevision, ContentState
from .cms_governance import REGISTRY as GOVERNANCE
from .cms_governance_models import GovernanceRecord, GovernanceRevision
from .cms_models import AdminAuditEvent
from .tests_v100_p01 import BASE, PASSWORD, SecurityFixture


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class RegistryAPIBoundaryTests(SecurityFixture, TestCase):
    def assert_rejected(self, response, code, status, audit_ids):
        self.code(response, code, status)
        self.assertEqual(response["Cache-Control"], "no-store")
        request_id = uuid.UUID(response["X-Request-ID"])
        self.assertEqual(request_id, uuid.UUID(response.json()["request_id"]))
        audit_ids.add(request_id)

    def verify_audit(self, audit_ids):
        recorded = set(AdminAuditEvent.objects.filter(
            request_id__in=audit_ids, outcome="denied"
        ).values_list("request_id", flat=True))
        self.assertEqual(recorded, audit_ids)

    def snapshot(self):
        return (
            ContentState.objects.count(),
            ContentRevision.objects.count(),
            GovernanceRecord.objects.count(),
            GovernanceRevision.objects.count(),
            tuple((kind, entry[0].objects.count()) for kind, entry in sorted(CONTENT.items())),
        )

    def post_with_token(self, client, token, path, body, etag=None):
        headers = {"HTTP_X_CSRFTOKEN": token}
        if etag is not None:
            headers["HTTP_IF_MATCH"] = etag
        return client.post(BASE + path, json.dumps(body),
                           content_type="application/json", **headers)

    def test_owner_lists_all_content_and_governance_types_and_invalid_create_is_atomic(self):
        client = self.sign_in(self.owner)
        token = self.csrf(client)
        before = self.snapshot()
        audit_ids = set()
        for kind in sorted(CONTENT):
            with self.subTest(kind=kind):
                path = f"content/{kind}/"
                result = client.get(BASE + path)
                self.assertEqual(result.status_code, 200, result.content)
                self.assertIn("results", result.json())
                self.assertEqual(result["Cache-Control"], "no-store")
                self.assert_rejected(
                    self.post_with_token(client, token, path, {"payload": {"__invalid_field__": True}}),
                    "INVALID_FIELDS", 400, audit_ids,
                )
        for resource_type in sorted(GOVERNANCE):
            with self.subTest(resource_type=resource_type):
                result = client.get(BASE + "governance/resources/", {"resource_type": resource_type})
                self.assertEqual(result.status_code, 200, result.content)
                self.assertIn("results", result.json())
                self.assertEqual(result["Cache-Control"], "no-store")
        self.assertEqual(self.snapshot(), before)
        self.verify_audit(audit_ids)

    def test_view_only_actor_cannot_create_edit_discard_validate_preview_or_archive_any_kind(self):
        # Grant every domain view capability, but none of the write/preview
        # capabilities. This isolates capability checks from authentication.
        viewer = self.user("matrix-viewer", staff=True, caps=[
            "cms_enter", "cms_catalog", *sorted({capability(kind, "view") for kind in CONTENT}),
        ])
        client = self.sign_in(viewer)
        token = self.csrf(client)
        before = self.snapshot()
        missing = str(uuid.uuid4())
        audit_ids = set()
        for kind in sorted(CONTENT):
            with self.subTest(kind=kind, action="create"):
                self.assert_rejected(
                    self.post_with_token(client, token, f"content/{kind}/",
                                         {"payload": {"name_en": "synthetic"}}),
                    "PERMISSION_DENIED", 403, audit_ids,
                )
            # Each action requires its own permission before resolving the
            # target. A synthetic missing ID ensures no content is touched.
            for action, body in (
                ("revisions", {"payload": {"name_en": "synthetic"}, "base_digest": "0" * 64}),
                ("discard", {"base_digest": "0" * 64}),
                ("validate", {}),
                ("preview", {}),
                ("archive", {}),
            ):
                with self.subTest(kind=kind, action=action):
                    self.assert_rejected(
                        self.post_with_token(client, token,
                                             f"content/{kind}/{missing}/{action}/", body, '"0"'),
                        "PERMISSION_DENIED", 403, audit_ids,
                    )
        self.assertEqual(self.snapshot(), before)
        self.verify_audit(audit_ids)

    def test_password_only_owner_cannot_read_registered_content_or_governance(self):
        client = Client(enforce_csrf_checks=True)
        TOTPDevice.objects.create(user=self.owner, name="default", confirmed=True)
        response = self.post(client, "auth/login/", {
            "username": self.owner.username, "password": PASSWORD,
        })
        self.assertEqual(response.status_code, 200, response.content)
        audit_ids = set()
        before = self.snapshot()
        for kind in sorted(CONTENT):
            with self.subTest(kind=kind):
                self.assert_rejected(client.get(BASE + f"content/{kind}/"),
                                     "UNAUTHENTICATED", 403, audit_ids)
        for resource_type in sorted(GOVERNANCE):
            with self.subTest(resource_type=resource_type):
                self.assert_rejected(client.get(BASE + "governance/resources/",
                                                 {"resource_type": resource_type}),
                                     "UNAUTHENTICATED", 403, audit_ids)
        self.assertEqual(self.snapshot(), before)
        self.verify_audit(audit_ids)

    def test_operator_without_domain_grants_cannot_read_content_or_governance(self):
        operator = self.user("matrix-no-domain", staff=True, caps=["cms_enter"])
        client = self.sign_in(operator)
        before = self.snapshot()
        audit_ids = set()
        for kind in sorted(CONTENT):
            with self.subTest(kind=kind):
                self.assert_rejected(client.get(BASE + f"content/{kind}/"),
                                     "PERMISSION_DENIED", 403, audit_ids)
        for resource_type in sorted(GOVERNANCE):
            with self.subTest(resource_type=resource_type):
                self.assert_rejected(client.get(BASE + "governance/resources/",
                                                 {"resource_type": resource_type}),
                                     "NOT_FOUND", 404, audit_ids)
        self.assertEqual(self.snapshot(), before)
        self.verify_audit(audit_ids)
