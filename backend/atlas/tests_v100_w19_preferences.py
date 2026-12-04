"""Self-only typed list preferences; no private searches, URLs, or authority."""
from django.contrib.auth.models import Permission
from django.test import TestCase, override_settings
from django.contrib import admin

from .cms_models import AdminAuditEvent
from .tests_v100_p01 import BASE, SecurityFixture


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ListPreferenceTests(SecurityFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.owner_client = self.sign_in(self.owner)
        self.other = self.user("p19-other", staff=True, caps=("cms_enter", "cms_core_view"))
        self.other_client = self.sign_in(self.other)

    def test_self_scope_typed_preferences_and_stale_save(self):
        from .cms_models import AdminListPreference
        path = "me/preferences/?list=reviews"
        default = self.owner_client.get(BASE + path)
        self.assertEqual(default.status_code, 200, default.content)
        self.assertEqual(default["ETag"], '"0"')
        self.assertFalse(AdminListPreference.objects.exists())
        body = {"filters": {"kind": "category", "status": "draft", "mine": True},
                "columns": {"tasks": False, "public_eligibility": True}}
        response = self.post(self.owner_client, path, body, etag='"0"')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response["ETag"], '"1"')
        self.assertEqual(response.json()["filters"], body["filters"])
        self.assertEqual(self.other_client.get(BASE + path).json()["version"], 0)
        self.assertEqual(AdminListPreference.objects.get().user_id, self.owner.pk)
        self.code(self.post(self.owner_client, path, body, etag='"0"'), "STALE_REVISION", 412)
        self.code(self.post(self.other_client, path, {**body, "user_id": self.owner.pk}, etag='"0"'), "INVALID_FIELDS", 400)
        self.code(self.post(self.other_client, path, {**body, "filters": {**body["filters"], "q": "PRIVATE_QUERY"}}, etag='"0"'), "INVALID_PREFERENCE", 400)
        self.code(self.post(self.other_client, path, {**body, "filters": {**body["filters"], "kind": "dsm-record"}}, etag='"0"'), "PERMISSION_DENIED")
        self.assertEqual(AdminListPreference.objects.count(), 1)
        self.assertFalse(admin.site.is_registered(AdminListPreference))
        self.assertEqual(AdminAuditEvent.objects.filter(action="preferences.saved").count(), 1)
        self.assertNotIn("PRIVATE_QUERY", str(list(AdminAuditEvent.objects.values())))

    def test_source_preset_and_live_permission_revocation(self):
        from .cms_models import AdminListPreference
        path = "me/preferences/?list=sources"
        self.assertEqual(self.other_client.get(BASE + path).status_code, 403)
        permission = Permission.objects.get(content_type__app_label="atlas", content_type__model="rolepolicy", codename="cms_source_view")
        self.other.user_permissions.add(permission)
        body = {"filters": {"archived": True}, "columns": {"verification": False, "usage": True}}
        response = self.post(self.other_client, path, body, etag='"0"')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(self.other_client.get(BASE + path).json()["columns"], body["columns"])
        self.assertEqual(self.owner_client.get(BASE + path).json()["version"], 0)
        self.other.user_permissions.remove(permission)
        self.assertEqual(self.other_client.get(BASE + path).status_code, 403)
        self.code(self.post(self.other_client, path, body, etag='"1"'), "PERMISSION_DENIED")
        self.assertEqual(AdminListPreference.objects.get(user=self.other).version, 1)
