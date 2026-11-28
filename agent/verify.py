"""Person C's quote checker, plugged into the agent (replaces the stand-in automatically).

The agent calls verify_quote(quote, filing_text) -> bool; C's version returns a dict,
so this returns its quote_verified field. No model call - pure text matching.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.part3_verify_quote import verify_quote as _c_verify_quote  # noqa: E402


def verify_quote(quote: str, filing_text: str) -> bool:
    return bool(_c_verify_quote(quote, filing_text)["quote_verified"])
