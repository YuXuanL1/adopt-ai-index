
import csv
import re
from pathlib import Path

from sklearn.metrics import (
    accuracy_score,
    f1_score,
    cohen_kappa_score,
    mean_absolute_error,
    precision_score,
    recall_score,
)

from part3_classify_passage import Rules


ROOT = Path(__file__).resolve().parent.parent
EVAL = ROOT / "eval"

GOLD = EVAL / "gold_labels.csv"
ON = EVAL / "gold_predictions_on.csv"
OFF = EVAL / "gold_predictions_off.csv"

OUTPUT = EVAL / "guardrails_comparison.csv"


def read_csv(path):
    with path.open(
        encoding="utf-8-sig", newline=""
    ) as f:
        return list(csv.DictReader(f))


def is_true(value):
    return str(value).strip().lower() == "true"


def index_rows(rows):
    result = {
        row["passage_id"]: row
        for row in rows
    }

    if len(result) != len(rows):
        raise ValueError("Duplicate passage IDs")

    return result


def evaluate(gold, predictions, rules, mode):

    pred_map = index_rows(predictions)
    gold_map = index_rows(gold)

    if len(gold) != 60:
        raise ValueError("Expected 60 gold passages")

    if set(pred_map) != set(gold_map):
        raise ValueError(
            "Predictions must match all 60 gold passages"
        )

    if any(
        p["guardrails"] != mode
        for p in predictions
    ):
        raise ValueError("Incorrect guardrail mode")

    aligned = [
        pred_map[g["passage_id"]]
        for g in gold
    ]

    if any(
        g["gold_id"] != p["gold_id"]
        for g, p in zip(gold, aligned)
    ):
        raise ValueError("Gold ID mismatch")

    accepted = [
        p["status"] == "classified"
        for p in aligned
    ]

    true_cat = [g["category"] for g in gold]
    true_frame = [g["framing"] for g in gold]

    pred_cat = [
        p["category"] if ok else "__rejected__"
        for p, ok in zip(aligned, accepted)
    ]

    pred_frame = [
        p["framing"] if ok else "__rejected__"
        for p, ok in zip(aligned, accepted)
    ]

    true_spec = []
    pred_spec = []

    invalid_categories = 0
    invalid_labels = 0
    verified_quotes = 0

    for g, p, ok in zip(gold, aligned, accepted):

        category = p["category"]
        framing = p["framing"]

        try:
            specificity = int(p["specificity"])
        except (ValueError, TypeError):
            specificity = None

        category_valid = category in rules.taxonomy

        label_valid = (
            category_valid
            and framing in rules.allowed(category)
            and specificity in range(1, 6)
            and (
                category != "C00"
                or specificity == 1
            )
        )

        if ok and not category_valid:
            invalid_categories += 1

        if ok and not label_valid:
            invalid_labels += 1

        if ok and is_true(
            p["passage_quote_verified"]
        ):
            verified_quotes += 1

        if ok and specificity in range(1, 6):
            true_spec.append(
                int(g["specificity"])
            )
            pred_spec.append(specificity)

    n = len(gold)

    actual_use = [
        f == "use" for f in true_frame
    ]

    predicted_use = [
        f == "use" for f in pred_frame
    ]

    c00_total = true_cat.count("C00")

    c00_correct = sum(
        a == "C00" and b == "C00"
        for a, b in zip(true_cat, pred_cat)
    )

    normalized_categories = []

    for category in pred_cat:
        match = re.fullmatch(
            r"(C\d{2})(?::.*)?",
            category,
        )

        normalized_categories.append(
            match.group(1)
            if match else category
        )

    return {
        "Sample Size": n,

        "Classified Outputs": sum(accepted),

        "Rejected Outputs": n - sum(accepted),

        "Category Accuracy": accuracy_score(
            true_cat, pred_cat
        ),

        "Category Accuracy (Normalized IDs)":
            accuracy_score(
                true_cat, normalized_categories
            ),

        "Category Macro-F1": f1_score(
            true_cat,
            pred_cat,
            labels=sorted(set(true_cat)),
            average="macro",
            zero_division=0,
        ),

        "Category Kappa": cohen_kappa_score(
            true_cat, pred_cat
        ),

        "Framing Accuracy": accuracy_score(
            true_frame, pred_frame
        ),

        "Framing Macro-F1": f1_score(
            true_frame,
            pred_frame,
            labels=["talk", "plan", "use"],
            average="macro",
            zero_division=0,
        ),

        "Framing Kappa": cohen_kappa_score(
            true_frame, pred_frame
        ),

        "Specificity Evaluated": len(true_spec),

        "Specificity Accuracy": (
            accuracy_score(true_spec, pred_spec)
            if true_spec else None
        ),

        "Specificity MAE": (
            mean_absolute_error(true_spec, pred_spec)
            if true_spec else None
        ),

        "Specificity Weighted Kappa": (
            cohen_kappa_score(
                true_spec,
                pred_spec,
                weights="quadratic",
            )
            if true_spec else None
        ),

        "Invalid Category Outputs":
            invalid_categories,

        "Invalid Category Rate":
            invalid_categories / n,

        "Invalid Label Outputs":
            invalid_labels,

        "Unverified Quotes in Classified Outputs":
            sum(accepted) - verified_quotes,

        "Quote Verification Rate":
            verified_quotes / n,

        "Predicted Use Count":
            sum(predicted_use),

        "False Use Predictions": sum(
            not a and b
            for a, b in zip(
                actual_use,
                predicted_use,
            )
        ),

        "Use Precision": precision_score(
            actual_use,
            predicted_use,
            zero_division=0,
        ),

        "Use Recall": recall_score(
            actual_use,
            predicted_use,
            zero_division=0,
        ),

        "C00 Correctly Identified":
            c00_correct,

        "C00 Recall": (
            c00_correct / c00_total
            if c00_total else None
        ),

        "C00 Missed":
            c00_total - c00_correct,
    }


def format_value(value):
    if value is None:
        return ""

    return f"{value:.4f}"


def main():

    rules = Rules.load()

    gold = read_csv(GOLD)
    on = read_csv(ON)
    off = read_csv(OFF)

    models_on = {p["model"] for p in on}
    models_off = {p["model"] for p in off}

    if (
        models_on != models_off
        or len(models_on) != 1
    ):
        raise ValueError(
            "Both experiments must use the same model"
        )

    on_metrics = evaluate(
        gold, on, rules, "on"
    )

    off_metrics = evaluate(
        gold, off, rules, "off"
    )

    rows = []

    for metric in on_metrics:

        without = off_metrics[metric]
        with_guardrails = on_metrics[metric]

        difference = (
            with_guardrails - without
            if without is not None
            and with_guardrails is not None
            else None
        )

        rows.append({
            "metric": metric,
            "guardrails_off": format_value(without),
            "guardrails_on": format_value(
                with_guardrails
            ),
            "change_on_minus_off": format_value(
                difference
            ),
        })

    with OUTPUT.open(
        "w", encoding="utf-8", newline=""
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=list(rows[0]),
        )

        writer.writeheader()
        writer.writerows(rows)

    print("\nGUARDRAILS COMPARISON")
    print("=" * 85)

    print(
        f"{'Metric':<45}"
        f"{'OFF':>12}"
        f"{'ON':>12}"
    )

    print("-" * 85)

    for row in rows:
        print(
            f"{row['metric']:<45}"
            f"{row['guardrails_off']:>12}"
            f"{row['guardrails_on']:>12}"
        )

    print("=" * 85)

    print(
        f"\nModel: {next(iter(models_on))}"
    )

    print(f"Results saved to: {OUTPUT}")


if __name__ == "__main__":
    main()
