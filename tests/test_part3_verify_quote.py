
from src.part3_verify_quote import (
    normalize_text,
    verify_quote,
    verify_classification,
)


def test_exact_quote():
    filing = "The firm uses AI to improve customer service."
    quote = "The firm uses AI to improve customer service."

    result = verify_quote(quote, filing)
    assert result["quote_verified"] is True


def test_whitespace_normalization():
    filing = "The firm uses AI to\n improve customer service."
    quote = "The firm uses AI to improve customer service."

    assert verify_quote(quote, filing)["quote_verified"] is True


def test_hyphenated_line_break():
    filing = "AI improves employee productiv-\nity."
    quote = "AI improves employee productivity."

    assert verify_quote(quote, filing)["quote_verified"] is True


def test_hallucinated_quote():
    filing = "The firm is exploring AI applications."
    quote = "The firm deployed AI and reduced costs by 40%."

    result = verify_quote(quote, filing)

    assert result["quote_verified"] is False
    assert "not found" in result["reason"]


def test_empty_quote():
    result = verify_quote("", "The firm uses AI.")

    assert result["quote_verified"] is False


def test_missing_filing():
    result = verify_quote("The firm uses AI.", "")

    assert result["quote_verified"] is False


def test_classification_verification():
    classification = {
        "passage_id": "test-001",
        "category": "C09",
        "framing": "use",
        "specificity": 3,
        "evidence_quote": "Employees use AI assistants.",
        "rationale": "AI is used by employees.",
    }

    filing = "Employees use AI assistants."

    result = verify_classification(
        classification,
        filing,
    )

    assert result["quote_verified"] is True
    assert result["category"] == "C09"


def test_normalize_text():
    text = "AI   improves\n\nproductivity."

    assert normalize_text(text) == (
        "AI improves productivity."
    )


def test_quote_is_not_paraphrased():
    filing = "The firm uses AI to improve efficiency."
    quote = "The company uses AI to improve efficiency."

    assert verify_quote(quote, filing)["quote_verified"] is False
