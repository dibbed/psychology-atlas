"""Runtime recovery regressions: isolated notice throttling, schema-outdated 503 diagnostics, and direct admin session guard."""
from unittest.mock import patch

from django.core.cache import cache
from django.db import OperationalError
from django.test import Client, RequestFactory, TestCase, override_settings
from django.urls import reverse
from django_otp.oath import TOTP
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework.throttling import AnonRateThrottle

from .cms_integration import CMSIntegrationMiddleware
from .tests_v100_p01 import PASSWORD, SecurityFixture


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class RuntimeRecoveryRegressionTests(SecurityFixture, TestCase):
    def tearDown(self):
        cache.clear()
        super().tearDown()

    def test_public_notice_uses_isolated_throttle_bucket(self):
        cache.clear()
        client = Client()
        with patch.dict(
            AnonRateThrottle.THROTTLE_RATES,
            {"anon": "2/min", "user": "10/min", "notice": "4/min"},
        ), override_settings(
            REST_FRAMEWORK={
                "DEFAULT_AUTHENTICATION_CLASSES": ("atlas.cms_jwt.VersionedJWTAuthentication",),
                "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.AllowAny",),
                "DEFAULT_PAGINATION_CLASS": "atlas.pagination.AtlasPagination",
                "DEFAULT_THROTTLE_CLASSES": (
                    "rest_framework.throttling.AnonRateThrottle",
                    "rest_framework.throttling.UserRateThrottle",
                ),
                "DEFAULT_THROTTLE_RATES": {"anon": "2/min", "user": "10/min", "notice": "4/min"},
            }
        ):
            for _ in range(4):
                self.assertEqual(client.get("/api/system-notice/").status_code, 200)
            self.assertEqual(client.get("/api/system-notice/").status_code, 429)
            # Exhausting notice rate must leave the shared anon public API budget intact.
            self.assertEqual(client.get("/api/atlas-overview/").status_code, 200)
            self.assertEqual(client.get("/api/atlas-overview/").status_code, 200)
            self.assertEqual(client.get("/api/atlas-overview/").status_code, 429)

    def test_outdated_schema_returns_actionable_503_without_leaking_unrelated_errors(self):
        mw = CMSIntegrationMiddleware(lambda req: None)
        req = RequestFactory().get("/api/system-notice/")
        with patch("atlas.cms_release_readiness.atlas_migration_evidence", return_value={"pending_atlas_migrations": 39}):
            res = mw.process_exception(req, OperationalError("no such table: atlas_systemnotice"))
            self.assertIsNotNone(res)
            self.assertEqual(res.status_code, 503)
            self.assertIn("no-store", res["Cache-Control"])
            self.assertIn(b"DATABASE_SCHEMA_OUTDATED", res.content)
            self.assertIn(b"39", res.content)
            self.assertIsNone(mw.process_exception(req, OperationalError("database is locked")))
        with patch("atlas.cms_release_readiness.atlas_migration_evidence", return_value={"pending_atlas_migrations": 0}):
            self.assertIsNone(mw.process_exception(req, OperationalError("no such table: atlas_systemnotice")))

    def test_direct_admin_requires_cms_session_and_avoids_otp_redirect_loop(self):
        anon = Client()
        r = anon.get("/admin/", follow=False)
        self.assertEqual(r.status_code, 302)
        self.assertIn("/admin/login/", r["Location"])
        # OTP-verified user via /account/login/?next=/admin/ without AdminSession must fail closed (403), not loop.
        device, _ = TOTPDevice.objects.get_or_create(user=self.owner, name="default", confirmed=True)
        tok = str(TOTP(device.bin_key, step=device.step, t0=device.t0, digits=device.digits).token()).zfill(device.digits)
        direct = Client()
        direct.post(
            reverse("two_factor:login") + "?next=/admin/",
            {"login_view-current_step": "auth", "auth-username": self.owner.username, "auth-password": PASSWORD},
        )
        step2 = direct.post(
            reverse("two_factor:login") + "?next=/admin/",
            {"login_view-current_step": "token", "token-otp_token": tok},
            follow=False,
        )
        self.assertEqual(step2.status_code, 302)
        self.assertEqual(step2["Location"], "/admin/")
        r_admin = direct.get("/admin/", follow=False)
        self.assertEqual(r_admin.status_code, 302)
        r_login = direct.get(r_admin["Location"], follow=False)
        self.assertEqual(r_login.status_code, 403)
        self.assertIn("no-store", r_login["Cache-Control"])
        self.assertIn(b"CMS_SESSION_REQUIRED", r_login.content)
        # Signed-in CMS owner retains full read-only /admin/ access.
        cms_client = self.sign_in(self.owner)
        self.assertEqual(cms_client.get("/admin/").status_code, 200)

    def test_security_boundaries_reject_nested_jwt_bad_charset_and_anon_daily_post(self):
        import base64
        import json

        anon = Client()
        # Anonymous mutation against AllowAny-GET /api/daily-challenge/ must still fail closed.
        self.assertEqual(
            anon.post("/api/daily-challenge/", data=json.dumps({"choice_id": 1}), content_type="application/json").status_code,
            401,
        )
        # Valid alg=none header and genuinely deep (RecursionError-triggering) nested JSON header must both return 401.
        alg_none_b64 = base64.urlsafe_b64encode(b'{"alg":"none","typ":"JWT"}').decode("ascii").rstrip("=")
        nested_raw = '{"alg":"HS256","x":' + '{"x":' * 3000 + '1' + '}' * 3000 + '}'
        nested_b64 = base64.urlsafe_b64encode(nested_raw.encode("ascii")).decode("ascii").rstrip("=")
        pay_b64 = base64.urlsafe_b64encode(b'{"user_id":1}').decode("ascii").rstrip("=")
        self.assertEqual(anon.get("/api/auth/me/", HTTP_AUTHORIZATION=f"Bearer {alg_none_b64}.{pay_b64}.").status_code, 401)
        self.assertEqual(anon.get("/api/auth/me/", HTTP_AUTHORIZATION=f"Bearer {nested_b64}.{pay_b64}.sig").status_code, 401)
        # Non-text bytes-to-bytes codec (e.g. bz2_codec / CVE-2026-114136) must be rejected with 400 (DRF >=3.18.2).
        res_charset = anon.generic(
            "POST", "/api/auth/login/", b'{"username":"x","password":"y"}', content_type="application/json; charset=bz2_codec"
        )
        self.assertEqual(res_charset.status_code, 400)
        res_accept = anon.get("/api/atlas-overview/", HTTP_ACCEPT="application/json" + ';q="0.9"' * 64)
        self.assertIn(res_accept.status_code, (200, 406))
