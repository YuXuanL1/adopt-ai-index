"""Official Part 4 run on the agent's labels (TP3 scope: 10-K, FY2021-FY2025).

Runs metrics -> index (frozen FY2021-22 baseline) -> sensitivity -> appendix tables ->
mentions-only vs use-weighted comparison -> dashboard_data.json, all into --out-dir.

Usage (from the repo root, where agent/ and outputs/ live):
  python part4/src/p4_from_agent.py --root . --out-dir part4/out_10k
  python part4/src/p4_from_agent.py --root . --out-dir part4/out_10k_off --guardrails off   # comparison run
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import p4_appendix  # noqa: E402
import p4_dashboard_export  # noqa: E402
import p4_metrics  # noqa: E402
import p4_sensitivity  # noqa: E402
from p4_agent_inputs import load_agent_outputs  # noqa: E402
from p4_common import ROOT as P4_ROOT, load_config, split_sectors, write_csv  # noqa: E402
from p4_client_index import METHOD, build_client_index, compare_rankings, load_investments  # noqa: E402
from p4_index import build  # noqa: E402

CONFIG_10K = P4_ROOT / "config" / "index_config_10k.yaml"


def firms_frame(root: Path, docs: pd.DataFrame) -> pd.DataFrame:
    """Sector tags: Person A's data/firms.csv (final_sectors/sectors), else part4/data/firms.csv."""
    for path in [root / "data" / "firms.csv", P4_ROOT / "data" / "firms.csv"]:
        if path.exists():
            f = pd.read_csv(path)
            col = next((c for c in ["final_sectors", "sectors"] if c in f.columns), None)
            if col and "firm_id" in f.columns:
                name = next((c for c in ["firm_name", "name"] if c in f.columns), None)
                out = pd.DataFrame({"firm_id": f.firm_id, "sectors": f[col],
                                    "firm_name": f[name] if name else f.firm_id})
                out = out[out.firm_id.isin(set(docs.firm_id))]
                if len(out):
                    return out
    return pd.DataFrame({"firm_id": sorted(set(docs.firm_id)), "sectors": "", "firm_name": sorted(set(docs.firm_id))})


def prepare(root: Path, cfg: dict, guardrails: str = "on", labels_csv=None):
    pas, lab, docs = load_agent_outputs(root, guardrails, labels_csv)
    p = p4_metrics.load_passages(pas, lab)
    d = docs.copy()
    d["form_key"] = d["form"].map(p4_metrics.form_key)
    d["doc_key"] = p4_metrics._doc_key(d)
    p4_metrics.assign_quarters(p, d, cfg["time"]["date_basis"])
    m, ev = p4_metrics.compute_metrics(p, d, cfg, cfg["time"]["last_quarter"], "2021Q1",
                                       "text" if d.n_chars.notna().all() else "partial")
    names = docs.drop_duplicates("firm_id").set_index("firm_id")["firm_name"]
    return p, d, m, ev, names


def mentions_vs_use(res: dict) -> pd.DataFrame:
    a = res["all_schemes"]
    a = a[a.scope == "all"]
    w = a.pivot_table(index=["firm_id", "quarter"], columns="scheme", values="index").reset_index()
    w["fiscal_year"] = w.quarter.str[:4].astype(int)
    cols = {"mentions_only": "mentions_only_index", "equal": "use_weighted_index"}
    w = w.rename(columns=cols)
    for c in cols.values():  # tiny panels can leave a scheme empty: keep the column, as NaN
        if c not in w.columns:
            w[c] = float("nan")
    keep = ["firm_id", "fiscal_year"] + list(cols.values())
    return w[keep].sort_values(["firm_id", "fiscal_year"])


def is_stand_in(root: Path, labels_csv=None) -> bool:
    path = Path(labels_csv) if labels_csv else root / "outputs" / "agent" / "agent_labels.csv"
    if not path.exists():
        return True
    lab = pd.read_csv(path)
    return ("model" in lab.columns and lab.model.astype(str).str.contains("stand-in|mock", case=False).any()) or \
        ("category" in lab.columns and lab.category.astype(str).eq("UNCATEGORIZED").any())


def run(root: Path, out: Path, guardrails="on", rebaseline=False, labels_csv=None, passages_for_export=None):
    cfg = load_config(CONFIG_10K)
    stand_in = is_stand_in(root, labels_csv)
    if stand_in:
        # Stand-in (keyword) labels: build everything, but never freeze a baseline from them.
        rebaseline = True
        out.mkdir(parents=True, exist_ok=True)
        (out / "STAND_IN_LABELS_NOT_RESULTS.txt").write_text(
            "These outputs use stand-in (keyword) or MOCK labels, not the real LLM classifier. Do not report them.\n"
            "The baseline is re-fitted on every run until real labels exist.\n")
    elif (out / "STAND_IN_LABELS_NOT_RESULTS.txt").exists():
        (out / "STAND_IN_LABELS_NOT_RESULTS.txt").unlink()
        rebaseline = True  # first run on real labels: fit and freeze a fresh baseline
    p, d, m, ev, names = prepare(root, cfg, guardrails, labels_csv)
    firms = firms_frame(root, d)
    write_csv(m, out / "firm_year_metrics.csv")
    write_csv(ev, out / "evidence_map.csv")
    res = build(m, firms, cfg, out, rebaseline)
    sens = p4_sensitivity.run(m, firms, cfg, out, res["params"])
    p4_appendix.write_appendix(out, cfg, [str(root / "outputs/agent/agent_labels.csv"),
                                          str(root / "outputs/agent/ai_passages.csv"),
                                          str(root / "outputs/part1/tenk_manifest.csv")])
    # ---- PRIMARY: Person C's client-informed index (0-100) ----
    ci = build_client_index(p, d, firms, cfg, load_investments(root, cfg))
    cx = ci["index"]
    write_csv(cx, out / "firm_quarter_index.csv")          # spec section 8 file name
    write_csv(ci["evidence"], out / "evidence_library.csv")
    write_csv(ci["coverage"], out / "source_coverage.csv")
    write_csv(ci["peers"], out / "peer_averages.csv")
    # peer-relative alternative = the baseline z-score index above
    z = mentions_vs_use(res).rename(columns={"use_weighted_index": "peer_relative_z_index",
                                             "mentions_only_index": "peer_relative_mentions_z"})
    cx = cx.merge(z, on=["firm_id", "fiscal_year"], how="left")
    sens_c = pd.DataFrame([compare_rankings(cx, cx.equal_weight_index, "equal-weight index (20% each)"),
                           compare_rankings(cx, cx.client_informed_index_peer_minmax, "peer min-max normalization (spec s.10)"),
                           compare_rankings(cx, cx.peer_relative_z_index, "peer-relative z-score index (baseline FY2021-22)"),
                           compare_rankings(cx, cx.mention_score_all_ai, "mentions only (all AI sentences)")])
    write_csv(sens_c, out / "client_index_sensitivity.csv")
    mv = cx[["firm_id", "fiscal_year", "source_coverage_status", "mention_score_all_ai", "client_informed_index",
             "equal_weight_index", "peer_relative_z_index", "peer_relative_mentions_z"]].copy()
    write_csv(mv, out / "mentions_vs_use.csv")
    # dashboard export reads <out>/latest; mirror the files there
    latest = out / "latest"
    latest.mkdir(parents=True, exist_ok=True)
    for f in ["index_firm_quarter.csv", "peer_groups.csv", "index_firm_sector_quarter.csv", "evidence_map.csv"]:
        (latest / f).write_bytes((out / f).read_bytes())
    m.to_csv(latest / "firm_quarter_metrics.csv", index=False)
    pex = latest / "_passages_for_export.csv"
    p.assign(text=p.get("focus_text", p.get("text"))).to_csv(pex, index=False)
    data = p4_dashboard_export.export(latest, pex)
    data["meta"]["scope"] = "10-K only, FY2021-FY2025; one score per fiscal year"
    data["meta"]["window"] = "one fiscal year = that year's 10-K ('quarter' field YYYYQ4 = fiscal year YYYY)"
    data["meta"]["index_scale"] = "100 = FY2021-22 average of all firms; index = 100 + 10 x mean z (full-sample SDs)"
    data["meta"]["labels"] = "STAND-IN keyword rules - not results" if stand_in else "agent (LLM) labels, verified quotes only"
    data["mentions_vs_use"] = json.loads(mv.to_json(orient="records"))
    data["meta"]["primary_index"] = "client_informed_index. " + METHOD
    data["client_index"] = json.loads(ci["index"].to_json(orient="records"))
    data["client_peer_averages"] = json.loads(ci["peers"].to_json(orient="records"))
    data["evidence_library"] = json.loads(ci["evidence"].head(400).to_json(orient="records"))
    (out / "dashboard_data.json").write_text(json.dumps(data, indent=1, ensure_ascii=False, allow_nan=False))
    pex.unlink()
    return res, sens, mv, m, ci, sens_c


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".", help="repo root containing outputs/agent and outputs/part1")
    ap.add_argument("--out-dir", default="part4/out_10k")
    ap.add_argument("--guardrails", default="on", choices=["on", "off"])
    ap.add_argument("--rebaseline", action="store_true")
    a = ap.parse_args(argv)
    res, sens, mv, m, ci, sens_c = run(Path(a.root), Path(a.out_dir), a.guardrails, a.rebaseline)
    pd.set_option("display.width", 200)
    t = ci["index"].pivot(index="firm_id", columns="quarter", values="client_informed_index")
    print("Client-informed index (Part 3 spec, 0-100):")
    print(t.round(1).to_string())
    print("\nRanking sensitivity vs the client-informed index:")
    print(sens_c.to_string(index=False))
    if is_stand_in(Path(a.root)):
        print("\n*** STAND-IN LABELS: pipeline test only, not results ***")
    print(f"\nbaseline: {res['params_status']}; labelled share: "
          f"{m['label_coverage'].mean():.0%}; outputs -> {a.out_dir}")


if __name__ == "__main__":
    main()
