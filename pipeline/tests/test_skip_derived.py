# --skip-derived: an incremental update that only harvests and reprocesses records, and leaves the tables that deduplication and merging
# build (cluster, finalized, ...) alone. Runs the real harvester against the repo's mock OAI-PMH server (tests/mock_api.py, port 8549).
import os
import socket
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ["diva_kth", "dedup", "dedup_merge"]
PORT = 8549


def _port_open():
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("localhost", PORT)) == 0


@pytest.fixture(scope="module")
def mock_server():
    if _port_open():
        pytest.skip(f"port {PORT} is already in use")
    proc = subprocess.Popen([sys.executable, "-m", "tests.mock_api"], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            if _port_open():
                break
            time.sleep(0.5)
        else:
            pytest.fail("the mock OAI-PMH server did not start")
        yield
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def _harvest(db, *args):
    env = dict(os.environ, SWEPUB_SOURCE_FILE=str(ROOT / "tests" / "sources_test.json"), SWEPUB_SKIP_REMOTE="1", SWEPUB_DB=str(db))
    return subprocess.run(
        [sys.executable, "-m", "pipeline.harvest", "--skip-unpaywall", "--skip-autoclassifier", "-d", str(db), *args],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=900,
    )


def _count(db, table):
    with sqlite3.connect(db) as con:
        return con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


@pytest.fixture(scope="module")
def db(tmp_path_factory, mock_server):
    path = tmp_path_factory.mktemp("skip_derived") / "test.sqlite3"
    first = _harvest(path, "--force-new", *SOURCES)
    assert first.returncode == 0, first.stdout + first.stderr
    return path


def test_full_run_builds_the_derived_tables(db):
    assert _count(db, "finalized") > 0
    assert _count(db, "cluster") > 0


def test_skip_derived_keeps_finalized_and_skips_the_derived_phases(db):
    finalized = _count(db, "finalized")
    result = _harvest(db, "--update", "--skip-derived", *SOURCES)
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "--skip-derived" in output
    assert "Phase 1 (harvesting)" in output and "Phase 2 (reprocessing" in output
    assert "Phase 3 (deduplication)" not in output and "Phase 4 (merging)" not in output
    assert _count(db, "finalized") == finalized


def test_update_without_the_flag_rebuilds_the_derived_tables(db):
    result = _harvest(db, "--update", *SOURCES)
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "Phase 3 (deduplication)" in output and "Phase 4 (merging)" in output
    # rebuilt from the clusters: one finalized record per cluster (the count itself can differ from the first full run, also without the flag)
    assert _count(db, "finalized") > 0
    assert _count(db, "finalized") == _count(db, "(SELECT DISTINCT cluster_id FROM cluster)")


def test_skip_derived_requires_update(tmp_path):
    result = _harvest(tmp_path / "x.sqlite3", "--purge", "--skip-derived")
    assert result.returncode != 0
    assert "--skip-derived can only be used with --update" in result.stderr
