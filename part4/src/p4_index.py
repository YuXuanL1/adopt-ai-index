"""Part 4, step 2: firm x quarter metrics -> AI Adoption Index.

Unit of analysis: firm x sector x quarter. Each firm is scored
  * once against the WHOLE universe (scope "all": the headline cross-sector index), and
  * once per sector tag against that sector's peers (Fidelity gets a retirement score AND an
    asset-management score). Peer-group averages come from the sector scores.

Steps
  1. Normalize each metric against a frozen baseline (default: z-score vs. 2021Q1-2022Q4).
  2. Orient (higher = more adoption), clip, and average sub-metrics into components
     (density is z-scored per document type, then averaged).
  3. Composite = weighted mean of the components a firm-quarter actually has; coverage =
     share of the total weight that was available. Below min_coverage -> no index value.
  4. Index = 100 + 10 x composite (100 = average firm in the baseline period).

Usage
  python src/p4_index.py --metrics out/firm_quarter_metrics.csv --firms data/firms.csv --out-dir out
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from p4_common import config_hash, expand_metrics, load_config, quarter_range, split_sectors, write_csv  # noqa: E402

EPS = 1e-9
_WARNED: set[str] = set()


# ---------------------------------------------------------------- setup
def component_map(cfg: dict, columns) -> dict[str, dict]:
    comps = {}
    for name, spec in cfg["components"].items():
        cols = expand_metrics(spec["metrics"], columns)
        comps[name] = {"metrics": cols, "direction": spec.get("direction", 1)}
        if not cols:
            warnings.warn(f"component {name!r}: no matching metric columns (it will be missing for every firm)")
    return comps


def scopes_for(metrics: pd.DataFrame, firms: pd.DataFrame | None, cfg: dict) -> dict[str, pd.DataFrame]:
    """'all' plus one scope per sector tag (a firm appears in every sector it is tagged with)."""
    out = {"all": metrics}
    if firms is None:
        return out
    tags = firms.set_index("firm_id")["sectors"].map(split_sectors).to_dict()
    unknown = set(metrics.firm_id) - set(tags)
    if unknown:
        warnings.warn(f"firms not in firms.csv (scored in 'all' only): {sorted(unknown)}")
    for s in cfg.get("sectors", []):
        ids = [f for f, t in tags.items() if s in t]
        sub = metrics[metrics.firm_id.isin(ids)]
        if len(sub):
            out[s] = sub
    return out


def baseline_quarters(df: pd.DataFrame, cfg: dict) -> list[str]:
    b = cfg["baseline"]
    if b["mode"] == "fixed":
        return quarter_range(str(b["start"]), str(b["end"]))
    qs_ = sorted(df["quarter"].unique(), key=lambda q: (int(q[:4]), int(q[-1])))
    return qs_[: int(b.get("first_n", 4))]


# ---------------------------------------------------------------- baseline parameters
def _stats(x: pd.Series) -> dict:
    x = x.dropna()
    return {"n": int(len(x)), "mean": float(x.mean()) if len(x) else None,
            "sd": float(x.std(ddof=1)) if len(x) > 1 else None,
            "min": float(x.min()) if len(x) else None, "max": float(x.max()) if len(x) else None}


def fit_params(scopes: dict, metric_cols: list[str], cfg: dict) -> dict:
    """Baseline mean/sd/min/max for every scope x metric, with documented fallbacks."""
    ncfg = cfg["normalization"]
    min_obs, floor_ratio = int(ncfg.get("min_obs", 5)), float(ncfg.get("sd_floor_ratio", 0.25))
    params = {}
    for scope, df in scopes.items():
        bq = baseline_quarters(df, cfg)
        base = df[df.quarter.isin(bq)]
        params[scope] = {"baseline_quarters": [bq[0], bq[-1]] if bq else None, "metrics": {}}
        for m in metric_cols:
            b, full = _stats(base[m]), _stats(df[m])
            rec = {**b, "full_sd": full["sd"], "full_min": full["min"], "full_max": full["max"], "note": "ok"}
            if b["n"] < min_obs:
                rec["note"] = "too_few_baseline_obs"
            elif full["sd"] and (b["sd"] or 0) < floor_ratio * full["sd"]:
                rec["note"] = "sd_floored"
            params[scope]["metrics"][m] = rec
    # sector scopes with too few baseline observations borrow the 'all' parameters
    for scope in params:
        if scope == "all":
            continue
        for m, rec in params[scope]["metrics"].items():
            if rec["note"] == "too_few_baseline_obs" and "all" in params:
                params[scope]["metrics"][m] = {**params["all"]["metrics"][m], "note": "borrowed_all"}
    return params


def load_or_fit_params(scopes, metric_cols, cfg, path: Path, rebaseline=False) -> tuple[dict, str]:
    h = config_hash(cfg)
    if path.exists() and not rebaseline:
        saved = json.loads(path.read_text())
        if saved.get("config_hash") != h:
            raise SystemExit(f"{path} was frozen with different baseline/normalization settings. "
                             "Re-run with --rebaseline if this is a deliberate index revision.")
        p = saved["params"]
        new = fit_params(scopes, metric_cols, cfg)
        added = []
        for scope, rec in new.items():
            if scope not in p:
                p[scope] = rec; added.append(scope)
            else:
                for m, r in rec["metrics"].items():
                    if m not in p[scope]["metrics"]:
                        p[scope]["metrics"][m] = r; added.append(f"{scope}:{m}")
        if added:
            warnings.warn(f"baseline params added for new scopes/metrics: {added}")
            _save_params(path, p, h, saved.get("frozen_on"))
        return p, "frozen (reused)"
    p = fit_params(scopes, metric_cols, cfg)
    _save_params(path, p, h)
    return p, "fitted and frozen" if not rebaseline else "re-fitted (rebaseline)"


def _save_params(path, params, h, frozen_on=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"config_hash": h, "frozen_on": frozen_on or dt.date.today().isoformat(),
                                "params": params}, indent=1))


# ---------------------------------------------------------------- normalization
def normalize(x: pd.Series, rec: dict, method: str, cfg: dict, pooled: dict | None = None) -> pd.Series:
    clip = float(cfg["normalization"].get("clip", 4.0))
    floor_ratio = float(cfg["normalization"].get("sd_floor_ratio", 0.25))
    if method == "pooled_z":
        mu, sd = pooled["mean"], pooled["sd"]
        if mu is None or not sd or sd < EPS:
            return pd.Series(np.nan, index=x.index)
        return ((x - mu) / sd).clip(-clip, clip)
    if rec["mean"] is None:
        return pd.Series(np.nan, index=x.index)
    if method == "baseline_minmax":
        lo, hi = rec["min"], rec["max"]
        if hi is None or hi - lo < EPS:
            lo, hi = rec["full_min"], rec["full_max"]
        if hi is None or hi - lo < EPS:
            return pd.Series(np.nan, index=x.index)
        return ((x - lo) / (hi - lo)).clip(-clip, 1 + clip)
    sd = rec["sd"] or 0.0
    if rec.get("full_sd"):
        sd = max(sd, floor_ratio * rec["full_sd"])
    if sd < EPS:
        return pd.Series(np.nan, index=x.index)
    return ((x - rec["mean"]) / sd).clip(-clip, clip)


def component_scores(df: pd.DataFrame, scope_params: dict, comps: dict, method: str, cfg: dict) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    for name, c in comps.items():
        zs = []
        for m in c["metrics"]:
            pooled = _stats(df[m]) if method == "pooled_z" else None
            zs.append(normalize(df[m], scope_params["metrics"][m], method, cfg, pooled) * c["direction"])
        out[name] = pd.concat(zs, axis=1).mean(axis=1, skipna=True) if zs else np.nan
    return out


# ---------------------------------------------------------------- weights / composite
def pca_weights(z: pd.DataFrame, names: list[str]) -> dict[str, float] | None:
    """First principal component of the component correlation matrix; negative loadings -> 0."""
    X = z[[n for n in names if n in z.columns]]
    X = X.loc[:, (X.notna().sum() >= 10) & (X.std() > EPS)]
    if X.shape[1] < 2:
        return None
    C = X.corr(min_periods=10).fillna(0.0).values  # pairwise: early quarters lack some components
    vals, vecs = np.linalg.eigh(C)
    v = vecs[:, -1]
    v = v if v.sum() >= 0 else -v
    v = np.clip(v, 0, None)
    if v.sum() < EPS:
        return None
    w = dict(zip(X.columns, v / v.sum() * len(X.columns)))
    return {n: float(w.get(n, 0.0)) for n in names}


def resolve_schemes(cfg: dict, z_base: pd.DataFrame) -> dict[str, dict[str, float]]:
    schemes = {}
    default = cfg["weight_schemes"][cfg["default_scheme"]]
    core = [k for k, v in default.items() if v]
    for name, w in cfg["weight_schemes"].items():
        if w == "auto":
            pw = pca_weights(z_base, core)
            if pw is None:
                if name not in _WARNED:
                    _WARNED.add(name)
                    warnings.warn(f"scheme {name!r}: not enough baseline data for PCA (needs >=2 components "
                                  "with >=10 baseline observations); skipped")
                continue
            schemes[name] = {k: pw.get(k, 0.0) for k in default}
        else:
            schemes[name] = {k: float(v) for k, v in w.items()}
    return schemes


def composite(z: pd.DataFrame, weights: dict[str, float], cfg: dict, method: str) -> pd.DataFrame:
    w = pd.Series({k: v for k, v in weights.items() if v and k in z.columns})
    if w.empty:
        return pd.DataFrame({"composite": np.nan, "coverage": 0.0, "index": np.nan, "flag": "no_weights"}, index=z.index)
    Z = z[w.index]
    avail = Z.notna()
    wsum = avail.mul(w, axis=1).sum(axis=1)
    comp = Z.fillna(0).mul(w, axis=1).sum(axis=1) / wsum.replace(0, np.nan)
    cov = wsum / w.sum()
    s = cfg["scale"]
    idx = 100 * comp if method == "baseline_minmax" else s["center"] + s["spread"] * comp
    ok = cov >= float(cfg.get("min_coverage", 0.5))
    return pd.DataFrame({"composite": comp, "coverage": cov.round(3), "index": idx.where(ok),
                         "flag": np.where(ok, "", "low_coverage")}, index=z.index)


# ---------------------------------------------------------------- driver
def build(metrics: pd.DataFrame, firms: pd.DataFrame | None, cfg: dict, out_dir: Path | None = None,
          rebaseline: bool = False, method: str | None = None, params: dict | None = None) -> dict:
    method = method or cfg["normalization"]["method"]
    comps = component_map(cfg, metrics.columns)
    metrics = metrics.copy()
    for name, spec in cfg["components"].items():  # e.g. density: log1p, so 0->1 and 10->100 sentences weigh alike
        if spec.get("transform") == "log1p":
            for m in comps[name]["metrics"]:
                metrics[m] = np.log1p(metrics[m].clip(lower=0))
    metric_cols = sorted({m for c in comps.values() for m in c["metrics"]})
    scopes = scopes_for(metrics, firms, cfg)
    status = "given"
    if params is None:
        if out_dir is not None and method != "pooled_z":
            params, status = load_or_fit_params(scopes, metric_cols, cfg, out_dir / cfg["baseline"]["params_file"], rebaseline)
        else:
            params, status = fit_params(scopes, metric_cols, cfg), "fitted (not saved)"

    names = (firms.set_index("firm_id")["firm_name"].to_dict() if firms is not None and "firm_name" in firms else {})
    tags = (firms.set_index("firm_id")["sectors"].to_dict() if firms is not None else {})

    # weights are fixed from the 'all' scope baseline (PCA needs baseline z-scores)
    z_all = component_scores(scopes["all"], params["all"], comps, method, cfg)
    bq = set(baseline_quarters(scopes["all"], cfg))
    schemes = resolve_schemes(cfg, z_all[scopes["all"].quarter.isin(bq)])

    results = []
    for scope, df in scopes.items():
        z = z_all if scope == "all" else component_scores(df, params[scope], comps, method, cfg)
        for sname, w in schemes.items():
            c = composite(z, w, cfg, method)
            r = pd.concat([df[["firm_id", "quarter"]], c, z.add_prefix("z_")], axis=1)
            r.insert(0, "scheme", sname)
            r.insert(0, "scope", scope)
            results.append(r)
    long = pd.concat(results, ignore_index=True)
    long["firm_name"] = long.firm_id.map(names)
    long["sectors"] = long.firm_id.map(tags)

    d = cfg["default_scheme"]
    head = long[(long.scope == "all") & (long.scheme == d)].drop(columns=["scope", "scheme"])
    by_sector = long[(long.scope != "all") & (long.scheme == d)].rename(columns={"scope": "sector"}).drop(columns="scheme")
    peers = (by_sector.groupby(["sector", "quarter"])["index"]
             .agg(peer_mean="mean", peer_median="median", n_firms="count").reset_index())
    peers_all = (head.groupby("quarter")["index"].agg(peer_mean="mean", peer_median="median", n_firms="count")
                 .reset_index().assign(sector="all"))
    peers = pd.concat([peers_all, peers], ignore_index=True)[["sector", "quarter", "peer_mean", "peer_median", "n_firms"]]
    res = {"index": head, "index_by_sector": by_sector, "peer_groups": peers, "all_schemes": long,
           "params": params, "params_status": status, "schemes": schemes, "components": comps, "method": method}

    if out_dir is not None:
        lead = ["firm_id", "firm_name", "sectors", "quarter", "index", "composite", "coverage", "flag"]
        write_csv(head[lead + [c for c in head.columns if c.startswith("z_")]], out_dir / "index_firm_quarter.csv")
        write_csv(by_sector[["sector"] + lead + [c for c in by_sector.columns if c.startswith("z_")]],
                  out_dir / "index_firm_sector_quarter.csv")
        write_csv(peers, out_dir / "peer_groups.csv")
        write_csv(long[["scope", "scheme", "firm_id", "quarter", "index", "composite", "coverage", "flag"]],
                  out_dir / "index_all_schemes.csv")
        (out_dir / "weights_used.json").write_text(json.dumps(schemes, indent=1))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--metrics", required=True)
    ap.add_argument("--firms")
    ap.add_argument("--config")
    ap.add_argument("--out-dir", default="out")
    ap.add_argument("--rebaseline", action="store_true", help="re-fit and overwrite the frozen baseline (index revision)")
    ap.add_argument("--min-coverage", type=float, help="override config min_coverage")
    ap.add_argument("--baseline-first-n", type=int, help="use each scope's first N quarters as the baseline")
    a = ap.parse_args(argv)
    cfg = load_config(a.config)
    if a.min_coverage is not None:
        cfg["min_coverage"] = a.min_coverage
    if a.baseline_first_n:
        cfg["baseline"]["mode"], cfg["baseline"]["first_n"] = "first_n", a.baseline_first_n
    m = pd.read_csv(a.metrics)
    firms = pd.read_csv(a.firms) if a.firms else None
    res = build(m, firms, cfg, Path(a.out_dir), a.rebaseline)
    h = res["index"]
    print(f"index: {h.firm_id.nunique()} firms x {h.quarter.nunique()} quarters; "
          f"{h['index'].notna().mean():.0%} scored; baseline {res['params_status']}; "
          f"schemes: {', '.join(res['schemes'])}")


if __name__ == "__main__":
    main()
