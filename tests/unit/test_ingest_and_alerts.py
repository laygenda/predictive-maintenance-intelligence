import json

import pandas as pd
import pytest

from src.config import Paths
from src.ingestion import ingest
from src.monitoring.run_log import read_runs, run_task, send_alert


def test_ingest_is_idempotent(workdir):
    first = ingest.run()
    second = ingest.run()
    assert first["rows_in_raw"] == second["rows_in_raw"] == 2000
    raw = pd.read_parquet(Paths.from_env().raw_parquet)
    assert raw["UDI"].is_unique
    assert {"ingestion_timestamp", "source_file"} <= set(raw.columns)


def test_ingest_missing_file_raises(workdir, monkeypatch):
    monkeypatch.setenv("SOURCE_CSV", str(workdir / "tidak_ada.csv"))
    with pytest.raises(FileNotFoundError):
        ingest.run()


def test_delimiter_detection(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("a;b;c\n1;2;3\n", encoding="utf-8")
    assert ingest.detect_delimiter(p) == ";"
    p.write_text("a,b,c\n1,2,3\n", encoding="utf-8")
    assert ingest.detect_delimiter(p) == ","


def test_run_task_logs_success_and_failure(workdir):
    run_task("ok_task", lambda: {"rows": 3}, run_id="r1")
    with pytest.raises(ValueError):
        run_task("bad_task", lambda: (_ for _ in ()).throw(ValueError("boom")), run_id="r1")
    runs = read_runs()
    assert [(r["task"], r["status"]) for r in runs] == [("ok_task", "success"), ("bad_task", "failed")]
    assert "boom" in runs[1]["message"]


def test_send_alert_writes_log(workdir):
    send_alert("judul", "pesan", run_id="x")
    text = Paths.from_env().alerts_log.read_text(encoding="utf-8")
    assert "ALERT judul" in text and json.loads(text.split("| ")[-1])["run_id"] == "x"
