"""Application-level security audit regressions covering attack-surface auth, BOLA/IDOR, MFA/session binding, JWT, and DoS bounds."""
import json
import uuid
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import URLPattern, URLResolver, get_resolver, reverse
from django.utils import timezone
from django_otp.oath import TOTP
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework.permissions import IsAuthenticated
from rest_framework.test import APIClient

from . import models
from .cms_jwt import VersionedRefreshToken
from .cms_models import AdminSession
from .tests_v100_p01 import BASE as CMS_BASE, PASSWORD, SecurityFixture


def _walk_patterns(patterns, prefix=""):
    out = []
    for p in patterns:
        pat = prefix + str(p.pattern)
        if isinstance(p, URLResolver):
            out.extend(_walk_patterns(p.url_patterns, pat))
        elif isinstance(p, URLPattern):
            out.append((pat, p.callback))
    return out


def _concrete_path(pattern: str) -> str:
    path = "/" + pattern.lstrip("^").rstrip("$")
    path = path.replace("<int:attempt_id>", "999999")
    path = path.replace("<int:plan_id>", "999999")
    path = path.replace("<int:block_id>", "999999")
    path = path.replace("<int:session_id>", "999999")
    path = path.replace("<int:user_id>", "999999")
    path = path.replace("<int:target_id>", "999999")
    path = path.replace("<int:source_id>", "999999")
    path = path.replace("<int:case_id>", "999999")
    path = path.replace("<int:revision_id>", "999999")
    path = path.replace("<int:quiz_id>", "999999")
    path = path.replace("<int:card_id>", "999999")
    path = path.replace("<int:item_id>", "999999")
    path = path.replace("<int:dataset_id>", "999999")
    path = path.replace("<int:record_id>", "999999")
    path = path.replace("<int:event_id>", "999999")
    path = path.replace("<str:kind>", "category")
    for slug_key in ("<slug:slug>", "<str:master_id>", "<str:target_id>", "<str:action>", "<str:key>"):
        path = path.replace(slug_key, "nonexistent-probe")
    for uid_key in ("<uuid:session_id>", "<uuid:artifact_id>", "<uuid:job_id>", "<uuid:stage_id>",
                    "<uuid:selection_id>", "<uuid:dossier_id>", "<uuid:plan_id>", "<uuid:record_id>"):
        path = path.replace(uid_key, str(uuid.uuid4()))
    return path


@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    DRF_ANON_RATE="5000/min",
    DRF_USER_RATE="5000/min",
)
class ExhaustiveAttackSurfaceAuthorizationTests(SecurityFixture, TestCase):
    def setUp(self):
        super().setUp()
        User = get_user_model()
        self.inactive_staff = User.objects.create_user("audit-inactive-staff", password=PASSWORD, is_staff=True, is_active=False)

    def test_every_non_auth_cms_route_fails_closed_for_anon_learner_inactive_and_pending_mfa(self):
        auth_exempt = {
            "/api/admin/auth/csrf/",
            "/api/admin/auth/login/",
            "/api/admin/auth/verify/",
            "/api/admin/auth/complete/",
            "/api/admin/auth/logout/",
            "/api/admin/auth/account-recovery/redeem/",
        }
        cms_routes = []
        for pat, cb in _walk_patterns(get_resolver().url_patterns):
            path = _concrete_path(pat)
            if not path.startswith("/api/admin/") or path in auth_exempt:
                continue
            cls = getattr(cb, "cls", None) or getattr(cb, "view_class", None)
            methods = [m for m in ("get", "post") if cls is not None and hasattr(cls, m)]
            cms_routes.append((path, methods))

        self.assertGreaterEqual(len(cms_routes), 170)

        anon = Client()
        learner = Client()
        learner.force_login(self.normal)
        inactive = Client()
        inactive.force_login(self.inactive_staff)
        pending = Client(enforce_csrf_checks=True)
        csrf = pending.get(CMS_BASE + "auth/csrf/").json()["csrf_token"]
        login_resp = pending.post(
            CMS_BASE + "auth/login/",
            data=json.dumps({"username": self.owner.username, "password": PASSWORD}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(login_resp.status_code, 200)
        pending_csrf = login_resp.json()["csrf_token"]

        for actor_name, cl in (("anon", anon), ("learner", learner), ("inactive_staff", inactive), ("pending_mfa", pending)):
            for path, methods in cms_routes:
                for m in methods:
                    with self.subTest(actor=actor_name, method=m, path=path):
                        resp = cl.get(path) if m == "get" else cl.post(path, data="{}", content_type="application/json", HTTP_X_CSRFTOKEN=pending_csrf if actor_name == "pending_mfa" else "")
                        self.assertIn(resp.status_code, (401, 403))

        # Unknown content kinds fail closed with 403 before kind resolution for unauthenticated/pending callers, and 404 only for authenticated CMS users.
        for cl in (anon, learner, pending):
            self.assertEqual(cl.get("/api/admin/content/nonexistent-probe/").status_code, 403)
        owner_client = self.sign_in(self.owner)
        self.assertEqual(owner_client.get("/api/admin/content/nonexistent-probe/").status_code, 404)
        # Invalid/stale CSRF on multipart endpoints rejects with 403 CSRF_FAILED before parser checks (never 415).
        self.assertEqual(
            owner_client.post(CMS_BASE + "artifacts/", data="{}", content_type="application/json", HTTP_X_CSRFTOKEN="bad-token").status_code,
            403,
        )

    def test_every_learner_authenticated_endpoint_denies_anonymous(self):
        auth_routes = []
        for pat, cb in _walk_patterns(get_resolver().url_patterns):
            path = _concrete_path(pat)
            if not path.startswith("/api/") or path.startswith("/api/admin/"):
                continue
            cls = getattr(cb, "cls", None) or getattr(cb, "view_class", None)
            perms = getattr(cls, "permission_classes", ()) if cls is not None else ()
            if any(isinstance(p, type) and issubclass(p, IsAuthenticated) for p in perms):
                methods = [m.lower() for m in getattr(cls, "http_method_names", ()) if m not in ("head", "options")]
                auth_routes.append((path, methods or ["get"]))

        self.assertGreaterEqual(len(auth_routes), 40)
        anon = APIClient()
        for path, methods in auth_routes:
            for m in methods:
                with self.subTest(method=m, path=path):
                    resp = getattr(anon, m)(path, data={}, format="json")
                    self.assertEqual(resp.status_code, 401)

    def test_trace_and_unauth_options_never_succeed_or_leak(self):
        client = Client()
        for path in ("/api/disorders/", "/api/concepts/", "/api/admin/me/"):
            trace_resp = client.generic("TRACE", path)
            self.assertIn(trace_resp.status_code, (403, 405))
        opt = client.options("/api/admin/me/")
        self.assertEqual(opt.status_code, 403)
        self.assertEqual(opt.json().get("code"), "UNAUTHENTICATED")


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class SecurityHardeningAndIsolationTests(SecurityFixture, TestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        User = get_user_model()
        self.learner_a = User.objects.create_user("sec-learner-a@example.com", email="sec-learner-a@example.com", password=PASSWORD)
        self.learner_b = User.objects.create_user("sec-learner-b@example.com", email="sec-learner-b@example.com", password=PASSWORD)
        self.cat = models.Category.objects.create(slug="sec-cat", name_en="Security Category", name_fa="امنیت", is_active=True)
        self.disorder = models.Disorder.objects.create(category=self.cat, slug="sec-dis", name_en="Security Disorder", name_fa="اختلال امنیتی", is_active=True)
        self.concept = models.Concept.objects.create(slug="sec-concept", name_en="Security Concept", name_fa="مفهوم امنیتی", is_active=True)
        self.case = models.ClinicalCase.objects.create(slug="sec-case", title="Security Case", is_active=False)
        self.revision = models.CaseRevision.objects.create(case=self.case, version=1, status=models.CaseRevision.Status.DRAFT)
        self.attempt_a = models.CaseAttempt.objects.create(user=self.learner_a, case=self.case, revision=self.revision, status=models.CaseAttempt.Status.IN_PROGRESS)
        self.plan_a = models.StudyPlan.objects.create(user=self.learner_a, name="Learner A Plan", status=models.StudyPlan.Status.ACTIVE)
        self.block_a = models.StudyBlock.objects.create(
            plan=self.plan_a,
            block_kind=models.StudyBlock.Kind.CONCEPT_REVIEW,
            scheduled_date=timezone.localdate(),
            estimated_minutes=15,
            snapshot_title="Concept",
            concept=self.concept,
        )
        self.session_a = models.StudySession.objects.create(
            user=self.learner_a,
            plan=self.plan_a,
            primary_block=self.block_a,
            block_id_at_start=self.block_a.pk,
            client_event_id=uuid.uuid4(),
            planned_minutes=15,
            started_at=timezone.now(),
            status=models.StudySession.Status.IN_PROGRESS,
        )
        models.UserNote.objects.create(user=self.learner_a, disorder=self.disorder, body="Learner A Private Note")

    def tearDown(self):
        cache.clear()
        super().tearDown()

    def test_num_proxies_zero_prevents_xff_rate_limit_bypass(self):
        from django.conf import settings
        from rest_framework.throttling import AnonRateThrottle

        self.assertEqual(settings.REST_FRAMEWORK.get("NUM_PROXIES"), 0)
        cache.clear()
        client = Client()
        with override_settings(
            REST_FRAMEWORK={**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": {"anon": "2/min", "user": "10/min", "notice": "10/min"}}
        ):
            AnonRateThrottle.THROTTLE_RATES["anon"] = "2/min"
            try:
                self.assertEqual(client.get("/api/atlas-overview/", HTTP_X_FORWARDED_FOR="198.51.100.1").status_code, 200)
                self.assertEqual(client.get("/api/atlas-overview/", HTTP_X_FORWARDED_FOR="198.51.100.2").status_code, 200)
                self.assertEqual(client.get("/api/atlas-overview/", HTTP_X_FORWARDED_FOR="198.51.100.3").status_code, 429)
            finally:
                AnonRateThrottle.THROTTLE_RATES["anon"] = "120/min"

    def test_two_factor_profile_and_setup_complete_require_valid_cms_session_or_pending_window(self):
        device, _ = TOTPDevice.objects.get_or_create(user=self.owner, name="default", confirmed=True)
        tok = str(TOTP(device.bin_key, step=device.step, t0=device.t0, digits=device.digits).token()).zfill(device.digits)

        # Direct /account/login/ OTP authentication without creating AdminSession cannot view ProfileView.
        direct = Client()
        direct.post(reverse("two_factor:login") + "?next=/admin/", {"login_view-current_step": "auth", "auth-username": self.owner.username, "auth-password": PASSWORD})
        direct.post(reverse("two_factor:login") + "?next=/admin/", {"login_view-current_step": "token", "token-otp_token": tok})
        self.assertEqual(direct.get("/account/two_factor/").status_code, 403)

        # Live CMS AdminSession retains /account/two_factor/ access, and revoking AdminSession blocks it immediately.
        cms_client = self.sign_in(self.owner)
        self.assertEqual(cms_client.get("/account/two_factor/").status_code, 200)
        AdminSession.objects.filter(pk=cms_client.session["cms_session_id"]).update(revoked_at=timezone.now())
        self.assertEqual(cms_client.get("/account/two_factor/").status_code, 403)

        # Expired pending window blocks /account/two_factor/setup/complete/ even with verified security_version.
        stale = Client(enforce_csrf_checks=True)
        csrf = stale.get(CMS_BASE + "auth/csrf/").json()["csrf_token"]
        stale.post(CMS_BASE + "auth/login/", data=json.dumps({"username": self.owner.username, "password": PASSWORD}), content_type="application/json", HTTP_X_CSRFTOKEN=csrf)
        session = stale.session
        session["cms_pending_until"] = (timezone.now() - timedelta(minutes=1)).timestamp()
        session.save()
        self.assertEqual(stale.get("/account/two_factor/setup/complete/").status_code, 403)

    def test_jwt_refresh_deleted_inactive_and_cross_user_logout_isolation(self):
        api_a = APIClient()
        res_a = api_a.post("/api/auth/login/", {"username": self.learner_a.username, "password": PASSWORD}, format="json")
        self.assertEqual(res_a.status_code, 200)
        refresh_a = res_a.json()["refresh"]

        api_b = APIClient()
        res_b = api_b.post("/api/auth/login/", {"username": self.learner_b.username, "password": PASSWORD}, format="json")
        access_b = res_b.json()["access"]

        # Learner B cannot blacklist Learner A's refresh token.
        bad_logout = api_b.post("/api/auth/logout/", {"refresh": refresh_a}, HTTP_AUTHORIZATION=f"Bearer {access_b}", format="json")
        self.assertEqual(bad_logout.status_code, 400)
        self.assertEqual(APIClient().post("/api/auth/refresh/", {"refresh": refresh_a}, format="json").status_code, 200)

        # Deactivating user blocks /api/auth/refresh/ with 401; deleted user without suppression also returns 401 (never 500).
        self.learner_a.is_active = False
        self.learner_a.save(update_fields=("is_active",))
        self.assertEqual(APIClient().post("/api/auth/refresh/", {"refresh": refresh_a}, format="json").status_code, 401)
        self.learner_a.delete()
        self.assertEqual(APIClient().post("/api/auth/refresh/", {"refresh": refresh_a}, format="json").status_code, 401)

    def test_registration_mass_assignment_and_serializer_fields_are_restricted(self):
        client = APIClient()
        resp = client.post(
            "/api/auth/register/",
            {"email": "SecNewUser@Example.COM", "password": "StrongPassword!987", "is_staff": True, "is_superuser": True, "is_active": False},
            format="json",
        )
        self.assertEqual(resp.status_code, 201)
        created = get_user_model().objects.get(email="secnewuser@example.com")
        self.assertFalse(created.is_staff)
        self.assertFalse(created.is_superuser)
        self.assertTrue(created.is_active)
        me = client.get("/api/auth/me/", HTTP_AUTHORIZATION=f"Bearer {resp.json()['access']}")
        self.assertEqual(set(me.json()), {"id", "email"})

    def test_cross_user_bola_idor_matrix_blocks_learner_b_across_personal_endpoints(self):
        b = APIClient()
        b.force_authenticate(user=self.learner_b)
        checks = [
            ("get", f"/api/case-attempts/{self.attempt_a.pk}/", None),
            ("post", f"/api/case-attempts/{self.attempt_a.pk}/decisions/", {"step_id": 1, "state_version": 0}),
            ("get", "/api/case-analytics/cases/sec-case/", None),
            ("get", f"/api/study/plans/{self.plan_a.pk}/", None),
            ("patch", f"/api/study/plans/{self.plan_a.pk}/", {"name": "Hijacked"}),
            ("put", f"/api/study/plans/{self.plan_a.pk}/availability/", {"days": []}),
            ("put", f"/api/study/plans/{self.plan_a.pk}/scopes/", {"scopes": []}),
            ("post", f"/api/study/plans/{self.plan_a.pk}/pause/", {}),
            ("post", f"/api/study/plans/{self.plan_a.pk}/archive/", {}),
            ("get", f"/api/study/plans/{self.plan_a.pk}/schedule/", None),
            ("post", f"/api/study/blocks/{self.block_a.pk}/reschedule/", {"scheduled_date": timezone.localdate().isoformat()}),
            ("post", f"/api/study/blocks/{self.block_a.pk}/skip/", {}),
            ("post", f"/api/study/blocks/{self.block_a.pk}/complete/", {}),
            ("post", f"/api/study/blocks/{self.block_a.pk}/unlock/", {}),
            ("get", f"/api/study/sessions/{self.session_a.pk}/", None),
            ("post", f"/api/study/sessions/{self.session_a.pk}/complete/", {}),
            ("post", f"/api/study/sessions/{self.session_a.pk}/abandon/", {}),
        ]
        for method, path, data in checks:
            with self.subTest(method=method, path=path):
                resp = getattr(b, method)(path, data=data, format="json") if data is not None else getattr(b, method)(path)
                self.assertIn(resp.status_code, (400, 404))
        self.plan_a.refresh_from_db()
        self.assertEqual(self.plan_a.name, "Learner A Plan")
        self.assertEqual(self.plan_a.status, models.StudyPlan.Status.ACTIVE)
        # Notes and dashboard expose zero cross-user data to Learner B.
        self.assertEqual(b.get("/api/notes/").json(), [])
        self.assertFalse(b.get(f"/api/notes/{self.disorder.slug}/").json()["exists"])
        # Deleting via Learner B leaves Learner A's note untouched.
        self.assertEqual(b.delete(f"/api/notes/{self.disorder.slug}/").status_code, 204)
        self.assertTrue(models.UserNote.objects.filter(user=self.learner_a, disorder=self.disorder).exists())

    def test_search_query_length_bounds_reject_oversized_q(self):
        long_q = "x" * 256
        client = APIClient()
        for path in ("/api/search/", "/api/disorders/", "/api/concepts/", "/api/dsm/records/",
                     "/api/therapies/", "/api/techniques/", "/api/psychologists/", "/api/theories/",
                     "/api/timeline/", "/api/brain-anatomy/", "/api/assessments/"):
            with self.subTest(path=path):
                self.assertEqual(client.get(path, {"q": long_q}).status_code, 400)
        auth = APIClient()
        auth.force_authenticate(user=self.learner_a)
        self.assertEqual(auth.get("/api/study/scope-catalog/", {"q": long_q}).status_code, 400)

    def test_upload_extension_content_type_and_privacy_fail_closed_defaults(self):
        from django.conf import settings
        self.assertFalse(settings.CMS_PRIVACY_ERASE_ENABLED)
        self.assertFalse(settings.CMS_PRIVACY_RETENTION_ENFORCEMENT_ENABLED)
        owner_client = self.sign_in(self.owner)
        bad_file = SimpleUploadedFile("../../evil.html", b"<script>alert(1)</script>", content_type="text/html")
        resp = owner_client.post(
            CMS_BASE + "artifacts/",
            {"kind": "learning_json", "file": bad_file},
            HTTP_X_CSRFTOKEN=self.csrf(owner_client),
        )
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json().get("code"), "INVALID_UPLOAD")
