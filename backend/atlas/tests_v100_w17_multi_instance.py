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
