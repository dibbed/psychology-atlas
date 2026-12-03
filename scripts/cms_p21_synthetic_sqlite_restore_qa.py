"""P21 synthetic SQLite migration + backup/restore smoke, never production data.

Runs exclusively under a new TemporaryDirectory owned by this script.
This is NOT evidence of a production backup adapter, tested RPO/RTO or
a rehearsal on a representative copy of the canonical database.
"""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import shutil
import sys
import tempfile
from time import monotonic
from uuid import UUID


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
CANONICAL = (BACKEND / "data" / "psychology_atlas.sqlite3").resolve()


def inspect(path):
    # Read-only SQLite URI guarantees this verifier cannot change any checked DB.
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        integrity = db.execute("PRAGMA integrity_check").fetchall()
        fk = db.execute("PRAGMA foreign_key_check").fetchall()
        tables = sorted(row[0] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
        counts, row_digests = {}, {}
        for table in tables:
            table_name = '"' + table.replace('"', '""') + '"'
            rows = [repr(tuple(row)) for row in db.execute("SELECT * FROM " + table_name)]
            counts[table] = len(rows)
            row_digests[table] = hashlib.sha256(
                "\n".join(sorted(rows)).encode("utf-8")).hexdigest()
        return {
            "integrity": integrity == [("ok",)],
            "foreign_keys_ok": not fk,
            "counts": counts,
            "row_digests": row_digests,
            "usernames": [row[0] for row in db.execute(
                "SELECT username FROM auth_user ORDER BY username")],
        }


def copy_online(source, destination):
    start = monotonic()
    # sqlite3.Connection context managers do not close file handles on Windows.
    with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(destination)) as dst:
        src.backup(dst, pages=64)
    return round(monotonic() - start, 3)


def file_hash(path):
    if not path.is_file() or path.is_symlink() or path.stat().st_nlink != 1:
        raise RuntimeError("Backup file is missing or not an owned regular file")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def backup_bundle(original, bundle, artifacts):
    """Only invoked with newly owned paths and synthetic database rows."""
    from atlas.cms_artifacts import artifact_bytes
    bundle.mkdir()
    storage = bundle / "artifacts"
    storage.mkdir()
    db = bundle / "snapshot.sqlite3"
    seconds = copy_online(original, db)
    entries = []
    for artifact in artifacts:
        filename = artifact.pk.hex + ".json"
        if artifact.storage_key != filename:
            raise RuntimeError("Invalid synthetic storage identity")
        raw = artifact_bytes(artifact)
        path = storage / filename
        path.write_bytes(raw)
        entries.append({"id": str(artifact.pk), "key": filename, "size": len(raw),
                        "sha256": file_hash(path)})
    document = {"schema": 1, "profile": "synthetic-fresh-sqlite-only",
                "database": {"sha256": file_hash(db), "size": db.stat().st_size},
                "artifacts": sorted(entries, key=lambda row: row["id"])}
    manifest = bundle / "manifest.json"
    manifest.write_text(json.dumps(document, sort_keys=True, separators=(",", ":")), encoding="utf-8")
    return file_hash(manifest), seconds


def verify_bundle(bundle, expected_manifest):
    manifest = bundle / "manifest.json"
    if file_hash(manifest) != expected_manifest:
        raise RuntimeError("Backup manifest checksum mismatch")
    document = json.loads(manifest.read_text(encoding="utf-8"))
    if (set(document) != {"schema", "profile", "database", "artifacts"}
            or document["schema"] != 1 or document["profile"] != "synthetic-fresh-sqlite-only"):
        raise RuntimeError("Unexpected synthetic backup manifest")
    db = bundle / "snapshot.sqlite3"
    if document["database"] != {"sha256": file_hash(db), "size": db.stat().st_size}:
        raise RuntimeError("Backup database checksum mismatch")
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as sql:
        db_rows = sql.execute(
            "SELECT id, storage_key, size, sha256 FROM atlas_adminartifact WHERE purged_at IS NULL"
        ).fetchall()
    expected = sorted([{"id": str(UUID(row[0])), "key": row[1], "size": row[2],
                        "sha256": row[3]} for row in db_rows], key=lambda row: row["id"])
    if document["artifacts"] != expected:
        raise RuntimeError("Manifest does not match persisted artifact identities")
    storage = bundle / "artifacts"
    if storage.is_symlink() or not storage.is_dir():
        raise RuntimeError("Backup artifact directory missing")
    if set(p.name for p in storage.iterdir()) != {row["key"] for row in expected}:
        raise RuntimeError("Backup artifact inventory mismatch")
    for row in expected:
        if row["key"] != UUID(row["id"]).hex + ".json":
            raise RuntimeError("Invalid storage identity")
        path = storage / row["key"]
        if file_hash(path) != row["sha256"] or path.stat().st_size != row["size"]:
            raise RuntimeError("Backup artifact checksum mismatch")
    state = inspect(db)
    if not state["integrity"] or not state["foreign_keys_ok"]:
        raise RuntimeError("Backup database integrity failed")
    return document


def restore_bundle(bundle, expected_manifest, destination, storage):
    # Validate all bytes before creating any restore destination.
    if destination.exists() or storage.exists():
        raise RuntimeError("Restore must use fresh destinations")
    document = verify_bundle(bundle, expected_manifest)
    seconds = copy_online(bundle / "snapshot.sqlite3", destination)
    storage.mkdir()
    for row in document["artifacts"]:
        target = storage / row["key"]
        shutil.copyfile(bundle / "artifacts" / row["key"], target)
        if file_hash(target) != row["sha256"]:
            raise RuntimeError("Restored artifact checksum mismatch")
    return seconds


def expect_restore_rejection(bundle, checksum, destination, storage):
    try:
        restore_bundle(bundle, checksum, destination, storage)
    except RuntimeError:
        if destination.exists() or storage.exists():
            raise RuntimeError("Restore mutated destination before validation")
    else:
        raise RuntimeError("Corrupt backup unexpectedly restored")


def verify_restore_privacy_suppression(owned):
    from datetime import timedelta
    from django.contrib.auth import get_user_model
    from django.core.management import call_command
    from django.utils import timezone
    from atlas.cms_privacy_erase import (
        erased_username_for,
        identity_digest,
        subject_ref_digest,
    )
    from atlas.models import Category, Concept, Disorder, UserNote

    User = get_user_model()
    subject = User.objects.create_user(
        username="p21-preerase-subject",
        email="p21-preerase-subject@example.com",
        password="SyntheticOnlyPassword123!",
    )
    category = Category.objects.create(
        slug="p21-preserved-category", name_en="Synthetic Category",
    )
    disorder = Disorder.objects.create(
        category=category, slug="p21-preserved-disorder", name_en="Synthetic Disorder",
    )
    concept = Concept.objects.create(
        slug="p21-preserved-concept", name_en="Synthetic Concept",
    )
    UserNote.objects.create(
        user=subject, disorder=disorder,
        body="Pre-erasure private note restored from snapshot",
    )
    ext_manifest = {
        "schema_version": "psychology-atlas-suppression-manifest-v1",
        "generated_at": timezone.now().isoformat(),
        "entries": [{
            "subject_id": subject.pk,
            "subject_ref": subject_ref_digest(subject.pk),
            "erased_username": erased_username_for(subject.pk),
            "username_digest": identity_digest("p21-preerase-subject"),
            "email_digest": identity_digest("p21-preerase-subject@example.com"),
            "suppress_until": (timezone.now() + timedelta(days=365)).isoformat(),
        }],
    }
    manifest_text = json.dumps(ext_manifest, sort_keys=True)
    if "p21-preerase-subject" in manifest_text or "example.com" in manifest_text:
        raise RuntimeError("Suppression manifest leaked raw subject identity")
    manifest_file = owned / "suppression-manifest.json"
    manifest_file.write_text(manifest_text, encoding="utf-8")
    call_command("reconcile_privacy_suppressions", manifest=str(manifest_file))
    subject.refresh_from_db()
    if (subject.is_active or subject.email or subject.has_usable_password()
            or not subject.username.startswith("erased-")
            or UserNote.objects.filter(user_id=subject.pk).exists()
            or not Concept.objects.filter(pk=concept.pk).exists()):
        raise RuntimeError("Post-restore privacy suppression failed to re-anonymize pre-erase data")
    return True


def main():
    if os.name != "nt":
        raise SystemExit("This local acceptance script is for the existing Windows venv.")
    start = monotonic()
    with tempfile.TemporaryDirectory(prefix="atlas-p21-synthetic-restore-") as directory:
        owned = Path(directory).resolve()
        if not (owned.name.startswith("atlas-p21-synthetic-restore-")
                and owned.parent == Path(tempfile.gettempdir()).resolve()):
            raise RuntimeError("Synthetic workspace escaped its temporary root")
        original, bundle, restored = (
            owned / "synthetic-origin.sqlite3", owned / "bundle",
            owned / "synthetic-restored.sqlite3")
        original_storage, restored_storage = owned / "private", owned / "restored-private"
        if not all(p.parent == owned and p.resolve() != CANONICAL
                   for p in (original, bundle, restored, original_storage, restored_storage)):
            raise RuntimeError("Refusing to touch a non-temporary or canonical database path")
        os.environ["DB_ENGINE"] = "sqlite"
        os.environ["DEBUG"] = "1"
        os.environ["SQLITE_PATH"] = str(original)
        os.environ["SQLITE_TEST_PATH"] = str(owned / "synthetic-tests.sqlite3")
        os.environ["CMS_ARTIFACT_ROOT"] = str(original_storage)
        os.environ["CMS_PUBLICATION_TARGET"] = "isolated-test"
        os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
        sys.path.insert(0, str(BACKEND))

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

        if (Path(settings.DATABASES["default"]["NAME"]).resolve() != original
                or connection.vendor != "sqlite"
                or settings.CMS_ARTIFACT_ROOT.resolve() != original_storage):
            raise RuntimeError("Refusing non-disposable Django database configuration")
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
                    owner_ref="synthetic-p21-owner", state=state,
                    filename="synthetic.json", sha256=hashlib.sha256(raw).hexdigest(),
                    size=len(raw), expires_at=timezone.now() + timedelta(days=1))
                artifact.storage_key = artifact.pk.hex + ".json"
                artifact.save()
                store_generated(artifact, raw)
                artifacts.append(artifact)
        connection.close()
        before = inspect(original)
        if not (before["integrity"] and before["foreign_keys_ok"]
                and before["counts"]["auth_user"] == 2
                and before["counts"]["django_migrations"] > 30
                and before["usernames"] == ["p21-disposable-example", "p21-disposable-outsider"]):
            raise RuntimeError("Fresh synthetic migrated database failed acceptance")

        checksum, backup_s = backup_bundle(original, bundle, artifacts)
        manifest = verify_bundle(bundle, checksum)
        snapshot = inspect(bundle / "snapshot.sqlite3")
        if snapshot != before:
            raise RuntimeError("Synthetic online backup is not row-equivalent")
        # Tamper and missing-file paths use the same verifier as a normal restore.
        entry = bundle / "artifacts" / artifacts[0].storage_key
        raw = entry.read_bytes()
        rejected_db, rejected_storage = owned / "rejected.sqlite3", owned / "rejected-private"
        entry.write_bytes(raw + b"corrupt")
        expect_restore_rejection(bundle, checksum, rejected_db, rejected_storage)
        entry.unlink()
        expect_restore_rejection(bundle, checksum, rejected_db, rejected_storage)
        entry.write_bytes(raw)
        expect_restore_rejection(bundle, "0" * 64, rejected_db, rejected_storage)
        restore_s = restore_bundle(bundle, checksum, restored, restored_storage)
        after = inspect(restored)
        if after != before:
            raise RuntimeError("Synthetic restored database is not row-equivalent")

        # Switch only this disposable process to its own newly restored database.
        connection.close()
        connection.settings_dict["NAME"] = str(restored)
        if Path(connection.settings_dict["NAME"]).resolve() != restored:
            raise RuntimeError("Restore smoke escaped the disposable database")
        try:
            with override_settings(CMS_ARTIFACT_ROOT=restored_storage):
                restored_owner = User.objects.get(pk=owner.pk)
                restored_outsider = User.objects.get(pk=outsider.pk)
                allowed = get_artifact(restored_owner, artifacts[0].pk, download=True)
                if artifact_bytes(allowed) != raw:
                    raise RuntimeError("Restored permitted artifact differs")
                for actor, target in ((restored_outsider, artifacts[0]), (restored_owner, artifacts[1])):
                    try:
                        get_artifact(actor, target.pk, download=True)
                    except CMSFailure:
                        pass
                    else:
                        raise RuntimeError("Restore bypassed artifact scope or revocation")
        finally:
            connection.close()
        if inspect(restored) != before:
            raise RuntimeError("Restore smoke changed persisted rows")

        # Post-restore W14 suppression drill on the disposable restored DB only.
        connection.close()
        connection.settings_dict["NAME"] = str(restored)
        if Path(connection.settings_dict["NAME"]).resolve() != restored:
            raise RuntimeError("Suppression drill escaped the disposable database")
        try:
            with override_settings(CMS_ARTIFACT_ROOT=restored_storage):
                suppression_verified = verify_restore_privacy_suppression(owned)
        finally:
            connection.close()

        report = {
            "status": "PASS", "scope": "synthetic_fresh_sqlite_only",
            "canonical_database_opened": False, "original_generated_under_temp": True,
            "backup_and_restore_automated_only_in_temp": True,
            "fresh_install_migrations": before["counts"]["django_migrations"],
            "tables_checked": len(before["counts"]),
            "rows_compared_total": sum(before["counts"].values()),
            "sqlite_integrity_ok": after["integrity"],
            "foreign_keys_ok": after["foreign_keys_ok"],
            "counts_match_before_after": before["counts"] == after["counts"],
            "logical_row_digests_match": before["row_digests"] == after["row_digests"],
            "synthetic_user_still_present": after["usernames"] == before["usernames"],
            "artifact_count": len(manifest["artifacts"]),
            "manifest_sha256": checksum,
            "artifact_bytes_verified": True,
            "corrupt_missing_and_manifest_mismatch_denied_before_restore": True,
            "restored_canonical_download_scope_and_revocation_verified": True,
            "privacy_suppression_reconciled_on_restore": suppression_verified,
            "backup_copy_seconds_local": backup_s,
            "restore_copy_seconds_local": restore_s,
            "total_seconds_local": round(monotonic() - start, 3),
            "real_backup_adapter_verified": False,
            "representative_production_restore_proven": False,
            "rpo_rto_validated": False,
            "production_release_gate_passed": False,
        }
        print(json.dumps(report, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
