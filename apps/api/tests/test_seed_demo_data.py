import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Organization


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "seed_demo_data.py"


def test_output_exports_isolated_readable_synthetic_database(tmp_path: Path):
    live_path = tmp_path / "live.db"
    output_path = tmp_path / "demo.sqlite"
    live_engine = create_engine(f"sqlite:///{live_path}")
    Base.metadata.create_all(live_engine)
    with Session(live_engine) as db:
        db.add(Organization(name="Live sentinel", brand="AGENCY"))
        db.commit()
        live_before = db.query(Organization).count()

    env = {**os.environ, "DATABASE_URL": f"sqlite:///{live_path}"}
    completed = subprocess.run(
        [sys.executable, str(SCRIPT), "--size", "small", "--output", str(output_path)],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    summary = json.loads(completed.stdout)

    assert output_path.is_file()
    assert summary["output_path"] == str(output_path.resolve())
    assert summary["counts"]["properties"] == 6
    assert summary["counts"]["leases"] == 6
    with sqlite3.connect(output_path) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("SELECT COUNT(*) FROM organizations").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM properties").fetchone()[0] == 6
        assert db.execute("SELECT COUNT(*) FROM leases").fetchone()[0] == 6
    with Session(live_engine) as db:
        assert db.query(Organization).count() == live_before


def test_output_refuses_non_sqlite_file(tmp_path: Path):
    output_path = tmp_path / "demo.json"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--output", str(output_path)],
        cwd=ROOT,
        env={**os.environ, "DATABASE_URL": f"sqlite:///{tmp_path / 'live.db'}"},
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "SQLite filename" in result.stderr
