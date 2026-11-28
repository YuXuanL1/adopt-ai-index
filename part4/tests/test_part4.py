"""Tests for Part 4. Run: python -m pytest -q tests"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import p4_backfill_edgar as bf  # noqa: E402
import p4_metrics as pm  # noqa: E402
from p4_common import load_config, qi, qs, quarter_of  # noqa: E402
from p4_index import build, composite  # noqa: E402
from p4_synthetic import generate  # noqa: E402


@pytest.fixture(scope="module")
def cfg():
    return load_config()


@pytest.fixture(scope="module")
def synth():
    return generate(seed=11)


def metrics_from(p, l, d, cfg, last, start="2021Q1"):
    lp = Path("/tmp/_p4_labels.csv"); l.to_csv(lp, index=False)
    pp = Path("/tmp/_p4_pass.csv"); p.to_csv(pp, index=False)
    dp = Path("/tmp/_p4_docs.csv"); d.to_csv(dp, index=False)
    P = pm.load_passages(pp, lp)
    D, src = pm.load_documents(dp, P)
    pm.assign_quarters(P, D, cfg["time"]["date_basis"])
    return pm.compute_metrics(P, D, cfg, last, start, src)[0]


# ---------------------------------------------------------------- basics
def test_quarters():
    assert qs(qi("2024Q4") + 1) == "2025Q1"
    assert quarter_of("2026-11-03") == "2026Q4"
    assert qi("2025Q1") - qi("2024Q1") == 4


def test_dedupe_only_within_window(cfg):
    # 2024 10-K passage A; 2025 10-K reprints it (dup_of=A). In a window containing only the 2025 10-K
    # the reprint must count; in a window containing both, it must not be double counted.
    p = pd.DataFrame([
        {"passage_id": "A", "firm_id": "f", "form": "10-K", "filing_date": "2024-02-15", "file": "a", "accession": "1",
         "n_strong": 1, "dup_of": None, "category": "C12"},
        {"passage_id": "B", "firm_id": "f", "form": "10-K", "filing_date": "2025-02-15", "file": "b", "accession": "2",
         "n_strong": 1, "dup_of": "A", "category": None},
    ])
    d = pd.DataFrame([{"firm_id": "f", "form": "10-K", "filing_date": x, "file": f, "accession": a, "n_chars": 100000}
                      for x, f, a in [("2024-02-15", "a", "1"), ("2025-02-15", "b", "2")]])
    p.to_csv("/tmp/_dd_p.csv", index=False); d.to_csv("/tmp/_dd_d.csv", index=False)
    P = pm.load_passages("/tmp/_dd_p.csv"); D, src = pm.load_documents("/tmp/_dd_d.csv", P)
    assert P.set_index("passage_id").loc["B", "category"] == "C12"  # reprint inherits the label
    pm.assign_quarters(P, D, "filing")
    c2 = {**cfg, "time": {**cfg["time"], "window_quarters": 8}}
    m, _ = pm.compute_metrics(P, D, c2, "2025Q4", "2024Q1", src)
    row = m[m.quarter == "2025Q4"].iloc[0]
    assert row.n_passages == 2 and row.n_unique == 1
    m4, _ = pm.compute_metrics(P, D, cfg, "2025Q4", "2025Q1", src)
    assert m4[m4.quarter == "2025Q4"].iloc[0].n_unique == 1  # only the reprint is in this window -> counted


def test_zero_hit_documents_lower_density(cfg):
    p = pd.DataFrame([{"passage_id": "A", "firm_id": "f", "form": "10-Q", "filing_date": "2025-05-01", "file": "q1",
                       "accession": "1", "n_strong": 2, "char_start": 50000, "position_pct": 10.0}])
    d = pd.DataFrame([{"firm_id": "f", "form": "10-Q", "filing_date": x, "file": f, "accession": a, "n_chars": 500000}
                      for x, f, a in [("2025-05-01", "q1", "1"), ("2025-08-01", "q2", "2"), ("2025-11-01", "q3", "3")]])
    p.to_csv("/tmp/_z_p.csv", index=False); d.to_csv("/tmp/_z_d.csv", index=False)
    P = pm.load_passages("/tmp/_z_p.csv")
    D, s = pm.load_documents("/tmp/_z_d.csv", P)
    De, se = pm.load_documents(None, P)
    for X in (D, De):
        pm.assign_quarters(P, X, "filing")
    with_manifest = pm.compute_metrics(P, D, cfg, "2025Q4", "2025Q1", s)[0].iloc[-1]["density_10-Q"]
    estimated = pm.compute_metrics(P, De, cfg, "2025Q4", "2025Q1", se)[0].iloc[-1]["density_10-Q"]
    assert with_manifest == pytest.approx(2 / 1_500_000 * 1e5)
    assert estimated == pytest.approx(3 * with_manifest)  # zero-hit 10-Qs invisible -> overstated


# ---------------------------------------------------------------- index
def test_coverage_reweighting(cfg):
    z = pd.DataFrame({"a": [1.0, 1.0], "b": [3.0, np.nan], "c": [np.nan, np.nan]})
    c = composite(z, {"a": 1, "b": 1, "c": 1}, {**cfg, "min_coverage": 0.5}, "baseline_z")
    assert c.composite.tolist() == [2.0, 1.0]
    assert c.coverage.tolist() == [pytest.approx(0.667, abs=1e-3), pytest.approx(0.333, abs=1e-3)]
    assert np.isnan(c["index"].iloc[1]) and c["index"].iloc[0] == 120


def test_baseline_centred_and_trend(cfg, synth):
    p, l, d, f = synth
    m = metrics_from(p, l, d, cfg, "2026Q3")
    r = build(m, f, cfg)
    idx = r["index"]
    base = idx[idx.quarter.isin(["2021Q4", "2022Q1", "2022Q2", "2022Q3", "2022Q4"])]["index"].mean()
    assert abs(base - 100) < 3
    assert idx[idx.quarter == "2026Q3"]["index"].mean() > base + 10  # synthetic ramp is recovered


def test_history_unchanged_after_refresh(cfg, synth, tmp_path):
    p, l, d, f = synth
    cut = "2025-12-31"
    m1 = metrics_from(p[p.filing_date <= cut], l, d[d.filing_date <= cut], cfg, "2025Q4")
    r1 = build(m1, f, cfg, out_dir=tmp_path)
    m2 = metrics_from(p, l, d, cfg, "2026Q3")
    r2 = build(m2, f, cfg, out_dir=tmp_path)  # reuses frozen baseline
    assert r2["params_status"].startswith("frozen")
    j = r1["index"].merge(r2["index"], on=["firm_id", "quarter"])
    assert len(j) > 200
    assert np.allclose(j.index_x, j.index_y, equal_nan=True)


def test_pooled_z_would_rewrite_history(cfg, synth):
    p, l, d, f = synth
    cut = "2025-12-31"
    m1 = metrics_from(p[p.filing_date <= cut], l, d[d.filing_date <= cut], cfg, "2025Q4")
    m2 = metrics_from(p, l, d, cfg, "2026Q3")
    a = build(m1, f, cfg, method="pooled_z")["index"]
    b = build(m2, f, cfg, method="pooled_z")["index"]
    j = a.merge(b, on=["firm_id", "quarter"]).dropna(subset=["index_x", "index_y"])
    assert not np.allclose(j.index_x, j.index_y)  # why the baseline is frozen


def test_sector_scopes_and_peers(cfg, synth):
    p, l, d, f = synth
    r = build(metrics_from(p, l, d, cfg, "2026Q3"), f, cfg)
    bs = r["index_by_sector"]
    # a multi-tagged firm is scored in each of its sectors
    assert set(bs[bs.firm_id == "syn_am1"].sector) == {"asset_mgmt", "retirement"}
    assert {"all", "retirement", "bank"} <= set(r["peer_groups"].sector)


# ---------------------------------------------------------------- backfill (offline fixture)
class FakeFetch:
    def __init__(self):
        self.calls = []

    def get_json(self, url):
        self.calls.append(url)
        if url.endswith("CIK0000000001.json"):
            return {"filings": {"recent": {
                "accessionNumber": ["a1", "a2", "a3", "a4"], "filingDate": ["2026-02-13", "2026-04-14", "2026-05-20", "2019-01-01"],
                "reportDate": ["2025-12-31", "2026-04-14", "2026-05-20", ""], "form": ["10-K", "8-K", "8-K", "10-K"],
                "primaryDocument": ["k.htm", "e.htm", "o.htm", "old.htm"], "items": ["", "2.02,9.01", "5.07", ""]},
                "files": [{"name": "CIK0000000001-submissions-001.json", "filingFrom": "2020-01-01", "filingTo": "2023-12-31"}]}}
        if url.endswith("submissions-001.json"):
            return {"accessionNumber": ["b1"], "filingDate": ["2021-02-20"], "reportDate": ["2020-12-31"],
                    "form": ["10-K"], "primaryDocument": ["k20.htm"], "items": [""]}
        raise AssertionError(url)


def test_list_filings_paging_and_8k_filter():
    f = bf.list_filings(1, FakeFetch(), "2020-10-01", "2026-12-31", ["10-K", "8-K"], ["2.02"])
    assert set(f.accession) == {"a1", "a2", "b1"}  # 5.07 8-K and pre-start 10-K dropped, old page included


def test_coverage_report():
    man = pd.DataFrame({"firm_id": ["x"] * 3, "form": ["10-K"] * 3,
                        "filing_date": ["2021-02-15", "2022-02-15", "2023-02-15"]})
    firms = pd.DataFrame({"firm_id": ["x", "y"], "sectors": ["bank", "retirement"]})
    c = bf.coverage_report(man, firms, 4, "2023Q4").set_index("firm_id")
    assert c.loc["x", "scoreable_quarters"] == 9 and c.loc["x", "meets_target"]
    assert c.loc["y", "scoreable_quarters"] == 0 and c.loc["y", "target"] == 12


# ---------------------------------------------------------------- Part 1 import
def test_import_part1_manifest(tmp_path):
    import p4_import_part1 as imp
    assert imp.file_role("8-K", "a1q26erfexhibit991narrative.htm") == "ex99_1_release"
    assert imp.file_role("8-K", "a1q26erfex992supplement.htm") == "ex99_2_supplement"
    assert imp.file_role("8-K", "jpm-20260414.htm") == "cover"
    raw = tmp_path / "raw" / "0000000001-26-000002"
    raw.mkdir(parents=True)
    (raw / "q2.htm").write_text("<html><body>" + "word " * 2000 + "</body></html>")  # 10,000 chars of text
    (tmp_path / "raw" / "q1.htm").write_text("<p>" + "x" * 5000 + "</p>")
    man = pd.DataFrame({"firm_id": ["f"] * 3, "firm_name": ["F"] * 3, "cik": [1] * 3, "period": ["2026Q1", "2026Q2", "2026Q3"],
                        "form": ["10-Q"] * 3, "filing_date": ["2026-05-01", "2026-08-01", "2026-11-01"],
                        "report_date": ["2026-03-31", "2026-06-30", "2026-09-30"],
                        "accession": ["0000000001-26-000001", "0000000001-26-000002", "0000000001-26-000003"],
                        "files": ["q1.htm", "q2.htm", "q3.htm"], "index_url": [""] * 3})
    pas = pd.DataFrame({"accession": ["0000000001-26-000001"], "file": ["q1.htm"], "char_start": [2000], "position_pct": [20.0]})
    d = imp.convert_manifest(man, pas, tmp_path / "raw").set_index("file")
    assert d.loc["q1.htm", "length_source"] == "part2_positions" and d.loc["q1.htm", "n_chars"] == 10000
    # measured 9,999 chars, scaled by the q1 ratio (10000 / 5000 = 2)
    assert d.loc["q2.htm", "length_source"] == "raw_measured"
    assert d.loc["q2.htm", "n_chars"] == pytest.approx(2 * 9999, rel=0.01)
    assert d.loc["q3.htm", "length_source"] == "imputed_same_form"
