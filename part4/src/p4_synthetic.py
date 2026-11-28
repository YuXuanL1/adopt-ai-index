"""Generate a FAKE multi-firm dataset shaped exactly like the Part 2 passages file.

For testing Part 4 only. Firms are fictional ("Synth ..."); nothing here is evidence about any real firm.
It writes passages.csv, passage_labels.csv, documents.csv and firms.csv with:
  * 2021Q1-2026Q3 filings for public firms (10-K, 10-Q, 8-K, DEF 14A, ARS) and
    private firms (press releases + Form ADV only), including documents with ZERO AI hits;
  * AI adoption that is flat before 2023 and ramps afterwards at a firm-specific speed;
  * reprinted passages (dup_of) and ~10% unlabelled passages.

Usage: python src/p4_synthetic.py --out-dir example_outputs/synthetic/input --seed 7
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from p4_common import write_csv  # noqa: E402

FIRMS = [  # id, name, sectors, public, speed (adoption ramp), start level
    ("syn_bank1", "Synth Bank One", "bank;broker_wealth;asset_mgmt", True, 1.0, 0.15),
    ("syn_bank2", "Synth Bank Two", "bank", True, 0.7, 0.10),
    ("syn_bank3", "Synth Regional Bank", "bank", True, 0.35, 0.05),
    ("syn_bank4", "Synth Commerce Bank", "bank", True, 0.5, 0.08),
    ("syn_am1", "Synth Asset Mgmt", "asset_mgmt;retirement", True, 0.8, 0.12),
    ("syn_am2", "Synth Investors", "asset_mgmt", True, 0.45, 0.06),
    ("syn_am3", "Synth Custody", "asset_mgmt;bank", True, 0.6, 0.10),
    ("syn_ret1", "Synth Retirement Co", "retirement;insurance", True, 0.55, 0.05),
    ("syn_ret2", "Synth Plan Services", "retirement", True, 0.4, 0.04),
    ("syn_ret3", "Synth Mutual (private)", "retirement;asset_mgmt", False, 0.75, 0.10),
    ("syn_ret4", "Synth Recordkeeper (private)", "retirement", False, 0.3, 0.03),
    ("syn_ret5", "Synth Benefits Tech", "retirement;fintech", True, 0.9, 0.12),
    ("syn_ins1", "Synth Life", "insurance;retirement", True, 0.4, 0.05),
    ("syn_ins2", "Synth Mutual Life", "insurance", True, 0.3, 0.04),
    ("syn_bw1", "Synth Brokerage", "broker_wealth", True, 0.7, 0.10),
    ("syn_fin1", "Synth Robo (private)", "fintech;broker_wealth", False, 1.0, 0.30),
]
FORMS_PUBLIC = [  # form, month, day, chars, base AI passages
    ("8-K", 1, 15, 25_000, 0.3), ("10-K", 2, 15, 1_200_000, 3.0), ("ARS", 4, 5, 1_300_000, 6.0),
    ("DEF 14A", 4, 5, 400_000, 2.0), ("8-K", 4, 15, 25_000, 0.3), ("10-Q", 5, 3, 600_000, 0.6),
    ("8-K", 7, 15, 25_000, 0.3), ("10-Q", 8, 3, 600_000, 0.6), ("8-K", 10, 15, 25_000, 0.3),
    ("10-Q", 11, 3, 600_000, 0.6),
]
FORMS_PRIVATE = [("PR", 2, 10, 8_000, 0.5), ("ADV", 3, 30, 150_000, 1.0), ("PR", 5, 10, 8_000, 0.5),
                 ("PR", 8, 10, 8_000, 0.5), ("PR", 11, 10, 8_000, 0.5)]
USE = [f"C{i:02d}" for i in range(1, 11)]


def adoption(year, month, speed, start):
    t = (year - 2023) + (month - 1) / 12  # years since start of 2023
    return float(np.clip(start + (speed * 0.35 * max(t, 0) if t > 0 else 0), 0, 1))


def generate(seed=7, end="2026-09-30"):
    rng = np.random.default_rng(seed)
    end = pd.Timestamp(end)
    docs, pas, labs = [], [], []
    for fid, name, sectors, public, speed, start in FIRMS:
        order = list(rng.permutation(USE))
        last_rf = []  # last 10-K risk-factor passages, reprinted next year
        for year in range(2021, 2027):
            for form, mo, day, chars, base in (FORMS_PUBLIC if public else FORMS_PRIVATE):
                fd = pd.Timestamp(year, mo, day)
                if fd > end:
                    continue
                acc = f"SYN-{fid}-{year}{mo:02d}{day:02d}-{form.replace(' ', '')}"
                file = f"{fid}-{year}{mo:02d}-{form.replace(' ', '').lower()}.htm"
                docs.append({"firm_id": fid, "accession": acc, "file": file, "form": form,
                             "filing_date": fd.date().isoformat(), "n_chars": int(chars * rng.uniform(0.9, 1.1))})
                a = adoption(year, mo, speed, start)
                n = rng.poisson(base * (0.15 + 2.5 * a))
                new_rf = []
                if form == "10-K" and last_rf:
                    for orig in last_rf:  # boilerplate risk factor carried over
                        pid = f"{acc}-{len(pas)}"
                        pas.append(_p(pid, fid, name, sectors, form, acc, fd, file, rng, dup_of=orig))
                        new_rf.append(orig)
                for _ in range(n):
                    pid = f"{acc}-{len(pas)}"
                    pas.append(_p(pid, fid, name, sectors, form, acc, fd, file, rng))
                    r = rng.random()
                    if r < 0.08:
                        cat = "C00"
                    elif r < 0.08 + (0.10 + 0.6 * a):
                        k = max(1, int(np.ceil(1 + 9 * a)))
                        cat = order[rng.integers(0, k)]
                    else:
                        cat = "C12" if form in ("10-K", "10-Q") and rng.random() < 0.7 else "C11"
                    if form == "10-K" and cat == "C12":
                        new_rf.append(pid)
                    if rng.random() < 0.9:  # ~10% left unlabelled
                        labs.append({"passage_id": pid, "category": cat,
                                     "specificity": int(np.clip(round(1.3 + 3.2 * a + rng.normal(0, 0.7)), 1, 5)),
                                     "framing": "deployed" if rng.random() < 0.15 + 0.75 * a else "planned",
                                     "tone": round(float(np.clip(rng.normal(0.25 * a - 0.15 * (cat == 'C12'), 0.3), -1, 1)), 2),
                                     "coder": "synthetic"})
                if form == "10-K":
                    last_rf = new_rf[-3:]
    firms = pd.DataFrame([{"firm_id": f, "firm_name": n, "sectors": s, "public": p, "ticker": "", "cik": ""}
                          for f, n, s, p, *_ in FIRMS])
    return pd.DataFrame(pas), pd.DataFrame(labs), pd.DataFrame(docs), firms


def _p(pid, fid, name, sectors, form, acc, fd, file, rng, dup_of=None):
    return {"passage_id": pid, "firm_id": fid, "firm_name": name, "sectors": sectors, "form": form,
            "accession": acc, "filing_date": fd.date().isoformat(), "file": file, "fiscal_year": fd.year,
            "n_strong": 1 + rng.poisson(1.0), "n_weak": 0, "dup_of": dup_of,
            "text": "[synthetic passage - no text]"}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="example_outputs/synthetic/input")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--end", default="2026-09-30")
    a = ap.parse_args(argv)
    p, l, d, f = generate(a.seed, a.end)
    out = Path(a.out_dir)
    for df, name in [(p, "passages.csv"), (l, "passage_labels.csv"), (d, "documents.csv"), (f, "firms.csv")]:
        write_csv(df, out / name)
    print(f"synthetic: {len(f)} firms, {len(d)} documents, {len(p)} passages, {len(l)} labels -> {out}")


if __name__ == "__main__":
    main()
