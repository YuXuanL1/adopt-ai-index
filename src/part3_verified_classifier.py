
from typing import Any, Callable

from src.part3_verify_quote import verify_classification


def classify_with_verification(
    classify_fn: Callable[[], dict[str, Any]],
    filing_text: str,
) -> dict[str, Any]:
    """
    Call a passage classifier and verify its evidence.

    Maximum attempts: 2 (initial call + one retry).

    classify_fn must return:
        category, framing, specificity,
        evidence_quote, rationale
    """
    for attempt in range(1, 3):
        classification = classify_fn()

        result = verify_classification(
            classification,
            filing_text,
        )

        result["verification_attempts"] = attempt

        if result["quote_verified"]:
            result["verification_status"] = "accepted"
            return result

    result["verification_status"] = "flagged"
    return result
