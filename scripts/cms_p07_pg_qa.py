"""Isolated Windows PostgreSQL regression harness. Never target an existing database."""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
PYTHON = BACKEND / ".venv" / "Scripts" / "python.exe"
# An immutable git archive has no venv. Reuse the invoking venv, not a copied
# or linked environment, while running all source files from the archive.
if not PYTHON.is_file() and sys.prefix != sys.base_prefix:
    PYTHON = Path(sys.executable)
BIN = Path(os.environ.get("CMS_QA_POSTGRES_BIN", r"C:\Program Files\PostgreSQL\17\bin"))
if os.name != "nt" or not PYTHON.is_file():
    raise SystemExit("This optional local PG harness is for the project's Windows venv only")
for executable in ("initdb.exe", "pg_ctl.exe", "createdb.exe"):
    if not (BIN / executable).is_file():
        raise SystemExit(f"Disposable PostgreSQL binary unavailable: {executable}")
TESTS = tuple(sys.argv[1:]) or (
    "atlas.tests_v100_p07_domains",
    "atlas.tests_v100_p07_content",
    "atlas.tests_v100_p07_integration",
    "atlas.tests_v100_p08_therapy",
    "atlas.tests_v100_p09_history",
    "atlas.tests_v100_p10_brain",
    "atlas.tests_v100_p11_assessment",
    "atlas.tests_v100_p02.RevisionConcurrencyTests",
    "atlas.tests_v100_p04.ReviewConcurrencyTests",
)
RESTORE_REHEARSAL = TESTS == ("--restore-rehearsal",)
if not RESTORE_REHEARSAL and any(label != "atlas" and (not label.startswith("atlas.tests") or not all(
        part.isidentifier() for part in label.split("."))) for label in TESTS):
    raise SystemExit("Pass atlas, dotted atlas.tests labels, or --restore-rehearsal alone")
if "atlas" in TESTS and TESTS != ("atlas",):
    raise SystemExit("The full atlas suite must run alone")
FULL_SUITE = TESTS == ("atlas",)
TEST_TIMEOUT = 5400 if FULL_SUITE else 1200
result = {"kind": "CMS_DISPOSABLE_POSTGRESQL", "tests": list(TESTS),
          "database": "fresh temporary cluster", "canonical_database_opened": False}
with tempfile.TemporaryDirectory(prefix="atlas-p07-pg-") as directory:
    owned = Path(directory)
    assert owned.name.startswith("atlas-p07-pg-") and owned.parent.resolve() == Path(tempfile.gettempdir()).resolve()
    data = owned / "pgdata"
    log = owned / "postgres.log"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = os.environ.copy()
    env.update({"DB_ENGINE": "postgres", "POSTGRES_HOST": "127.0.0.1",
                "SQLITE_PATH": str(owned / "unused-runtime.sqlite3"),
                "SQLITE_TEST_PATH": str(owned / "unused-tests.sqlite3"),
                "CMS_ARTIFACT_ROOT": str(owned / "private-artifacts"),
                "POSTGRES_PORT": str(port), "POSTGRES_DB": "atlas_p07_disposable",
                "POSTGRES_USER": "p07_disposable", "POSTGRES_PASSWORD": "disposable-local-only",
                "DEBUG": "1", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1"})
    def run(args, *, timeout=150, env_override=None):
        # pg_ctl spawns a server that inherits pipes on Windows. Capturing pg_ctl
        # stdout can hang communicate() after pg_ctl exits until the server stops.
        pg_ctl = Path(str(args[0])).name.lower() == "pg_ctl.exe"
        proc = subprocess.run([str(a) for a in args], cwd=BACKEND, env=env_override or env,
                              stdout=subprocess.DEVNULL if pg_ctl else subprocess.PIPE,
                              stderr=subprocess.DEVNULL if pg_ctl else subprocess.PIPE,
                              text=True, errors="replace", timeout=timeout)
        if proc.returncode:
            print("COMMAND_FAIL", Path(str(args[0])).name, "exit", proc.returncode, flush=True)
            print(((proc.stdout or "") + "\n" + (proc.stderr or ""))[-7500:], flush=True)
            raise RuntimeError("Disposable PG command failed")
        return proc
    started = False
    test_result = None
    try:
        print("P07_PG_STEP:initdb", flush=True)
        run([BIN / "initdb.exe", "-D", data, "-U", "p07_disposable", "-A", "trust", "--no-instructions"], timeout=120)
        print("P07_PG_STEP:start", flush=True)
        run([BIN / "pg_ctl.exe", "-D", data, "-l", log, "-o", f"-h 127.0.0.1 -p {port}", "-w", "start"], timeout=90)
        started = True
        run([BIN / "createdb.exe", "-h", "127.0.0.1", "-p", str(port), "-U", "p07_disposable", "atlas_p07_disposable"], timeout=30)
        print("P07_PG_STEP:tests", flush=True)
        args = [PYTHON, "manage.py", "test", *TESTS, "--noinput", "--verbosity=2" if FULL_SUITE else "--verbosity=1"]
        if RESTORE_REHEARSAL:
            from cms_p21_synthetic_pg_restore_qa import run_rehearsal
            test_result = run_rehearsal(owned, env, run, BIN, port)
        elif FULL_SUITE:
            # Stream the actual full-suite output through the durable job.
            # Do not silently truncate the failure list or skip reasons.
            tests = subprocess.run([str(a) for a in args], cwd=BACKEND, env=env,
                                   timeout=TEST_TIMEOUT)
            if tests.returncode:
                raise RuntimeError(f"Disposable full PG suite exit {tests.returncode}")
            test_result = {"full_suite_output_streamed": True}
        else:
            tests = run(args, timeout=TEST_TIMEOUT)
            test_result = {"test_stdout_tail": tests.stdout[-500:], "test_stderr_tail": tests.stderr[-850:]}
    finally:
        if started:
            stopped = subprocess.run([str(BIN / "pg_ctl.exe"), "-D", str(data),
                                      "-m", "immediate", "-w", "stop"],
                                     cwd=BACKEND, env=env, capture_output=True, text=True, timeout=45)
            print("P07_PG_STEP:stopped", stopped.returncode == 0, flush=True)
            if stopped.returncode:
                raise RuntimeError("Disposable PostgreSQL teardown failed")
# PASS is emitted only after cluster shutdown and owned workspace cleanup.
if test_result is None:
    raise RuntimeError("Missing disposable PostgreSQL test result")
result.update({"status": "PASS", "port_was_localhost_only": True,
               "cluster_stopped": True, **test_result})
print(json.dumps(result), flush=True)
