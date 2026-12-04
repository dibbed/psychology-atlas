"""Synthetic two-process public cache checks on the Django disposable test DB."""
import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

from django.conf import settings
from django.db import connection, transaction
from django.test import TransactionTestCase, override_settings
from unittest.mock import patch

from .cms_policy import CMSFailure
from .cms_domains import DOMAIN_SPECS
from .cms_publication_plan_models import PublicationReceipt
from .tests_v100_p07_publication import PublicationFixture
from .tests_v100_w16_withdrawal import EDITORIAL_CASES

from .cms_public_cache import advance_graph_generation, graph_generation
from .models import Concept, DSMCorpus, DSMRecord

WORKER = """
import os, json, sys, logging
logging.disable(logging.WARNING)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django
django.setup()
from django.core.cache import cache
from rest_framework.test import APIClient
from atlas.cms_public_cache import graph_generation
from django.conf import settings
from django.db import connection
client = APIClient()
print(json.dumps({"ready": True, "db": str(connection.settings_dict["NAME"]),
                  "target": settings.CMS_PUBLICATION_TARGET}), flush=True)
for command in sys.stdin:
    if command.strip() == "stop":
        break
    req = json.loads(command) if command.startswith("{") else None
    if req and req.get("announce"):
        print(json.dumps({"started": True}), flush=True)
    before = cache.get("atlas_graph")
    graph = client.get("/api/concept-map/")
    if req is not None:
        slug = req["slug"]
        search = client.get("/api/search/", {"q": slug})
        detail = client.get("/api/" + req["route"] + "/" + slug + "/")
        assert graph.status_code == search.status_code == 200
        print(json.dumps({"revision": graph_generation(), "warm": isinstance(before, dict),
                          "graph": slug in {r["slug"] for r in graph.json()["nodes"]},
                          "search": slug in {r["slug"] for r in search.json()[req["key"]]},
                          "detail": detail.status_code}), flush=True)
        continue
    dsm = client.get("/api/dsm/graph/")
    search = client.get("/api/search/", {"q": "W17 synthetic"})
    detail = client.get("/api/concepts/w17-cache-fixture/")
    assert graph.status_code == dsm.status_code == search.status_code == 200
    print(json.dumps({"revision": graph_generation(), "warm": isinstance(before, dict),
                      "graph": [r["id"] for r in graph.json()["nodes"]],
                      "dsm": [r["id"] for r in dsm.json()["nodes"]],
                      "search": [r["slug"] for r in search.json()["concepts"]],
                      "detail": detail.status_code}), flush=True)
"""


class PublicWorkerFixture:
    def start_worker(self):
        conf = connection.settings_dict
        env = dict(os.environ, ALLOWED_HOSTS="testserver,localhost", DEBUG="1",
                   DJANGO_SETTINGS_MODULE="config.settings", PYTHONDONTWRITEBYTECODE="1",
                   CMS_PUBLICATION_TARGET=settings.CMS_PUBLICATION_TARGET)
        if connection.vendor == "sqlite":
            db_name = str(conf["NAME"])
            self.assertTrue(Path(db_name).is_file(), "Independent worker requires a disposable file test database.")
            self.assertNotEqual(Path(db_name).resolve(), Path(__file__).resolve().parents[1] / "data" / "psychology_atlas.sqlite3")
            env.update(DB_ENGINE="sqlite", SQLITE_PATH=db_name)
        else:
            self.assertTrue(str(conf["NAME"]).startswith("test_"), "Refuse a non-test PostgreSQL database.")
            env.update(DB_ENGINE="postgresql", POSTGRES_DB=str(conf["NAME"]), POSTGRES_USER=conf["USER"],
                       POSTGRES_PASSWORD=conf["PASSWORD"], POSTGRES_HOST=conf["HOST"], POSTGRES_PORT=str(conf["PORT"]))
        self.worker = subprocess.Popen([sys.executable, "-u", "-c", WORKER],
                                       cwd=Path(__file__).resolve().parents[1], env=env,
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT, text=True, encoding="utf-8")
        self.addCleanup(self.stop_worker)
        self.lines = queue.Queue()
        threading.Thread(target=lambda: [self.lines.put(line) for line in self.worker.stdout], daemon=True).start()
        ready = self.receive()
        self.assertEqual(ready, {"ready": True, "db": str(conf["NAME"]),
                                 "target": settings.CMS_PUBLICATION_TARGET})

    def receive(self):
        line = self.lines.get(timeout=60)
        try:
            return json.loads(line)
        except json.JSONDecodeError as exc:
            raise AssertionError(f"Unexpected synthetic worker output: {line[:1000]!r}") from exc

    def send_worker(self, request=None):
        self.worker.stdin.write((json.dumps(request) if request else "read") + "\n")
        self.worker.stdin.flush()

    def read_worker(self, request=None):
        self.send_worker(request)
        return self.receive()

    def stop_worker(self):
        if self.worker.poll() is None:
            try:
                self.worker.stdin.write("stop\n")
                self.worker.stdin.flush()
                self.worker.wait(timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                self.worker.kill()
                self.worker.wait(timeout=10)
        self.worker.stdin.close()
        self.worker.stdout.close()


class PublicGraphMultiInstanceTests(PublicWorkerFixture, TransactionTestCase):
    def setUp(self):
        self.concept = Concept.objects.create(slug="w17-cache-fixture", name_en="W17 synthetic concept",
                                              simple_definition="Synthetic educational fixture")
        corpus = DSMCorpus.objects.create(key="w17-synthetic", title="Synthetic only",
                                          source_filename="fixture.json", source_sha256="0" * 64)
        self.record = DSMRecord.objects.create(corpus=corpus, master_id="W17-CACHE",
                                               name_en="W17 synthetic DSM", summary="Synthetic fixture")
        self.start_worker()

    def assert_visibility(self, value, visible):
        self.assertEqual("concept:w17-cache-fixture" in value["graph"], visible)
        self.assertEqual("W17-CACHE" in value["dsm"], visible)
        self.assertEqual("w17-cache-fixture" in value["search"], visible)
        self.assertEqual(value["detail"], 200 if visible else 404)

    def test_worker_local_cache_observes_committed_generation_and_rollback(self):
        first = self.read_worker()
        self.assert_visibility(first, True)
        warm = self.read_worker()
        self.assertTrue(warm["warm"])
        self.assertEqual(warm["revision"], first["revision"])

        with transaction.atomic():
            self.concept.is_active = False
            self.concept.save(update_fields=["is_active"])
            self.record.is_active = False
            self.record.save(update_fields=["is_active"])
            self.assertNotEqual(graph_generation(), first["revision"])
            # Worker retains its prior committed view while writer is uncommitted.
            uncommitted = self.read_worker()
            self.assert_visibility(uncommitted, True)
            self.assertEqual(uncommitted["revision"], first["revision"])
            transaction.set_rollback(True)
        self.assertEqual(graph_generation(), first["revision"])
        self.assert_visibility(self.read_worker(), True)

        with transaction.atomic():
            self.concept.save(update_fields=["is_active"])
            self.record.save(update_fields=["is_active"])
        hidden = self.read_worker()
        self.assertTrue(hidden["warm"], "Worker retained its old process-local graph.")
        self.assertNotEqual(hidden["revision"], first["revision"])
        self.assert_visibility(hidden, False)
        self.assert_visibility(self.read_worker(), False)

        with transaction.atomic():
            self.concept.is_active = True
            self.concept.save(update_fields=["is_active"])
            self.record.is_active = True
            self.record.save(update_fields=["is_active"])
        restored = self.read_worker()
        self.assertNotEqual(restored["revision"], hidden["revision"])
        self.assert_visibility(restored, True)


@override_settings(CMS_PUBLICATION_TARGET="isolated-test",
                   PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class EditorialPublicationMultiInstanceTests(PublicationFixture, PublicWorkerFixture, TransactionTestCase):
    def assert_domain_visibility(self, request, visible):
        result = self.read_worker(request)
        self.assertTrue(result["warm"], "Reader must retain its prior process-local cache.")
        self.assertEqual(result["detail"], 200 if visible else 404)
        self.assertEqual(result["search"], visible)
        self.assertEqual(result["graph"], visible)
        self.assertEqual(result["revision"], graph_generation())
        return result

    def test_committed_publication_and_withdrawal_across_editorial_domains(self):
        advance_graph_generation()
        self.start_worker()
        keys = {"therapy": "techniques", "history": "timeline_events",
                "brain": "brain_entities", "assessment": "assessments"}
        for domain, kind, payload, route, materials in EDITORIAL_CASES:
            with self.subTest(domain=domain):
                request = {"slug": payload["slug"], "route": route, "key": keys[domain]}
                self.read_worker(request)
                state = self.draft(kind, payload.copy())
                self.review(state)
                for material in materials:
                    self.rights(state, domain, material)
                plan = self.freeze(domain, state)
                self.ok(self.act(plan, "approve", proof=True), 201)
                hidden = self.assert_domain_visibility(request, False)
                receipt = self.ok(self.act(plan, "apply", proof=True), 201)
                published = self.assert_domain_visibility(request, True)
                self.assertNotEqual(published["revision"], hidden["revision"])
                data = self.request_data(plan, receipt_id=receipt["id"], reason="PUBLICATION_SAFETY")
                self.step_up(self.editor, self.owner, "publication_emergency_withdraw", plan["id"], data)
                with patch("atlas.cms_editorial_publication._audit", side_effect=CMSFailure("TEST_ATOMIC_ROLLBACK", 503)):
                    self.code(self.act(plan, "emergency_withdraw", data), "TEST_ATOMIC_ROLLBACK", 503)
                rolled_back = self.assert_domain_visibility(request, True)
                self.assertEqual(rolled_back["revision"], published["revision"])
                self.ok(self.act(plan, "emergency_withdraw", data, proof=True), 201)
                withdrawn = self.assert_domain_visibility(request, False)
                self.assertNotEqual(withdrawn["revision"], published["revision"])
                self.assert_domain_visibility(request, False)

    def test_committed_rights_revocation_across_editorial_domains(self):
        advance_graph_generation()
        self.start_worker()
        keys = {"therapy": "techniques", "history": "timeline_events",
                "brain": "brain_entities", "assessment": "assessments"}
        for domain, kind, payload, route, materials in EDITORIAL_CASES:
            with self.subTest(domain=domain):
                request = {"slug": payload["slug"], "route": route, "key": keys[domain]}
                self.read_worker(request)
                state = self.draft(kind, payload.copy())
                self.review(state)
                rights = {material: self.rights(state, domain, material) for material in materials}
                plan = self.freeze(domain, state)
                self.ok(self.act(plan, "approve", proof=True), 201)
                receipt = self.ok(self.act(plan, "apply", proof=True), 201)
                published = self.assert_domain_visibility(request, True)
                state.refresh_from_db()
                model = DOMAIN_SPECS[kind]["model"]
                canonical = model.objects.filter(pk=state.canonical_pk).values().get()
                history = list(state.revisions.order_by("pk").values())
                historical_receipt = PublicationReceipt.objects.filter(pk=receipt["id"]).values().get()
                # Revoke the exact approved metadata scope through the actual API,
                # without withdrawing or rewriting the canonical publication.
                right = rights["metadata"]
                url = f"governance/rights/{right['id']}/revoke/"
                body = {"reason": "CORRECTION_REQUIRED"}
                etag = f'"{right["version"]}"'
                with transaction.atomic():
                    self.ok(self.post(self.editor, url, body, etag=etag))
                    self.assertNotEqual(graph_generation(), published["revision"])
                    # Receipt readers acquire policy_lock too. Initiate the
                    # concurrent read, then release the writer lock before
                    # collecting the answer; waiting inside the lock deadlocks.
                    self.send_worker({**request, "announce": True})
                    self.assertEqual(self.receive(), {"started": True})
                    transaction.set_rollback(True)
                self.assertEqual(self.receive(), published)
                self.assertEqual(graph_generation(), published["revision"])
                self.assert_domain_visibility(request, True)
                self.ok(self.post(self.editor, url, body, etag=etag))
                revoked = self.assert_domain_visibility(request, False)
                self.assertNotEqual(revoked["revision"], published["revision"])
                self.assert_domain_visibility(request, False)
                state.refresh_from_db()
                self.assertEqual(state.publication_receipt_id, receipt["id"])
                self.assertEqual(model.objects.filter(pk=state.canonical_pk).values().get(), canonical)
                self.assertEqual(list(state.revisions.order_by("pk").values()), history)
                self.assertEqual(PublicationReceipt.objects.filter(pk=receipt["id"]).values().get(),
                                 historical_receipt)

    def test_multi_instance_core_dsm_and_learning_publication_and_withdrawal_refill(self):
        from .cms_governance import LEARNING_RIGHTS_TYPES, resource_binding
        from .cms_publication_attestations import ATTESTATION_STEP_UP
        from .cms_review_models import ReviewPolicy
        from .models import (
            Category, Disorder, DSMCorpus, DSMRecord, Flashcard, Quiz, QuizChoice, QuizQuestion,
        )

        advance_graph_generation()
        self.start_worker()
        base_cat = Category.objects.create(slug="w17-multi-base-cat", name_en="W17 Multi Cat")
        state = self.draft("disorder", {
            "slug": "w17-multi-disorder", "category": base_cat.pk, "name_en": "W17 Multi Disorder",
        })
        self.review(state)
        self.rights(state, "core", "metadata")
        plan = self.freeze("core", state)
        self.ok(self.act(plan, "approve", proof=True), 201)
        req = {"slug": "w17-multi-disorder", "route": "disorders", "key": "disorders"}
        before = self.read_worker(req)
        self.assertEqual(before["detail"], 404)
        receipt = self.ok(self.act(plan, "apply", proof=True), 201)
        published = self.assert_domain_visibility(req, True)
        self.assertNotEqual(published["revision"], before["revision"])
        self.ok(self.act(plan, "emergency_withdraw", self.request_data(
            plan, receipt_id=receipt["id"], reason="PUBLICATION_SAFETY",
        ), proof=True), 201)
        withdrawn = self.assert_domain_visibility(req, False)
        self.assertNotEqual(withdrawn["revision"], published["revision"])

        corpus = DSMCorpus.objects.create(
            key="w17-multi-dsm", title="W17 Multi DSM", source_sha256="c" * 64,
            is_active=False, raw_document={"dsm": "Archive"}, source_registry={"d1": {"title": "Src"}},
        )
        dsm_rec = DSMRecord.objects.create(corpus=corpus, master_id="W17-MULTI-DSM", name_en="W17 DSM", source_keys=["d1"])
        d_state = self.draft("dsm-corpus", {"title": corpus.title}, canonical=corpus)
        self.review(d_state, "dsm-source:d1")
        for m in ("metadata", "text", "translation"):
            self.rights(d_state, "dsm", m)
        d_plan = self.freeze("dsm", d_state)
        self.ok(self.act(d_plan, "approve", proof=True), 201)
        self.ok(self.act(d_plan, "apply", proof=True), 201)
        after_dsm = self.read_worker()
        self.assertIn("W17-MULTI-DSM", after_dsm["dsm"])
        self.assertNotEqual(after_dsm["revision"], withdrawn["revision"])

        dis_for_quiz = Disorder.objects.create(category=base_cat, slug="w17-multi-q-dis", name_en="W17 Quiz Dis")
        quiz = Quiz.objects.create(slug="w17-multi-quiz", title="W17 Quiz", disorder=dis_for_quiz, is_active=False)
        qq = QuizQuestion.objects.create(quiz=quiz, prompt="W17 Q", explanation="W17 E")
        QuizChoice.objects.create(question=qq, text="A", is_correct=True)
        QuizChoice.objects.create(question=qq, text="B", is_correct=False)
        card = Flashcard.objects.create(slug="w17-multi-card", concept=None, front="F", back="B", is_active=False)
        from .models import Concept
        c = Concept.objects.create(slug="w17-multi-concept", name_en="W17 Multi Concept", subtype=Concept.Subtype.COGNITIVE_DISTORTION)
        card.concept = c
        card.save(update_fields=["concept"])
        from .tests_v100_p01 import BASE
        from django.utils import timezone
        ReviewPolicy.objects.filter(pk=1).update(mode="two_person")
        reviewer = self.user("w17-multi-reviewer", staff=True, caps=("cms_owner",))
        applier = self.user("w17-multi-applier", staff=True, caps=("cms_owner",))
        r_client, a_client = self.sign_in(reviewer), self.sign_in(applier)
        day = timezone.localdate().isoformat()
        ev = [{"source_id": self.source.pk, "locator": "W17 evidence"}]

        def grant(rtype, pk, mat):
            b = resource_binding(rtype, pk)
            rec = self.ok(self.post(self.editor, "governance/rights/", {
                "resource_type": rtype, "resource_id": pk, "resource_version": b["resource_version"],
                "evidence": ev, "reason": "CORRECTION_REQUIRED", "material": mat, "intended_use": "public_display",
                "status": "allowed", "rightsholder": "Test", "holder_identification": "Test", "holder_evidence": ev,
                "public_access": "public", "reviewed_on": day, "effective_on": day, "limitations": "Test",
            }), 201)["record"]
            asgn = self.ok(self.post(self.editor, f"governance/rights/{rec['id']}/assign/", {"reviewer_id": reviewer.pk}, etag=f'"{rec["version"]}"'))["record"]
            self.ok(self.post(r_client, f"governance/rights/{rec['id']}/decide/", {"outcome": "approve", "reason": "RIGHTS_SCOPE_VERIFIED", "self_review_ack": True}, etag=f'"{asgn["version"]}"'))

        grant("source_reference", self.source.pk, "metadata")
        for k, obj, eq_k, eq_id in (("quiz", quiz, "quiz-question", qq.pk), ("flashcard", card, "flashcard", card.pk)):
            for m in ("metadata", "text", "translation", "item"):
                grant(LEARNING_RIGHTS_TYPES[k], obj.pk, m)
            prev = self.editor.get(BASE + f"learning/evidence/{eq_k}/{eq_id}/")
            self.assertEqual(prev.status_code, 200)
            self.ok(self.post(self.editor, f"learning/evidence/{eq_k}/{eq_id}/", {"sources": [{"source_id": self.source.pk, "locator": "W17 locator"}]}, etag=prev["ETag"]))
        inv = self.ok(self.editor.get(BASE + "publication/preflight/?domain=learning"))["results"]
        entries = [{"kind": r["kind"], "resource_id": r["resource_id"], "expected_digest": r["content_digest"]}
                   for r in inv if (r["kind"], r["resource_id"]) in {("quiz", quiz.pk), ("flashcard", card.pk)}]
        sel = self.ok(self.post(self.editor, "publication/selections/", {"domain": "learning", "request_key": str(__import__("uuid").uuid4()), "entries": entries}), 201)
        dos = self.ok(self.post(self.editor, f"publication/selections/{sel['id']}/prepare/", {"request_key": str(__import__("uuid").uuid4()), "selection_digest": sel["selection_digest"]}), 201)
        dry = self.ok(self.editor.get(BASE + f"publication/preparations/{dos['id']}/dry-run/"))
        lplan = self.ok(self.post(self.editor, f"publication/preparations/{dos['id']}/freeze/", {"dossier_digest": dry["dossier_digest"], "request_key": str(__import__("uuid").uuid4())}), 201)
        for ak in ("source", "scientific", "rights"):
            ab = {"kind": ak, "outcome": "attested", "manifest_digest": lplan["manifest_digest"], "request_key": str(__import__("uuid").uuid4()), "evidence_source_ids": [self.source.pk], "rights_scope": ["metadata", "text", "translation", "item"] if ak == "rights" else [], "evidence_reference": "W17 attest", "self_review_ack": True}
            self.step_up(r_client, reviewer, ATTESTATION_STEP_UP, lplan["id"], ab)
            self.ok(self.post(r_client, f"publication/plans/{lplan['id']}/attestations/", ab), 201)
        self.ok(self.act(lplan, "approve", client=r_client, user=reviewer, proof=True), 201)
        lreceipt = self.ok(self.act(lplan, "apply", client=a_client, user=applier, proof=True), 201)
        gen_published = graph_generation()
        self.assertNotEqual(gen_published, after_dsm["revision"])
        self.assertEqual(self.client.get("/api/quizzes/w17-multi-quiz/").status_code, 200)
        self.ok(self.act(lplan, "emergency_withdraw", self.request_data(lplan, receipt_id=lreceipt["id"], reason="PUBLICATION_SAFETY"), client=self.editor, user=self.owner, proof=True), 201)
        self.assertNotEqual(graph_generation(), gen_published)
        self.assertEqual(self.client.get("/api/quizzes/w17-multi-quiz/").status_code, 404)
