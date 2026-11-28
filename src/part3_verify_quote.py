
import re
import unicodedata
from typing import Any


def normalize_text(text: str) -> str:
    """
    Normalize formatting differences without changing
    the meaning of the evidence.

    Handles:
    - Unicode text variants
    - Non-breaking spaces
    - Line-break hyphenation
    - Repeated whitespace
    """
    text = unicodedata.normalize("NFC", text)

    # Join words broken by a line-ending hyphen.
    # Example: "technol-\nogy" -> "technology"
    text = re.sub(
        r"(?<=[A-Za-z])-\s*\n\s*(?=[A-Za-z])",
        "",
        text,
    )

    # Normalize whitespace, including newlines and tabs.
    text = re.sub(r"\s+", " ", text)

    return text.strip()


def verify_quote(
    quote: str,
    filing_text: str,
) -> dict[str, Any]:
    """
    Verify an evidence quote against the source filing.

    Args:
        quote: Exact evidence sentence returned by the LLM.
        filing_text: Full original SEC filing text.

    Returns:
        dict containing:
            quote_verified: bool
            reason: str
            normalized_quote: str

    This function does not call an LLM.
    """
    if not isinstance(quote, str) or not quote.strip():
        return {
            "quote_verified": False,
            "reason": "Empty or invalid evidence quote",
            "normalized_quote": "",
        }

    if not isinstance(filing_text, str) or not filing_text.strip():
        return {
            "quote_verified": False,
            "reason": "Missing filing text",
            "normalized_quote": normalize_text(quote),
        }

    normalized_quote = normalize_text(quote)
    normalized_filing = normalize_text(filing_text)

    verified = normalized_quote in normalized_filing

    return {
        "quote_verified": verified,
        "reason": (
            "Quote found in original filing"
            if verified
            else "Quote not found verbatim in original filing"
        ),
        "normalized_quote": normalized_quote,
    }


def verify_classification(
    classification: dict[str, Any],
    filing_text: str,
) -> dict[str, Any]:
    """
    Add quote verification to a classification result.

    The classification is not accepted as verified unless
    its evidence quote matches the filing.
    """
    result = classification.copy()

    verification = verify_quote(
        quote=result.get("evidence_quote", ""),
        filing_text=filing_text,
    )

    result["quote_verified"] = verification["quote_verified"]
    result["verification_reason"] = verification["reason"]

    return result
