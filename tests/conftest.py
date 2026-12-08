from pathlib import Path

import pytest

from job_radar.config import load_config

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture
def cfg():
    return load_config(RAIZ / "config.toml")
