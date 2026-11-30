# -*- coding: utf-8 -*-
"""Optional L3 post-ranking analyzers.

DSA is one analyzer backend. The pipeline can also use local scorecards or an
external HTTP scoring tool without making DSA part of the core selection path.
"""

from __future__ import annotations

from dataclasses import asdict
from urllib.parse import urlsplit

import requests

from alphasift.config import Config
from alphasift.dsa import analyze_picks_with_dsa, apply_dsa_overlay
from alphasift.jsonutil import finite_float, json_safe, safe_int
from alphasift.models import Pick
from alphasift.normalize import (
    normalize_code,
    safe_text,
)


def _finite_or_default(value: object, default: float) -> float:
    num = finite_float(value)
    return default if num is None else num


def _effective_timeout(value: object, *, default: float = 15.0) -> float:
    num = finite_float(value)
    return num if num is not None and num > 0 else default


def _clean_string_items(value: object) -> list[str]:
    if value is None or isinstance(value, (bool, dict)):
        return []
    if isinstance(value, str):
        text = safe_text(value)
        return [text] if text else []
    if isinstance(value, (list, tuple, set)):
        return [text for item in value if (text := safe_text(item))]
    return []


def _normalize_code(value: object) -> str:
    # Pick codes and analyzer response code fields are structured, so
    # US tickers may pass through (see normalize_code docstring).
    return normalize_code(value, allow_ticker=True)

SUPPORTED_POST_ANALYZERS = {"dsa", "scorecard", "external_http"}
_DEFAULT_SCORECARD_PROFILE = {
    "value_quality_value_min": 75.0,
    "value_quality_stability_min": 65.0,
    "value_quality_bonus": 2.4,
    "capital_confirmed_momentum_min": 72.0,
    "capital_confirmed_activity_min": 65.0,
    "capital_confirmed_bonus": 1.8,
    "controlled_reversal_min": 75.0,
    "controlled_reversal_bonus": 1.2,
    "hot_money_activity_min": 90.0,
    "hot_money_stability_max": 45.0,
    "hot_money_penalty": 2.5,
    "volume_spike_ratio": 5.0,
    "volume_spike_penalty": 1.2,
    "high_llm_confidence": 0.75,
    "high_llm_confidence_bonus": 0.8,
    "low_llm_confidence": 0.40,
    "low_llm_confidence_penalty": 1.0,
    "catalyst_bonus": 0.5,
    "catalyst_bonus_cap": 1.5,
    "llm_risk_penalty": 0.8,
    "llm_risk_penalty_cap": 2.4,
    "score_delta_cap": 8.0,
}


def normalize_post_analyzers(analyzers: list[str] | str | None) -> list[str]:
    """Normalize comma-separated/repeated analyzer names."""
    if analyzers is None or isinstance(analyzers, bool):
        return []
    if isinstance(analyzers, str):
        raw_items: list[object] = [analyzers]
    elif isinstance(analyzers, (list, tuple, set)):
        raw_items = list(analyzers)
    else:
        raw_items = [analyzers]

    result: list[str] = []
    seen = set()
    for raw in raw_items:
        if isinstance(raw, bool):
            raise ValueError(
                f"Unknown post analyzer '{raw}'. "
                f"Supported: {', '.join(sorted(SUPPORTED_POST_ANALYZERS))}"
            )
        text = safe_text(raw)
        if not text:
            continue
        for item in text.split(","):
            name = safe_text(item).lower()
            if not name or name in seen:
                continue
            if name not in SUPPORTED_POST_ANALYZERS:
                raise ValueError(
                    f"Unknown post analyzer '{name}'. "
                    f"Supported: {', '.join(sorted(SUPPORTED_POST_ANALYZERS))}"
                )
            seen.add(name)
            result.append(name)
    return result


def _resolve_analyzer_names(analyzer_names: list[str] | str | None) -> list[str]:
    if analyzer_names is None or isinstance(analyzer_names, bool):
        return []
    if isinstance(analyzer_names, str):
        return normalize_post_analyzers(analyzer_names)
    if isinstance(analyzer_names, (list, tuple, set)):
        raw_items = list(analyzer_names)
    else:
        return []

    result: list[str] = []
    seen: set[str] = set()
    for raw in raw_items:
        if isinstance(raw, bool):
            continue
        text = safe_text(raw)
        if not text:
            continue
        for item in text.split(","):
            name = safe_text(item).lower()
            if not name or name in seen:
                continue
            seen.add(name)
            result.append(name)
    return result


def run_post_analyzers(
    picks: list[Pick],
    *,
    analyzer_names: list[str] | str,
    run_id: str,
    config: Config,
    max_picks: int | None = None,
    scorecard_profile: dict[str, object] | None = None,
) -> tuple[list[Pick], list[str]]:
    """Run selected post analyzers and re-rank by final_score."""
    names = _resolve_analyzer_names(analyzer_names)
    if not picks or not names:
        return picks, []

    degradation: list[str] = []
    result = picks

    for analyzer in names:
        if analyzer == "dsa":
            default_max = max(safe_int(config.post_analysis_max_picks, default=1), 0)
            max_count = default_max if max_picks is None else max(safe_int(max_picks, default=default_max), 0)
            result, messages = _run_dsa_analyzer(result, run_id=run_id, config=config, max_picks=max_count)
        elif analyzer == "scorecard":
            max_count = len(result) if max_picks is None else max(safe_int(max_picks, default=len(result)), 0)
            result, messages = _run_scorecard_analyzer(
                result,
                max_picks=max_count,
                profile=scorecard_profile,
            )
        elif analyzer == "external_http":
            default_max = max(safe_int(config.post_analysis_max_picks, default=1), 0)
            max_count = default_max if max_picks is None else max(safe_int(max_picks, default=default_max), 0)
            result, messages = _run_external_http_analyzer(result, run_id=run_id, config=config, max_picks=max_count)
        else:
            messages = [f"Unknown post analyzer skipped: {analyzer}"]
        degradation.extend(messages)

    result.sort(key=lambda item: _finite_or_default(item.final_score, 0.0), reverse=True)
    for i, pick in enumerate(result, start=1):
        pick.rank = i
    return result, degradation


def _run_dsa_analyzer(
    picks: list[Pick],
    *,
    run_id: str,
    config: Config,
    max_picks: int,
) -> tuple[list[Pick], list[str]]:
    if isinstance(config.dsa_api_url, bool) or not safe_text(config.dsa_api_url):
        raise ValueError("post analyzer 'dsa' requested but DSA_API_URL is not configured")

    before_scores = {pick.code: _finite_or_default(pick.final_score, 0.0) for pick in picks}
    analyzed, degradation = analyze_picks_with_dsa(
        picks,
        run_id=run_id,
        api_url=config.dsa_api_url,
        report_type=config.dsa_report_type,
        max_picks=max_picks,
        timeout_sec=config.dsa_timeout_sec,
        force_refresh=config.dsa_force_refresh,
        notify=config.dsa_notify,
    )
    analyzed = apply_dsa_overlay(analyzed)
    for pick in analyzed:
        status = safe_text(pick.deep_analysis_status)
        summary = safe_text(pick.deep_analysis_summary)
        after_score = _finite_or_default(pick.final_score, 0.0)
        delta = round(after_score - before_scores.get(pick.code, after_score), 4)
        _record_post_result(
            pick,
            "dsa",
            status=status,
            summary=summary,
            score_delta=delta,
            payload=pick.deep_analysis_result if isinstance(pick.deep_analysis_result, dict) else {},
            risk_flags=_clean_string_items(pick.deep_analysis_risk_flags),
            tags=["dsa"] if status == "completed" else [],
        )
    return analyzed, degradation


def _run_scorecard_analyzer(
    picks: list[Pick],
    *,
    max_picks: int,
    profile: dict[str, object] | None = None,
) -> tuple[list[Pick], list[str]]:
    for idx, pick in enumerate(picks):
        if idx >= max_picks:
            _record_post_result(pick, "scorecard", status="skipped", summary="", score_delta=0.0)
            continue
        delta, flags, tags, summary = _scorecard_delta(pick, profile=profile)
        pick.final_score = round(_finite_or_default(pick.final_score, 0.0) + delta, 4)
        pick.risk_flags = _unique([*_clean_string_items(pick.risk_flags), *flags])
        _record_post_result(
            pick,
            "scorecard",
            status="completed",
            summary=summary,
            score_delta=delta,
            payload={"risk_flags": flags, "tags": tags},
            risk_flags=flags,
            tags=tags,
        )
    return picks, []


def _validated_analyzer_url(raw_url: object) -> str:
    if isinstance(raw_url, bool):
        raise ValueError("post analyzer 'external_http' requested but POST_ANALYZER_URL is not configured")
    analyzer_url = safe_text(raw_url)
    if not analyzer_url:
        raise ValueError("post analyzer 'external_http' requested but POST_ANALYZER_URL is not configured")
    if any(ch.isspace() or ord(ch) < 32 for ch in analyzer_url):
        raise ValueError("POST_ANALYZER_URL must start with http:// or https:// and contain a valid host")
    try:
        parsed = urlsplit(analyzer_url)
    except ValueError as exc:
        raise ValueError("POST_ANALYZER_URL must start with http:// or https:// and contain a valid host") from exc
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise ValueError("POST_ANALYZER_URL must start with http:// or https:// and contain a valid host")
    return analyzer_url


def _run_external_http_analyzer(
    picks: list[Pick],
    *,
    run_id: str,
    config: Config,
    max_picks: int,
) -> tuple[list[Pick], list[str]]:
    analyzer_url = _validated_analyzer_url(config.post_analyzer_url)

    if max_picks <= 0:
        for pick in picks:
            _record_post_result(pick, "external_http", status="skipped", summary="", score_delta=0.0)
        return picks, []

    target_picks = picks[:max_picks]
    candidates = [asdict(pick) for pick in target_picks]
    response = requests.post(
        analyzer_url,
        json=json_safe({"run_id": run_id, "candidates": candidates}),
        timeout=_effective_timeout(config.post_analyzer_timeout_sec, default=15.0),
    )
    response.raise_for_status()
    body = response.json()
    if isinstance(body, list):
        items = body
    elif isinstance(body, dict):
        items = body.get("ranked", [])
    else:
        items = []
    if not isinstance(items, list):
        raise ValueError("external_http analyzer response must be a list or contain ranked=list")

    by_code = {code: pick for pick in target_picks if (code := _normalize_code(pick.code))}
    for item in items:
        if not isinstance(item, dict):
            continue
        code = _normalize_code(item.get("code", ""))
        if not code:
            continue
        pick = by_code.get(code)
        if pick is None:
            continue
        delta = _finite_or_default(item.get("score_delta"), 0.0)
        summary = safe_text(item.get("summary"))
        risk_flags = _clean_string_items(item.get("risk_flags"))
        tags = _clean_string_items(item.get("tags"))
        pick.final_score = round(_finite_or_default(pick.final_score, 0.0) + delta, 4)
        pick.risk_flags = _unique([*_clean_string_items(pick.risk_flags), *risk_flags])
        _record_post_result(
            pick,
            "external_http",
            status="completed",
            summary=summary,
            score_delta=delta,
            payload=json_safe(item),
            risk_flags=risk_flags,
            tags=tags,
        )

    for pick in picks[max_picks:]:
        _record_post_result(pick, "external_http", status="skipped", summary="", score_delta=0.0)
    return picks, []


def _scorecard_delta(
    pick: Pick,
    *,
    profile: dict[str, object] | None = None,
) -> tuple[float, list[str], list[str], str]:
    profile = _scorecard_profile(profile)
    factors = pick.factor_scores if isinstance(pick.factor_scores, dict) else {}
    value = _finite_or_default(factors.get("value"), 50.0)
    stability = _finite_or_default(factors.get("stability"), 50.0)
    momentum = _finite_or_default(factors.get("momentum"), 50.0)
    activity = _finite_or_default(factors.get("activity"), 50.0)
    reversal = _finite_or_default(factors.get("reversal"), 50.0)

    delta = 0.0
    flags: list[str] = []
    tags: list[str] = []

    if value >= profile["value_quality_value_min"] and stability >= profile["value_quality_stability_min"]:
        delta += profile["value_quality_bonus"]
        tags.append("value_quality")
    if momentum >= profile["capital_confirmed_momentum_min"] and activity >= profile["capital_confirmed_activity_min"]:
        delta += profile["capital_confirmed_bonus"]
        tags.append("capital_confirmed")
    change_pct = finite_float(pick.change_pct)
    if reversal >= profile["controlled_reversal_min"] and change_pct is not None and change_pct < 0:
        delta += profile["controlled_reversal_bonus"]
        tags.append("controlled_reversal")
    if activity >= profile["hot_money_activity_min"] and stability < profile["hot_money_stability_max"]:
        delta -= profile["hot_money_penalty"]
        flags.append("hot_money_instability")
    volume_ratio = finite_float(pick.volume_ratio)
    if volume_ratio is not None and volume_ratio >= profile["volume_spike_ratio"]:
        delta -= profile["volume_spike_penalty"]
        flags.append("volume_spike")
    llm_confidence = finite_float(pick.llm_confidence)
    if llm_confidence is not None:
        if llm_confidence >= profile["high_llm_confidence"]:
            delta += profile["high_llm_confidence_bonus"]
        elif llm_confidence < profile["low_llm_confidence"]:
            delta -= profile["low_llm_confidence_penalty"]
            flags.append("low_llm_confidence")
    catalysts = _clean_string_items(pick.llm_catalysts)
    if catalysts:
        delta += min(
            len(catalysts) * max(profile["catalyst_bonus"], 0.0),
            max(profile["catalyst_bonus_cap"], 0.0),
        )
    llm_risks = _clean_string_items(pick.llm_risks)
    if llm_risks:
        delta -= min(
            len(llm_risks) * max(profile["llm_risk_penalty"], 0.0),
            max(profile["llm_risk_penalty_cap"], 0.0),
        )
        flags.extend(llm_risks)

    cap = max(_finite_or_default(profile["score_delta_cap"], 8.0), 0.0)
    delta = round(max(min(delta, cap), -cap), 4)
    clean_flags = _unique(flags)
    clean_tags = _unique(tags)
    summary = "本地后置评分: " + (
        "、".join(clean_tags) if clean_tags else "未发现额外加分项"
    )
    if clean_flags:
        summary += f"；风险: {'、'.join(clean_flags[:3])}"
    return delta, clean_flags, clean_tags, summary


def _scorecard_profile(profile: dict[str, object] | None) -> dict[str, float]:
    result = dict(_DEFAULT_SCORECARD_PROFILE)
    if not isinstance(profile, dict):
        return result
    for key, value in profile.items():
        if key in result:
            num = finite_float(value)
            if num is not None:
                result[key] = num
    return result


def _record_post_result(
    pick: Pick,
    analyzer: str,
    *,
    status: str,
    summary: str,
    score_delta: float,
    payload: dict | None = None,
    risk_flags: list[str] | None = None,
    tags: list[str] | None = None,
) -> None:
    if isinstance(pick.post_analysis_status, dict):
        pick.post_analysis_status[analyzer] = safe_text(status)
    if isinstance(pick.post_analysis_summaries, dict):
        pick.post_analysis_summaries[analyzer] = safe_text(summary)
    if isinstance(pick.post_analysis_score_deltas, dict):
        pick.post_analysis_score_deltas[analyzer] = round(_finite_or_default(score_delta, 0.0), 4)
    if payload is not None and isinstance(pick.post_analysis_results, dict):
        pick.post_analysis_results[analyzer] = payload
    clean_flags = _clean_string_items(risk_flags)
    if clean_flags:
        pick.risk_flags = _unique([*_clean_string_items(pick.risk_flags), *clean_flags])
    clean_tags = _clean_string_items(tags)
    if clean_tags:
        pick.post_analysis_tags = _unique([*_clean_string_items(pick.post_analysis_tags), *clean_tags])


def _unique(items: list[str]) -> list[str]:
    seen = set()
    result = []
    for item in items:
        key = safe_text(item)
        if key and key not in seen:
            seen.add(key)
            result.append(key)
    return result
