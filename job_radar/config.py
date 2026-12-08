"""Lê config.toml e, se existir, mescla config.local.toml (ignorado pelo git)."""
import tomllib
from pathlib import Path


def _merge(base: dict, extra: dict) -> dict:
    out = dict(base)
    for k, v in extra.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load_config(path: str | Path = "config.toml") -> dict:
    path = Path(path)
    cfg = tomllib.loads(path.read_text(encoding="utf-8"))
    local = path.with_name(path.stem + ".local.toml")
    if local.exists():
        cfg = _merge(cfg, tomllib.loads(local.read_text(encoding="utf-8")))
    return cfg
