
from pathlib import Path
import argparse
import csv
import json
import math
import time

from openai import APIError
from sklearn.metrics import (
    accuracy_score,
    cohen_kappa_score,
    f1_score,
    precision_recall_fscore_support,
    mean_absolute_error,
)

from part3_classify_passage import (
    Rules,
    ClassificationError,
    classify_with_openai,
)

from part3_verify_quote import verify_quote


# ==================================================
# 1. File paths
# ==================================================

ROOT = Path(__file__).resolve().parent.parent

EVAL = ROOT / "eval"

GOLD = EVAL / "gold_labels.csv"

PASSAGES = ROOT / "outputs/part2/ai_passages.csv"

SKILL = (
    ROOT
    / "skills"
    / "ai-disclosure-labeling"
    / "SKILL.md"
)

PREDICTIONS = EVAL / "gold_predictions_on.csv"

SUMMARY = EVAL / "gold_evaluation_summary.json"

CATEGORIES = EVAL / "gold_per_category.csv"

FRAMINGS = EVAL / "gold_per_framing.csv"


FIELDS = [
    "gold_id",
    "passage_id",
    "category",
    "framing",
    "specificity",
    "evidence_quote",
    "rationale",
    "passage_quote_verified",
    "model",
    "guardrails",
    "status",
    "error",
]


# ==================================================
# 2. CSV utilities
# ==================================================

def read_csv(path):
    with path.open(
        encoding="utf-8-sig",
        newline="",
    ) as f:
        return list(csv.DictReader(f))


def write_csv(path, rows):
    if not rows:
        return

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=list(rows[0]),
        )

        writer.writeheader()
        writer.writerows(rows)


def append_prediction(row):
    PREDICTIONS.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    new_file = (
        not PREDICTIONS.exists()
        or PREDICTIONS.stat().st_size == 0
    )

    with PREDICTIONS.open(
        "a",
        encoding="utf-8",
        newline="",
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=FIELDS,
        )

        if new_file:
            writer.writeheader()

        writer.writerow(row)


# ==================================================
# 3. Evaluation utilities
# ==================================================

def safe_kappa(actual, predicted, weights=None):
    if not actual:
        return None

    value = float(
        cohen_kappa_score(
            actual,
            predicted,
            weights=weights,
        )
    )

    return value if math.isfinite(value) else None


def label_report(y_true, y_pred, labels):
    precision, recall, f1, support = (
        precision_recall_fscore_support(
            y_true,
            y_pred,
            labels=labels,
            zero_division=0,
        )
    )

    return [
        {
            "label": label,
            "support": int(support[i]),
            "predicted_count": y_pred.count(label),
            "precision": round(float(precision[i]), 4),
            "recall": round(float(recall[i]), 4),
            "f1": round(float(f1[i]), 4),
        }
        for i, label in enumerate(labels)
    ]


# ==================================================
# 4. Evaluate predictions against gold labels
# ==================================================

def evaluate(gold_rows, predictions):

    pred_map = {
        row["passage_id"]: row
        for row in predictions
    }

    matched = [
        (gold, pred_map[gold["passage_id"]])
        for gold in gold_rows
        if gold["passage_id"] in pred_map
    ]

    if not matched:
        print("No predictions to evaluate.")
        return

    # ----------------------------------------------
    # Category evaluation
    # ----------------------------------------------

    true_cat = [
        gold["category"]
        for gold, pred in matched
    ]

    pred_cat = [
        pred["category"]
        if pred["status"] == "classified"
        else "__rejected__"
        for gold, pred in matched
    ]

    # ----------------------------------------------
    # Framing evaluation
    # ----------------------------------------------

    true_frame = [
        gold["framing"]
        for gold, pred in matched
    ]

    pred_frame = [
        pred["framing"]
        if pred["status"] == "classified"
        else "__rejected__"
        for gold, pred in matched
    ]

    # ----------------------------------------------
    # Specificity evaluation
    # ----------------------------------------------

    valid = [
        (gold, pred)
        for gold, pred in matched
        if pred["status"] == "classified"
    ]

    true_spec = [
        int(gold["specificity"])
        for gold, pred in valid
    ]

    pred_spec = [
        int(pred["specificity"])
        for gold, pred in valid
    ]

    n = len(matched)

    # ----------------------------------------------
    # Overall evaluation summary
    # ----------------------------------------------

    summary = {
        "taxonomy_version": "v1.0",
        "guardrails": "on",
        "verification_scope": "passage_only",

        "gold_total": len(gold_rows),
        "evaluated": n,
        "classified": len(valid),
        "rejected": n - len(valid),

        "complete": n == len(gold_rows),

        "classification_coverage": (
            len(valid) / n
        ),

        "category_accuracy": accuracy_score(
            true_cat,
            pred_cat,
        ),

        "category_macro_f1": f1_score(
            true_cat,
            pred_cat,
            labels=sorted(set(true_cat)),
            average="macro",
            zero_division=0,
        ),

        "category_kappa": safe_kappa(
            true_cat,
            pred_cat,
        ),

        "framing_accuracy": accuracy_score(
            true_frame,
            pred_frame,
        ),

        "framing_macro_f1": f1_score(
            true_frame,
            pred_frame,
            labels=["talk", "plan", "use"],
            average="macro",
            zero_division=0,
        ),

        "framing_kappa": safe_kappa(
            true_frame,
            pred_frame,
        ),

        "specificity_evaluated": len(valid),

        "specificity_accuracy": (
            accuracy_score(
                true_spec,
                pred_spec,
            )
            if valid else None
        ),

        "specificity_mae": (
            mean_absolute_error(
                true_spec,
                pred_spec,
            )
            if valid else None
        ),

        "specificity_weighted_kappa": (
            safe_kappa(
                true_spec,
                pred_spec,
                weights="quadratic",
            )
            if valid else None
        ),

        "passage_quote_verified_rate": (
            sum(
                pred["passage_quote_verified"]
                .lower() == "true"
                for gold, pred in matched
            ) / n
        ),
    }

    # ----------------------------------------------
    # Per-category metrics
    # ----------------------------------------------

    category_rows = label_report(
        true_cat,
        pred_cat,
        [f"C{i:02d}" for i in range(13)],
    )

    write_csv(
        CATEGORIES,
        category_rows,
    )

    # ----------------------------------------------
    # Per-framing metrics
    # ----------------------------------------------

    framing_rows = label_report(
        true_frame,
        pred_frame,
        ["talk", "plan", "use"],
    )

    write_csv(
        FRAMINGS,
        framing_rows,
    )

    # ----------------------------------------------
    # Save overall evaluation
    # ----------------------------------------------

    SUMMARY.write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )

    print("\n" + "=" * 55)
    print("GOLD SET EVALUATION")
    print("=" * 55)

    print(
        json.dumps(summary, indent=2)
    )

    print("\nResults saved to:")

    print(f"  {PREDICTIONS}")
    print(f"  {SUMMARY}")
    print(f"  {CATEGORIES}")
    print(f"  {FRAMINGS}")


# ==================================================
# 5. Main classification pipeline
# ==================================================

def main():

    parser = argparse.ArgumentParser(
        description="Evaluate classifier on the gold set."
    )

    parser.add_argument(
        "--model",
        default="gemini-3.5-flash-lite",
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=60,
    )

    parser.add_argument(
        "--delay",
        type=float,
        default=4,
    )

    args = parser.parse_args()

    if args.limit < 0 or args.delay < 0:
        parser.error(
            "--limit and --delay must be non-negative."
        )

    # ----------------------------------------------
    # Check the frozen codebook
    # ----------------------------------------------

    if not SKILL.is_file():
        raise FileNotFoundError(SKILL)

    codebook = SKILL.read_text(
        encoding="utf-8"
    )

    if "v1.0 - frozen" not in codebook:
        raise ValueError(
            "Expected frozen v1.0 SKILL.md"
        )

    if "unless a separate sentence" not in codebook:
        raise ValueError(
            "SKILL.md is missing the updated CHG11 rule."
        )

    # ----------------------------------------------
    # Load gold labels and passage text
    # ----------------------------------------------

    gold_rows = read_csv(GOLD)

    passage_rows = read_csv(PASSAGES)

    passage_map = {
        row["passage_id"]: row["text"]
        for row in passage_rows
    }

    if len(passage_map) != len(passage_rows):
        raise ValueError(
            "Duplicate passage IDs detected."
        )

    if len(gold_rows) != 60:
        raise ValueError(
            "Expected 60 gold labels."
        )

    gold_ids = {
        row["passage_id"]
        for row in gold_rows
    }

    if len(gold_ids) != len(gold_rows):
        raise ValueError(
            "Duplicate gold passage IDs."
        )

    missing = gold_ids - passage_map.keys()

    if missing:
        raise ValueError(
            f"Missing gold passages: {sorted(missing)}"
        )

    if any(
        not passage_map[pid].strip()
        for pid in gold_ids
    ):
        raise ValueError(
            "Empty gold passage text detected."
        )

    print(
        f"Loaded {len(passage_rows)} passages."
    )

    print("Matched 60/60 gold passages.")

    # ----------------------------------------------
    # Resume previous predictions
    # ----------------------------------------------

    existing = (
        read_csv(PREDICTIONS)
        if PREDICTIONS.exists()
        else []
    )

    if any(
        row["model"] != args.model
        or row["guardrails"] != "on"
        for row in existing
    ):
        raise ValueError(
            "Existing predictions use another model "
            "or guardrail configuration. "
            "Archive them before starting a new run."
        )

    done = {
        row["passage_id"]
        for row in existing
    }

    if (
        len(done) != len(existing)
        or not done <= gold_ids
    ):
        raise ValueError(
            "Invalid prediction checkpoint."
        )

    print(
        f"Previously completed: {len(done)}/60"
    )

    rules = Rules.load()

    processed = 0

    # ----------------------------------------------
    # Run Gemini on gold passages
    # ----------------------------------------------

    for gold in gold_rows:

        pid = gold["passage_id"]

        if pid in done:
            continue

        if processed >= args.limit:
            break

        passage = passage_map[pid]

        row = {
            field: ""
            for field in FIELDS
        }

        row.update({
            "gold_id": gold["gold_id"],
            "passage_id": pid,
            "model": args.model,
            "guardrails": "on",
        })

        try:

            # Only original passage text is sent
            # to the model. Gold answers are never
            # included in the model prompt.

            result = classify_with_openai(
                passage=passage,
                model=args.model,
                provider="gemini",
                rules=rules,
            )

            verification = verify_quote(
                result["evidence_quote"],
                passage,
            )

            row.update({
                key: result[key]
                for key in (
                    "category",
                    "framing",
                    "specificity",
                    "evidence_quote",
                    "rationale",
                )
            })

            row["passage_quote_verified"] = (
                verification["quote_verified"]
            )

            row["status"] = (
                "classified"
                if verification["quote_verified"]
                else "rejected"
            )

        except ClassificationError as exc:

            # Classification failed after retry.
            # Configuration errors should still stop
            # the pipeline.

            if not str(exc).startswith(
                "Classification failed after"
            ):
                raise

            row["status"] = "rejected"

            row["passage_quote_verified"] = False

            row["error"] = str(exc)

        except APIError as exc:

            # Stop on API errors without losing
            # previously completed predictions.

            print(f"\nAPI error: {exc}")

            print(
                "Checkpoint saved. "
                "Resume using the same command."
            )

            break

        # Save every completed result immediately.

        append_prediction(row)

        done.add(pid)

        processed += 1

        print(
            f"[{len(done)}/60] "
            f"{gold['gold_id']} "
            f"{row['category']} "
            f"{row['framing']} "
            f"{row['status']}",
            flush=True,
        )

        time.sleep(args.delay)

    # ----------------------------------------------
    # Calculate evaluation metrics
    # ----------------------------------------------

    if PREDICTIONS.exists():

        evaluate(
            gold_rows,
            read_csv(PREDICTIONS),
        )


if __name__ == "__main__":
    main()
