"""Synthetic SEC cache for offline agent tests: five fake JPMorgan 10-Ks (not real filings)."""
import json


def seed(C):
    """Write fake submissions + 10-K pages under cache folder C; return accession numbers."""
    for h in ("data.sec.gov", "www.sec.gov"):
        (C/h).mkdir(parents=True, exist_ok=True); (C/h/"robots.txt").write_text("User-agent: *\nDisallow: /cgi-bin/\n")
    filler = "The Firm manages credit, market and liquidity risk across its businesses. " * 30
    def doc(y):
        use = (f"In {y}, we deployed a generative AI assistant called LLM Suite to 200,000 employees, which reduced "
               f"document review time by 30%. ") if y >= 2023 else ""
        plan = "We plan to expand our use of machine learning in fraud detection over the next two years. " if y >= 2022 else ""
        return f"""<html><body><p>Table of contents. Item 1. Business 3 Item 1A. Risk Factors 9 Item 7. Management's Discussion 40</p>
    <h2>Item 1. Business</h2><p>JPMorgan Chase is a financial holding company. {filler}</p>
    <p>We use machine learning models to detect fraudulent card transactions in real time. {use}{plan}
    Our analysts read the Federal Reserve's reports each quarter.</p>
    <h2>Item 1A. Risk Factors</h2><p>{filler} The use of artificial intelligence could expose the Firm to new legal and
    regulatory risks. Regulators may adopt rules on AI that increase compliance costs.</p>
    <h2>Item 7. Management's Discussion and Analysis</h2><p>{filler} Technology spending rose, including investments
    in artificial intelligence and cloud infrastructure. The Firm's AIG exposure was reduced.</p></body></html>"""
    rows = [(f"0000019617-{y+1-2000:02d}-000010","10-K",f"{y+1}-02-20",f"{y}-12-31",f"jpm-{y}1231.htm","") for y in range(2021, 2026)]
    blk = {k:[r[i] for r in rows] for i,k in enumerate(["accessionNumber","form","filingDate","reportDate","primaryDocument","items"])}
    (C/"data.sec.gov/submissions").mkdir(parents=True, exist_ok=True)
    (C/"data.sec.gov/submissions/CIK0000019617.json").write_text(json.dumps({"cik":"19617","name":"JPMORGAN CHASE & CO","sic":"6021","filings":{"recent":blk,"files":[]}}))
    for r in rows:
        d = C/f"www.sec.gov/Archives/edgar/data/19617/{r[0].replace('-','')}"; d.mkdir(parents=True, exist_ok=True)
        (d/r[4]).write_text(doc(int(r[3][:4])))
    return [r[0] for r in rows]
