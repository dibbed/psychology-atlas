"""Verified, idempotent-guarded SQLite-to-PostgreSQL canonical data transfer and parity verifier."""
from contextlib import closing
import datetime
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import sqlite3
import uuid

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, models, transaction
from django.db.migrations.loader import MigrationLoader
from django.utils.dateparse import parse_date, parse_datetime, parse_time
from psycopg.types.json import Jsonb

from atlas.cms_release_readiness import atlas_migration_evidence, atlas_runtime_table_evidence

BASELINE_SEEDED_TABLES = frozenset({
    "django_migrations",
    "django_content_type",
    "auth_permission",
    "auth_group",
    "auth_group_permissions",
    "atlas_rolepolicy",
    "atlas_reviewpolicy",
    "atlas_publicgraphgeneration",
})

TRUNCATE_RESET_ORDER = (
    "auth_group_permissions",
    "auth_group",
    "auth_permission",
    "django_content_type",
    "atlas_rolepolicy",
    "atlas_reviewpolicy",
    "atlas_publicgraphgeneration",
)


def _utc_iso(value):
    if value is None:
        return None
    if isinstance(value, datetime.datetime):
        dt = value
    elif isinstance(value, str):
        dt = parse_datetime(value)
        if dt is None:
            raise CommandError(f"Invalid datetime value in source SQLite: {value!r}")
    else:
        raise CommandError(f"Unexpected datetime type: {type(value).__name__}")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc).isoformat()


def _value_field(field):
    return field.target_field if (field.is_relation and hasattr(field, "target_field")) else field


def _coerce_for_pg(field, value):
    target = _value_field(field)
    if value is None:
        if not field.null:
            raise CommandError(f"Unexpected NULL value in non-null field {field.model._meta.db_table}.{field.column}")
        return None
    if isinstance(target, models.BooleanField):
        if value in (0, 1, False, True):
            return bool(value)
        raise CommandError(f"Invalid boolean value {value!r} in {field.model._meta.db_table}.{field.column}")
    if isinstance(target, models.JSONField):
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
            except json.JSONDecodeError as exc:
                raise CommandError(f"Corrupt JSON in {field.model._meta.db_table}.{field.column}: {exc}") from exc
        else:
            parsed = value
        return Jsonb(parsed)
    if isinstance(target, models.UUIDField):
        return uuid.UUID(str(value))
    if isinstance(target, models.DateTimeField):
        if isinstance(value, datetime.datetime):
            dt = value
        else:
            dt = parse_datetime(str(value))
            if dt is None:
                raise CommandError(f"Invalid DateTime value {value!r} in {field.model._meta.db_table}.{field.column}")
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return dt.astimezone(datetime.timezone.utc)
    if isinstance(target, models.DateField):
        if isinstance(value, datetime.date) and not isinstance(value, datetime.datetime):
            return value
        d = parse_date(str(value))
        if d is None:
            raise CommandError(f"Invalid Date value {value!r} in {field.model._meta.db_table}.{field.column}")
        return d
    if isinstance(target, models.TimeField):
        if isinstance(value, datetime.time):
            return value
        t = parse_time(str(value))
        if t is None:
            raise CommandError(f"Invalid Time value {value!r} in {field.model._meta.db_table}.{field.column}")
        return t
    if isinstance(target, models.DecimalField):
        try:
            return Decimal(str(value))
        except InvalidOperation as exc:
            raise CommandError(f"Invalid Decimal value {value!r} in {field.model._meta.db_table}.{field.column}") from exc
    if isinstance(target, models.BinaryField):
        return bytes(value)
    if isinstance(target, models.IntegerField):
        return int(value)
    if isinstance(target, models.FloatField):
        return float(value)
    if isinstance(target, (models.CharField, models.TextField)):
        text = value if isinstance(value, str) else str(value)
        if isinstance(target, models.CharField) and target.max_length and len(text) > target.max_length:
            raise CommandError(
                f"String length {len(text)} exceeds max_length={target.max_length} in {field.model._meta.db_table}.{field.column}"
            )
        return text
    return value


def _normalize_for_hash(field, value, *, from_sqlite):
    target = _value_field(field)
    if value is None:
        return None
    if isinstance(target, models.BooleanField):
        return bool(value)
    if isinstance(target, models.JSONField):
        if isinstance(value, str):
            return json.loads(value)
        return value
    if isinstance(target, models.UUIDField):
        return str(uuid.UUID(str(value)))
    if isinstance(target, models.DateTimeField):
        return _utc_iso(value)
    if isinstance(target, models.DateField):
        return value.isoformat() if isinstance(value, datetime.date) else parse_date(str(value)).isoformat()
    if isinstance(target, models.TimeField):
        return value.isoformat() if isinstance(value, datetime.time) else parse_time(str(value)).isoformat()
    if isinstance(target, models.DecimalField):
        return str(Decimal(str(value)).normalize())
    if isinstance(target, models.BinaryField):
        return bytes(value).hex()
    return value


def _managed_models():
    return [
        model for model in apps.get_models(include_auto_created=True)
        if model._meta.managed and model._meta.can_migrate(connection)
    ]


def _topological_models(model_list):
    by_table = {model._meta.db_table: model for model in model_list}
    deps = {model._meta.db_table: set() for model in model_list}
    for model in model_list:
        table = model._meta.db_table
        for field in model._meta.concrete_fields:
            if field.is_relation and (field.many_to_one or field.one_to_one):
                target = field.target_field.model._meta.db_table
                if target in by_table and target != table:
                    deps[table].add(target)
    ordered = []
    remaining = dict(deps)
    while remaining:
        ready = sorted(t for t, d in remaining.items() if not d)
        if not ready:
            # Mutual cycles (e.g., ContentState <-> ContentRevision) are broken alphabetically and resolved by DEFERRABLE FKs.
            ready = [sorted(remaining)[0]]
        for t in ready:
            ordered.append(by_table[t])
            remaining.pop(t)
        for d in remaining.values():
            d.difference_update(ready)
    return ordered


def _inspect_sqlite_source(source_path: Path):
    if not source_path.is_file():
        raise CommandError(f"Source SQLite database does not exist: {source_path}")
    with closing(sqlite3.connect(source_path.resolve().as_uri() + "?mode=ro", uri=True)) as sconn:
        ic = sconn.execute("PRAGMA integrity_check").fetchall()
        fk = sconn.execute("PRAGMA foreign_key_check").fetchall()
        if ic != [("ok",)]:
            raise CommandError(f"Source SQLite integrity check failed: {ic}")
        if fk:
            raise CommandError(f"Source SQLite foreign_key_check returned violations: {fk[:10]}")
        sqlite_tables = {
            row[0] for row in sconn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        if "django_migrations" not in sqlite_tables:
            raise CommandError(f"Source SQLite database has no django_migrations table: {source_path}")
        source_migs = {(r[0], r[1]) for r in sconn.execute("SELECT app, name FROM django_migrations")}
    return sqlite_tables, source_migs


def _table_digest(fields, rows, *, from_sqlite):
    normalized_rows = []
    for row in rows:
        norm = [_normalize_for_hash(field, val, from_sqlite=from_sqlite) for field, val in zip(fields, row)]
        normalized_rows.append(json.dumps(norm, sort_keys=True, ensure_ascii=False, separators=(",", ":")))
    normalized_rows.sort()
    payload = "\n".join(normalized_rows).encode("utf-8")
    return len(normalized_rows), hashlib.sha256(payload).hexdigest()


def verify_parity(source_path: Path):
    models_ordered = _topological_models(_managed_models())
    with closing(sqlite3.connect(source_path.resolve().as_uri() + "?mode=ro", uri=True)) as sconn:
        mismatches = []
        seq_issues = []
        table_report = {}
        with connection.cursor() as pg_cur:
            sq_migs = sorted(sconn.execute("SELECT app, name FROM django_migrations").fetchall())
            pg_cur.execute("SELECT app, name FROM django_migrations ORDER BY app, name")
            pg_migs = sorted(pg_cur.fetchall())
            if sq_migs != pg_migs:
                mismatches.append({"table": "django_migrations", "reason": "migration_rows_differ"})
            for model in models_ordered:
                table = model._meta.db_table
                fields = list(model._meta.concrete_fields)
                cols_sql = ", ".join(connection.ops.quote_name(f.column) for f in fields)
                sq_rows = sconn.execute(f"SELECT {cols_sql} FROM \"{table}\"").fetchall()
                pg_cur.execute(f"SELECT {cols_sql} FROM {connection.ops.quote_name(table)}")
                pg_rows = pg_cur.fetchall()
                sq_count, sq_hash = _table_digest(fields, sq_rows, from_sqlite=True)
                pg_count, pg_hash = _table_digest(fields, pg_rows, from_sqlite=False)
                table_report[table] = {"count": pg_count, "sha256": pg_hash}
                if sq_count != pg_count or sq_hash != pg_hash:
                    mismatches.append({
                        "table": table,
                        "sqlite_count": sq_count,
                        "postgres_count": pg_count,
                        "sqlite_sha256": sq_hash,
                        "postgres_sha256": pg_hash,
                    })
                pk_field = model._meta.pk
                if isinstance(pk_field, (models.AutoField, models.BigAutoField, models.SmallAutoField)):
                    pg_cur.execute("SELECT pg_get_serial_sequence(%s, %s)", [table, pk_field.column])
                    seq_name = pg_cur.fetchone()[0]
                    if not seq_name:
                        seq_issues.append({"table": table, "reason": "missing_sequence"})
                    else:
                        pg_cur.execute(f"SELECT COALESCE(MAX({connection.ops.quote_name(pk_field.column)}), 0) FROM {connection.ops.quote_name(table)}")
                        max_pk = pg_cur.fetchone()[0]
                        pg_cur.execute(f"SELECT last_value, is_called FROM {seq_name}")
                        last_val, is_called = pg_cur.fetchone()
                        if max_pk > 0 and (last_val < max_pk or not is_called):
                            seq_issues.append({"table": table, "sequence": seq_name, "max_pk": max_pk, "last_value": last_val, "is_called": is_called})
            pg_cur.execute("""
                SELECT COUNT(*), COUNT(*) FILTER (WHERE NOT c.convalidated)
                FROM pg_catalog.pg_constraint c
                JOIN pg_catalog.pg_namespace n ON n.oid = c.connamespace
                WHERE n.nspname = 'public' AND c.contype = 'f'
            """)
            fk_count, unvalidated_fk = pg_cur.fetchone()

    migration_ev = atlas_migration_evidence()
    schema_ev = atlas_runtime_table_evidence()
    ok = (
        not mismatches
        and not seq_issues
        and unvalidated_fk == 0
        and migration_ev["migration_history_matches_files"]
        and all(
            schema_ev[k] for k in (
                "runtime_tables_present",
                "runtime_columns_present",
                "runtime_required_nullability_present",
                "runtime_idempotency_uniques_present",
                "runtime_foreign_keys_present",
            )
        )
    )
    return {
        "ok": ok,
        "tables_verified": len(table_report),
        "total_rows": sum(item["count"] for item in table_report.values()),
        "mismatches": mismatches,
        "sequence_issues": seq_issues,
        "validated_fk_count": fk_count,
        "unvalidated_fk_count": unvalidated_fk,
        "migration_evidence": migration_ev,
        "schema_evidence": schema_ev,
        "tables": table_report,
    }


class Command(BaseCommand):
    help = "Safely transfer all canonical SQLite tables to PostgreSQL and verify parity, sequences, and constraints."

    def add_arguments(self, parser):
        parser.add_argument("--source", required=True, help="Path to read-only source SQLite database.")
        parser.add_argument("--apply", action="store_true", help="Execute transfer atomically into PostgreSQL (default is dry-run check).")
        parser.add_argument("--verify-only", action="store_true", help="Only verify parity between source SQLite and active PostgreSQL.")
        parser.add_argument("--report", default="", help="Optional JSON path to write verification summary.")

    def handle(self, *args, **options):
        if connection.vendor != "postgresql":
            raise CommandError(f"Active database backend must be postgresql (got {connection.vendor!r}).")
        source_path = Path(options["source"]).resolve()
        sqlite_tables, source_migs = _inspect_sqlite_source(source_path)
        mig_ev = atlas_migration_evidence()
        if not mig_ev["migration_history_matches_files"]:
            raise CommandError("Target PostgreSQL migrations are incomplete; run 'python manage.py migrate --noinput' first.")
        schema_ev = atlas_runtime_table_evidence()
        if not all(schema_ev[k] for k in ("runtime_tables_present", "runtime_columns_present", "runtime_foreign_keys_present")):
            raise CommandError("Target PostgreSQL physical schema failed structural pre-check.")

        models_ordered = _topological_models(_managed_models())
        expected_tables = {m._meta.db_table for m in models_ordered} | {"django_migrations"}
        if expected_tables != sqlite_tables:
            raise CommandError(f"Schema mismatch between SQLite and Django models: extra={sorted(sqlite_tables - expected_tables)} missing={sorted(expected_tables - sqlite_tables)}")

        if options["verify_only"]:
            summary = verify_parity(source_path)
            if options["report"]:
                Path(options["report"]).write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
            self.stdout.write(json.dumps({k: v for k, v in summary.items() if k != "tables"}, ensure_ascii=False))
            if not summary["ok"]:
                raise CommandError("POST_MIGRATION_VERIFICATION_FAILED")
            return

        with connection.cursor() as pg_cur:
            pg_cur.execute("SELECT app, name FROM django_migrations")
            pg_migs = set(pg_cur.fetchall())
            if source_migs != pg_migs:
                raise CommandError(f"Migration history mismatch between SQLite and PostgreSQL: diff={sorted(source_migs ^ pg_migs)}")
            non_empty_user_tables = {}
            for model in models_ordered:
                tbl = model._meta.db_table
                if tbl in BASELINE_SEEDED_TABLES:
                    continue
                pg_cur.execute(f"SELECT COUNT(*) FROM {connection.ops.quote_name(tbl)}")
                cnt = pg_cur.fetchone()[0]
                if cnt:
                    non_empty_user_tables[tbl] = cnt
            if non_empty_user_tables:
                raise CommandError(
                    "Refusing duplicate import: target PostgreSQL already contains non-baseline rows in "
                    f"{sorted(non_empty_user_tables)[:10]} ({len(non_empty_user_tables)} table(s))."
                )

        if not options["apply"]:
            with closing(sqlite3.connect(source_path.as_uri() + "?mode=ro", uri=True)) as sconn:
                dry_counts = {
                    m._meta.db_table: sconn.execute(f'SELECT COUNT(*) FROM "{m._meta.db_table}"').fetchone()[0]
                    for m in models_ordered
                }
            self.stdout.write(json.dumps({
                "mode": "dry_run",
                "target_ready": True,
                "tables": len(dry_counts),
                "source_total_rows": sum(dry_counts.values()),
            }, ensure_ascii=False))
            return

        with closing(sqlite3.connect(source_path.as_uri() + "?mode=ro", uri=True)) as sconn:
            with transaction.atomic():
                with connection.cursor() as pg_cur:
                    pg_cur.execute("SET CONSTRAINTS ALL DEFERRED")
                    for tbl in TRUNCATE_RESET_ORDER:
                        pg_cur.execute(f"DELETE FROM {connection.ops.quote_name(tbl)}")
                    for model in models_ordered:
                        table = model._meta.db_table
                        fields = list(model._meta.concrete_fields)
                        cols_sqlite = ", ".join(f'"{f.column}"' for f in fields)
                        cols_pg = ", ".join(connection.ops.quote_name(f.column) for f in fields)
                        placeholders = ", ".join(["%s"] * len(fields))
                        raw_rows = sconn.execute(f'SELECT {cols_sqlite} FROM "{table}"').fetchall()
                        if not raw_rows:
                            continue
                        coerced_rows = [
                            tuple(_coerce_for_pg(field, val) for field, val in zip(fields, row))
                            for row in raw_rows
                        ]
                        insert_sql = f"INSERT INTO {connection.ops.quote_name(table)} ({cols_pg}) VALUES ({placeholders})"
                        pg_cur.executemany(insert_sql, coerced_rows)
                    # Force full FK & deferred constraint validation inside the atomic transaction before commit.
                    pg_cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
                    for model in models_ordered:
                        pk_field = model._meta.pk
                        if isinstance(pk_field, (models.AutoField, models.BigAutoField, models.SmallAutoField)):
                            table = model._meta.db_table
                            pg_cur.execute("SELECT pg_get_serial_sequence(%s, %s)", [table, pk_field.column])
                            seq_name = pg_cur.fetchone()[0]
                            if seq_name:
                                pg_cur.execute(f"SELECT MAX({connection.ops.quote_name(pk_field.column)}) FROM {connection.ops.quote_name(table)}")
                                max_pk = pg_cur.fetchone()[0]
                                if max_pk is None:
                                    pg_cur.execute("SELECT setval(%s::regclass, 1, false)", [seq_name])
                                else:
                                    pg_cur.execute("SELECT setval(%s::regclass, %s, true)", [seq_name, max_pk])

        summary = verify_parity(source_path)
        if options["report"]:
            Path(options["report"]).write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        self.stdout.write(json.dumps({k: v for k, v in summary.items() if k != "tables"}, ensure_ascii=False))
        if not summary["ok"]:
            raise CommandError("POST_MIGRATION_VERIFICATION_FAILED")
