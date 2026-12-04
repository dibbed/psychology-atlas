"""Run a full Atlas backend suite on an immutable Git archive, not the live worktree.

The caller supplies an exact commit SHA and one vendor. No real data, deployment,
release approval, or production profile is inferred from this local evidence.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from time import monotonic
import zipfile


ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sha")
    parser.add_argument("vendor", choices=("sqlite", "postgresql"))
    args = parser.parse_args()
    if sys.prefix == sys.base_prefix:
        raise SystemExit("Use the existing project virtual environment")
    if not re.fullmatch(r"[a-f0-9]{40}", args.sha):
        raise SystemExit("An exact 40-character commit SHA is required")
    sha = subprocess.check_output(["git", "rev-parse", "--verify", args.sha + "^{commit}"],
                                  cwd=ROOT, text=True).strip()
    if sha != args.sha:
        raise SystemExit("Requested commit was not resolved exactly")
    started = monotonic()
    with tempfile.TemporaryDirectory(prefix="atlas-p21-candidate-") as directory:
        owned = Path(directory).resolve()
        archive = owned / "source.zip"
        snapshot = owned / "source"
        subprocess.run(["git", "archive", "--format=zip", "-o", str(archive), sha],
                       cwd=ROOT, check=True, timeout=120)
        snapshot.mkdir()
        with zipfile.ZipFile(archive) as source:
            for member in source.infolist():
                target = (snapshot / member.filename).resolve()
                if not target.is_relative_to(snapshot):
                    raise RuntimeError("Archive entry escaped the isolated snapshot")
            source.extractall(snapshot)
        backend = snapshot / "backend"
        env = os.environ.copy()
        env.update({
            "DB_ENGINE": "sqlite", "DEBUG": "1",
            "SECRET_KEY": "synthetic-local-candidate-testing-not-a-production-secret",
            "SQLITE_PATH": str(owned / "runtime.sqlite3"),
            "SQLITE_TEST_PATH": str(owned / "tests.sqlite3"),
            "CMS_ARTIFACT_ROOT": str(owned / "private-artifacts"),
            "CMS_PUBLICATION_TARGET": "",
            "DJANGO_SETTINGS_MODULE": "config.settings",
            "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1",
        })
        print(json.dumps({"candidate_sha": sha, "vendor": args.vendor,
                          "scope": "immutable_git_archive_disposable_backend",
                          "canonical_database_opened": False, "status": "RUNNING"}), flush=True)
        if args.vendor == "sqlite":
            command = [sys.executable, "-B", "manage.py", "test", "atlas", "--noinput", "--verbosity", "2"]
        else:
            command = [sys.executable, "-B", str(snapshot / "scripts" / "cms_p07_pg_qa.py"), "atlas"]
        result = subprocess.run(command, cwd=backend, env=env, timeout=6000)
        code = result.returncode
    print(json.dumps({"candidate_sha": sha, "vendor": args.vendor,
                      "exit_code": code, "elapsed_seconds": round(monotonic() - started, 3),
                      "status": "PASS" if code == 0 else "FAIL",
                      "production_release_gate_passed": False}), flush=True)
    raise SystemExit(code)


if __name__ == "__main__":
    main()
