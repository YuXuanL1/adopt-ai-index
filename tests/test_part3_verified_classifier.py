
from src.part3_verified_classifier import (
    classify_with_verification,
)


def test_valid_quote_first_attempt():
    calls = 0

    def mock_classifier():
        nonlocal calls
        calls += 1
        return {
            "category": "C09",
            "framing": "use",
            "specificity": 3,
            "evidence_quote": "Employees use AI assistants.",
            "rationale": "Employees use AI.",
        }

    result = classify_with_verification(
        mock_classifier,
        "Employees use AI assistants.",
    )

    assert calls == 1
    assert result["quote_verified"] is True
    assert result["verification_status"] == "accepted"
    assert result["verification_attempts"] == 1


def test_retry_succeeds():
    calls = 0

    def mock_classifier():
        nonlocal calls
        calls += 1

        quote = (
            "AI reduced costs by 50%."
            if calls == 1
            else "The firm uses AI for fraud detection."
        )

        return {
            "category": "C01",
            "framing": "use",
            "specificity": 3,
            "evidence_quote": quote,
            "rationale": "AI is used for fraud detection.",
        }

    result = classify_with_verification(
        mock_classifier,
        "The firm uses AI for fraud detection.",
    )

    assert calls == 2
    assert result["quote_verified"] is True
    assert result["verification_status"] == "accepted"
    assert result["verification_attempts"] == 2


def test_retry_fails_and_flags():
    calls = 0

    def mock_classifier():
        nonlocal calls
        calls += 1

        return {
            "category": "C07",
            "framing": "use",
            "specificity": 5,
            "evidence_quote": "AI saved 10 million dollars.",
            "rationale": "AI generated cost savings.",
        }

    result = classify_with_verification(
        mock_classifier,
        "The firm is exploring AI applications.",
    )

    assert calls == 2
    assert result["quote_verified"] is False
    assert result["verification_status"] == "flagged"
    assert result["verification_attempts"] == 2
