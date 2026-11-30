
from typing import Any, Callable

from src.part3_classify_passage import (
    Rules,
    ClassificationError,
    classify_passage,
    validate_classification,
)
from src.part3_verify_quote import verify_quote


def classify_agent_passage(
    passage: str,
    filing_text: str,
    model_call: Callable[[str, dict], dict],
    model_name: str,
    rules: Rules | None = None,
) -> dict[str, Any]:
    """
    Classify one passage with quote-verification guardrails.

    - Validate category, framing, specificity, and quote.
    - Verify quote against full filing text.
    - Retry once with error feedback.
    - Flag a persistently unverified quote.
    """
    rules = rules or Rules.load()
    last_valid = None
    attempts = 0

    def checked_model_call(prompt, schema):
        nonlocal last_valid, attempts
        attempts += 1

        candidate = model_call(prompt, schema)

        # Reject malformed or invalid classification outputs.
        validated = validate_classification(
            candidate, passage, rules
        )

        last_valid = validated.copy()

        verification = verify_quote(
            validated["evidence_quote"],
            filing_text,
        )

        if not verification["quote_verified"]:
            raise ClassificationError(
                "The evidence_quote was not found in the "
                "original filing. Return a corrected quote "
                "copied directly from the passage."
            )

        return validated

    try:
        result = classify_passage(
            passage=passage,
            model_call=checked_model_call,
            rules=rules,
            max_attempts=2,
        )

        return {
            **result,
            "quote_verified": True,
            "verification_status": "accepted",
            "verification_attempts": attempts,
            "model": model_name,
            "guardrails": "on",
        }

    except ClassificationError:
        if last_valid is None:
            # No valid classification was produced.
            # Do not turn an invalid response into a label.
            raise

        return {
            **last_valid,
            "quote_verified": False,
            "verification_status": "flagged",
            "verification_attempts": attempts,
            "model": model_name,
            "guardrails": "on",
        }
