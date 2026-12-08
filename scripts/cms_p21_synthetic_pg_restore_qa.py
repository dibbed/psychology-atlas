"""Synthetic PostgreSQL dump/restore acceptance, invoked only by the owned PG QA harness.

No production adapter, canonical database input or restore endpoint. Timings and\nsynthetic recovery markers describe this exercise only, not production RPO/RTO.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from time import monotonic
from uuid import UUID

from cms_p21_synthetic_sqlite_restore_qa import (
    file_hash,
    verify_restore_privacy_suppression,
)


SOURCE = "atlas_p07_disposable"
DESTINATION = "atlas_p21_restored"
REJECTED = "atlas_p21_rejected"
PROFILE = "synthetic-fresh-postgresql-only"


def assert_owned_connection(connection, owned, name):
    settings = connection.settings_dict
    if (connection.vendor != "postgresql" or settings["HOST"] != "127.0.0.1"
            or settings["NAME"] != name):
        raise RuntimeError("Not the disposable PostgreSQL database")
    with connection.cursor() as cursor:
        cursor.execute("SELECT current_database(), current_setting('data_directory')")
        db, directory = cursor.fetchone()
    if db != name or Path(directory).resolve() != (owned / "pgdata").resolve():
        raise RuntimeError("PostgreSQL server is not the owned temporary cluster")


def inspect(connection):
    """Compare every public table's logical rows, sequence state and validated FKs."""
    counts, digests = {}, {}
    with connection.cursor() as cursor:
        cursor.execute("SELECT tablename FROM pg_catalog.pg_tables WHERE schemaname = 'public' ORDER BY tablename")
        tables = [row[0] for row in cursor.fetchall()]
        for table in tables:
            quoted = connection.ops.quote_name(table)
            cursor.execute(f"SELECT row_to_json(t)::text FROM public.{quoted} AS t ORDER BY row_to_json(t)::text COLLATE \"C\"")
            rows = cursor.fetchall()
            counts[table] = len(rows)
            digests[table] = hashlib.sha256(
                "\n".join(row[0] for row in rows).encode("utf-8")).hexdigest()
        cursor.execute("SELECT sequencename, last_value FROM pg_catalog.pg_sequences WHERE schemaname = 'public' ORDER BY sequencename")
        sequences = dict(cursor.fetchall())
        cursor.execute("""SELECT count(*), count(*) FILTER (WHERE NOT convalidated)
            FROM pg_catalog.pg_constraint c
            JOIN pg_catalog.pg_namespace n ON n.oid = c.connamespace
            WHERE n.nspname = 'public' AND c.contype = 'f'""")
        fk_count, unvalidated = cursor.fetchone()
        cursor.execute("SELECT username FROM auth_user ORDER BY username")
        usernames = [row[0] for row in cursor.fetchall()]
    from atlas.cms_release_readiness import atlas_runtime_table_evidence, atlas_migration_evidence
    schema = atlas_runtime_table_evidence()
    migration = atlas_migration_evidence()
    if (not migration["migration_history_matches_files"] or not fk_count or unvalidated
            or not all(schema[key] for key in ("runtime_tables_present", "runtime_columns_present",
                "runtime_idempotency_uniques_present", "runtime_required_nullability_present",
                "runtime_foreign_keys_present"))):
        raise RuntimeError("Disposable database failed physical schema acceptance")
    return {"counts": counts, "digests": digests, "sequences": sequences,
            "validated_fk_count": fk_count, "usernames": usernames}


def verify_bundle(bundle, digest, entries):
    manifest = bundle / "manifest.json"
    if file_hash(manifest) != digest:
        raise RuntimeError("Manifest checksum mismatch")
    document = json.loads(manifest.read_text(encoding="utf-8"))
    snapshot = bundle / "snapshot.dump"
    if document != {"schema": 1, "profile": PROFILE,
                    "database": {"sha256": file_hash(snapshot), "size": snapshot.stat().st_size},
                    "artifacts": entries}:
        raise RuntimeError("Backup manifest or dump mismatch")
    storage = bundle / "artifacts"
    if storage.is_symlink() or not storage.is_dir():
        raise RuntimeError("Invalid artifact directory")
    if set(p.name for p in storage.iterdir()) != {row["key"] for row in entries}:
        raise RuntimeError("Artifact inventory mismatch")
    for entry in entries:
        if entry["key"] != UUID(entry["id"]).hex + ".json":
            raise RuntimeError("Invalid artifact key")
        path = storage / entry["key"]
        if file_hash(path) != entry["sha256"] or path.stat().st_size != entry["size"]:
            raise RuntimeError("Artifact checksum mismatch")


def run_rehearsal(owned, env, run, bin_path, port):
    # Only the parent harness creates the temporary cluster and supplies its port.
    owned = owned.resolve()
    if (not owned.name.startswith("atlas-p07-pg-")
            or env["POSTGRES_DB"] != SOURCE or env["POSTGRES_HOST"] != "127.0.0.1"
            or env["POSTGRES_PORT"] != str(port)
            or Path(env["CMS_ARTIFACT_ROOT"]).resolve() != owned / "private-artifacts"):
        raise RuntimeError("Refusing non-disposable configuration")
    os.environ.update(env)
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    import django
    django.setup()
    from django.conf import settings
    from django.contrib.auth.models import Permission, User
    from django.core.management import call_command
    from django.db import connection, transaction
    from django.test.utils import override_settings
    from django.utils import timezone
    from datetime import timedelta
    from atlas.cms_artifacts import artifact_bytes, get_artifact, store_generated
    from atlas.cms_job_models import AdminArtifact
    from atlas.cms_models import RolePolicy
    from atlas.cms_policy import CMSFailure

    if settings.CMS_ARTIFACT_ROOT.resolve() != owned / "private-artifacts":
        raise RuntimeError("Refusing non-disposable artifact storage")
    start = monotonic()
    try:
        assert_owned_connection(connection, owned, SOURCE)
        print("P21_PG_RESTORE_STEP:migrate_seed", flush=True)
        call_command("migrate", interactive=False, verbosity=0)
        RolePolicy.objects.get_or_create(pk=1)
        owner = User.objects.create_user(username="p21-disposable-example", is_staff=True)
        owner.user_permissions.add(Permission.objects.get(content_type__app_label="atlas",
            content_type__model="rolepolicy", codename="cms_owner"))
        outsider = User.objects.create_user(username="p21-disposable-outsider", is_staff=True)
        artifacts = []
        for state in ("ready", "revoked"):
            raw = json.dumps({"synthetic": True, "state": state, "not_scientific_evidence": True}).encode()
            with transaction.atomic():
                artifact = AdminArtifact(kind="research_json", domain="research", owner=owner,
                    owner_ref="synthetic-p21-owner", state=state, filename="synthetic.json",
                    sha256=hashlib.sha256(raw).hexdigest(), size=len(raw),
                    expires_at=timezone.now() + timedelta(days=1))
                artifact.storage_key = artifact.pk.hex + ".json"
                artifact.save()
                store_generated(artifact, raw)
                artifacts.append(artifact)
        # A committed marker before the dump, and another after it, make the
        # actual snapshot boundary observable without touching real user data.
        marker_before = "p21-snapshot-before"
        marker_after = "p21-snapshot-after"
        User.objects.create_user(username=marker_before, is_active=False)
        marker_before_committed = monotonic()
        before = inspect(connection)
        if before["usernames"] != ["p21-disposable-example", "p21-disposable-outsider", marker_before]:
            raise RuntimeError("Unexpected synthetic database users")
        bundle = owned / "bundle"
        bundle.mkdir()
        (bundle / "artifacts").mkdir()
        snapshot = bundle / "snapshot.dump"
        entries = []
        for artifact in artifacts:
            target = bundle / "artifacts" / artifact.storage_key
            target.write_bytes(artifact_bytes(artifact))
            entries.append({"id": str(artifact.pk), "key": artifact.storage_key,
                            "size": target.stat().st_size, "sha256": file_hash(target)})
        entries.sort(key=lambda row: row["id"])
        # Explicit connection arguments and scrubbed libpq overrides.
        cli_env = {key: value for key, value in env.items() if not key.upper().startswith("PG")}
        cli_env["PGCONNECT_TIMEOUT"] = "5"
        args = ["-h", "127.0.0.1", "-p", str(port), "-U", env["POSTGRES_USER"]]
        connection.close()
        print("P21_PG_RESTORE_STEP:dump", flush=True)
        backup_start = monotonic()
        run([bin_path / "pg_dump.exe", *args, "-Fc", "-f", snapshot, SOURCE],
            timeout=180, env_override=cli_env)
        backup_seconds = round(monotonic() - backup_start, 3)
        manifest = bundle / "manifest.json"
        document = {"schema": 1, "profile": PROFILE,
                    "database": {"sha256": file_hash(snapshot), "size": snapshot.stat().st_size},
                    "artifacts": entries}
        manifest.write_text(json.dumps(document, sort_keys=True, separators=(",", ":")), encoding="utf-8")
        digest = file_hash(manifest)

        def restore(name, checksum, storage):
            verify_bundle(bundle, checksum, entries)
            # Destination must be new; no --clean, drop or overwrite is permitted.
            run([bin_path / "createdb.exe", *args, name], timeout=30, env_override=cli_env)
            run([bin_path / "pg_restore.exe", *args, "--dbname", name, "--exit-on-error",
                "--single-transaction", "--no-owner", "--no-acl", snapshot],
                timeout=240, env_override=cli_env)
            storage.mkdir()
            for row in entries:
                target = storage / row["key"]
                shutil.copyfile(bundle / "artifacts" / row["key"], target)
                if file_hash(target) != row["sha256"]:
                    raise RuntimeError("Restored artifact digest mismatch")

        def reject(checksum):
            rejected_storage = owned / "rejected-storage"
            try:
                restore(REJECTED, checksum, rejected_storage)
            except RuntimeError:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT EXISTS(SELECT 1 FROM pg_database WHERE datname = %s)", [REJECTED])
                    created = cursor.fetchone()[0]
                connection.close()
                if created or rejected_storage.exists():
                    raise RuntimeError("Corruption created a restore destination")
            else:
                raise RuntimeError("Corrupt backup restored")

        entry = bundle / "artifacts" / artifacts[0].storage_key
        expected_raw = entry.read_bytes()
        entry.write_bytes(expected_raw + b"corrupt")
        reject(digest)
        entry.unlink()
        reject(digest)
        entry.write_bytes(expected_raw)
        reject("0" * 64)
        # Test corrupt dump too, before any destination exists.
        with snapshot.open("ab") as stream:
            stream.write(b"corrupt")
        reject(digest)
        with snapshot.open("r+b") as stream:
            stream.truncate(document["database"]["size"])

        # Simulate one acknowledged write after the backup, before an
        # imagined failure. The source must retain it; the dump must not.
        assert_owned_connection(connection, owned, SOURCE)
        User.objects.create_user(username=marker_after, is_active=False)
        if not User.objects.filter(username=marker_after).exists():
            raise RuntimeError("Post-snapshot marker was not committed")
        incident_at = monotonic()
        connection.close()
        print("P21_PG_RESTORE_STEP:restore", flush=True)
        restored_storage = owned / "restored-artifacts"
        restore_start = monotonic()
        restore(DESTINATION, digest, restored_storage)
        restore_seconds = round(monotonic() - restore_start, 3)
        connection.close()
        connection.settings_dict["NAME"] = DESTINATION
        assert_owned_connection(connection, owned, DESTINATION)
        after = inspect(connection)
        if not User.objects.filter(username=marker_before).exists() or User.objects.filter(username=marker_after).exists():
            raise RuntimeError("Unexpected snapshot recovery boundary")
        if before != after:
            raise RuntimeError("Restored rows, sequences or validated FK count differ")
        persisted = sorted([{"id": str(a.pk), "key": a.storage_key,
            "size": a.size, "sha256": a.sha256}
            for a in AdminArtifact.objects.filter(purged_at__isnull=True)], key=lambda row: row["id"])
        if persisted != entries:
            raise RuntimeError("Restored manifest differs from persisted artifact identity")
        with override_settings(CMS_ARTIFACT_ROOT=restored_storage):
            allowed = get_artifact(User.objects.get(pk=owner.pk), artifacts[0].pk, download=True)
            if artifact_bytes(allowed) != expected_raw:
                raise RuntimeError("Restored allowed artifact differs")
            for actor, target in ((outsider, artifacts[0]), (owner, artifacts[1])):
                try:
                    get_artifact(User.objects.get(pk=actor.pk), target.pk, download=True)
                except CMSFailure:
                    pass
                else:
                    raise RuntimeError("Restored scope or revocation bypass")
        if inspect(connection) != before:
            raise RuntimeError("Restore smoke unexpectedly changed persisted data")
        with override_settings(CMS_ARTIFACT_ROOT=restored_storage):
            suppression_verified = verify_restore_privacy_suppression(owned)
        verified_at = monotonic()
        # This is an observed exercise duration, including restore, verification
        # and suppression reconciliation. It excludes detection, provisioning,
        # external services and traffic recovery.
        return {"scope": PROFILE, "canonical_database_opened": False,
                "fresh_install_migrations": before["counts"]["django_migrations"],
                "tables_checked": len(before["counts"]), "rows_compared_total": sum(before["counts"].values()),
                "logical_row_digests_match": True, "sequence_values_match": True,
                "validated_foreign_keys": before["validated_fk_count"], "artifact_count": len(entries),
                "manifest_sha256": digest, "artifact_bytes_verified": True,
                "corrupt_missing_and_manifest_mismatch_denied_before_restore": True,
                "restored_scope_and_revocation_verified": True,
                "privacy_suppression_reconciled_on_restore": suppression_verified,
                "dump_seconds_local": backup_seconds, "restore_seconds_local": restore_seconds,
                "synthetic_recovery_boundary": {
                    "pre_snapshot_marker_restored": True,
                    "post_snapshot_marker_committed_on_source": True,
                    "post_snapshot_marker_absent_on_restore": True,
                    "known_post_snapshot_writes_not_restored": 1,
                    "elapsed_pre_snapshot_marker_to_simulated_incident_seconds": round(incident_at - marker_before_committed, 3),
                    "elapsed_simulated_incident_to_verified_restore_seconds": round(verified_at - incident_at, 3),
                    "scope": "synthetic_local_snapshot_exercise_not_production_rpo_rto",
                },
                "total_seconds_local": round(monotonic() - start, 3),
                "real_backup_adapter_verified": False, "representative_production_restore_proven": False,
                "rpo_rto_validated": False, "production_release_gate_passed": False}
    finally:
        connection.close()
