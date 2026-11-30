"""Part 4, step 0: backfill filings from SEC EDGAR and check quarter coverage.

What it does
  1. Resolves each firm's CIK (firms.csv `cik`, or `ticker` via SEC's company_tickers.json).
  2. Lists every filing of the chosen forms between --start and --end from the EDGAR
     submissions API (data.sec.gov), including the older "files" pages, so it reaches back years.
  3. Compares with the existing document manifest and writes backfill_plan.csv (have / missing).
  4. With --download: fetches the missing documents (primary document; for earnings 8-Ks the
     EX-99 press-release exhibits), stores raw copies, and APPENDS them to the manifest with
     n_chars, so documents with zero AI hits still count in the density denominator.
  5. Writes coverage_report.csv: per firm, how many scoreable quarters (full trailing windows) exist.

Fair-access rules (SEC): declared User-Agent with contact email, <= 10 requests/second.
This script uses ~8/s, retries 429/5xx with back-off, and never re-downloads a file it has.

Usage
  export SEC_USER_AGENT="CMU AI-Index project your_email@andrew.cmu.edu"
  python src/p4_backfill_edgar.py --firms data/firms.csv --manifest data/documents.csv \
      --start 2020-10-01 --raw-dir raw --download
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from p4_common import form_key, qi, qs, quarter_of, split_sectors, write_csv  # noqa: E402

SUBMISSIONS = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
SUBMISSIONS_PAGE = "https://data.sec.gov/submissions/{name}"
TICKERS = "https://www.sec.gov/files/company_tickers.json"
ARCHIVE = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{file}"
INDEX_JSON = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/index.json"
DEFAULT_FORMS = ["10-K", "10-Q", "8-K", "DEF 14A", "ARS"]


class Fetcher:
    """Polite HTTP client: User-Agent, rate limit, retries."""

    def __init__(self, user_agent: str, per_second: float = 8.0, max_retries: int = 5):
        if not user_agent or "@" not in user_agent:
            raise SystemExit("Set SEC_USER_AGENT (or --user-agent) to 'Project name your_email@domain' - SEC requires it.")
        import requests
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"})
        self.min_gap, self.max_retries, self._last = 1.0 / per_second, max_retries, 0.0

    def get(self, url: str) -> bytes:
        for attempt in range(self.max_retries):
            wait = self.min_gap - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            r = self.s.get(url, timeout=60)
            if r.status_code == 200:
                return r.content
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(2 ** attempt * 2)
                continue
            r.raise_for_status()
        raise RuntimeError(f"gave up after {self.max_retries} tries: {url}")

    def get_json(self, url: str) -> dict:
        return json.loads(self.get(url))


# ---------------------------------------------------------------- listing filings
def resolve_ciks(firms: pd.DataFrame, fetch: Fetcher) -> pd.DataFrame:
    firms = firms.copy()
    firms["cik"] = pd.to_numeric(firms.get("cik"), errors="coerce")
    need = firms["cik"].isna() & firms.get("ticker", pd.Series("", index=firms.index)).fillna("").astype(bool)
    if need.any():
        tick = {v["ticker"].upper(): int(v["cik_str"]) for v in fetch.get_json(TICKERS).values()}
        firms.loc[need, "cik"] = firms.loc[need, "ticker"].str.upper().map(tick)
    return firms


def _frame(block: dict) -> pd.DataFrame:
    cols = ["accessionNumber", "filingDate", "reportDate", "form", "primaryDocument", "items"]
    return pd.DataFrame({c: block.get(c, [None] * len(block.get("accessionNumber", []))) for c in cols})


def list_filings(cik: int, fetch: Fetcher, start: str, end: str, forms: list[str], items_8k: list[str]) -> pd.DataFrame:
    sub = fetch.get_json(SUBMISSIONS.format(cik=cik))
    frames = [_frame(sub["filings"]["recent"])]
    for page in sub["filings"].get("files", []):  # older filings live in extra pages
        if page.get("filingTo", "9999") >= start:
            frames.append(_frame(fetch.get_json(SUBMISSIONS_PAGE.format(name=page["name"]))))
    f = pd.concat(frames, ignore_index=True).drop_duplicates("accessionNumber")
    f = f[(f.filingDate >= start) & (f.filingDate <= end) & f.form.isin(forms)]
    if items_8k:
        is8k = f.form == "8-K"
        keep = f["items"].fillna("").apply(lambda s: any(i in s for i in items_8k))
        f = f[~is8k | keep]
    f = f.rename(columns={"accessionNumber": "accession", "filingDate": "filing_date",
                          "reportDate": "report_date", "primaryDocument": "file"})
    f["cik"] = cik
    return f.reset_index(drop=True)


# ---------------------------------------------------------------- downloading
def text_length(path: Path) -> int:
    """Characters of readable text (same notion of length the passage extractor uses)."""
    if path.suffix.lower() == ".pdf":
        try:
            out = subprocess.run(["pdftotext", "-q", str(path), "-"], capture_output=True, timeout=300)
            return len(out.stdout.decode("utf-8", "ignore"))
        except Exception:
            return 0
    raw = path.read_bytes().decode("utf-8", "ignore")
    raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
    txt = html.unescape(re.sub(r"(?s)<[^>]+>", " ", raw))
    return len(re.sub(r"\s+", " ", txt).strip())


def files_for(row, fetch: Fetcher) -> list[str]:
    """Primary document; for 8-Ks, the EX-99 exhibits (the earnings release) instead."""
    if row.form != "8-K":
        return [row.file]
    acc = row.accession.replace("-", "")
    try:
        idx = fetch.get_json(INDEX_JSON.format(cik=int(row.cik), acc=acc))
        names = [i["name"] for i in idx["directory"]["item"]]
    except Exception:
        return [row.file]
    ex = [n for n in names if re.search(r"(ex|exhibit)[-_]?99", n, re.I) and n.lower().endswith((".htm", ".html", ".txt", ".pdf"))]
    return ex or [row.file]


def download(plan: pd.DataFrame, fetch: Fetcher, raw_dir: Path, firm_col="firm_id") -> pd.DataFrame:
    rows = []
    for r in plan.itertuples():
        acc = r.accession.replace("-", "")
        for fn in files_for(r, fetch):
            dest = raw_dir / getattr(r, firm_col) / r.accession / fn
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(fetch.get(ARCHIVE.format(cik=int(r.cik), acc=acc, file=fn)))
            rows.append({"firm_id": getattr(r, firm_col), "accession": r.accession, "file": fn, "form": r.form,
                         "filing_date": r.filing_date,
                         "period_quarter": quarter_of(r.report_date) if isinstance(r.report_date, str) and r.report_date else "",
                         "n_chars": text_length(dest), "sha256": hashlib.sha256(dest.read_bytes()).hexdigest(),
                         "source_url": ARCHIVE.format(cik=int(r.cik), acc=acc, file=fn), "local_path": str(dest),
                         "retrieved_on": dt.date.today().isoformat()})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- coverage
def coverage_report(manifest: pd.DataFrame, firms: pd.DataFrame, window: int, last_q: str,
                    target: int = 8, target_retirement: int = 12) -> pd.DataFrame:
    """Scoreable quarters per firm = quarters whose full trailing window lies inside the backfill."""
    m = manifest.copy()
    m["qi"] = m["filing_date"].map(lambda d: qi(quarter_of(d)))
    out = []
    for f in firms.itertuples():
        mf = m[m.firm_id == f.firm_id]
        tags = split_sectors(getattr(f, "sectors", ""))
        tgt = target_retirement if "retirement" in tags else target
        if mf.empty:
            out.append({"firm_id": f.firm_id, "sectors": ";".join(tags), "n_docs": 0, "first_filing": None,
                        "scoreable_quarters": 0, "target": tgt, "meets_target": False, "forms": ""})
            continue
        first = int(mf.qi.min())
        n = max(0, qi(last_q) - (first + window - 1) + 1)
        empty_q = [qs(i) for i in range(first, qi(last_q) + 1) if i not in set(mf.qi)]
        out.append({"firm_id": f.firm_id, "sectors": ";".join(tags), "n_docs": len(mf),
                    "first_filing": mf.filing_date.min(), "scoreable_quarters": n, "target": tgt,
                    "meets_target": n >= tgt, "forms": ";".join(sorted(set(mf.form.map(form_key)))),
                    "quarters_without_documents": ";".join(empty_q)})
    return pd.DataFrame(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--firms", required=True)
    ap.add_argument("--manifest", default="data/documents.csv")
    ap.add_argument("--start", default="2020-10-01", help="first filing date (default gives a full 2021 baseline)")
    ap.add_argument("--end", default=dt.date.today().isoformat())
    ap.add_argument("--forms", default=",".join(DEFAULT_FORMS))
    ap.add_argument("--items-8k", default="2.02", help="8-K items to keep (2.02 = results of operations)")
    ap.add_argument("--raw-dir", default="raw")
    ap.add_argument("--out-dir", default="out")
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--user-agent", default=os.environ.get("SEC_USER_AGENT", ""))
    ap.add_argument("--window", type=int, default=4)
    a = ap.parse_args(argv)

    fetch = Fetcher(a.user_agent)
    firms = resolve_ciks(pd.read_csv(a.firms), fetch)
    man_path = Path(a.manifest)
    manifest = pd.read_csv(man_path) if man_path.exists() else pd.DataFrame(
        columns=["firm_id", "accession", "file", "form", "filing_date", "n_chars"])
    have = set(manifest.get("accession", pd.Series(dtype=str)).astype(str))

    plans = []
    for f in firms.itertuples():
        if pd.isna(f.cik):
            print(f"  {f.firm_id}: no CIK (private / non-SEC filer) - use manual sources", file=sys.stderr)
            continue
        fl = list_filings(int(f.cik), fetch, a.start, a.end, a.forms.split(","),
                          [s for s in a.items_8k.split(",") if s])
        fl["firm_id"] = f.firm_id
        plans.append(fl)
    plan = pd.concat(plans, ignore_index=True) if plans else pd.DataFrame()
    if not plan.empty:
        plan["status"] = plan.accession.isin(have).map({True: "have", False: "missing"})
    out = Path(a.out_dir)
    write_csv(plan, out / "backfill_plan.csv")
    print(f"plan: {len(plan)} filings, {int((plan.get('status') == 'missing').sum()) if len(plan) else 0} missing")

    if a.download and len(plan):
        new = download(plan[plan.status == "missing"], fetch, Path(a.raw_dir))
        manifest = pd.concat([manifest, new], ignore_index=True)
        write_csv(manifest, man_path)
        print(f"downloaded {len(new)} documents -> manifest {man_path}")

    last_q = qs(qi(quarter_of(a.end)) - 1)
    cov = coverage_report(manifest, firms, a.window, last_q)
    write_csv(cov, out / "coverage_report.csv")
    short = cov[~cov.meets_target]
    print(f"coverage: {len(cov) - len(short)}/{len(cov)} firms meet their quarter target"
          + (f"; short: {', '.join(short.firm_id)}" if len(short) else ""))


if __name__ == "__main__":
    main()
