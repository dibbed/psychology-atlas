"""PostgreSQL primary configuration, migration command, recovery, and two-factor template tests."""
from contextlib import closing
import datetime
from decimal import Decimal
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
import uuid

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection, models
from django.test import SimpleTestCase, TestCase, TransactionTestCase
from django.test.utils import override_settings

from atlas.management.commands.migrate_sqlite_to_postgres import _coerce_for_pg, _normalize_for_hash
from atlas.models import Category, Disorder, SourceReference


class PostgreSQLPrimarySettingsTests(SimpleTestCase):
    def test_settings_default_to_postgresql_without_silent_sqlite_fallback(self):
        backend_dir = Path(__file__).resolve().parents[1]
        env = {
            k: v for k, v in os.environ.items()
            if k not in {"DB_ENGINE", "POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD", "SQLITE_PATH"}
        }
        # Blank POSTGRES_* prevents dotenv fallback while testing unset config fail-closed behavior.
        env.update({"POSTGRES_DB": "", "POSTGRES_USER": "", "POSTGRES_PASSWORD": ""})
        proc = subprocess.run(
            [sys.executable, "-c", "import config.settings"],
            cwd=backend_dir,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertNotEqual(proc.returncode, 0, "Missing PostgreSQL env must fail closed, never fall back to SQLite")
        self.assertIn("PostgreSQL configuration incomplete", proc.stderr)

    def test_unreachable_postgresql_fails_closed_without_sqlite_fallback(self):
        if connection.vendor != "postgresql":
            self.skipTest("PostgreSQL connectivity failure mode test")
        backend_dir = Path(__file__).resolve().parents[1]
        env = dict(os.environ)
        env.update({
            "DB_ENGINE": "postgresql",
            "POSTGRES_HOST": "127.0.0.1",
            "POSTGRES_PORT": "59999",
            "PGCONNECT_TIMEOUT": "2",
        })
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "import os, django; os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings'); django.setup(); from django.db import connection; connection.ensure_connection()",
            ],
            cwd=backend_dir,
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertNotEqual(proc.returncode, 0, "Unreachable PostgreSQL must fail, never silently fall back to SQLite")
        self.assertRegex(proc.stderr, r"(?i)(59999|connection|timeout|refused|operationalerror)")

    def test_postgresql_connection_health_checks_enabled(self):
        if connection.vendor != "postgresql":
            self.skipTest("Active database is not PostgreSQL")
        self.assertTrue(connection.settings_dict.get("CONN_HEALTH_CHECKS"))


class SQLiteToPostgreSQLCoercionAndGuardTests(TestCase):
    def test_coercion_and_normalization_preserve_persian_json_types_and_fk_uuids(self):
        from atlas.cms_content_models import ContentRevision

        state_fk = ContentRevision._meta.get_field("state")
        uid = uuid.uuid4()
        self.assertEqual(_coerce_for_pg(state_fk, uid.hex), uid)
        self.assertEqual(
            _normalize_for_hash(state_fk, uid.hex, from_sqlite=True),
            _normalize_for_hash(state_fk, uid, from_sqlite=False),
        )

        json_field = Disorder._meta.get_field("aliases") if hasattr(Disorder, "aliases") else SourceReference._meta.get_field("raw_metadata") if hasattr(SourceReference, "raw_metadata") else models.JSONField()
        sample_json = {"نام": "اختلال اضطراب", "ok": True, "n": 2}
        raw_str = json.dumps(sample_json, ensure_ascii=False)
        pg_val = _coerce_for_pg(json_field, raw_str)
        self.assertEqual(pg_val.obj, sample_json)
        self.assertEqual(
            _normalize_for_hash(json_field, raw_str, from_sqlite=True),
            _normalize_for_hash(json_field, raw_str, from_sqlite=False),
        )

        bool_field = Disorder._meta.get_field("is_active")
        self.assertIs(_coerce_for_pg(bool_field, 1), True)
        self.assertIs(_coerce_for_pg(bool_field, 0), False)

        dt_field = Disorder._meta.get_field("created_at")
        dt = _coerce_for_pg(dt_field, "2026-10-30 17:48:42.123456")
        self.assertEqual(dt.tzinfo, datetime.timezone.utc)

        char_field = Disorder._meta.get_field("slug")
        with self.assertRaises(CommandError):
            _coerce_for_pg(char_field, "x" * (char_field.max_length + 5))

        dec_field = models.DecimalField(max_digits=6, decimal_places=3)
        self.assertEqual(_coerce_for_pg(dec_field, "0.873"), Decimal("0.873"))
        self.assertEqual(_normalize_for_hash(dec_field, "0.870", from_sqlite=True), "0.87")

    def test_duplicate_import_refused_on_non_empty_postgresql(self):
        if connection.vendor != "postgresql":
            self.skipTest("PostgreSQL-only transfer command guard")
        from atlas.management.commands.migrate_sqlite_to_postgres import _managed_models

        Category.objects.get_or_create(slug="pg-dup-guard", defaults={"name_en": "PG Guard", "name_fa": "محافظ"})
        with TemporaryDirectory() as tmpdir:
            bad_sqlite = Path(tmpdir) / "no_migrations.sqlite3"
            with closing(sqlite3.connect(str(bad_sqlite))) as conn:
                conn.execute("CREATE TABLE dummy (id INTEGER PRIMARY KEY)")
                conn.commit()
            with self.assertRaises(CommandError):
                call_command("migrate_sqlite_to_postgres", source=str(bad_sqlite), apply=True)

            dummy_sqlite = Path(tmpdir) / "source.sqlite3"
            with closing(sqlite3.connect(str(dummy_sqlite))) as conn:
                for model in _managed_models():
                    conn.execute(f'CREATE TABLE "{model._meta.db_table}" (id INTEGER PRIMARY KEY)')
                conn.execute("CREATE TABLE django_migrations (id INTEGER PRIMARY KEY, app TEXT, name TEXT, applied TEXT)")
                with connection.cursor() as pg_cur:
                    pg_cur.execute("SELECT id, app, name, applied FROM django_migrations")
                    for mid, app, name, applied in pg_cur.fetchall():
                        conn.execute(
                            "INSERT INTO django_migrations (id, app, name, applied) VALUES (?, ?, ?, ?)",
                            (mid, app, name, str(applied)),
                        )
                conn.commit()
            with self.assertRaises(CommandError) as ctx:
                call_command("migrate_sqlite_to_postgres", source=str(dummy_sqlite), apply=True)
            self.assertIn("Refusing duplicate import", str(ctx.exception))

    def test_two_factor_login_view_renders_inline_icon_without_cdn(self):
        resp = self.client.get("/account/login/")
        self.assertEqual(resp.status_code, 200)
        body = resp.content.decode("utf-8", errors="ignore")
        self.assertNotIn("cdnjs.cloudflare.com", body)
        self.assertIn('rel="icon"', body)


class PostgreSQLConnectionRecoveryAndTwoFactorTemplateTests(TransactionTestCase):
    def test_connection_recovers_after_backend_termination(self):
        if connection.vendor != "postgresql":
            self.skipTest("PostgreSQL connection termination recovery check")
        import psycopg

        conf = connection.settings_dict
        with connection.cursor() as cur:
            cur.execute("SELECT pg_backend_pid()")
            pid = cur.fetchone()[0]
        # Forcefully terminate Django's backend session from an independent connection.
        with psycopg.connect(
            host=conf["HOST"], port=conf["PORT"], dbname=conf["NAME"],
            user=conf["USER"], password=conf["PASSWORD"], autocommit=True,
        ) as admin_conn:
            with admin_conn.cursor() as cur:
                cur.execute("SELECT pg_terminate_backend(%s)", [pid])
        connection.close_if_unusable_or_obsolete()
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
            self.assertEqual(cur.fetchone()[0], 1)

    @override_settings(DEBUG=True)
    def test_two_factor_base_template_has_no_cdn_and_has_icon(self):
        from django.template.loader import render_to_string

        rendered = render_to_string("two_factor/_base.html", {})
        self.assertNotIn("cdnjs.cloudflare.com", rendered)
        self.assertIn('rel="icon"', rendered)
        self.assertIn(":focus-visible", rendered)
