"""Pencatatan eksekusi task dan alerting.

* ``run_task`` membungkus setiap task: mencatat status, durasi, dan metrik ke
  ``reports/pipeline_runs.jsonl`` (dibaca halaman Pipeline Monitoring pada dashboard).
* ``send_alert`` menulis ``reports/alerts.log`` dan, bila ``ALERT_WEBHOOK_URL`` diisi,
  mengirim notifikasi JSON ke webhook (Slack/Discord/Teams-compatible generic POST).
"""
from __future__ import annotations

import json
import os
import time
import urllib.request
from datetime import datetime, timezone
from typing import Any, Callable

from src.config import Paths


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def log_event(task: str, status: str, run_id: str, started_at: str, duration_s: float,
              message: str = "", metrics: dict[str, Any] | None = None) -> None:
    paths = Paths.from_env()
    paths.reports_dir.mkdir(parents=True, exist_ok=True)
    record = {
        "run_id": run_id, "task": task, "status": status, "started_at": started_at,
        "finished_at": utc_now(), "duration_s": round(duration_s, 2),
        "message": message, "metrics": metrics or {},
    }
    with paths.run_log.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, default=str) + "\n")


def run_task(task: str, fn: Callable[[], dict[str, Any] | None], run_id: str | None = None):
    """Jalankan ``fn`` dan catat hasilnya. Exception diteruskan setelah dicatat."""
    run_id = run_id or "manual"
    started_at, t0 = utc_now(), time.time()
    try:
        result = fn()
    except Exception as exc:  # noqa: BLE001 - dicatat lalu dilempar ulang
        log_event(task, "failed", run_id, started_at, time.time() - t0,
                  message=f"{type(exc).__name__}: {exc}")
        raise
    log_event(task, "success", run_id, started_at, time.time() - t0,
              metrics=result if isinstance(result, dict) else {})
    return result


def read_runs() -> list[dict[str, Any]]:
    path = Paths.from_env().run_log
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def send_alert(title: str, message: str, **context: Any) -> None:
    paths = Paths.from_env()
    paths.reports_dir.mkdir(parents=True, exist_ok=True)
    line = f"[{utc_now()}] ALERT {title} | {message} | {json.dumps(context, default=str)}"
    with paths.alerts_log.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    url = os.environ.get("ALERT_WEBHOOK_URL")
    if not url:
        return
    body = json.dumps({"text": f":rotating_light: {title}\n{message}"}).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=5)  # noqa: S310 - URL berasal dari konfigurasi
    except Exception:  # noqa: BLE001 - kegagalan webhook tidak boleh menjatuhkan pipeline
        pass
