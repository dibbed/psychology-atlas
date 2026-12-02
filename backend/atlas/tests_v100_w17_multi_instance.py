"""Synthetic two-process public cache checks on the Django disposable test DB."""
import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

from django.db import connection, transaction
from django.test import TransactionTestCase

from .cms_public_cache import graph_generation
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
from django.db import connection
client = APIClient()
print(json.dumps({"ready": True, "db": str(connection.settings_dict["NAME"])}), flush=True)
for command in sys.stdin:
    if command.strip() == "stop":
        break
    before = cache.get("atlas_graph")
    graph = client.get("/api/concept-map/")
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


class PublicGraphMultiInstanceTests(TransactionTestCase):
    def setUp(self):
        self.concept = Concept.objects.create(slug="w17-cache-fixture", name_en="W17 synthetic concept",
                                              simple_definition="Synthetic educational fixture")
        corpus = DSMCorpus.objects.create(key="w17-synthetic", title="Synthetic only",
                                          source_filename="fixture.json", source_sha256="0" * 64)
        self.record = DSMRecord.objects.create(corpus=corpus, master_id="W17-CACHE",
                                               name_en="W17 synthetic DSM", summary="Synthetic fixture")
        conf = connection.settings_dict
        env = dict(os.environ, ALLOWED_HOSTS="testserver,localhost", DEBUG="1",
                   DJANGO_SETTINGS_MODULE="config.settings", PYTHONDONTWRITEBYTECODE="1")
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
        self.assertEqual(ready, {"ready": True, "db": str(conf["NAME"])})

    def receive(self):
        line = self.lines.get(timeout=60)
        return json.loads(line)

    def read_worker(self):
        self.worker.stdin.write("read\n")
        self.worker.stdin.flush()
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
