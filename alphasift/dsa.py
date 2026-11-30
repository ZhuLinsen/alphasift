# -*- coding: utf-8 -*-
"""Optional DSA integration for L3 deep analysis."""

from __future__ import annotations

import logging
from urllib.parse import urlparse, urlunparse

import requests

from alphasift.jsonutil import dumps_strict_json, finite_float, safe_int as _json_safe_int
from alphasift.models import Pick
from alphasift.normalize import safe_bool, safe_text


def _finite_or_default(value: object, default: float = 0.0) -> float:
    num = finite_float(value)
    return default if num is None else num


def _effective_timeout(value: object, *, default: float) -> float:
    num = finite_float(value)
    return num if num is not None and num > 0 else default


def _clean_risk_flags(value: object) -> list[str]:
    if isinstance(value, str):
        text = safe_text(value)
        return [text] if text else []
    if isinstance(value, (list, tuple, set)):
        return [text for item in value if (text := safe_text(item))]
    return []

logger = logging.getLogger(__name__)
_DEFAULT_ANALYZE_PATH = "/api/v1/analysis/analyze"
_ADVICE_SCORE_MAP = {
    "强烈买入": 10.0,
    "买入": 8.0,
    "增持": 5.0,
    "持有": 1.5,
    "中性": 0.0,
    "观望": -4.0,
    "减持": -8.0,
    "卖出": -12.0,
    "回避": -12.0,
}
_TREND_SCORE_MAP = {
    "看多": 4.0,
    "震荡": 0.0,
    "中性": 0.0,
    "看空": -6.0,
}


def analyze_picks_with_dsa(
    picks: list[Pick],
    *,
    run_id: str,
    api_url: str,
    report_type: str = "detailed",
    max_picks: int = 3,
    timeout_sec: float = 120.0,
    force_refresh: bool = False,
    notify: bool = False,
) -> tuple[list[Pick], list[str]]:
    """Run DSA deep analysis for the top picks and attach results in place."""
    if isinstance(api_url, bool):
        raise ValueError("DSA_API_URL is required when deep_analysis=True")
    clean_url = safe_text(api_url)
    if not clean_url:
        raise ValueError("DSA_API_URL is required when deep_analysis=True")
    analyze_limit = max(_json_safe_int(max_picks, default=0), 0)
    if analyze_limit <= 0:
        return picks, []

    analyze_count = min(analyze_limit, len(picks))
    degradation: list[str] = []
    endpoint = build_dsa_analyze_url(clean_url)

    for idx, pick in enumerate(picks):
        if idx >= analyze_count:
            pick.deep_analysis_status = "skipped"
            continue

        try:
            result = call_dsa_analysis(
                endpoint,
                stock_code=pick.code,
                stock_name=pick.name,
                report_type=report_type,
                query_id=f"{run_id}-{pick.rank}-{pick.code}",
                timeout_sec=timeout_sec,
                force_refresh=force_refresh,
                notify=notify,
            )
            pick.deep_analysis_status = "completed"
            pick.deep_analysis_query_id = safe_text(result.get("query_id"))
            pick.deep_analysis_result = result
            pick.deep_analysis_summary = extract_deep_analysis_summary(result)
            _attach_deep_analysis_fields(pick, result)
        except Exception as exc:
            logger.warning("DSA deep analysis failed for %s: %s", pick.code, exc)
            pick.deep_analysis_status = "failed"
            pick.deep_analysis_error = str(exc)
            degradation.append(f"DSA deep analysis failed for {pick.code}: {exc}")

    return picks, degradation


def build_dsa_analyze_url(api_url: str) -> str:
    """Accept a base URL or a full endpoint URL."""
    if isinstance(api_url, bool):
        raise ValueError("DSA_API_URL must be an http:// or https:// URL")
    stripped = safe_text(api_url)
    if not stripped or any(ch.isspace() or ord(ch) < 32 for ch in stripped):
        raise ValueError("DSA_API_URL must be an http:// or https:// URL")
    try:
        parsed = urlparse(stripped)
    except ValueError as exc:
        raise ValueError("DSA_API_URL must be an http:// or https:// URL") from exc
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        raise ValueError("DSA_API_URL must be an http:// or https:// URL")
    if parsed.path and parsed.path not in ("", "/"):
        return stripped.rstrip("/")
    return urlunparse(parsed._replace(path=_DEFAULT_ANALYZE_PATH))


def check_dsa_readiness(api_url: str, *, timeout_sec: float = 5.0) -> dict:
    """Best-effort DSA endpoint readiness probe for CLI/runtime diagnostics."""
    if isinstance(api_url, bool):
        return {
            "available": False,
            "status": "invalid_url",
            "endpoint": "",
            "http_status": None,
            "error": "DSA_API_URL must be an http:// or https:// URL",
        }
    clean_url = safe_text(api_url)
    if not clean_url:
        return {
            "available": False,
            "status": "missing_url",
            "endpoint": "",
            "http_status": None,
            "error": "DSA_API_URL is not configured",
        }

    try:
        endpoint = build_dsa_analyze_url(clean_url)
    except ValueError as exc:
        return {
            "available": False,
            "status": "invalid_url",
            "endpoint": "",
            "http_status": None,
            "error": str(exc),
        }
    try:
        response = requests.get(endpoint, timeout=_effective_timeout(timeout_sec, default=5.0))
    except requests.RequestException as exc:
        return {
            "available": False,
            "status": "unreachable",
            "endpoint": endpoint,
            "http_status": None,
            "error": str(exc),
        }

    status_code = _json_safe_int(getattr(response, "status_code", 0), default=0)
    if status_code in {200, 204, 405, 422}:
        status = "route_present"
        available = True
    elif status_code in {401, 403}:
        status = "unauthorized"
        available = False
    elif status_code == 404:
        status = "route_missing"
        available = False
    else:
        status = "unexpected_status"
        available = False

    return {
        "available": available,
        "status": status,
        "endpoint": endpoint,
        "http_status": status_code,
        "error": "" if available else _safe_str(getattr(response, "text", ""))[:280],
    }


def call_dsa_analysis(
    endpoint: str,
    *,
    stock_code: str,
    stock_name: str = "",
    report_type: str = "detailed",
    query_id: str = "",
    timeout_sec: float = 120.0,
    force_refresh: bool = False,
    notify: bool = False,
) -> dict:
    """Call the DSA sync analysis endpoint and return parsed JSON."""
    target_endpoint = build_dsa_analyze_url(endpoint)
    clean_code = safe_text(stock_code)
    clean_name = safe_text(stock_name)
    payload = {
        "stock_code": clean_code,
        "report_type": safe_text(report_type) or "detailed",
        "force_refresh": safe_bool(force_refresh) is True,
        "async_mode": False,
        "stock_name": clean_name or None,
        "original_query": clean_code,
        "selection_source": "import",
        "notify": safe_bool(notify) is True,
    }
    if query_id:
        # The current DSA public API does not require query_id,
        # but we keep it in the payload for forward compatibility.
        payload["query_id"] = safe_text(query_id)

    response = requests.post(target_endpoint, json=payload, timeout=_effective_timeout(timeout_sec, default=120.0))
    response.raise_for_status()
    try:
        body = response.json()
    except ValueError:
        return {"raw_text": response.text}
    if not isinstance(body, dict):
        return {"raw_result": body}
    return body


def extract_deep_analysis_summary(result: dict) -> str:
    """Best-effort extraction of a short summary from a DSA response."""
    if not isinstance(result, dict):
        return ""

    for key in ("summary", "analysis_summary", "conclusion", "message"):
        value = result.get(key)
        if isinstance(value, str) and (text := safe_text(value)):
            return text

    report = result.get("report")
    if isinstance(report, dict):
        summary = report.get("summary")
        if isinstance(summary, str) and (text := safe_text(summary)):
            return text
        if isinstance(summary, dict):
            for key in (
                "analysis_summary",
                "summary",
                "conclusion",
                "recommendation",
                "operation_advice",
                "signal_level",
            ):
                value = summary.get(key)
                if isinstance(value, str) and (text := safe_text(value)):
                    return text
            rendered = dumps_strict_json(summary, indent=None)
            return rendered[:280]

    rendered = dumps_strict_json(result, indent=None)
    return rendered[:280]


def apply_dsa_overlay(picks: list[Pick]) -> list[Pick]:
    """Use DSA structured output as the final low-frequency risk/alpha overlay."""
    rescored: list[tuple[int, Pick]] = []
    for idx, pick in enumerate(picks):
        base_score = _finite_or_default(pick.final_score, 0.0)
        if pick.deep_analysis_status == "completed":
            base_score += _compute_dsa_overlay_score(pick)
        pick.final_score = round(base_score, 4)
        rescored.append((idx, pick))

    rescored.sort(key=lambda item: (-_finite_or_default(item[1].final_score, 0.0), item[0]))
    reranked = [pick for _, pick in rescored]
    for i, pick in enumerate(reranked, start=1):
        pick.rank = i
    return reranked


def _attach_deep_analysis_fields(pick: Pick, result: dict) -> None:
    summary = _extract_report_summary(result)
    trend = _extract_trend_result(result)

    pick.deep_analysis_signal_score = _safe_int(trend.get("signal_score"))
    pick.deep_analysis_sentiment_score = _safe_int(summary.get("sentiment_score"))
    pick.deep_analysis_operation_advice = _safe_str(summary.get("operation_advice"))
    pick.deep_analysis_trend_prediction = _safe_str(summary.get("trend_prediction"))
    pick.deep_analysis_risk_flags = _extract_risk_flags(trend)


def _compute_dsa_overlay_score(pick: Pick) -> float:
    score = 0.0

    signal_score = finite_float(pick.deep_analysis_signal_score)
    if signal_score is not None:
        score += (signal_score - 50) * 0.20
    sentiment_score = finite_float(pick.deep_analysis_sentiment_score)
    if sentiment_score is not None:
        score += (sentiment_score - 50) * 0.12

    advice = safe_text(pick.deep_analysis_operation_advice)
    score += _ADVICE_SCORE_MAP.get(advice, 0.0)

    trend = safe_text(pick.deep_analysis_trend_prediction)
    score += _TREND_SCORE_MAP.get(trend, 0.0)

    risk_flags = _clean_risk_flags(pick.deep_analysis_risk_flags)
    if risk_flags:
        score -= min(len(risk_flags) * 2.0, 6.0)

    return score


def _extract_report_summary(result: dict) -> dict:
    report = result.get("report")
    if not isinstance(report, dict):
        return {}
    summary = report.get("summary")
    return summary if isinstance(summary, dict) else {}


def _extract_trend_result(result: dict) -> dict:
    report = result.get("report")
    if not isinstance(report, dict):
        return {}
    details = report.get("details")
    if not isinstance(details, dict):
        return {}
    context_snapshot = details.get("context_snapshot")
    if not isinstance(context_snapshot, dict):
        return {}
    trend = context_snapshot.get("trend_result")
    return trend if isinstance(trend, dict) else {}


def _extract_risk_flags(trend_result: dict) -> list[str]:
    return _clean_risk_flags(trend_result.get("risk_factors"))


def _safe_int(value: object) -> int | None:
    num = finite_float(value)
    return None if num is None else int(num)


def _safe_str(value: object) -> str:
    if isinstance(value, bool):
        return ""
    return safe_text(value)
