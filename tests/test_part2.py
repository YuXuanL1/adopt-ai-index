"""Offline tests for Part 2 (pytest). No network, no real filings needed: everything is synthetic."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pytest  # noqa: E402

from part2_common import read_csv, write_csv  # noqa: E402

# ------------------------------------------------------------- document sample
def _fake_raw(root: Path, firms=("jpm",)):
    """A data/raw/edgar-style tree: per firm 3 10-Ks, 9 10-Qs, 12 8-Ks over 2023Q4-2026Q3, 1 proxy/year."""
    n = 0
    for firm in firms:
        quarters = [f"{y}Q{q}" for y in (2023, 2024, 2025, 2026) for q in (1, 2, 3, 4)][3:15]
        for qt in quarters:
            forms = ["8-K"] + (["10-K"] if qt.endswith("Q4") else ["10-Q"])
            for form in forms:
                n += 1
                d = root / firm / qt / f"{form}_0000000000-00-{n:06d}"
                d.mkdir(parents=True)
                (d / "doc.htm").write_text("<p>x</p>")
        for y in (2024, 2025, 2026):
            n += 1
            d = root / firm / f"{y}-annual" / f"DEF14A_0000000000-00-{n:06d}"
            d.mkdir(parents=True)
            (d / "proxy.htm").write_text("<p>x</p>")
    (root / firms[0] / "2024Q1" / "10-Q_empty").mkdir(parents=True)   # empty folder -> reported, skipped
    return root


def test_scan_filings_reads_tree_and_reports_gaps(tmp_path):
    from part2_common import scan_filings
    raw = _fake_raw(tmp_path / "raw")
    man = tmp_path / "m.csv"
    write_csv(man, [{"accession": "9999999999-99-999999", "firm_id": "jpm", "form": "10-K", "files": "a.htm"}],
              ["accession", "firm_id", "form", "files"])
    filings, problems = scan_filings(raw, man)
    forms = [f.form for f in filings]
    assert forms.count("10-K") == 3 and forms.count("10-Q") == 9 and forms.count("DEF 14A") == 3
    assert {p["issue"] for p in problems} == {"in manifest, not on disk", "folder is empty"}
    proxy = next(f for f in filings if f.form == "DEF 14A" and f.period == "2026-annual")
    assert proxy.fiscal_year == 2025                       # proxy filed in 2026 reports on FY2025
    _, none = scan_filings(tmp_path / "does-not-exist", tmp_path / "nope.csv")
    assert none == []


def test_scan_filings_reads_tp3_fy_folders_once(tmp_path):
    """TP3 10-K pull uses <firm>/FY2024/10-K_<acc>/; the same accession may also sit in a Part 1 2024Q4 folder."""
    from part2_common import scan_filings
    raw = tmp_path / "raw"
    for period, acc in (("2024Q4", "0000000000-25-000001"), ("FY2024", "0000000000-25-000001"),
                        ("FY2021", "0000000000-22-000002")):
        d = raw / "jpm" / period / f"10-K_{acc}"
        d.mkdir(parents=True)
        (d / "jpm.htm").write_text("<p>x</p>")
    tenk = tmp_path / "tenk.csv"
    write_csv(tenk, [{"accession": "0000000000-22-000002", "firm_id": "jpm", "form": "10-K",
                      "filing_date": "2022-02-22", "report_date": "2021-12-31"}],
              ["accession", "firm_id", "form", "filing_date", "report_date"])
    filings, problems = scan_filings(raw, tmp_path / "none.csv", extra_manifests=(tenk,))
    assert sorted(f.fiscal_year for f in filings) == [2021, 2024]       # duplicate accession read once
    fy21 = next(f for f in filings if f.period == "FY2021")
    assert fy21.filing_date == "2022-02-22" and fy21.in_manifest and problems == []


def test_sample_spread_deterministic_and_stable_when_firms_added(tmp_path):
    from part2_common import scan_filings
    from part2_sample_docs import draw
    plan = {"10-K": 2, "10-Q": 2, "8-K": 2, "DEF 14A": 1}
    one, _ = scan_filings(_fake_raw(tmp_path / "a", ("jpm",)), tmp_path / "none.csv")
    two, _ = scan_filings(_fake_raw(tmp_path / "b", ("jpm", "bac")), tmp_path / "none.csv")
    s1 = draw(one, plan, ["jpm"], seed=1)
    assert [f.accession for f in s1] == [f.accession for f in draw(one, plan, ["jpm"], seed=1)]
    assert len(s1) == 7
    for form in ("10-K", "10-Q", "8-K"):                   # two picks of a form come from two different years
        yrs = [f.fiscal_year for f in s1 if f.form == form]
        assert len(set(yrs)) == 2
    s2 = draw(two, plan, ["jpm", "bac"], seed=1)
    key = lambda fs: [(f.period, f.form) for f in fs if f.firm_id == "jpm"]   # noqa: E731
    assert key(s1) == key(s2)                               # adding BAC leaves JPM's picks unchanged


def test_sample_freeze_and_resample_rules(tmp_path, monkeypatch):
    import part2_sample_docs as sd
    monkeypatch.setattr(sd, "OUT", tmp_path / "out")
    monkeypatch.setattr(sd, "RAW_ROOT", _fake_raw(tmp_path / "raw"))
    monkeypatch.setattr(sd, "P1_MANIFEST", tmp_path / "none.csv")
    run = lambda *a: (monkeypatch.setattr(sys, "argv", ["x", "--firms", "jpm", *a]), sd.main())  # noqa: E731
    run()
    assert (tmp_path / "out" / "sample_manifest_draft.csv").exists()
    assert not (tmp_path / "out" / "sample_manifest.csv").exists()
    with pytest.raises(SystemExit):
        run("--freeze")                                     # no reason
    run("--freeze", "--reason", "test")
    frozen = read_csv(tmp_path / "out" / "sample_manifest.csv")
    with pytest.raises(SystemExit):
        run("--freeze", "--reason", "again")                # frozen: needs --resample
    run()                                                   # a draft run never touches the frozen file
    assert read_csv(tmp_path / "out" / "sample_manifest.csv") == frozen
    run("--freeze", "--resample", "--reason", "new data")
    log = read_csv(tmp_path / "out" / "sample_log.csv")
    assert [r["action"] for r in log] == ["freeze", "resample"] and log[1]["archived_as"]
    assert len(list((tmp_path / "out" / "archive").glob("sample_manifest_*.csv"))) == 1


# ------------------------------------------------------------- AI passage extraction
SETTINGS = {"context_sentences": 1, "weak_window_sentences": 2, "max_passage_sentences": 6, "max_passage_chars": 3000}


def _terms():
    from part2_common import load_keywords
    return load_keywords()          # the real data/ai_keywords.csv - tests guard the shipped list


def test_keywords_skip_false_positives():
    from part2_common import find_hits
    text = ("Shareholders voted AGAINST the plan. Said director sits on the board of GlobalAI Cloud Inc. "
            "We OBTAIN data. The CHAIRMAN spoke. Maintain controls.")
    assert [h for h in find_hits(text, _terms()) if h.strength == "strong"] == []
    hits = find_hits("We use AI, GenAI, machine-learning and an LLM Suite; see A.I. policy.", _terms())
    assert {h.term_id for h in hits} >= {"ai_acronym", "genai", "machine_learning", "llm_acronym", "ai_dotted"}


def test_merrill_ml_excluded_but_machine_learning_ml_kept():
    from part2_common import find_hits
    hits = find_hits("Clients of Merrill Lynch (ML) grew. We use AI/ML models.", _terms())
    ml = [h for h in hits if h.term_id == "ml_acronym"]
    assert len(ml) == 1 and ml[0].start > 30


def test_weak_terms_need_a_strong_term_nearby():
    from part2_common import find_hits
    from part2_extract_ai_passages import build_passages
    far = ("We use an automated valuation model for homes. " + "Filler sentence about deposits. " * 6
           + "We use artificial intelligence in fraud checks.")
    ps = build_passages(far, find_hits(far, _terms()), SETTINGS)
    assert len(ps) == 1 and "automated valuation" not in ps[0]["text"]
    near = "We use an automated valuation model. Filler sentence here. We use AI in fraud checks."
    ps = build_passages(near, find_hits(near, _terms()), SETTINGS)
    assert len(ps) == 1 and {h.term_id for h in ps[0]["hits"]} == {"automation", "ai_acronym"}


def test_passages_merge_and_cap():
    from part2_common import find_hits
    from part2_extract_ai_passages import build_passages
    sents = [f"Sentence {i} mentions AI here." if i in (2, 3, 20) else f"Sentence {i} is plain text." for i in range(25)]
    text = " ".join(sents)
    ps = build_passages(text, find_hits(text, _terms()), SETTINGS)
    assert len(ps) == 2                                   # 2 and 3 merge; 20 is separate
    assert ps[0]["text"].startswith("Sentence 1 ") and ps[0]["text"].endswith("Sentence 4 is plain text.")
    many = " ".join(f"Sentence {i} mentions AI." for i in range(20))
    ps = build_passages(many, find_hits(many, _terms()), SETTINGS)
    assert all(p["text"].count("Sentence") <= 6 for p in ps) and len(ps) >= 3
    assert all(a["char_end"] <= b["char_start"] for a, b in zip(ps, ps[1:]))     # no overlap


def test_section_detection_ignores_cross_references():
    from part2_common import load_sections, section_at, section_index
    text = ("Item 1. Business We bank. Item 1A. Risk Factors AI may fail. "
            "See Part I, Item 1A: Risk Factors on pages 9-30. Management’s discussion and analysis We use AI.")
    idx = section_index(text, load_sections()["10-K"])
    assert section_at(text.index("AI may"), idx) == "Item 1A Risk Factors"
    assert section_at(text.index("We use AI"), idx) == "MD&A"


def test_duplicates_marked_across_pdf_and_html_spacing():
    from part2_extract_ai_passages import mark_duplicates
    base = {"firm_id": "jpm", "file": "f", "char_start": 0}
    rows = [{**base, "passage_id": "ars", "form": "ARS", "filing_date": "2025-04-07",
             "text": "The Firm uses models, including those based on machine learning or AI tech - niques, across busi - nesses."},
            {**base, "passage_id": "k", "form": "10-K", "filing_date": "2025-02-14",
             "text": "The Firm uses models, including those based on machine learning or AI techniques, across businesses."},
            {**base, "passage_id": "other", "form": "10-K", "filing_date": "2025-02-14",
             "text": "Completely different text about AI coding assistants used by engineers."}]
    mark_duplicates(rows)
    by = {r["passage_id"]: r for r in rows}
    assert by["k"]["dup_of"] == "" and by["ars"]["dup_of"] == "k" and by["other"]["dup_of"] == ""


def test_coding_sheet_keeps_team_input():
    from part2_extract_ai_passages import merge_coding_sheet
    old = [{"passage_id": "p1", "use_description": "fraud scoring", "proposed_category": "C01"},
           {"passage_id": "gone", "use_description": "typed by a teammate"},
           {"passage_id": "gone-empty", "use_description": ""}]
    new = [{"passage_id": "p1", "text": "AI", "dup_of": ""}, {"passage_id": "p2", "text": "AI", "dup_of": "p1"}]
    rows = {r["passage_id"]: r for r in merge_coding_sheet(old, new)}
    assert rows["p1"]["proposed_category"] == "C01" and rows["p1"]["status"] == "to_code"
    assert rows["p2"]["status"] == "duplicate" and rows["gone"]["status"] == "orphaned"
    assert "gone-empty" not in rows


def test_exhibit_names():
    from part2_extract_ai_passages import exhibit_of
    assert exhibit_of("a1q26erfexhibit991narrative.htm") == "EX-99.1"
    assert exhibit_of("a1q26erfex992supplement.htm") == "EX-99.2"
    assert exhibit_of("jpm-20260414.htm") == "main"


def test_taxonomy_file_is_consistent():
    from config import DATA
    tax = read_csv(DATA / "taxonomy.csv")
    need = {"category_id", "category", "definition", "include_rules", "exclude_rules", "example_paraphrase", "example_citation"}
    assert need <= set(tax[0]) and len({t["category_id"] for t in tax}) == len(tax)
    assert len({t["status"] for t in tax}) == 1                                 # one version for the whole codebook
    assert all(re.match(r"v\d+\.\d+", t["status"]) for t in tax)
    framing = read_csv(DATA / "framing_rules.csv")
    assert [f["framing"] for f in framing] == ["talk", "plan", "use"]
    for t in tax:                                      # every allowed framing exists; risk and C00 are talk only
        allowed = t["allowed_framing"].split(";")
        assert allowed and set(allowed) <= {"talk", "plan", "use"}
        if t["category_id"] in ("C12", "C00"):
            assert allowed == ["talk"]
    assert [r["score"] for r in read_csv(DATA / "specificity_rubric.csv")] == ["1", "2", "3", "4", "5"]
    changes = read_csv(DATA / "taxonomy_changelog.csv")
    assert changes and len({c["change_id"] for c in changes}) == len(changes)


# ------------------------------------------------------------- taxonomy document
def test_taxonomy_doc_pairs_examples_and_flags_bad_citations():
    import part2_taxonomy_doc as td
    assert td.numbered("[1] first one [2] second [3] third") == ["first one", "second", "third"]
    rows = [{"category_id": "C01", "category": "Fraud", "definition": "d", "include_rules": "a; b",
             "exclude_rules": "x (-> C02). Y.", "is_ai_use": "y", "status": "v0.1-DRAFT",
             "example_paraphrase": "[1] p one [2] p two",
             "example_citation": "[1] Doc A; passage jpm-2025-annual-ARS-1eecf2 [2] Doc B; passage jpm-2024Q4-10-K-abcdef",
             "starter_mapping": "kept", "supporting_passages": "x;y", "review_notes": ""},
            {"category_id": "C00", "category": "Context", "definition": "d", "include_rules": "a",
             "exclude_rules": "z", "is_ai_use": "n", "status": "v0.1-DRAFT",
             "example_paraphrase": "[1] only one", "example_citation": "[1] Doc C; passage jpm-2026Q1-8-K-123456",
             "starter_mapping": "new", "supporting_passages": "", "review_notes": "check"}]
    passages = [{"passage_id": "jpm-2025-annual-ARS-1eecf2", "accession": "1", "firm_id": "jpm", "form": "ARS",
                 "dup_of": ""},
                {"passage_id": "jpm-2026Q1-8-K-123456", "accession": "2", "firm_id": "jpm", "form": "8-K",
                 "dup_of": ""}]
    problems = td.check_citations(rows, passages)
    assert any("jpm-2024Q4-10-K-abcdef" in p for p in problems)          # cited id not in passages
    assert any(p.startswith("C00: 1 examples") for p in problems)        # fewer than 2 examples
    doc = td.build(rows, [], passages, frozen=False, today="2026-01-01")
    assert "p one" in doc and "_Source: Doc A; passage jpm-2025-annual-ARS-1eecf2_" in doc
    assert "C00 — Context _(not an AI use)_" in doc and "sample not frozen" in doc


def test_taxonomy_doc_word_copy(tmp_path):
    pytest.importorskip("docx")
    import part2_taxonomy_doc as td
    from docx import Document
    md = "# Title\n\nText with **bold**, *it* and `code`.\n\n| A | B |\n|---|---|\n| x \\| y | z |\n\n1. one  \n   _Source: s_\n"
    out = tmp_path / "t.docx"
    assert td.md_to_docx(md, out)
    d = Document(out)
    assert d.paragraphs[0].text == "Title" and "**" not in d.paragraphs[1].text and "*" not in d.paragraphs[1].text
    assert d.tables[0].cell(1, 0).text == "x | y" and "Source: s" in d.paragraphs[-1].text


# ------------------------------------------------------------- TP3 scope + gold set
def test_extractor_scope_filter():
    from part2_extract_ai_passages import keep_filing
    assert keep_filing("jpm", "10-K", 2023, ["jpm"], ["10-K"], [2021, 2025])
    assert not keep_filing("jpm", "ARS", 2023, ["jpm"], ["10-K"], [2021, 2025])      # form outside scope
    assert not keep_filing("jpm", "10-K", 2026, ["jpm"], ["10-K"], [2021, 2025])     # year outside scope
    assert not keep_filing("wfc", "10-K", 2023, ["jpm"], ["10-K"], [2021, 2025])     # firm outside scope
    assert not keep_filing("jpm", "10-K", "", None, None, [2021, 2025])              # unknown year
    assert keep_filing("x", "8-K", "", None, None, None)                              # no limits


def _gold_passages():
    rows = []
    for firm, fy, form, n in (("jpm", "2023", "10-K", 30), ("jpm", "2024", "10-K", 15), ("bac", "2024", "10-K", 4),
                              ("bac", "2025", "10-K", 1), ("jpm", "2024", "ARS", 20)):
        rows += [{"passage_id": f"{firm}-{fy}-{form}-{i:02d}", "firm_id": firm, "fiscal_year": fy, "form": form,
                  "section": "", "page": "", "text": f"AI text {i}", "dup_of": ""} for i in range(n)]
    rows.append({"passage_id": "dup-1", "firm_id": "jpm", "fiscal_year": "2024", "form": "10-K", "section": "",
                 "page": "", "text": "AI text 0", "dup_of": "jpm-2023-10-K-00"})
    return rows


def test_gold_sample_scope_spread_and_blank():
    import part2_gold_sample as gs
    pool = [p for p in _gold_passages() if gs.in_scope(p, ["10-K"], [2021, 2025])]
    assert len(pool) == 50 and all(p["form"] == "10-K" for p in pool)                 # ARS and duplicate dropped
    s1, s2 = gs.draw_sample(pool, 20, seed=7), gs.draw_sample(pool, 20, seed=7)
    assert [p["passage_id"] for p in s1] == [p["passage_id"] for p in s2] and len(s1) == 20
    assert {(p["firm_id"], p["fiscal_year"]) for p in s1} == {("jpm", "2023"), ("jpm", "2024"), ("bac", "2024"),
                                                              ("bac", "2025")}           # every firm-year present
    rows = gs.sheet_rows(s1)
    assert all(r[c] == "" for r in rows for c in gs.LABEL_COLS) and rows[0]["gold_id"] == "G001"


def test_gold_cli_refuses_to_overwrite(tmp_path, monkeypatch):
    import part2_gold_sample as gs
    pfile = tmp_path / "ai_passages.csv"
    write_csv(pfile, _gold_passages(), list(_gold_passages()[0]))
    argv = ["x", "--passages", str(pfile), "--out", str(tmp_path), "--n", "10", "--forms", "10-K"]
    monkeypatch.setattr(sys, "argv", argv)
    gs.main()
    a, b = read_csv(tmp_path / "gold_coder1.csv"), read_csv(tmp_path / "gold_coder2.csv")
    assert a == b and len(a) == 10 and (tmp_path / "gold_rating_guide.md").exists()
    with pytest.raises(SystemExit):
        gs.main()                                                     # a coder may have started
    monkeypatch.setattr(sys, "argv", argv + ["--force"])
    gs.main()
    assert len(list((tmp_path / "archive").glob("gold_coder*.csv"))) == 2


# ------------------------------------------------------------- gold-set agreement (kappa)
def test_cohen_kappa_matches_reference_values():
    from part2_kappa import band, cohen_kappa
    assert cohen_kappa([1, 1, 0, 0], [1, 0, 0, 0]) == pytest.approx(0.5)
    a, b = [1, 2, 3, 4, 5, 3, 2, 1, 4, 5, 2, 3], [1, 3, 3, 4, 4, 2, 2, 1, 5, 5, 2, 4]
    assert cohen_kappa(a, b) == pytest.approx(0.47826, abs=1e-4)               # = sklearn cohen_kappa_score
    assert cohen_kappa(a, b, "quadratic", [1, 2, 3, 4, 5]) == pytest.approx(0.88372, abs=1e-4)
    assert cohen_kappa(["use"] * 3, ["use"] * 3) is None                     # one value only: undefined
    assert band(0.7) == "substantial" and band(None) == "n/a" and band(-0.1) == "poor"


_TAX = [{"category_id": "C03", "allowed_framing": "talk;plan;use", "status": "v0.2-DRAFT"},
        {"category_id": "C12", "allowed_framing": "talk", "status": "v0.2-DRAFT"},
        {"category_id": "C00", "allowed_framing": "talk", "status": "v0.2-DRAFT"}]
_TEXT = "The firm uses machine learning models for fraud detection. AI may also create new risks."


def _sheet(labels):
    from part2_gold_sample import SHEET_COLS
    rows = []
    for i, lab in enumerate(labels, 1):
        r = {c: "" for c in SHEET_COLS}
        r.update(gold_id=f"G{i:03d}", passage_id=f"p-{i}", firm_id="jpm", text=_TEXT)
        if lab:
            r.update(category=lab[0], framing=lab[1], specificity=str(lab[2]), evidence_quote=lab[3])
        rows.append(r)
    return rows


def test_kappa_flags_invalid_labels_and_lists_disagreements(tmp_path):
    from part2_kappa import compare, disagreement_rows
    q1, q2 = "The firm uses machine learning models for fraud detection.", "AI may also create new risks."
    c1 = _sheet([("C03", "use", 3, q1), ("C12", "use", 1, q2), ("c03", "USE", 3, q1), None])
    c2 = _sheet([("C03", "use", 3, q1), ("C12", "talk", 1, q2), ("C03", "plan", 2, "not in the text"), None])
    res = compare(c1, c2, _TAX)
    assert res["labelled"] == (3, 3) and len(res["both"]) == 3
    assert res["stats"]["category"]["agree"] == 3                              # case is ignored
    probs = {(who, gid, p) for who, gid, p in res["problems"]}
    assert ("coder 1", "G002", "C12 allows only talk, not use") in probs
    assert ("coder 2", "G003", "evidence_quote not found in the passage text") in probs
    assert [a["gold_id"] for a, _, _ in res["disagree"]] == ["G002", "G003"]
    prev = [{"gold_id": "G003", "final_category": "C03", "final_framing": "use", "final_specificity": "3",
             "final_evidence_quote": "", "resolution_notes": "rolled out = use"}]
    rows = disagreement_rows(res["disagree"], prev)
    assert rows[1]["final_framing"] == "use" and rows[1]["differs"] == "framing;specificity"   # kept on re-run
    assert rows[0]["final_category"] == ""


def test_kappa_finalize_needs_every_row_resolved(tmp_path):
    from part2_kappa import finalize
    q1, q2 = "The firm uses machine learning models for fraud detection.", "AI may also create new risks."
    c1 = _sheet([("C03", "use", 3, q1), ("C12", "talk", 1, q2)])
    c2 = _sheet([("C03", "use", 3, "  the firm uses machine learning models   for fraud detection. "),
                 ("C03", "use", 2, q1)])
    gold, errors = finalize(c1, c2, [], _TAX)
    assert gold == [] and errors and "G002" in errors[0]                      # unresolved -> nothing written
    bad = [{"gold_id": "G002", "final_category": "C12", "final_framing": "use", "final_specificity": "1"}]
    assert finalize(c1, c2, bad, _TAX)[0] == []                                # C12 cannot be use
    ok = [{"gold_id": "G002", "final_category": "C12", "final_framing": "talk", "final_specificity": "1",
           "final_evidence_quote": "", "resolution_notes": "risk factor"}]
    gold, errors = finalize(c1, c2, ok, _TAX)
    assert errors == [] and [g["resolution"] for g in gold] == ["agreed", "resolved"]
    assert gold[1]["evidence_quote"] == q2 and gold[1]["taxonomy_version"] == "v0.2-DRAFT"
    assert all(g["quote_verified"] == "True" for g in gold)


def test_kappa_finalize_blank_final_keeps_agreed_field():
    from part2_kappa import finalize
    q = "AI may also create new risks."
    c1 = _sheet([("C12", "talk", 1, q)])
    c2 = _sheet([("C12", "talk", 2, q)])
    only_spec = [{"gold_id": "G001", "final_specificity": "2"}]                # category/framing agreed
    gold, errors = finalize(c1, c2, only_spec, _TAX)
    assert errors == [] and (gold[0]["category"], gold[0]["framing"], gold[0]["specificity"]) == ("C12", "talk", 2)
    gold, errors = finalize(c1, c2, [{"gold_id": "G001", "final_category": "C12"}], _TAX)
    assert gold == [] and "specificity" in errors[0]                           # the differing field is still blank


def test_kappa_cli_reports_and_refuses_unfinished_finalize(tmp_path, monkeypatch, capsys):
    import part2_kappa as pk
    q1 = "The firm uses machine learning models for fraud detection."
    write_csv(tmp_path / "gold_coder1.csv", _sheet([("C03", "use", 3, q1), None]), list(_sheet([None])[0]))
    write_csv(tmp_path / "gold_coder2.csv", _sheet([("C03", "plan", 3, q1), None]), list(_sheet([None])[0]))
    write_csv(tmp_path / "tax.csv", _TAX, ["category_id", "allowed_framing", "status"])
    argv = ["x", "--sheets", str(tmp_path), "--taxonomy", str(tmp_path / "tax.csv"), "--gold", str(tmp_path / "g.csv")]
    monkeypatch.setattr(sys, "argv", argv)
    pk.main()
    assert "both: 1" in capsys.readouterr().out
    assert (tmp_path / "gold_agreement.md").exists() and len(read_csv(tmp_path / "gold_disagreements.csv")) == 1
    monkeypatch.setattr(sys, "argv", argv + ["--finalize"])
    with pytest.raises(SystemExit):
        pk.main()
    assert not (tmp_path / "g.csv").exists()


# ------------------------------------------------------------- SKILL.md (agent codebook)
def test_skill_md_covers_codebook_and_matches_output_schema():
    from part2_skill_md import OUTPUT_FIELDS, build, split_rules
    from config import DATA
    tax, fr, rub = (read_csv(DATA / f) for f in ("taxonomy.csv", "framing_rules.csv", "specificity_rubric.csv"))
    text = build(tax, fr, rub)
    assert text.startswith("---\nname: ai-disclosure-labeling\ndescription: ")
    assert all(f"### {t['category_id']} - " in text for t in tax)
    assert all(f"### `{f}` - " in text for f in ("talk", "plan", "use"))
    assert all(f'"{k}"' in text for k in OUTPUT_FIELDS)
    assert "C12, C00 are always `talk`" in text
    risk_rule = next(l for l in text.splitlines() if l.startswith("- Risk-factor and forward-looking-statement text"))
    assert "unless a separate sentence states the firm's own AI use" in risk_rule      # CHG11 exception
    assert split_rules("a; b (e.g. X, Y).", include=True) == ["A", "B (e.g. X, Y)"]
    assert split_rules("Not this (-> C01). Nor that.", include=False) == ["Not this (-> C01)", "Nor that"]


def test_committed_skill_md_is_in_sync_with_data():
    """Fails when data/ changed but SKILL.md was not regenerated: run python src/part2_skill_md.py."""
    from part2_skill_md import SKILL_DIR, build
    from config import DATA
    path = SKILL_DIR / "SKILL.md"
    tax, fr, rub = (read_csv(DATA / f) for f in ("taxonomy.csv", "framing_rules.csv", "specificity_rubric.csv"))
    assert path.exists() and path.read_text(encoding="utf-8") == build(tax, fr, rub)


def test_skill_md_check_flag(tmp_path, monkeypatch):
    import part2_skill_md as sk
    out = tmp_path / "SKILL.md"
    monkeypatch.setattr(sys, "argv", ["x", "--out", str(out), "--check"])
    with pytest.raises(SystemExit):
        sk.main()                                                    # missing -> out of date
    monkeypatch.setattr(sys, "argv", ["x", "--out", str(out)])
    sk.main()
    monkeypatch.setattr(sys, "argv", ["x", "--out", str(out), "--check"])
    sk.main()                                                        # now up to date, no exit


# ------------------------------------------------------------- labeling tool (HTML)
def test_label_tool_embeds_rows_safely_and_imports_back(tmp_path, monkeypatch):
    import json
    import part2_label_tool as lt
    from part2_gold_sample import SHEET_COLS
    rows = _sheet([("C03", "use", 3, "The firm uses machine learning models for fraud detection."), None])
    rows[1]["text"] = "Evil </script><script>alert(1)</script> text"
    html = lt.build_html(rows, 1, _TAX, [{"framing": "talk"}], [{"score": "1"}], "<script>__DATA__</script>")
    assert "</script><script>alert" not in html                                  # cannot break out of the script tag
    data = json.loads(html[len("<script>"):-len("</script>")])
    assert data["filename"] == "gold_coder1.csv" and data["columns"] == SHEET_COLS
    assert data["rows"][1]["text"].startswith("Evil </script>") and data["rows"][0]["category"] == "C03"

    write_csv(tmp_path / "gold_coder1.csv", _sheet([None, None]), SHEET_COLS)
    exported = tmp_path / "export.csv"
    write_csv(exported, rows, SHEET_COLS)
    monkeypatch.setattr(sys, "argv", ["x", "--coder", "1", "--sheets", str(tmp_path), "--import", str(exported)])
    lt.main()
    got = read_csv(tmp_path / "gold_coder1.csv")
    assert got[0]["category"] == "C03" and got[1]["text"] == _TEXT                # labels in, sheet text kept
    assert len(list((tmp_path / "archive").glob("gold_coder1_*.csv"))) == 1


def test_label_tool_rejects_export_from_another_sample(tmp_path, monkeypatch):
    import part2_label_tool as lt
    from part2_gold_sample import SHEET_COLS
    write_csv(tmp_path / "gold_coder1.csv", _sheet([None, None]), SHEET_COLS)
    other = _sheet([None, None])
    other[1]["passage_id"] = "p-somewhere-else"
    write_csv(tmp_path / "other.csv", other, SHEET_COLS)
    assert lt.check_import(other, _sheet([None, None]))
    monkeypatch.setattr(sys, "argv", ["x", "--coder", "1", "--sheets", str(tmp_path), "--import", str(tmp_path / "other.csv")])
    with pytest.raises(SystemExit):
        lt.main()
    assert not (tmp_path / "archive").exists()                                   # sheet untouched


def test_read_csv_tolerates_excel_bom(tmp_path):
    p = tmp_path / "excel.csv"
    p.write_bytes("﻿gold_id,category\nG001,C12\n".encode("utf-8"))
    assert read_csv(p) == [{"gold_id": "G001", "category": "C12"}]
