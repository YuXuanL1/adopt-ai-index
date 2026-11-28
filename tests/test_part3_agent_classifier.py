
from src.part3_agent_classifier import classify_agent_passage


def make_result(quote):
    return {
        "category": "C09",
        "framing": "use",
        "specificity": 3,
        "evidence_quote": quote,
        "rationale": "AI supports employee productivity.",
    }


def test_agent_accepts_verified_quote():
    passage = "Employees use AI assistants."

    def mock_model(prompt, schema):
        return make_result(passage)

    result = classify_agent_passage(
        passage=passage,
        filing_text=passage,
        model_call=mock_model,
        model_name="mock",
    )

    assert result["quote_verified"] is True
    assert result["verification_status"] == "accepted"
    assert result["verification_attempts"] == 1
    assert result["guardrails"] == "on"


def test_agent_retries_with_feedback():
    passage = (
        "Employees use AI assistants. "
        "AI improves internal productivity."
    )
    filing = "Employees use AI assistants."
    prompts = []

    def mock_model(prompt, schema):
        prompts.append(prompt)

        if len(prompts) == 1:
            return make_result(
                "AI improves internal productivity."
            )

        return make_result(
            "Employees use AI assistants."
        )

    result = classify_agent_passage(
        passage=passage,
        filing_text=filing,
        model_call=mock_model,
        model_name="mock",
    )

    assert result["quote_verified"] is True
    assert result["verification_attempts"] == 2
    assert "not found" in prompts[1]


def test_agent_flags_unverified_quote():
    passage = "Employees use AI assistants."
    filing = "The firm is exploring AI applications."

    def mock_model(prompt, schema):
        return make_result(passage)

    result = classify_agent_passage(
        passage=passage,
        filing_text=filing,
        model_call=mock_model,
        model_name="mock",
    )

    assert result["quote_verified"] is False
    assert result["verification_status"] == "flagged"
    assert result["verification_attempts"] == 2
