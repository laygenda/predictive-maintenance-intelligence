import shutil
from pathlib import Path

import pytest

CODE_ROOT = Path(__file__).resolve().parents[1]
SOURCE = CODE_ROOT / "data" / "source" / "ai4i2020.csv"
SAMPLE = CODE_ROOT / "data" / "sample" / "ai4i2020_sample.csv"
BROKEN = CODE_ROOT / "data" / "sample" / "ai4i2020_missing_torque.csv"


@pytest.fixture()
def workdir(tmp_path, monkeypatch):
    """Root output sementara agar pengujian tidak menyentuh data proyek."""
    monkeypatch.setenv("PROJECT_ROOT", str(tmp_path))
    monkeypatch.setenv("SOURCE_CSV", str(SAMPLE))
    monkeypatch.delenv("ALERT_WEBHOOK_URL", raising=False)
    return tmp_path


@pytest.fixture()
def full_source(workdir, monkeypatch):
    monkeypatch.setenv("SOURCE_CSV", str(SOURCE))
    return workdir


@pytest.fixture()
def broken_source(workdir, tmp_path_factory, monkeypatch):
    dst = tmp_path_factory.mktemp("broken") / BROKEN.name
    shutil.copy(BROKEN, dst)
    monkeypatch.setenv("SOURCE_CSV", str(dst))
    return workdir
