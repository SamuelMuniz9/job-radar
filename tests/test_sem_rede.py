"""Guarda: nenhum teste pode tocar a rede nem a credencial real do Supabase."""
from pathlib import Path

import pytest

from job_radar import escritorio, reddit


def test_tentativa_de_rede_real_falha():
    with pytest.raises(AssertionError, match="rede de verdade"):
        reddit.urllib_http("GET", "https://example.com/", {})


def test_push_com_http_padrao_nunca_sai_da_maquina(tmp_path):
    cfg = tmp_path / "c.json"
    cfg.write_text('{"url": "https://abcdefghijklmnop.supabase.co", "key": "k", "refresh_token": "r"}')
    from job_radar.models import Job
    j = Job(source="t", title="DevOps", url="https://x.com/1", score=90)
    with pytest.raises(AssertionError, match="rede de verdade"):
        escritorio.push([j], 70, "2026-12-09", path=cfg)


def test_credencial_real_nunca_e_usada():
    real = Path("~/.config/job-radar/supabase.json").expanduser()
    assert escritorio.CONFIG != real
    assert "sem_credencial" in str(escritorio.CONFIG)
