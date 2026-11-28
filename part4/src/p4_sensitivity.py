"""Part 4, step 3: does the index depend on our design choices?

Compares the default index with
  * every other weight scheme in the config (incl. PCA and "mentions only"),
  * leave-one-component-out versions of the default,
  * the other normalization methods (baseline min-max; pooled z, which rewrites history),
and reports internal-consistency diagnostics (component correlations, Cronbach's alpha, coverage).

Robust index = rankings barely move (cross-sectional Spearman near 1, small rank shifts).

Usage
  python src/p4_sensitivity.py --metrics out/firm_quarter_metrics.csv --firms data/firms.csv --out-dir out
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from p4_common import load_config, write_csv  # noqa: E402
from p4_index import baseline_quarters, build, composite  # noqa: E402


def compare(base: pd.DataFrame, alt: pd.DataFrame, label: str, kind: str) -> dict:
    j = base[["firm_id", "quarter", "index"]].merge(alt[["firm_id", "quarter", "index"]],
                                                    on=["firm_id", "quarter"], suffixes=("_d", "_a")).dropna()
    out = {"variant": label, "kind": kind, "n_firm_quarters": len(j)}
    if j.empty:
        return out
    j["rank_d"] = j.groupby("quarter")["index_d"].rank(ascending=False)
    j["rank_a"] = j.groupby("quarter")["index_a"].rank(ascending=False)
    # Spearman = Pearson on ranks (computed directly, so scipy is not required)
    xs = [g["index_d"].rank().corr(g["index_a"].rank()) for _, g in j.groupby("quarter") if len(g) >= 3]
    ts = [g["index_d"].corr(g["index_a"]) for _, g in j.groupby("firm_id")
          if len(g) >= 4 and g["index_d"].std() > 0 and g["index_a"].std() > 0]
    shift = (j.rank_d - j.rank_a).abs()
    lastq = j.quarter.max()
    lj = j[j.quarter == lastq]
    k = min(5, max(1, len(lj) // 3))
    top_d = set(lj.nlargest(k, "index_d").firm_id)
    top_a = set(lj.nlargest(k, "index_a").firm_id)
    out.update({
        "xs_spearman_mean": round(float(np.nanmean(xs)), 3) if xs else np.nan,
        "xs_spearman_min": round(float(np.nanmin(xs)), 3) if xs else np.nan,
        "ts_pearson_mean": round(float(np.nanmean(ts)), 3) if ts else np.nan,
        "mean_abs_rank_shift": round(float(shift.mean()), 2),
        "max_abs_rank_shift": int(shift.max()),
        f"top{k}_overlap_{lastq}": f"{len(top_d & top_a)}/{k}",
    })
    return out


def cronbach_alpha(Z: pd.DataFrame) -> tuple[float, int]:
    X = Z.dropna()
    k = X.shape[1]
    if k < 2 or len(X) < 5:
        return np.nan, len(X)
    tot = X.sum(axis=1).var(ddof=1)
    if tot <= 0:
        return np.nan, len(X)
    return float(k / (k - 1) * (1 - X.var(ddof=1).sum() / tot)), len(X)


def run(metrics: pd.DataFrame, firms: pd.DataFrame | None, cfg: dict, out_dir: Path | None = None,
        params: dict | None = None) -> dict:
    res = build(metrics, firms, cfg, out_dir=None, params=params)
    allz = res["all_schemes"]
    allz = allz[allz.scope == "all"]
    d = cfg["default_scheme"]
    base = allz[allz.scheme == d]
    rows = []
    for s in res["schemes"]:
        if s != d:
            rows.append(compare(base, allz[allz.scheme == s], s, "weight scheme"))

    zcols = [c for c in base.columns if c.startswith("z_")]
    Z = base[zcols].rename(columns=lambda c: c[2:])
    dw = res["schemes"][d]
    for comp, w in dw.items():
        if w and comp in Z.columns:
            loo = {**dw, comp: 0.0}
            c = composite(Z, loo, cfg, res["method"])
            rows.append(compare(base, pd.concat([base[["firm_id", "quarter"]], c], axis=1),
                                f"drop {comp}", "leave one out"))
    for meth in ["baseline_minmax", "pooled_z"]:
        if meth != res["method"]:
            alt = build(metrics, firms, cfg, out_dir=None, method=meth,
                        params=res["params"] if meth != "pooled_z" else None)
            rows.append(compare(base, alt["index"], meth, "normalization"))
    sens = pd.DataFrame(rows)

    core = [c for c, w in dw.items() if w and c in Z.columns]
    alpha, n_alpha = cronbach_alpha(Z[core])
    corr = Z[[c for c in Z.columns]].corr(min_periods=10).round(2)
    bq = set(baseline_quarters(metrics, cfg))
    diag = {
        "default_scheme": d, "weights": res["schemes"],
        "normalization": res["method"], "baseline_status": res["params_status"],
        "cronbach_alpha_core_components": None if np.isnan(alpha) else round(alpha, 3),
        "alpha_complete_rows": n_alpha,
        "component_availability": {c: round(float(Z[c].notna().mean()), 3) for c in Z.columns},
        "share_firm_quarters_scored": round(float(base["index"].notna().mean()), 3),
        "share_low_coverage": round(float((base["flag"] == "low_coverage").mean()), 3),
        "baseline_mean_index": round(float(base.loc[base.quarter.isin(bq), "index"].mean()), 2)
        if base.quarter.isin(bq).any() else None,
        "latest_quarter": base.quarter.max(),
        "latest_mean_index": round(float(base.loc[base.quarter == base.quarter.max(), "index"].mean()), 2),
    }
    if out_dir is not None:
        write_csv(sens, out_dir / "sensitivity.csv")
        corr.to_csv(out_dir / "component_correlations.csv")
        (out_dir / "diagnostics.json").write_text(json.dumps(diag, indent=1, default=str))
    return {"sensitivity": sens, "correlations": corr, "diagnostics": diag}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--metrics", required=True)
    ap.add_argument("--firms")
    ap.add_argument("--config")
    ap.add_argument("--out-dir", default="out")
    ap.add_argument("--min-coverage", type=float)
    ap.add_argument("--baseline-first-n", type=int)
    a = ap.parse_args(argv)
    cfg = load_config(a.config)
    if a.min_coverage is not None:
        cfg["min_coverage"] = a.min_coverage
    if a.baseline_first_n:
        cfg["baseline"]["mode"], cfg["baseline"]["first_n"] = "first_n", a.baseline_first_n
    out = Path(a.out_dir)
    pf = out / cfg["baseline"]["params_file"]
    params = json.loads(pf.read_text())["params"] if pf.exists() else None  # use the frozen baseline
    r = run(pd.read_csv(a.metrics), pd.read_csv(a.firms) if a.firms else None, cfg, out, params)
    pd.set_option("display.width", 200)
    print(r["sensitivity"].to_string(index=False))
    print(json.dumps({k: r["diagnostics"][k] for k in ["cronbach_alpha_core_components", "share_low_coverage"]}))


if __name__ == "__main__":
    main()
