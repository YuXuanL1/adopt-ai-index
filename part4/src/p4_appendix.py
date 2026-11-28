"""Part 4, step 4: write the numeric tables of the methodology appendix from a run's outputs.

The prose of the appendix explains WHY; this file records WHAT was actually run (settings,
baseline parameters, weights, diagnostics, sensitivity, coverage, input file hashes), so a reader
can reproduce the index exactly. Regenerated on every refresh.

Usage: python src/p4_appendix.py --out-dir out [--inputs passages.csv labels.csv ...]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from p4_common import load_config  # noqa: E402


def md_table(df: pd.DataFrame, floatfmt="{:.3g}") -> str:
    df = df.copy()
    for c in df.columns:
        if pd.api.types.is_float_dtype(df[c]):
            df[c] = df[c].map(lambda v: "" if pd.isna(v) else floatfmt.format(v))
    df = df.fillna("").astype(str)
    head = "| " + " | ".join(df.columns) + " |\n|" + "---|" * len(df.columns) + "\n"
    return head + "".join("| " + " | ".join(r) + " |\n" for r in df.values)


def sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


def write_appendix(out_dir: Path, cfg: dict, inputs: list[str] | None = None) -> Path:
    out_dir = Path(out_dir)
    diag = json.loads((out_dir / "diagnostics.json").read_text()) if (out_dir / "diagnostics.json").exists() else {}
    params = json.loads((out_dir / cfg["baseline"]["params_file"]).read_text())
    idx = pd.read_csv(out_dir / "index_firm_quarter.csv")
    L = [f"# Methodology appendix - generated tables\n",
         f"*Generated {dt.date.today().isoformat()} by src/p4_appendix.py. Do not edit by hand; re-run the pipeline.*\n"]

    t, b, n = cfg["time"], cfg["baseline"], cfg["normalization"]
    L.append("## A1. Settings\n")
    L.append(md_table(pd.DataFrame([
        ["Unit of analysis", "firm x sector x quarter (plus a cross-sector 'all' score per firm x quarter)"],
        ["Date basis", f"{t['date_basis']} (quarter a document became public)" if t["date_basis"] == "filing" else t["date_basis"]],
        ["Window", f"trailing {t['window_quarters']} quarters"],
        ["Baseline", f"{b['start']}-{b['end']}" if b["mode"] == "fixed" else f"first {b['first_n']} scored quarters per scope"],
        ["Baseline frozen on", params.get("frozen_on")], ["Baseline config hash", params.get("config_hash")],
        ["Normalization", f"{n['method']}, |z| clipped at {n['clip']}, SD floor {n.get('sd_floor_ratio')} x full-sample SD, "
                          f"sectors with < {n['min_obs']} baseline obs borrow the all-firm baseline"],
        ["Scale", f"index = {cfg['scale']['center']} + {cfg['scale']['spread']} x composite z"],
        ["Missing components", f"weights re-normalized over available components; no score if coverage < {cfg['min_coverage']}"],
        ["Default weights", cfg["default_scheme"]],
    ], columns=["Setting", "Value"])))

    L.append("\n## A2. Components\n")
    L.append(md_table(pd.DataFrame([[k, ", ".join(v["metrics"]), v.get("direction", 1), v.get("what", "")]
                                    for k, v in cfg["components"].items()],
                                   columns=["Component", "Metric column(s)", "Direction", "Definition"])))

    w = json.loads((out_dir / "weights_used.json").read_text())
    L.append("\n## A3. Weight schemes (as run; PCA weights are estimated)\n")
    L.append(md_table(pd.DataFrame(w).T.reset_index().rename(columns={"index": "scheme"}), "{:.2f}"))

    L.append("\n## A4. Baseline parameters - scope 'all'\n")
    pa = params["params"]["all"]
    L.append(f"Baseline quarters used: {pa.get('baseline_quarters')}\n\n")
    L.append(md_table(pd.DataFrame([{"metric": m, "n": r["n"], "mean": r["mean"], "sd": r["sd"],
                                     "full_sd": r.get("full_sd"), "note": r["note"]}
                                    for m, r in pa["metrics"].items()])))
    notes = {s: {m: r["note"] for m, r in v["metrics"].items() if r["note"] != "ok"}
             for s, v in params["params"].items() if s != "all"}
    notes = {s: v for s, v in notes.items() if v}
    if notes:
        L.append("\nSector scopes with fallbacks: " + "; ".join(f"**{s}**: " + ", ".join(f"{m} ({k})" for m, k in v.items())
                                                                  for s, v in notes.items()) + "\n")

    if diag:
        L.append("\n## A5. Diagnostics\n")
        L.append(md_table(pd.DataFrame([
            ["Cronbach's alpha (core components)", diag.get("cronbach_alpha_core_components"), f"{diag.get('alpha_complete_rows')} complete firm-quarters"],
            ["Firm-quarters scored", diag.get("share_firm_quarters_scored"), ""],
            ["Firm-quarters below coverage threshold", diag.get("share_low_coverage"), ""],
            ["Mean index, baseline quarters", diag.get("baseline_mean_index"), "should be close to 100"],
            [f"Mean index, {diag.get('latest_quarter')}", diag.get("latest_mean_index"), ""],
        ], columns=["Check", "Value", "Note"])))
        L.append("\nComponent availability (share of firm-quarters): "
                 + ", ".join(f"{k} {v:.0%}" for k, v in diag.get("component_availability", {}).items()) + "\n")
    if (out_dir / "component_correlations.csv").exists():
        L.append("\n## A6. Component correlations (pairwise, all firm-quarters)\n")
        L.append(md_table(pd.read_csv(out_dir / "component_correlations.csv").rename(columns={"Unnamed: 0": ""}), "{:.2f}"))
    if (out_dir / "sensitivity.csv").exists():
        L.append("\n## A7. Sensitivity of the index to design choices (vs. default)\n")
        L.append(md_table(pd.read_csv(out_dir / "sensitivity.csv")))

    L.append("\n## A8. Coverage by firm\n")
    cov = idx.groupby(["firm_id"]).agg(first_quarter=("quarter", "min"), last_quarter=("quarter", "max"),
                                       quarters=("quarter", "count"), scored=("index", "count"),
                                       mean_coverage=("coverage", "mean")).reset_index()
    L.append(md_table(cov, "{:.2f}"))

    if inputs:
        L.append("\n## A9. Input files (for exact reproduction)\n")
        L.append(md_table(pd.DataFrame([[Path(p).name, sha(p)] for p in inputs if Path(p).exists()],
                                       columns=["File", "SHA-256 (first 16)"])))
    path = out_dir / "methodology_appendix_tables.md"
    path.write_text("\n".join(L))
    return path


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="out")
    ap.add_argument("--config")
    ap.add_argument("--inputs", nargs="*")
    a = ap.parse_args(argv)
    print(write_appendix(Path(a.out_dir), load_config(a.config), a.inputs))


if __name__ == "__main__":
    main()
