"""Shared helpers for Part 4: quarters, config, file IO."""
from __future__ import annotations

import datetime as dt
import fnmatch
import hashlib
import json
import re
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "config" / "index_config.yaml"

_Q_RE = re.compile(r"^(\d{4})Q([1-4])$")


# ---------------------------------------------------------------- quarters
def qi(q: str) -> int:
    """'2024Q3' -> integer index (year*4 + quarter-1) so quarters can be subtracted."""
    m = _Q_RE.match(str(q))
    if not m:
        raise ValueError(f"not a quarter label: {q!r}")
    return int(m.group(1)) * 4 + int(m.group(2)) - 1


def qs(i: int) -> str:
    """Integer index -> '2024Q3'."""
    return f"{i // 4}Q{i % 4 + 1}"


def quarter_of(date) -> str:
    d = pd.Timestamp(date)
    return f"{d.year}Q{(d.month - 1) // 3 + 1}"


def quarter_range(start: str, end: str) -> list[str]:
    return [qs(i) for i in range(qi(start), qi(end) + 1)]


def last_complete_quarter(today: dt.date | None = None) -> str:
    today = today or dt.date.today()
    return qs(qi(quarter_of(today)) - 1)


def is_quarter(x) -> bool:
    return bool(_Q_RE.match(str(x)))


# ---------------------------------------------------------------- config
def load_config(path: str | Path | None = None) -> dict:
    with open(path or DEFAULT_CONFIG) as f:
        cfg = yaml.safe_load(f)
    return cfg


def config_hash(cfg: dict, keys=("baseline", "normalization", "categories", "metrics")) -> str:
    """Hash of the settings that define the baseline, stored with frozen params."""
    sub = {k: cfg.get(k) for k in keys}
    return hashlib.sha256(json.dumps(sub, sort_keys=True, default=str).encode()).hexdigest()[:12]


def expand_metrics(patterns: list[str], columns) -> list[str]:
    out = []
    for p in patterns:
        out += [c for c in columns if fnmatch.fnmatch(c, p) and c not in out]
    return out


def form_key(form: str) -> str:
    """'DEF 14A' -> 'DEF14A', '10-K/A' -> '10-K' (amendments count with the original form)."""
    f = str(form).strip().upper().replace(" ", "")
    return f.split("/")[0]


def split_sectors(s) -> list[str]:
    if pd.isna(s) or str(s).strip() == "":
        return []
    return [x.strip() for x in re.split(r"[;,|]", str(s)) if x.strip()]


def write_csv(df: pd.DataFrame, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    return path
