import uuid
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework_simplejwt.tokens import RefreshToken

from . import models
from .cms_content_models import ContentRevision, ContentState
from .cms_job_models import AdminArtifact, AdminJob
from .cms_jobs import run_once
from .cms_models import AdminAuditEvent, AdminSession
from .cms_review_models import ReviewDecision, ReviewTask
from .tests_v100_p01 import BASE, PASSWORD, SecurityFixture
from .tests_v100_p14_privacy import PrivacyFixture


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class PrivacyRetentionPolicyTests(SecurityFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.owner_client = self.sign_in(self.owner)
        self.reviewer = self.user("privacy_reviewer", staff=True, caps=["cms_enter", "cms_user_view", "cms_settings_edit"])
        self.reviewer_client = self.sign_in(self.reviewer)
        self.route = "settings/privacy-retention/"
        self.preview_route = "settings/privacy-retention/preview/"

    def test_get_requires_owner_and_returns_ceilings_and_consumer_summary(self):
        self.assertEqual(self.reviewer_client.get(BASE + self.route).status_code, 403)
        res = self.owner_client.get(BASE + self.route)
        self.assertEqual(res.status_code, 200, res.content)
        body = res.json()
        self.assertIn("ETag", res.headers)
        self.assertEqual(body["version"], 0)
        self.assertIn("note_retention_days", body)
        self.assertIn("activity_retention_days", body)
        self.assertIn("erased_suppression_days", body)
        self.assertIn("ceilings", body)
        self.assertIn("consumer_summary", body)
        self.assertEqual(body["history"]["count"], 0)

    def test_preview_and_mfa_update_and_rollback_with_etag(self):
        category = models.Category.objects.create(slug="ret-cat", name_en="Ret Cat")
        disorder = models.Disorder.objects.create(category=category, slug="d-ret", name_en="D Ret")
        old_note = models.UserNote.objects.create(user=self.normal, disorder=disorder, body="old note")
        models.UserNote.objects.filter(pk=old_note.pk).update(updated_at=timezone.now() - timedelta(days=400))

        preview = self.post(self.owner_client, self.preview_route, {
            "note_retention_days": 90,
            "activity_retention_days": 180,
            "erased_suppression_days": 365,
        })
        self.assertEqual(preview.status_code, 200, preview.content)
        pjson = preview.json()
        self.assertTrue(pjson["valid"])
        self.assertGreaterEqual(pjson["proposed"]["expired_notes"], 1)

        bad = self.post(self.owner_client, self.preview_route, {
            "note_retention_days": 5,
            "activity_retention_days": 180,
            "erased_suppression_days": 365,
        })
        self.assertEqual(bad.status_code, 400)

        payload = {
            "note_retention_days": 90,
            "activity_retention_days": 180,
            "erased_suppression_days": 365,
            "reason": "تنظیم دورهٔ نگهداری با تأیید مالک",
        }
        res_no_if_match = self.post(self.owner_client, self.route, payload)
        self.assertEqual(res_no_if_match.status_code, 428)

        res_no_mfa = self.post(self.owner_client, self.route, payload, etag='"0"')
        self.code(res_no_mfa, "STEP_UP_REQUIRED", 403)

        self.step_up(self.owner_client, self.owner, "privacy_retention", 1, payload)
        updated = self.post(self.owner_client, self.route, payload, etag='"0"')
        self.assertEqual(updated.status_code, 200, updated.content)
        self.assertEqual(updated.json()["version"], 1)
        self.assertEqual(updated.json()["note_retention_days"], 90)
        self.assertEqual(updated.json()["erased_suppression_days"], 365)

        stale = self.post(self.owner_client, self.route, payload, etag='"0"')
        self.assertEqual(stale.status_code, 409)

        rollback_payload = {
            "note_retention_days": 1095,
            "activity_retention_days": 1095,
            "erased_suppression_days": 1825,
            "reason": "بازگشت به سیاست پیشین نگهداری",
            "restores_version": 0,
        }
        self.step_up(self.owner_client, self.owner, "privacy_retention", 1, rollback_payload)
        rolled = self.post(self.owner_client, self.route, rollback_payload, etag='"1"')
        self.assertEqual(rolled.status_code, 200, rolled.content)
        self.assertEqual(rolled.json()["version"], 2)
        self.assertEqual(rolled.json()["history"]["count"], 2)
        self.assertTrue(AdminAuditEvent.objects.filter(action="settings.privacy_retention", outcome="success").exists())


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class PrivacyLegalHoldAndEraseTests(PrivacyFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.normal.email = "normal-subject@example.com"
        self.normal.save(update_fields=("email",))
        self.eraser = self.user("privacy_eraser", staff=True, caps=[
            "cms_enter", "cms_user_view", "cms_privacy_erase", "cms_privacy_sensitive_read", "cms_privacy_export",
        ])
        self.client = self.sign_in(self.eraser)
        self.owner_client = self.sign_in(self.owner)
        self.foreign_eraser = self.user("foreign_eraser", staff=True, caps=[
            "cms_enter", "cms_user_view", "cms_privacy_erase",
        ])
        self.foreign_client = self.sign_in(self.foreign_eraser)
        self.hold_route = f"users/{self.normal.pk}/privacy/legal-hold/"
        self.erase_route = f"users/{self.normal.pk}/privacy/erase/"
        self.anon = Client()

    def _erase_body(self, case_ref=None, key=None):
        return {
            "purpose": "DATA_SUBJECT_ERASURE",
            "case_ref": case_ref or str(uuid.uuid4()),
            "request_key": key or str(uuid.uuid4()),
        }

    def test_legal_hold_lifecycle_blocks_erase_until_released_and_avoids_plaintext_case_ref(self):
        case_ref = str(uuid.uuid4())
        place_body = {
            "action": "place",
            "hold_scope": "legal_preservation",
            "case_ref": case_ref,
            "request_key": str(uuid.uuid4()),
        }
        self.code(self.post(self.client, self.hold_route, place_body), "STEP_UP_REQUIRED", 403)
        self.step_up(self.client, self.eraser, "privacy_legal_hold", self.normal.pk, place_body)
        placed = self.post(self.client, self.hold_route, place_body)
        self.assertEqual(placed.status_code, 201, placed.content)
        hold_data = placed.json()["active_hold"]
        self.assertEqual(hold_data["status"], "active")
        self.assertNotIn(case_ref, str(hold_data))

        replay = self.post(self.client, self.hold_route, place_body)
        self.assertEqual(replay.status_code, 200, replay.content)
        self.assertEqual(replay.json()["active_hold"]["id"], hold_data["id"])

        preview = self.client.get(BASE + self.erase_route)
        self.assertEqual(preview.status_code, 200, preview.content)
        self.assertTrue(preview.json()["legal_hold_active"])
        self.assertEqual(preview.json()["protected_reason"], "PRIVACY_LEGAL_HOLD_ACTIVE")

        with override_settings(CMS_PRIVACY_ERASE_ENABLED=True):
            ebody = self._erase_body(case_ref=case_ref)
            self.step_up(self.client, self.eraser, "privacy_erase", self.normal.pk, ebody)
            blocked = self.post(self.client, self.erase_route, ebody)
            self.code(blocked, "PRIVACY_LEGAL_HOLD_ACTIVE", 409)

        release_body = {
            "action": "release",
            "hold_id": hold_data["id"],
            "case_ref": case_ref,
            "request_key": str(uuid.uuid4()),
        }
        self.step_up(self.client, self.eraser, "privacy_legal_hold", self.normal.pk, release_body)
        released = self.post(self.client, self.hold_route, release_body)
        self.assertEqual(released.status_code, 200, released.content)
        self.assertIsNone(released.json()["active_hold"])
        self.assertEqual(released.json()["history"]["results"][0]["status"], "released")

    def test_erase_is_fail_closed_by_default_and_protects_self_owner_superuser_and_staff(self):
        preview = self.client.get(BASE + self.erase_route)
        self.assertEqual(preview.status_code, 200, preview.content)
        self.assertFalse(preview.json()["enabled"])
        self.assertGreater(preview.json()["will_delete"]["UserNote"], 0)

        ebody = self._erase_body()
        self.step_up(self.client, self.eraser, "privacy_erase", self.normal.pk, ebody)
        disabled = self.post(self.client, self.erase_route, ebody)
        self.code(disabled, "PRIVACY_ERASE_DISABLED", 503)

        with override_settings(CMS_PRIVACY_ERASE_ENABLED=True):
            for target_id, expected_code in (
                (self.eraser.pk, "PRIVACY_ERASE_FORBIDDEN"),
                (self.owner.pk, "PRIVILEGED_ACCOUNT_PROTECTED"),
                (self.foreign_eraser.pk, "PRIVILEGED_ACCOUNT_PROTECTED"),
            ):
                route = f"users/{target_id}/privacy/erase/"
                self.step_up(self.client, self.eraser, "privacy_erase", target_id, ebody)
                res = self.post(self.client, route, ebody)
                self.code(res, expected_code, 409)

    def test_hold_placed_between_enqueue_and_worker_fails_closed_with_zero_deletion(self):
        with override_settings(CMS_PRIVACY_ERASE_ENABLED=True):
            ebody = self._erase_body()
            self.step_up(self.client, self.eraser, "privacy_erase", self.normal.pk, ebody)
            queued = self.post(self.client, self.erase_route, ebody)
            self.assertEqual(queued.status_code, 202, queued.content)
            job_id = queued.json()["job"]["id"]

            place_body = {
                "action": "place",
                "hold_scope": "security_investigation",
                "case_ref": str(uuid.uuid4()),
                "request_key": str(uuid.uuid4()),
            }
            self.step_up(self.owner_client, self.owner, "privacy_legal_hold", self.normal.pk, place_body)
            self.assertEqual(self.post(self.owner_client, f"users/{self.normal.pk}/privacy/legal-hold/", place_body).status_code, 201)

            job = run_once()
            self.assertEqual(str(job.pk), job_id)
            self.assertEqual(job.status, "failed")
            self.assertEqual(job.error_code, "PRIVACY_LEGAL_HOLD_ACTIVE")
            self.normal.refresh_from_db()
            self.assertEqual(self.normal.username, "normal")
            self.assertTrue(models.UserNote.objects.filter(user=self.normal).exists())

    def test_end_to_end_erasure_deletes_personal_data_preserves_editorial_and_suppresses_restores(self):
        original_email = self.normal.email
        original_username = self.normal.username
        TOTPDevice.objects.create(user=self.normal, name="subject-totp", confirmed=True)
        AdminSession.objects.create(
            user=self.normal, django_session_id=None, last_seen=timezone.now(),
            expires_at=timezone.now() + timedelta(hours=1), mfa_at=timezone.now(),
        )
        content_state = ContentState.objects.create(
            kind=ContentState.Kind.DISORDER,
            canonical_pk=self.disorder.pk,
            canonical_digest="digest-w14",
        )
        rev = ContentRevision.objects.create(
            state=content_state,
            sequence=1,
            base_version=0,
            base_digest="basehash",
            payload={"title": "Authored"},
            payload_digest="payhash",
            dependency_digest="dephash",
            status=ContentRevision.Status.SUBMITTED,
            actor=self.normal,
        )
        task = ReviewTask.objects.create(
            subject=rev,
            review_type=ReviewTask.Type.SCIENTIFIC,
            revision_hash="revhash",
            dependency_digest="depdigest",
            policy_version=1,
            policy_mode="solo_owner",
        )
        decision = ReviewDecision.objects.create(
            task=task,
            revision=rev,
            actor=self.normal,
            actor_ref="actor-ref",
            outcome="approved",
            reason="SCIENCE_VERIFIED",
            revision_hash="revhash",
            dependency_digest="depdigest",
            policy_version=1,
            policy_mode="solo_owner",
        )
        token_pair = RefreshToken.for_user(self.normal)
        access_token = str(token_pair.access_token)
        refresh_token = str(token_pair)

        audit_before = AdminAuditEvent.objects.count()
        with override_settings(CMS_PRIVACY_ERASE_ENABLED=True):
            ebody = self._erase_body()
            self.step_up(self.client, self.eraser, "privacy_erase", self.normal.pk, ebody)
            queued = self.post(self.client, self.erase_route, ebody)
            self.assertEqual(queued.status_code, 202, queued.content)
            self.assertEqual(self.post(self.client, self.erase_route, ebody).status_code, 202)
            self.assertEqual(self.post(self.foreign_client, self.erase_route, ebody).status_code, 409)

            job = run_once()
            self.assertEqual(job.status, "succeeded", job.error_code)
            self.assertGreaterEqual(job.result["deleted_total"], 1)
            self.assertGreaterEqual(job.result["preserved_total"], 2)

        self.normal.refresh_from_db()
        self.assertFalse(self.normal.is_active)
        self.assertTrue(self.normal.username.startswith("erased-"))
        self.assertEqual(self.normal.email, "")
        self.assertFalse(self.normal.has_usable_password())

        self.assertFalse(models.UserNote.objects.filter(user=self.normal).exists())
        self.assertFalse(TOTPDevice.objects.filter(user=self.normal).exists())
        self.assertFalse(AdminSession.objects.filter(user=self.normal).exists())

        self.assertTrue(ContentRevision.objects.filter(pk=rev.pk, actor=self.normal).exists())
        self.assertTrue(ReviewDecision.objects.filter(pk=decision.pk, actor=self.normal).exists())
        self.assertGreater(AdminAuditEvent.objects.count(), audit_before)

        self.assertEqual(self.anon.get("/api/auth/me/", HTTP_AUTHORIZATION=f"Bearer {access_token}").status_code, 401)
        self.assertEqual(self.anon.post("/api/auth/refresh/", {"refresh": refresh_token}, format="json").status_code, 401)
        self.assertEqual(self.anon.post("/api/auth/login/", {"username": original_username, "password": PASSWORD}, format="json").status_code, 401)
        rereg = self.anon.post("/api/auth/register/", {"email": original_email, "password": "NewStrongPassword!99"}, format="json")
        self.assertEqual(rereg.status_code, 400)

        get_user_model().objects.filter(pk=self.normal.pk).update(
            username=original_username, email=original_email, is_active=True,
        )
        restored = get_user_model().objects.get(pk=self.normal.pk)
        restored.set_password(PASSWORD)
        restored.save(update_fields=("password",))

        self.assertEqual(self.anon.post("/api/auth/login/", {"username": original_username, "password": PASSWORD}, format="json").status_code, 401)
        self.assertEqual(self.anon.get("/api/auth/me/", HTTP_AUTHORIZATION=f"Bearer {access_token}").status_code, 401)
        self.assertEqual(self.post(self.anon, "auth/login/", {"username": original_username, "password": PASSWORD}).status_code, 403)

        call_command("reconcile_privacy_suppressions")
        self.normal.refresh_from_db()
        self.assertFalse(self.normal.is_active)
        self.assertTrue(self.normal.username.startswith("erased-"))
        self.assertEqual(self.normal.email, "")
        self.assertTrue(AdminAuditEvent.objects.filter(action="privacy.restore_reconciled", target_id=self.normal.pk).exists())

        from .cms_privacy_erase import reconcile_erase
        self.assertIsNotNone(reconcile_erase(job))


class PrivacyEraseDispositionCoverageTests(TestCase):
    def test_every_user_and_personal_child_fk_is_explicitly_classified(self):
        from .cms_privacy_erase import verify_erasure_disposition_coverage
        uncovered = verify_erasure_disposition_coverage()
        self.assertEqual(uncovered, [])


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class PrivacyErasureDurableLifecycleAndRetentionTests(PrivacyFixture, TransactionTestCase):
    def setUp(self):
        super().setUp()
        self.normal.email = "durable-subject@example.com"
        self.normal.save(update_fields=("email",))
        self.erase_only = self.user("erase_only", staff=True, caps=["cms_enter", "cms_user_view", "cms_privacy_erase"])
        self.export_only = self.user("export_only", staff=True, caps=["cms_enter", "cms_user_view", "cms_privacy_export", "cms_artifact_download"])
        self.erase_client = self.sign_in(self.erase_only)
        self.export_client = self.sign_in(self.export_only)
        self.owner_client = self.sign_in(self.owner)
        self.erase_route = f"users/{self.normal.pk}/privacy/erase/"
        self.hold_route = f"users/{self.normal.pk}/privacy/legal-hold/"
        self.export_route = f"users/{self.normal.pk}/privacy/export/"

    def test_least_privilege_separation_between_erase_export_and_sensitive_read(self):
        # Export-only actor gets a privacy export artifact ready for subject
        exp_body = {"purpose": "DATA_SUBJECT_REQUEST", "case_ref": str(uuid.uuid4()), "request_key": str(uuid.uuid4())}
        self.step_up(self.export_client, self.export_only, "privacy_export", self.normal.pk, exp_body)
        exp_res = self.post(self.export_client, self.export_route, exp_body)
        self.assertEqual(exp_res.status_code, 202, exp_res.content)
        exp_job_id = exp_res.json()["job"]["id"]
        exp_job = run_once()
        self.assertEqual(exp_job.status, "succeeded", exp_job.error_code)

        # Owner or erase-only actor can enqueue/manage erase WITHOUT cms_privacy_export or cms_privacy_sensitive_read
        with override_settings(CMS_PRIVACY_ERASE_ENABLED=True):
            er_body = {"purpose": "DATA_SUBJECT_ERASURE", "case_ref": str(uuid.uuid4()), "request_key": str(uuid.uuid4())}
            self.step_up(self.erase_client, self.erase_only, "privacy_erase", self.normal.pk, er_body)
            er_res = self.post(self.erase_client, self.erase_route, er_body)
            self.assertEqual(er_res.status_code, 202, er_res.content)
            er_job_id = er_res.json()["job"]["id"]
            er_art_id = er_res.json()["job"]["artifact_id"]

            # Export-only actor cannot inspect/download/clean erase request artifact or view erase job
            self.assertEqual(self.export_client.get(BASE + f"jobs/{er_job_id}/").status_code, 404)
            self.assertEqual(self.export_client.get(BASE + f"artifacts/{er_art_id}/").status_code, 403)
            self.assertNotIn(er_art_id, [r["id"] for r in self.export_client.get(BASE + "artifacts/").json()["results"]])
            self.assertNotIn(er_job_id, [r["id"] for r in self.export_client.get(BASE + "jobs/").json()["results"]])

            # Erase-only actor cannot read sensitive records, export user data, or access export artifacts/jobs
            self.assertEqual(self.post(self.erase_client, f"users/{self.normal.pk}/privacy/read/", {}).status_code, 403)
            self.assertEqual(self.erase_client.get(BASE + f"jobs/{exp_job_id}/").status_code, 404)
            self.assertEqual(self.erase_client.get(BASE + f"artifacts/{exp_job.output_artifact_id}/download/?purpose=privacy_request").status_code, 403)
            self.assertNotIn(str(exp_job.output_artifact_id), [r["id"] for r in self.erase_client.get(BASE + "artifacts/").json()["results"]])
            self.assertEqual(self.erase_client.get(BASE + f"jobs/{er_job_id}/").status_code, 200)

    def test_durable_completion_lost_response_retry_crash_reconciliation_session_and_export_revocation(self):
        import tempfile
        from pathlib import Path
        from django.contrib.sessions.models import Session
        from .cms_privacy_erase import export_suppression_manifest, reconcile_restore_suppressions
        from .cms_privacy_models import PrivacyEraseReceipt, PrivacyRestoreSuppression

        with tempfile.TemporaryDirectory() as tmpdir:
            with override_settings(CMS_ARTIFACT_ROOT=tmpdir, CMS_PRIVACY_ERASE_ENABLED=True):
                # Seed an active AdminSession + Django Session, a prior ready privacy export artifact, and a queued export job
                dj_sess = Session.objects.create(
                    session_key="subjsess" + "x" * 24, session_data="{}", expire_date=timezone.now() + timedelta(hours=1),
                )
                AdminSession.objects.create(
                    user=self.normal, django_session=dj_sess, last_seen=timezone.now(),
                    expires_at=timezone.now() + timedelta(hours=1), mfa_at=timezone.now(),
                )
                exp1_body = {"purpose": "DATA_SUBJECT_REQUEST", "case_ref": str(uuid.uuid4()), "request_key": str(uuid.uuid4())}
                self.step_up(self.export_client, self.export_only, "privacy_export", self.normal.pk, exp1_body)
                self.assertEqual(self.post(self.export_client, self.export_route, exp1_body).status_code, 202)
                done_exp = run_once()
                self.assertEqual(done_exp.status, "succeeded")
                export_out_id = done_exp.output_artifact_id
                self.assertEqual(self.export_client.get(BASE + f"artifacts/{export_out_id}/download/?purpose=privacy_request").status_code, 200)

                # Enqueue a second export job scheduled slightly later so erasure executes first and cancels queued exports
                exp2_body = {"purpose": "DATA_SUBJECT_REQUEST", "case_ref": str(uuid.uuid4()), "request_key": str(uuid.uuid4())}
                self.step_up(self.export_client, self.export_only, "privacy_export", self.normal.pk, exp2_body)
                queued_exp2 = self.post(self.export_client, self.export_route, exp2_body)
                self.assertEqual(queued_exp2.status_code, 202)
                exp2_id = queued_exp2.json()["job"]["id"]
                AdminJob.objects.filter(pk=exp2_id).update(available_at=timezone.now() + timedelta(minutes=5))

                # Enqueue & run erase as erase-only operator
                er_key = str(uuid.uuid4())
                er_body = {"purpose": "DATA_SUBJECT_ERASURE", "case_ref": str(uuid.uuid4()), "request_key": er_key}
                self.step_up(self.erase_client, self.erase_only, "privacy_erase", self.normal.pk, er_body)
                q_res = self.post(self.erase_client, self.erase_route, er_body)
                self.assertEqual(q_res.status_code, 202, q_res.content)
                job_id = q_res.json()["job"]["id"]

                # Complete erase worker: succeeds atomically WITHOUT NOT_FOUND on job finalization
                ran = run_once()
                self.assertIsNotNone(ran)
                self.assertEqual((str(ran.pk), ran.status, ran.error_code), (job_id, "succeeded", ""))
                self.assertEqual(PrivacyEraseReceipt.objects.filter(job_id=ran.pk).count(), 1)
                self.assertEqual(PrivacyRestoreSuppression.objects.filter(subject_id=self.normal.pk, active=True).count(), 1)

                # Django Session + AdminSession + prior privacy export artifact + queued export job are wiped/revoked/cancelled
                self.assertFalse(Session.objects.filter(pk=dj_sess.pk).exists())
                self.assertEqual(AdminArtifact.objects.get(pk=export_out_id).state, "revoked")
                self.assertIn(self.export_client.get(BASE + f"artifacts/{export_out_id}/download/?purpose=privacy_request").status_code, (404, 409))
                self.assertEqual(AdminJob.objects.get(pk=exp2_id).status, "cancelled")

                # Polling succeeded job via GET /jobs/{id}/ and lost-response retry return exact original receipt
                poll = self.erase_client.get(BASE + f"jobs/{job_id}/")
                self.assertEqual(poll.status_code, 200, poll.content)
                self.assertEqual(poll.json()["job"]["status"], "succeeded")
                self.assertEqual(poll.json()["job"]["result"]["receipt_id"], ran.result["receipt_id"])

                retry_res = self.post(self.erase_client, self.erase_route, er_body)
                self.assertEqual(retry_res.status_code, 202, retry_res.content)
                self.assertEqual(retry_res.json()["job"]["id"], job_id)
                self.assertEqual(retry_res.json()["job"]["status"], "succeeded")
                self.assertEqual(PrivacyEraseReceipt.objects.count(), 1)

                # Fresh request_key against erased subject still fails closed
                fresh_body = {"purpose": "DATA_SUBJECT_ERASURE", "case_ref": str(uuid.uuid4()), "request_key": str(uuid.uuid4())}
                self.step_up(self.erase_client, self.erase_only, "privacy_erase", self.normal.pk, fresh_body)
                self.code(self.post(self.erase_client, self.erase_route, fresh_body), "PRIVACY_ALREADY_ERASED", 409)

                # Crash-recovery simulation: if job stayed running with expired lease & complete checkpoint, claim/run_once reconciles without repeating erasure
                AdminJob.objects.filter(pk=ran.pk).update(
                    status="running", lease_token=uuid.uuid4(), lease_expires_at=timezone.now() - timedelta(seconds=5),
                )
                reconciled = run_once()
                self.assertEqual((reconciled.pk, reconciled.status), (ran.pk, "succeeded"))
                self.assertEqual(PrivacyEraseReceipt.objects.count(), 1)

                # Live capability revocation blocks access to succeeded erase job & new erase requests
                self.erase_only.user_permissions.remove(self.erase_only.user_permissions.get(codename="cms_privacy_erase"))
                self.assertEqual(self.erase_client.get(BASE + f"jobs/{job_id}/").status_code, 403)

                # Restore suppression covers personal data even when User identity stayed wiped, duplicate User PK by digest, and out-of-backup manifest!
                models.UserNote.objects.create(user=self.normal, disorder=self.disorder, body="Partial restore note")
                dup_user = get_user_model().objects.create_user("normal", email="durable-subject@example.com", password=PASSWORD)
                models.UserNote.objects.create(user=dup_user, disorder=self.disorder, body="Duplicate PK restored note")
                manifest_path = Path(tmpdir) / "suppression-manifest.json"
                call_command("reconcile_privacy_suppressions", export_manifest=str(manifest_path))
                call_command("reconcile_privacy_suppressions", manifest=str(manifest_path))
                self.assertFalse(models.UserNote.objects.filter(user=self.normal).exists())
                self.assertFalse(models.UserNote.objects.filter(user=dup_user).exists())
                dup_user.refresh_from_db()
                self.assertFalse(dup_user.is_active)
                self.assertTrue(dup_user.username.startswith("erased-"))

                # Simulated pre-erasure DB rollback (delete suppression+receipt on another subject after capturing manifest)
                subj2 = self.user("rollback_target")
                subj2.email = "rollback@example.com"
                subj2.save(update_fields=("email",))
                models.UserNote.objects.create(user=subj2, disorder=self.disorder, body="Rollback subject note")
                from .cms_privacy_erase import erased_username_for, identity_digest, subject_ref_digest
                ext_manifest = {
                    "schema_version": "psychology-atlas-suppression-manifest-v1",
                    "generated_at": timezone.now().isoformat(),
                    "entries": [{
                        "subject_id": subj2.pk,
                        "subject_ref": subject_ref_digest(subj2.pk),
                        "erased_username": erased_username_for(subj2.pk),
                        "username_digest": identity_digest("rollback_target"),
                        "email_digest": identity_digest("rollback@example.com"),
                    }],
                }
                count_ext = reconcile_restore_suppressions(request_id="test:rollback", manifest=ext_manifest)
                self.assertEqual(count_ext, 1)
                subj2.refresh_from_db()
                self.assertFalse(subj2.is_active)
                self.assertEqual(subj2.email, "")
                self.assertFalse(models.UserNote.objects.filter(user=subj2).exists())

    def test_operational_retention_consumer_respects_feature_gate_bounds_and_legal_holds(self):
        from django.core.management.base import CommandError
        from .cms_privacy_retention import enforce_privacy_retention

        concept = models.Concept.objects.create(slug="ret-concept", name_en="Ret Concept")
        ret_disorder = models.Disorder.objects.create(category=self.disorder.category, slug="ret-disorder-2", name_en="Ret Disorder 2")
        old_unheld_note = models.UserNote.objects.create(user=self.scoped, disorder=ret_disorder, body="Expired note")
        models.UserNote.objects.filter(pk=old_unheld_note.pk).update(updated_at=timezone.now() - timedelta(days=1200))
        fresh_note = models.ConceptNote.objects.create(user=self.scoped, concept=concept, body="Recent concept note")
        old_held_note = self.note
        models.UserNote.objects.filter(pk=old_held_note.pk).update(updated_at=timezone.now() - timedelta(days=1200))
        old_act = models.StudyActivity.objects.create(
            user=self.scoped, activity_type=models.StudyActivity.Kind.CONCEPT_VIEW, concept=concept,
        )
        models.StudyActivity.objects.filter(pk=old_act.pk).update(occurred_at=timezone.now() - timedelta(days=1200))

        # Place active legal hold on self.normal
        hold_body = {
            "action": "place", "hold_scope": "legal_preservation",
            "case_ref": str(uuid.uuid4()), "request_key": str(uuid.uuid4()),
        }
        self.step_up(self.owner_client, self.owner, "privacy_legal_hold", self.normal.pk, hold_body)
        self.assertEqual(self.post(self.owner_client, self.hold_route, hold_body).status_code, 201)

        # Dry-run succeeds when enforcement is disabled and deletes nothing; --apply fails closed (PRIVACY_RETENTION_DISABLED)
        dry = enforce_privacy_retention(apply=False, batch_limit=50)
        self.assertTrue(dry["dry_run"])
        self.assertGreaterEqual(dry["total"], 2)
        with self.assertRaises(CommandError):
            call_command("apply_privacy_retention", "--apply")
        self.assertTrue(models.UserNote.objects.filter(pk=old_unheld_note.pk).exists())

        # With explicit enforcement gate enabled, bounded batch deletes ONLY non-held expired rows
        with override_settings(CMS_PRIVACY_RETENTION_ENFORCEMENT_ENABLED=True):
            batch_one = enforce_privacy_retention(apply=True, batch_limit=1, request_id="test:ret1")
            self.assertEqual(batch_one["total"], 1)
            self.assertFalse(models.UserNote.objects.filter(pk=old_unheld_note.pk).exists())
            self.assertTrue(models.StudyActivity.objects.filter(pk=old_act.pk).exists())

            call_command("apply_privacy_retention", "--apply", "--batch-limit", "100")
            self.assertFalse(models.StudyActivity.objects.filter(pk=old_act.pk).exists())
            self.assertTrue(models.ConceptNote.objects.filter(pk=fresh_note.pk).exists())
            self.assertTrue(models.UserNote.objects.filter(pk=old_held_note.pk).exists())
            self.assertGreaterEqual(AdminAuditEvent.objects.filter(action="privacy.retention_applied").count(), 2)
