# -*- coding: utf-8 -*-
"""Shared normalization and safe parsing helpers."""

from __future__ import annotations

import math
import re

def _has_foreign_yahoo_suffix(text: str) -> bool:
    from alphasift.markets import has_foreign_yahoo_suffix

    return has_foreign_yahoo_suffix(text)


_NULL_TEXT_VALUES = {"", "nan", "none", "<na>", "na", "null"}

# US-style ticker: ASCII letters/digits with optional dot/dash separators,
# at least one letter (pure digits are A-share codes).
_TICKER_RE = re.compile(r"^(?=.*[A-Za-z])[A-Za-z0-9][A-Za-z0-9.\-]{0,19}$")


def _unwrap_scalar(value: object) -> object:
    """Unwrap 0-d scalar objects (such as NumPy scalars) into Python primitives."""
    if isinstance(value, (str, bytes, bool, int, float)):
        return value
    ndim = getattr(value, "ndim", None)
    item = getattr(value, "item", None)
    if (ndim is None or ndim == 0) and callable(item):
        try:
            return item()
        except Exception:  # noqa: BLE001
            return value
    return value


def safe_text(value: object, *, max_len: int | None = None) -> str:
    """Return cleaned text, treating common null spellings as empty."""
    if value is None or type(value).__name__ == "NaTType":
        return ""
    value = _unwrap_scalar(value)
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return ""
    text = str(value).strip()
    if text.lower() in _NULL_TEXT_VALUES:
        return ""
    if max_len is not None and not isinstance(max_len, bool):
        try:
            limit = max(0, int(max_len))
        except (TypeError, ValueError):
            return text
        return text[:limit]
    return text


def normalize_code(value: object, *, width: int = 6, allow_ticker: bool = False) -> str:
    """Normalize A-share style stock codes from numeric, prefixed, or suffixed text.

    A-share recognition always takes precedence and is unchanged. With
    ``allow_ticker=True``, text with no embedded A-share code that looks like
    a US-style ticker (AAPL, BRK-B) passes through uppercased instead of
    normalizing to "". Only opt in for structured code fields (snapshot rows,
    LLM ranking JSON, stored picks) — free-text mining paths must stay strict
    so garbage tokens keep dropping to "".
    """
    value = _unwrap_scalar(value)
    if isinstance(value, bool):
        return ""
    eff_width = 6
    if not isinstance(width, bool):
        try:
            parsed_width = int(width)
            if parsed_width > 0:
                eff_width = parsed_width
        except (TypeError, ValueError):
            pass
    text = safe_text(value, max_len=80)
    if not text:
        return ""
    if text.endswith(".0") and text[:-2].isdigit():
        text = text[:-2]
    if text.isdigit():
        return text.zfill(eff_width)[-eff_width:]
    if allow_ticker and _has_foreign_yahoo_suffix(text):
        # 005930.KS / 0700.HK / 7203.T: the suffix is the market, keep it.
        return text.upper()
    match = re.search(r"(?<!\d)(\d{6})(?!\d)", text)
    if match:
        return match.group(1)
    if allow_ticker and _TICKER_RE.match(text):
        return text.upper()
    digits = "".join(ch for ch in text if ch.isdigit())
    return digits.zfill(eff_width)[-eff_width:] if digits else ""


def safe_float(value: object, default: float | None = None) -> float | None:
    """Parse a float from loose snapshot/provider values."""
    value = _unwrap_scalar(value)
    if isinstance(value, bool):
        return default
    text = safe_text(value)
    if not text or text in {"-", "--"}:
        return default
    try:
        parsed = float(text.replace("%", "").replace(",", ""))
    except (TypeError, ValueError):
        return default
    if not math.isfinite(parsed):
        return default
    return parsed


def safe_int(value: object, default: int | None = None) -> int | None:
    """Parse an int from loose numeric values."""
    parsed = safe_float(value)
    if parsed is None:
        return default
    return int(parsed)


def safe_bool(value: object) -> bool | None:
    """Parse a bool when the input is present, otherwise return None."""
    value = _unwrap_scalar(value)
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        if not math.isfinite(value):
            return None
        if value == 1:
            return True
        if value == 0:
            return False
    text = safe_text(value)
    if not text:
        return None
    return text.lower() in {"1", "1.0", "true", "yes", "on"}


def bounded_float(value: object, *, low: float, high: float) -> float | None:
    """Parse and clamp a float to an inclusive range."""
    low_f = safe_float(low)
    high_f = safe_float(high)
    if low_f is None or high_f is None:
        return None
    if low_f > high_f:
        low_f, high_f = high_f, low_f
    parsed = safe_float(value)
    if parsed is None:
        return None
    return max(low_f, min(parsed, high_f))


def safe_string_list(value: object, *, max_len: int = 80) -> list[str]:
    """Return a cleaned string list from list-like API payload fields."""
    if not isinstance(value, (list, tuple)):
        return []
    return [
        text
        for text in (safe_text(item, max_len=max_len) for item in value)
        if text
    ]
