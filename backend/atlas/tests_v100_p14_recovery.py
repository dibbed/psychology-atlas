"""Synthetic verified-channel contract; no real user, channel or persistent database."""
import uuid
from datetime import timedelta
from unittest.mock import patch

from django.test import Client, TestCase, override_settings
from django.utils import timezone
from django.db import DatabaseError

from .cms_models import AdminAuditEvent
from .cms_sessions import generation
from .tests_v100_p01 import BASE, PASSWORD, SecurityFixture


class SyntheticRecoveryProvider:
    delivered = {}
    notices = set()

    def deliver(self, subject_id, challenge_id, token, expires_at):
        self.delivered[str(challenge_id)] = (subject_id, token)
        return True

    def notify_completed(self, subject_id, challenge_id):
        self.notices.add((subject_id, str(challenge_id)))
        return True


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
                   CMS_ACCOUNT_RECOVERY_PROVIDER="atlas.tests_v100_p14_recovery.SyntheticRecoveryProvider")
class AccountRecoveryTests(SecurityFixture, TestCase):
    def setUp(self):
        super().setUp()
        SyntheticRecoveryProvider.delivered.clear()
        SyntheticRecoveryProvider.notices.clear()
        self.operator = self.user("recovery-operator", staff=True, caps=(
            "cms_enter", "cms_user_view", "cms_user_recovery"))
        self.client = self.sign_in(self.operator)
        self.route = f"users/{self.normal.pk}/recovery/"
        self.body = {"case_ref": str(uuid.uuid4()), "request_key": str(uuid.uuid4())}

    def issue(self, target=None, client=None, actor=None):
        target = target or self.normal
        client, actor = client or self.client, actor or self.operator
        self.step_up(client, actor, "account_recovery", target.pk, self.body)
        return self.post(client, f"users/{target.pk}/recovery/", self.body, etag=self.etag())

    def redeem(self, challenge, token, password="Fresh-synthetic-only-password-456!"):
        return self.post(Client(enforce_csrf_checks=True), "auth/account-recovery/redeem/",
                         {"challenge_id": challenge, "token": token, "password": password})

    def test_delivery_unconfigured_fails_closed_and_denied_scope(self):
        self.assertEqual(self.sign_in(self.scoped).get(BASE + self.route).status_code, 403)
        with override_settings(CMS_ACCOUNT_RECOVERY_PROVIDER=""):
            result = self.client.get(BASE + self.route)
            self.assertEqual(result.status_code, 200)
            self.assertFalse(result.json()["available"])
            self.code(self.post(self.client, self.route, self.body, etag=self.etag()), "RECOVERY_UNAVAILABLE", 503)
        self.assertEqual(SyntheticRecoveryProvider.delivered, {})
        self.assertFalse(AdminAuditEvent.objects.filter(action="account.recovery_requested").exists())

    def test_issue_exact_one_time_redeem_and_jwt_revocation(self):
        old = Client().post("/api/auth/login/", {"username": self.normal.username, "password": PASSWORD})
        self.assertEqual(old.status_code, 200, old.content)
        version = generation(self.normal.pk)
        self.assertEqual(self.post(self.client, self.route, self.body, etag=self.etag()).status_code, 403)
        result = self.issue()
        self.assertEqual(result.status_code, 201, result.content)
        self.assertIn("no-store", result.headers.get("Cache-Control", ""))
        challenge = result.json()["challenge_id"]
        subject, token = SyntheticRecoveryProvider.delivered[challenge]
        self.assertEqual(subject, self.normal.pk)
        self.assertNotIn(token, result.content.decode())
        self.assertNotIn(token, str(AdminAuditEvent.objects.values()))
        self.assertNotIn(token, self.client.get(BASE + self.route).content.decode())
        replay = self.post(self.client, self.route, self.body, etag=self.etag())
        self.assertEqual(replay.status_code, 200, replay.content)
        self.assertEqual(replay.json()["challenge_id"], challenge)
        self.assertEqual(len(SyntheticRecoveryProvider.delivered), 1)
        self.assertEqual(self.redeem(challenge, "a" * 43).status_code, 400)
        with self.captureOnCommitCallbacks(execute=True):
            completed = self.redeem(challenge, token)
        self.assertEqual(completed.status_code, 200, completed.content)
        self.assertEqual(completed.json(), {"status": "RECOVERY_COMPLETED"})
        self.normal.refresh_from_db()
        self.assertTrue(self.normal.check_password("Fresh-synthetic-only-password-456!"))
        self.assertEqual(generation(self.normal.pk), version + 1)
        self.assertIn((self.normal.pk, challenge), SyntheticRecoveryProvider.notices)
        self.assertEqual(self.redeem(challenge, token).status_code, 400)
        self.assertEqual(Client().get("/api/auth/me/", HTTP_AUTHORIZATION="Bearer " + old.json()["access"]).status_code, 401)
        self.assertEqual(Client().post("/api/auth/refresh/", {"refresh": old.json()["refresh"]}).status_code, 401)
        self.assertNotIn(token, str(AdminAuditEvent.objects.values()))
        self.assertNotIn("Fresh-synthetic-only-password-456!", str(AdminAuditEvent.objects.values()))

    def test_owner_and_privileged_target_protection(self):
        owner = self.sign_in(self.owner)
        self.code(self.issue(self.owner, owner, self.owner), "RECOVERY_TARGET_DENIED")
        self.code(self.issue(self.scoped), "RECOVERY_TARGET_DENIED")
        self.assertFalse(SyntheticRecoveryProvider.delivered)

    def test_expired_disabled_and_stale_challenge_rejected(self):
        from .cms_models import AccountRecoveryChallenge
        result = self.issue()
        self.assertEqual(result.status_code, 201, result.content)
        challenge = result.json()["challenge_id"]
        token = SyntheticRecoveryProvider.delivered[challenge][1]
        self.normal.is_active = False
        self.normal.save(update_fields=("is_active",))
        self.assertEqual(self.redeem(challenge, token).status_code, 400)
        self.normal.is_active = True
        self.normal.save(update_fields=("is_active",))
        AccountRecoveryChallenge.objects.filter(pk=challenge).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.redeem(challenge, token).status_code, 400)
        self.body = {"case_ref": str(uuid.uuid4()), "request_key": str(uuid.uuid4())}
        result = self.issue()
        self.assertEqual(result.status_code, 201, result.content)
        challenge = result.json()["challenge_id"]
        token = SyntheticRecoveryProvider.delivered[challenge][1]
        self.normal.set_password("Changed-separately-synthetic-456!")
        self.normal.save(update_fields=("password",))
        self.assertEqual(self.redeem(challenge, token).status_code, 400)

    def test_notice_failure_retry_and_postcommit_throttle_failure(self):
        result = self.issue()
        challenge = result.json()["challenge_id"]
        token = SyntheticRecoveryProvider.delivered[challenge][1]
        with patch.object(SyntheticRecoveryProvider, "notify_completed", return_value=False):
            with patch("atlas.cms_account_recovery.login_succeeded", side_effect=DatabaseError("synthetic outage")):
                with self.captureOnCommitCallbacks(execute=True):
                    self.assertEqual(self.redeem(challenge, token).status_code, 200)
        self.assertEqual(self.client.get(BASE + self.route).json()["latest"]["status"], "notice_pending")
        body = {"challenge_id": challenge}
        route = self.route + "notice/"
        self.assertEqual(self.post(self.client, route, body, etag=self.etag()).status_code, 403)
        self.step_up(self.client, self.operator, "recovery_notice", self.normal.pk, body)
        response = self.post(self.client, route, body, etag=self.etag())
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["status"], "completed")
        self.assertEqual(generation(self.normal.pk), 1)
        self.assertEqual(self.post(self.client, route, body, etag=self.etag()).json(), response.json())
        self.assertEqual(self.redeem(challenge, token).status_code, 400)

    def test_issuer_permission_revocation_prevents_redeem(self):
        result = self.issue()
        challenge = result.json()["challenge_id"]
        token = SyntheticRecoveryProvider.delivered[challenge][1]
        self.operator.user_permissions.remove(self.operator.user_permissions.get(codename="cms_user_recovery"))
        self.assertEqual(self.redeem(challenge, token).status_code, 400)
        self.assertEqual(generation(self.normal.pk), 0)

    def test_provider_failure_never_enables_redemption(self):
        from .cms_models import AccountRecoveryChallenge
        with patch.object(SyntheticRecoveryProvider, "deliver", return_value=False):
            result = self.issue()
        self.code(result, "RECOVERY_DELIVERY_FAILED", 503)
        row = AccountRecoveryChallenge.objects.get(subject=self.normal)
        self.assertEqual(row.delivery_state, "failed")
        self.assertEqual(self.redeem(str(row.pk), "a" * 43).status_code, 400)
        self.assertEqual(generation(self.normal.pk), 0)
