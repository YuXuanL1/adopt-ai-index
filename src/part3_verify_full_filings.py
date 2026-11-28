
import csv
from pathlib import Path
from collections import Counter

from part2_common import read_text
from part3_verify_quote import verify_quote


ROOT = Path(__file__).resolve().parent.parent

RAW = ROOT / "data/raw/edgar"

PASSAGES = ROOT / "outputs/part2/ai_passages.csv"

PREDICTIONS = ROOT / "eval/gold_predictions_on.csv"

OUTPUT = ROOT / "eval/full_filing_verification.csv"


def read_csv(path):
    with path.open(
        encoding="utf-8-sig",
        newline="",
    ) as f:
        return list(csv.DictReader(f))


def find_filing(passage):
    """
    Locate the original filing using its accession
    number, firm ID and filename.
    """
    firm = passage["firm_id"]
    accession = passage["accession"]
    filename = passage["file"]
    period = passage["quarter"]

    # First try the original directory.
    expected = (
        RAW
        / firm
        / period
        / f"10-K_{accession}"
        / filename
    )

    if expected.is_file():
        return expected

    # Fall back to another period directory
    # containing the same filing accession.
    candidates = sorted(
        (RAW / firm).glob(
            f"*/10-K_{accession}/{filename}"
        )
    )

    if len(candidates) == 1:
        return candidates[0]

    if len(candidates) > 1:
        contents = {
            path.read_bytes()
            for path in candidates
        }

        if len(contents) == 1:
            return candidates[0]

        raise ValueError(
            "Multiple different filing copies found"
        )

    return None


def main():

    passages = read_csv(PASSAGES)
    predictions = read_csv(PREDICTIONS)

    passage_map = {
        row["passage_id"]: row
        for row in passages
    }

    if len(passage_map) != len(passages):
        raise ValueError("Duplicate passage IDs")

    if len(predictions) != 60:
        raise ValueError(
            "Expected 60 gold predictions"
        )

    prediction_ids = {
        row["passage_id"]
        for row in predictions
    }

    if len(prediction_ids) != 60:
        raise ValueError(
            "Duplicate prediction IDs"
        )

    filing_cache = {}
    results = []

    for prediction in predictions:

        pid = prediction["passage_id"]

        row = {
            "gold_id": prediction["gold_id"],
            "passage_id": pid,
            "firm_id": "",
            "fiscal_year": "",
            "accession": "",
            "category": prediction["category"],
            "framing": prediction["framing"],
            "evidence_quote": prediction["evidence_quote"],
            "filing_path": "",
            "passage_quote_verified": (
                prediction["passage_quote_verified"]
            ),
            "quote_verified": "",
            "verification_scope": "full_filing",
            "status": "",
            "reason": "",
        }

        if pid not in passage_map:

            row["status"] = "missing_passage"
            row["reason"] = "Passage ID not found"

        elif prediction["status"] != "classified":

            row["status"] = "rejected_prediction"
            row["reason"] = "Classification not accepted"

        else:

            passage = passage_map[pid]

            row.update({
                "firm_id": passage["firm_id"],
                "fiscal_year": passage["fiscal_year"],
                "accession": passage["accession"],
            })

            try:

                filing = find_filing(passage)

                if filing is None:

                    row["status"] = "missing_filing"
                    row["reason"] = (
                        "Original filing not available locally"
                    )

                else:

                    row["filing_path"] = (
                        filing.relative_to(ROOT).as_posix()
                    )

                    if filing not in filing_cache:

                        filing_cache[filing] = (
                            read_text(filing).text
                        )

                    filing_text = filing_cache[filing]

                    if not filing_text.strip():
                        raise ValueError("Empty filing text")

                    verification = verify_quote(
                        quote=prediction["evidence_quote"],
                        filing_text=filing_text,
                    )

                    row["quote_verified"] = (
                        verification["quote_verified"]
                    )

                    row["reason"] = (
                        verification["reason"]
                    )

                    row["status"] = (
                        "verified"
                        if verification["quote_verified"]
                        else "unverified"
                    )

            except Exception as exc:

                row["status"] = "filing_error"
                row["reason"] = str(exc)

        results.append(row)

        print(
            f"[{len(results)}/60] "
            f"{row['gold_id']} "
            f"{row['firm_id']} "
            f"{row['status']}"
        )

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with OUTPUT.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=list(results[0]),
        )

        writer.writeheader()
        writer.writerows(results)

    counts = Counter(
        row["status"]
        for row in results
    )

    verified = counts["verified"]
    unverified = counts["unverified"]

    evaluated = verified + unverified

    print("\nFULL FILING VERIFICATION")
    print("=" * 50)

    print(f"Total predictions: {len(results)}")
    print(f"Filings loaded: {len(filing_cache)}")
    print(f"Verified: {verified}")
    print(f"Unverified: {unverified}")

    print(
        f"Missing filings: {counts['missing_filing']}"
    )

    print(
        f"Filing errors: {counts['filing_error']}"
    )

    print(
        f"Verification coverage: "
        f"{evaluated / len(results):.2%}"
    )

    if evaluated:
        print(
            f"Full filing verification rate: "
            f"{verified / evaluated:.2%}"
        )
    else:
        print(
            "Full filing verification rate: N/A"
        )

    print(f"Results saved to: {OUTPUT}")


if __name__ == "__main__":
    main()
