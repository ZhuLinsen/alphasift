# -*- coding: utf-8 -*-
"""UI-ready strategy cards combining catalog, readiness, and run history."""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from typing import Any

from alphasift.config import Config
from alphasift.doctor import doctor_data_sources
from alphasift.jsonutil import finite_float, json_safe, safe_int
from alphasift.models import StrategyInfo
from alphasift.normalize import safe_bool, safe_text
from alphasift.performance_history import build_strategy_performance_summary
from alphasift.run_history import build_strategy_run_summary
from alphasift.strategy import list_strategies


def build_strategy_cards(
    config: Config,
    *,
    strategy_name: str | None = None,
    runs_limit: int = 100,
    live_data_check: bool = False,
) -> dict[str, Any]:
    """Build strategy cards for dashboards and agents."""
    eff_limit = max(safe_int(runs_limit, default=100), 0)
    clean_strategy = safe_text(strategy_name) or None
    live_check = safe_bool(live_data_check) is True
    strategies = _filtered_strategies(
        list_strategies(config.strategies_dir),
        strategy_name=clean_strategy,
    )
    doctor = doctor_data_sources(
        config,
        run_live=live_check,
        strategy_name=clean_strategy,
        all_strategies=clean_strategy is None,
    ).to_dict()
    run_history = build_strategy_run_summary(
        data_dir=config.data_dir,
        limit=eff_limit,
        strategy=clean_strategy,
    )
    performance = build_strategy_performance_summary(
        data_dir=config.data_dir,
        limit=eff_limit,
        strategy=clean_strategy,
    )
    return build_strategy_cards_from_parts(
        strategies,
        strategy_coverage=doctor.get("strategy_coverage", []),
        run_history_summary=run_history,
        performance_summary=performance,
        live_data_check=live_check,
        strategy_filter=clean_strategy or "",
    )


def _index_strategy_dicts(raw_items: object) -> dict[str, dict[str, Any]]:
    if not isinstance(raw_items, list):
        return {}
    indexed: dict[str, dict[str, Any]] = {}
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        key = safe_text(item.get("strategy"))
        if key:
            indexed[key] = item
    return indexed


def build_strategy_cards_from_parts(
    strategies: list[StrategyInfo],
    *,
    strategy_coverage: list[dict[str, Any]] | None = None,
    run_history_summary: dict[str, Any] | None = None,
    performance_summary: dict[str, Any] | None = None,
    live_data_check: bool = False,
    strategy_filter: str = "",
) -> dict[str, Any]:
    """Build cards from data already gathered by overview or the API layer."""
    coverage_by_strategy = _index_strategy_dicts(strategy_coverage)
    history_by_strategy = _index_strategy_dicts(
        run_history_summary.get("strategies") if isinstance(run_history_summary, dict) else None
    )
    performance_by_strategy = _index_strategy_dicts(
        performance_summary.get("strategies") if isinstance(performance_summary, dict) else None
    )
    live_check = safe_bool(live_data_check) is True
    cards = [
        _strategy_card(
            strategy,
            coverage=coverage_by_strategy.get(safe_text(strategy.name), {}),
            history=history_by_strategy.get(safe_text(strategy.name), {}),
            performance=performance_by_strategy.get(safe_text(strategy.name), {}),
            live_data_check=live_check,
        )
        for strategy in strategies
    ]
    lanes = _card_lanes(cards)
    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "strategy_filter": safe_text(strategy_filter),
        "summary": _cards_summary(cards, lanes=lanes, live_data_check=live_check),
        "lanes": lanes,
        "cards": cards,
    }


def _filtered_strategies(
    strategies: list[StrategyInfo],
    *,
    strategy_name: str | None,
) -> list[StrategyInfo]:
    clean_name = safe_text(strategy_name)
    if not clean_name:
        return strategies
    matches = [item for item in strategies if safe_text(item.name) == clean_name]
    if not matches:
        raise ValueError(f"Strategy '{clean_name}' not found")
    return matches


def _clean_factor_weights(weights: object) -> dict[str, float]:
    if not isinstance(weights, dict):
        return {}
    cleaned: dict[str, float] = {}
    for name, weight in weights.items():
        key = safe_text(name)
        val = finite_float(weight)
        if key and val is not None:
            cleaned[key] = val
    return cleaned


def _strategy_card(
    strategy: StrategyInfo,
    *,
    coverage: dict[str, Any],
    history: dict[str, Any],
    performance: dict[str, Any],
    live_data_check: bool,
) -> dict[str, Any]:
    cov_dict = coverage if isinstance(coverage, dict) else {}
    hist_dict = history if isinstance(history, dict) else {}
    perf_dict = performance if isinstance(performance, dict) else {}
    readiness_status = safe_text(cov_dict.get("status")) or "skipped"
    history_payload = _history_payload(hist_dict)
    performance_payload = _performance_payload(perf_dict)
    clean_weights = _clean_factor_weights(strategy.factor_weights)
    requires_daily = safe_bool(strategy.requires_daily_features) is True
    live_check = safe_bool(live_data_check) is True
    raw_style = json_safe(dict(strategy.style)) if isinstance(strategy.style, dict) else {}
    raw_profile_keys = json_safe(dict(strategy.profile_keys)) if isinstance(strategy.profile_keys, dict) else {}
    return {
        "name": safe_text(strategy.name),
        "display_name": safe_text(strategy.display_name),
        "description": safe_text(strategy.description),
        "version": safe_text(strategy.version),
        "category": safe_text(strategy.category),
        "tags": _string_list(strategy.tags),
        "style": raw_style if isinstance(raw_style, dict) else {},
        "use_case": _use_case(strategy),
        "data": {
            "requirements": _string_list(strategy.data_requirements),
            "requires_daily_features": requires_daily,
            "required_snapshot_fields": _string_list(strategy.required_snapshot_fields),
            "required_daily_fields": _string_list(strategy.required_daily_fields),
            "active_filters": _string_list(strategy.active_filters),
        },
        "scoring": {
            "factor_weights": clean_weights,
            "top_factors": _top_factors(clean_weights),
            "profile_keys": raw_profile_keys if isinstance(raw_profile_keys, dict) else {},
        },
        "readiness": {
            "status": readiness_status,
            "live_data_check": live_check,
            "snapshot_missing_fields": _string_list(cov_dict.get("snapshot_missing_fields", [])),
            "daily_missing_fields": _string_list(cov_dict.get("daily_missing_fields", [])),
        },
        "history": history_payload,
        "performance": performance_payload,
        "actions": _card_actions(
            strategy,
            readiness_status=readiness_status,
            history=history_payload,
            performance=performance_payload,
        ),
    }


def _cards_summary(
    cards: list[dict[str, Any]],
    *,
    lanes: dict[str, dict[str, Any]],
    live_data_check: bool,
) -> dict[str, Any]:
    status_counts: dict[str, int] = {}
    for card in cards:
        status = str((card.get("readiness") or {}).get("status") or "unknown")
        status_counts[status] = status_counts.get(status, 0) + 1
    return {
        "strategy_count": len(cards),
        "daily_strategy_count": sum(
            1 for card in cards if bool((card.get("data") or {}).get("requires_daily_features"))
        ),
        "snapshot_only_strategy_count": sum(
            1 for card in cards if not bool((card.get("data") or {}).get("requires_daily_features"))
        ),
        "ready_strategy_count": status_counts.get("ok", 0),
        "attention_strategy_count": status_counts.get("degraded", 0) + status_counts.get("failed", 0),
        "unchecked_strategy_count": status_counts.get("skipped", 0),
        "history_seeded_strategy_count": sum(
            1 for card in cards if safe_int((card.get("history") or {}).get("run_count")) > 0
        ),
        "evaluated_strategy_count": sum(
            1 for card in cards if safe_int((card.get("performance") or {}).get("evaluation_count")) > 0
        ),
        "needs_history_count": _lane_count(lanes, "needs_history"),
        "needs_evaluation_count": _lane_count(lanes, "needs_evaluation"),
        "performance_leader_count": _lane_count(lanes, "performance_leaders"),
        "operational_attention_count": _lane_count(lanes, "attention"),
        "status_counts": status_counts,
        "live_data_check": bool(live_data_check),
    }


def _card_lanes(cards: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    needs_history = [
        card for card in cards if safe_int((card.get("history") or {}).get("run_count")) <= 0
    ]
    needs_evaluation = [
        card
        for card in cards
        if safe_int((card.get("history") or {}).get("run_count")) > 0
        and safe_int((card.get("performance") or {}).get("evaluation_count")) <= 0
    ]
    performance_leaders = [
        card
        for card in cards
        if str((card.get("performance") or {}).get("outcome") or "") in {"strong", "positive"}
    ]
    attention = [
        card for card in cards if _needs_attention(card)
    ]
    return {
        "needs_history": _lane_payload(
            sorted(needs_history, key=_card_name),
            reason="no_saved_runs",
        ),
        "needs_evaluation": _lane_payload(
            sorted(needs_evaluation, key=_card_name),
            reason="runs_without_saved_evaluations",
        ),
        "performance_leaders": _lane_payload(
            sorted(performance_leaders, key=_performance_card_sort_key, reverse=True),
            reason="positive_saved_evaluation_outcome",
        ),
        "attention": _lane_payload(
            sorted(attention, key=_attention_card_sort_key, reverse=True),
            reason="readiness_source_or_performance_attention",
        ),
    }


def _lane_payload(cards: list[dict[str, Any]], *, reason: str) -> dict[str, Any]:
    return {
        "reason": reason,
        "count": len(cards),
        "cards": [_compact_card(card) for card in cards[:10]],
    }


def _compact_card(card: dict[str, Any]) -> dict[str, Any]:
    history = card.get("history") or {}
    performance = card.get("performance") or {}
    readiness = card.get("readiness") or {}
    return {
        "name": str(card.get("name") or ""),
        "display_name": str(card.get("display_name") or ""),
        "category": str(card.get("category") or ""),
        "readiness_status": str(readiness.get("status") or "unknown"),
        "run_count": _non_neg_int(history.get("run_count")),
        "evaluation_count": _non_neg_int(performance.get("evaluation_count")),
        "performance_score": finite_float(performance.get("performance_score")),
        "outcome": str(performance.get("outcome") or "insufficient_data"),
        "latest_run_id": str(history.get("latest_run_id") or performance.get("latest_run_id") or ""),
        "actions": list(card.get("actions", []) or [])[:2],
    }


def _needs_attention(card: dict[str, Any]) -> bool:
    readiness = card.get("readiness") or {}
    history = card.get("history") or {}
    performance = card.get("performance") or {}
    return (
        str(readiness.get("status") or "") in {"degraded", "failed"}
        or safe_int(history.get("source_error_count")) > 0
        or safe_int(history.get("degradation_count")) > 0
        or str(performance.get("outcome") or "") in {"negative", "mixed"}
    )


def _lane_count(lanes: dict[str, dict[str, Any]], lane_name: str) -> int:
    return safe_int((lanes.get(lane_name) or {}).get("count"))


def _card_name(card: dict[str, Any]) -> str:
    return str(card.get("name") or "")


def _performance_card_sort_key(card: dict[str, Any]) -> tuple[float, str]:
    performance = card.get("performance") or {}
    return (finite_float(performance.get("performance_score")) or 0.0, _card_name(card))


def _attention_card_sort_key(card: dict[str, Any]) -> tuple[int, int, float, str]:
    readiness = card.get("readiness") or {}
    history = card.get("history") or {}
    performance = card.get("performance") or {}
    status_rank = {"failed": 4, "degraded": 3, "skipped": 1, "ok": 0}.get(
        str(readiness.get("status") or ""),
        0,
    )
    source_issues = safe_int(history.get("source_error_count")) + safe_int(history.get("degradation_count"))
    performance_rank = {"negative": 3, "mixed": 2}.get(str(performance.get("outcome") or ""), 0)
    return (
        status_rank + performance_rank,
        source_issues,
        finite_float(performance.get("performance_score")) or 0.0,
        _card_name(card),
    )


def _use_case(strategy: StrategyInfo) -> dict[str, object]:
    style = strategy.style if isinstance(strategy.style, dict) else {}
    regimes = _string_list(style.get("market_regime", []))
    risk = safe_text(style.get("risk_profile")) or "balanced"
    holding = safe_text(style.get("holding_period")) or "watchlist"
    execution = safe_text(style.get("execution_style")) or safe_text(strategy.category) or "general"
    data_mode = "daily-confirmed" if strategy.requires_daily_features else "snapshot-only"
    return {
        "risk_profile": risk,
        "holding_period": holding,
        "execution_style": execution,
        "market_regime": regimes,
        "capital_profile": safe_text(style.get("capital_profile")),
        "ui_badge": safe_text(style.get("ui_badge")),
        "summary": (
            f"{risk} {holding} strategy for {','.join(regimes) or 'general'} "
            f"using {execution}; {data_mode}"
        ),
    }


def _dict_items(raw: object, *, limit: int = 3) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    return [item for item in raw if isinstance(item, dict)][:limit]


def _history_payload(history: dict[str, Any]) -> dict[str, Any]:
    return {
        "run_count": _non_neg_int(history.get("run_count")),
        "latest_run_id": safe_text(history.get("latest_run_id")),
        "latest_created_at": safe_text(history.get("latest_created_at")),
        "latest_report_path": safe_text(history.get("latest_report_path")),
        "latest_snapshot_source": safe_text(history.get("latest_snapshot_source")),
        "total_picks": _non_neg_int(history.get("total_picks")),
        "average_picks": finite_float(history.get("average_picks")),
        "source_error_count": _non_neg_int(history.get("source_error_count")),
        "source_error_samples": _string_list(history.get("source_error_samples", []))[:5],
        "degradation_count": _non_neg_int(history.get("degradation_count")),
        "degradation_samples": _string_list(history.get("degradation_samples", []))[:5],
        "llm_ranked_runs": _non_neg_int(history.get("llm_ranked_runs")),
        "daily_enriched_runs": _non_neg_int(history.get("daily_enriched_runs")),
        "recent_runs": _dict_items(history.get("recent_runs"), limit=3),
    }


def _performance_payload(performance: dict[str, Any]) -> dict[str, Any]:
    raw_elapsed = performance.get("latest_elapsed_days")
    elapsed_num = finite_float(raw_elapsed)
    elapsed_days = safe_int(raw_elapsed) if (elapsed_num is not None and elapsed_num >= 0) else None
    return {
        "evaluation_count": _non_neg_int(performance.get("evaluation_count")),
        "latest_run_id": safe_text(performance.get("latest_run_id")),
        "latest_evaluated_at": safe_text(performance.get("latest_evaluated_at")),
        "latest_elapsed_days": elapsed_days,
        "pick_count": _non_neg_int(performance.get("pick_count")),
        "evaluated_pick_count": _non_neg_int(performance.get("evaluated_pick_count")),
        "missing_count": _non_neg_int(performance.get("missing_count")),
        "average_return_pct": finite_float(performance.get("average_return_pct")),
        "median_return_pct": finite_float(performance.get("median_return_pct")),
        "win_rate": finite_float(performance.get("win_rate")),
        "average_run_return_pct": finite_float(performance.get("average_run_return_pct")),
        "run_win_rate": finite_float(performance.get("run_win_rate")),
        "performance_score": finite_float(performance.get("performance_score")),
        "outcome": safe_text(performance.get("outcome")) or "insufficient_data",
        "next_actions": _string_list(performance.get("next_actions", []))[:3],
        "recent_evaluations": _dict_items(performance.get("recent_evaluations"), limit=3),
    }


def _top_factors(weights: dict[str, float]) -> list[dict[str, object]]:
    cleaned = _clean_factor_weights(weights)
    rows = [
        {"name": name, "weight": weight}
        for name, weight in cleaned.items()
        if weight > 0
    ]
    rows.sort(key=lambda item: (-float(item["weight"]), str(item["name"])))
    return rows[:3]


def _card_actions(
    strategy: StrategyInfo,
    *,
    readiness_status: str,
    history: dict[str, Any],
    performance: dict[str, Any],
) -> list[str]:
    actions: list[str] = []
    if readiness_status == "skipped":
        actions.append(f"Run `alphasift doctor data-sources --strategy {strategy.name} --explain`.")
    elif readiness_status in {"degraded", "failed"}:
        actions.append(f"Review missing fields before screening `{strategy.name}`.")
    if strategy.requires_daily_features:
        actions.append(f"Check daily data quality before running `{strategy.name}`.")
    if safe_int(history.get("run_count")) <= 0:
        actions.append(f"Run `alphasift screen {strategy.name} --save-run` to seed history.")
    elif safe_int(history.get("degradation_count")) > 0:
        actions.append(f"Review latest report for `{strategy.name}` data degradation.")
    if safe_int(performance.get("evaluation_count")) <= 0:
        actions.append(f"Run `alphasift evaluate <run_id> --save` to seed `{strategy.name}` performance.")
    elif str(performance.get("outcome") or "") in {"negative", "mixed"}:
        actions.extend(_string_list(performance.get("next_actions", []))[:1])
    return list(dict.fromkeys(actions))


def _non_neg_int(value: object) -> int:
    return max(safe_int(value, default=0), 0)


def _string_list(value: object) -> list[str]:
    if isinstance(value, (list, tuple)):
        return [txt for item in value if (txt := safe_text(item))]
    if isinstance(value, str) and value:
        return [txt for item in value.split(",") if (txt := safe_text(item))]
    return []


def strategy_cards_to_jsonable(payload: Any) -> Any:
    """Normalize dataclass and non-finite JSON values before serialization."""
    if isinstance(payload, type):
        return {}
    raw = asdict(payload) if is_dataclass(payload) else payload
    return json_safe(raw)
