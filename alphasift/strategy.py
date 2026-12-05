# -*- coding: utf-8 -*-
"""Strategy YAML loader."""

import copy
import hashlib
import logging
import math
from dataclasses import asdict, fields
from pathlib import Path
from typing import Any

import yaml

from alphasift.jsonutil import finite_float, safe_int
from alphasift.models import (
    HardFilterConfig,
    ScreeningConfig,
    Strategy,
    StrategyInfo,
    StrategyStyle,
)
from alphasift.normalize import safe_text

logger = logging.getLogger(__name__)


def _clean_factor_weights(weights: object) -> dict[str, float]:
    if not isinstance(weights, dict):
        return {}
    cleaned: dict[str, float] = {}
    for key, value in weights.items():
        num = finite_float(value)
        if num is not None:
            cleaned[str(key)] = num
    return cleaned
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_BUNDLED_STRATEGIES_DIR = Path(__file__).resolve().parent / "strategies"
_TOP_LEVEL_KEYS = {
    "name",
    "display_name",
    "description",
    "version",
    "category",
    "tags",
    "style",
    "screening",
}
_SCREENING_KEYS = {
    "enabled",
    "market_scope",
    "hard_filters",
    "tech_weight",
    "factor_weights",
    "scoring_profile",
    "risk_profile",
    "portfolio_profile",
    "scorecard_profile",
    "event_profile",
    "ranking_hints",
    "max_output",
}
_HARD_FILTER_KEYS = set(HardFilterConfig.__dataclass_fields__.keys())
_SCORING_PROFILE_KEYS = {
    "momentum_base",
    "momentum_intraday_slope",
    "momentum_chase_start_pct",
    "momentum_chase_penalty_slope",
    "momentum_downside_start_pct",
    "momentum_downside_penalty_slope",
    "momentum_60d_base",
    "momentum_60d_slope",
    "momentum_60d_overheat_pct",
    "momentum_60d_overheat_penalty_slope",
    "momentum_60d_breakdown_pct",
    "momentum_60d_breakdown_penalty_slope",
    "macd_bullish_bonus",
    "macd_bearish_penalty",
    "reversal_ideal_change_pct",
    "reversal_distance_penalty_slope",
    "reversal_collapse_start_pct",
    "reversal_collapse_penalty_slope",
    "reversal_chase_start_pct",
    "reversal_chase_penalty_slope",
    "rsi_oversold_bonus",
    "rsi_overbought_penalty",
    "activity_ideal_volume_ratio",
    "activity_volume_ratio_distance_slope",
    "activity_high_volume_ratio",
    "activity_high_volume_ratio_penalty_slope",
    "activity_ideal_turnover_rate",
    "activity_turnover_distance_slope",
    "activity_high_turnover_rate",
    "activity_high_turnover_penalty_slope",
    "stability_base",
    "stability_change_abs_penalty_slope",
    "stability_hot_change_pct",
    "stability_hot_change_penalty_slope",
    "stability_high_turnover_rate",
    "stability_high_turnover_penalty_slope",
    "stability_high_volume_ratio",
    "stability_high_volume_ratio_penalty_slope",
    "stability_invalid_pe_penalty",
    "stability_high_volatility_pct",
    "stability_high_volatility_penalty_slope",
    "stability_max_drawdown_floor_pct",
    "stability_drawdown_penalty_slope",
    "stability_high_atr_pct",
    "stability_high_atr_penalty_slope",
    "stability_low_daily_quality_score",
    "stability_low_daily_quality_penalty_slope",
    "stability_bad_daily_quality_flag_penalty",
    "theme_heat_unknown_score",
    "theme_heat_change_slope",
    "theme_heat_rank_bonus",
    "theme_heat_trend_min_observations",
    "theme_heat_trend_slope",
    "theme_heat_trend_bonus_cap",
    "theme_heat_cooling_penalty_slope",
    "theme_heat_cooling_penalty_cap",
    "theme_heat_persistence_min_score",
    "theme_heat_persistence_slope",
    "theme_heat_persistence_bonus_cap",
    "theme_heat_cooling_score_penalty_slope",
    "theme_heat_cooling_score_penalty_cap",
    "theme_heat_overheat_score",
    "theme_heat_overheat_penalty_slope",
    "factor_rank_blend",
}
_RISK_PROFILE_KEYS = {
    "chase_change_pct",
    "chase_points",
    "breakdown_change_pct",
    "breakdown_points",
    "abnormal_volume_ratio",
    "abnormal_volume_ratio_points",
    "high_turnover_rate",
    "high_turnover_points",
    "invalid_pe_points",
    "high_pb",
    "high_pb_points",
    "weak_signal_score",
    "weak_signal_points",
    "macd_bearish_points",
    "rsi_overbought_points",
    "low_llm_confidence",
    "low_llm_confidence_points",
    "llm_risk_points",
    "llm_risk_points_cap",
    "deep_risk_points",
    "deep_risk_points_cap",
    "low_daily_quality_score",
    "low_daily_quality_points",
    "bad_daily_quality_flag_points",
    "stale_daily_cache_points",
    "fallback_daily_errors_points",
    "fetch_failed_daily_points",
}
_PORTFOLIO_PROFILE_KEYS = {"mode", "max_same_bucket", "concentration_penalty", "buckets"}
_PORTFOLIO_MODES = {"soft", "hard_cap"}
_SCORECARD_PROFILE_KEYS = {
    "value_quality_value_min",
    "value_quality_stability_min",
    "value_quality_bonus",
    "capital_confirmed_momentum_min",
    "capital_confirmed_activity_min",
    "capital_confirmed_bonus",
    "controlled_reversal_min",
    "controlled_reversal_bonus",
    "hot_money_activity_min",
    "hot_money_stability_max",
    "hot_money_penalty",
    "volume_spike_ratio",
    "volume_spike_penalty",
    "high_llm_confidence",
    "high_llm_confidence_bonus",
    "low_llm_confidence",
    "low_llm_confidence_penalty",
    "catalyst_bonus",
    "catalyst_bonus_cap",
    "llm_risk_penalty",
    "llm_risk_penalty_cap",
    "score_delta_cap",
}
_EVENT_PROFILE_KEYS = {
    "preferred_event_tags",
    "avoided_event_tags",
    "preferred_announcement_categories",
    "avoided_announcement_categories",
    "source_weights",
    "notes",
}
_STYLE_KEYS = {
    "risk_profile",
    "holding_period",
    "execution_style",
    "market_regime",
    "capital_profile",
    "ui_badge",
}
_STRATEGY_DIR_CACHE: dict[
    Path,
    tuple[tuple[tuple[str, int, int, str], ...], dict[str, Strategy]],
] = {}


def load_strategy(filepath: Path) -> Strategy:
    """Load a screening strategy from a YAML file."""
    with open(filepath, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    if not isinstance(data, dict):
        raise ValueError(f"Invalid strategy file: {filepath}")

    _raise_unknown_keys(data, _TOP_LEVEL_KEYS, f"strategy file {filepath.name}")

    screening_data = data.get("screening", {})
    if not isinstance(screening_data, dict):
        raise ValueError(f"Invalid screening section in strategy file: {filepath}")
    _raise_unknown_keys(screening_data, _SCREENING_KEYS, f"screening section of {filepath.name}")

    hf_data = screening_data.get("hard_filters", {})
    if hf_data is None:
        hf_data = {}
    if not isinstance(hf_data, dict):
        raise ValueError(f"Invalid hard_filters section in strategy file: {filepath}")
    _raise_unknown_keys(hf_data, _HARD_FILTER_KEYS, f"hard_filters section of {filepath.name}")

    hard_filters = HardFilterConfig(**hf_data)
    market_scope = [m.lower() for m in _string_list(screening_data.get("market_scope"))] or ["cn"]

    screening = ScreeningConfig(
        enabled=screening_data.get("enabled", False),
        market_scope=market_scope,
        hard_filters=hard_filters,
        tech_weight=_validate_tech_weight(screening_data, filepath),
        factor_weights=_validate_factor_weights(screening_data, filepath),
        scoring_profile=_scoring_profile(screening_data, filepath),
        risk_profile=_optional_mapping(
            screening_data, "risk_profile", filepath, allowed_keys=_RISK_PROFILE_KEYS
        ),
        portfolio_profile=_portfolio_profile(screening_data, filepath),
        scorecard_profile=_optional_mapping(
            screening_data, "scorecard_profile", filepath, allowed_keys=_SCORECARD_PROFILE_KEYS
        ),
        event_profile=_optional_mapping(
            screening_data, "event_profile", filepath, allowed_keys=_EVENT_PROFILE_KEYS
        ),
        ranking_hints=safe_text(screening_data.get("ranking_hints")),
        max_output=_validate_max_output(screening_data, filepath),
    )

    name = safe_text(data.get("name")) or filepath.stem
    return Strategy(
        name=name,
        display_name=safe_text(data.get("display_name")) or name,
        description=safe_text(data.get("description")),
        version=safe_text(data.get("version")) or "1",
        category=safe_text(data.get("category")) or "trend",
        tags=_string_list(data.get("tags")),
        style=_strategy_style(data, filepath),
        screening=screening,
    )


def load_all_strategies(strategies_dir: Path) -> dict[str, Strategy]:
    """Load all strategies from a directory."""
    resolved_dir = strategies_dir.resolve()
    signature = _strategy_dir_signature(resolved_dir)
    cached = _STRATEGY_DIR_CACHE.get(resolved_dir)
    if cached is not None and cached[0] == signature:
        return dict(cached[1])

    _validate_strategy_dir_sync(strategies_dir)
    strategies = {}
    if not strategies_dir.is_dir():
        _STRATEGY_DIR_CACHE[resolved_dir] = (signature, strategies)
        return strategies
    for f in sorted(strategies_dir.glob("*.yaml")):
        try:
            s = load_strategy(f)
            if s.screening.enabled:
                strategies[s.name] = s
        except Exception as e:
            logger.warning("Failed to load strategy %s: %s", f.name, e)
            continue
    _STRATEGY_DIR_CACHE[resolved_dir] = (signature, dict(strategies))
    return dict(strategies)


def _strategy_dir_signature(strategies_dir: Path) -> tuple[tuple[str, int, int, str], ...]:
    if not strategies_dir.is_dir():
        return ()
    signature = []
    for filepath in sorted(strategies_dir.glob("*.yaml")):
        try:
            stat = filepath.stat()
            digest = hashlib.sha256(filepath.read_bytes()).hexdigest()
        except OSError:
            continue
        signature.append((filepath.name, stat.st_mtime_ns, stat.st_size, digest))
    return tuple(signature)


def list_strategies(strategies_dir: Path | None = None) -> list[StrategyInfo]:
    """List available screening strategies."""
    from alphasift.config import Config
    from alphasift.filter import requires_daily_features

    if strategies_dir is None:
        strategies_dir = Config.from_env().strategies_dir

    strategies = load_all_strategies(strategies_dir)
    infos: list[StrategyInfo] = []
    for s in strategies.values():
        daily_required = requires_daily_features(s.screening.hard_filters)
        infos.append(StrategyInfo(
            name=s.name,
            display_name=s.display_name,
            description=s.description,
            version=s.version,
            category=s.category,
            tags=s.tags,
            market_scope=s.screening.market_scope,
            requires_daily_features=daily_required,
            data_requirements=_strategy_data_requirements(s, daily_required=daily_required),
            required_snapshot_fields=_required_snapshot_fields(s.screening.hard_filters),
            required_daily_fields=_required_daily_fields(s.screening.hard_filters),
            active_filters=_active_hard_filters(s.screening.hard_filters),
            factor_weights=_clean_factor_weights(s.screening.factor_weights),
            profile_keys=_strategy_profile_keys(s.screening),
            style=_style_to_dict(s.style),
        ))
    return infos


def strategy_facets(strategies_dir: Path | None = None) -> dict[str, object]:
    """Return UI-ready filter facets for the strategy catalog."""
    return strategy_facets_from_infos(list_strategies(strategies_dir))


def strategy_facets_from_infos(strategies: list[StrategyInfo]) -> dict[str, object]:
    """Build strategy catalog facets from already loaded strategy metadata."""
    return {
        "schema_version": 1,
        "strategy_count": len(strategies),
        "daily_strategy_count": sum(1 for item in strategies if item.requires_daily_features),
        "facets": [
            _strategy_facet(
                strategies,
                name="category",
                query_param="category",
                multi=False,
                values_fn=lambda item: [item.category],
            ),
            _strategy_facet(
                strategies,
                name="risk_profile",
                query_param="risk_profile",
                multi=False,
                values_fn=lambda item: [str(item.style.get("risk_profile") or "")],
            ),
            _strategy_facet(
                strategies,
                name="holding_period",
                query_param="holding_period",
                multi=False,
                values_fn=lambda item: [str(item.style.get("holding_period") or "")],
            ),
            _strategy_facet(
                strategies,
                name="execution_style",
                query_param="execution_style",
                multi=False,
                values_fn=lambda item: [str(item.style.get("execution_style") or "")],
            ),
            _strategy_facet(
                strategies,
                name="capital_profile",
                query_param="capital_profile",
                multi=False,
                values_fn=lambda item: [str(item.style.get("capital_profile") or "")],
            ),
            _strategy_facet(
                strategies,
                name="market_regime",
                query_param="market_regime",
                multi=True,
                values_fn=lambda item: item.style.get("market_regime", []),
            ),
            _strategy_facet(
                strategies,
                name="data_requirement",
                query_param="data_requirement",
                multi=True,
                values_fn=lambda item: item.data_requirements,
            ),
            _strategy_facet(
                strategies,
                name="tag",
                query_param="tag",
                multi=True,
                values_fn=lambda item: item.tags,
            ),
            _strategy_facet(
                strategies,
                name="daily_required",
                query_param="daily_required",
                multi=False,
                values_fn=lambda item: [str(bool(item.requires_daily_features)).lower()],
            ),
            _strategy_facet(
                strategies,
                name="required_snapshot_field",
                query_param="",
                multi=True,
                filterable=False,
                values_fn=lambda item: item.required_snapshot_fields,
            ),
            _strategy_facet(
                strategies,
                name="required_daily_field",
                query_param="",
                multi=True,
                filterable=False,
                values_fn=lambda item: item.required_daily_fields,
            ),
        ],
    }


def _strategy_facet(
    strategies: list[StrategyInfo],
    *,
    name: str,
    query_param: str,
    multi: bool,
    values_fn,
    filterable: bool = True,
) -> dict[str, object]:
    groups: dict[str, list[str]] = {}
    for item in strategies:
        raw_values = values_fn(item) or []
        if isinstance(raw_values, str):
            raw_values = [raw_values]
        for raw_value in raw_values:
            value = safe_text(raw_value)
            if value:
                groups.setdefault(value, []).append(item.name)
    values = [
        {
            "value": value,
            "count": len(strategy_names),
            "strategies": sorted(strategy_names),
        }
        for value, strategy_names in groups.items()
    ]
    values.sort(key=lambda item: (-int(item["count"]), str(item["value"])))
    return {
        "name": name,
        "query_param": query_param,
        "filterable": bool(filterable),
        "multi": bool(multi),
        "values": values,
    }


def match_strategies(
    strategies_dir: Path | None = None,
    *,
    risk_profile: str = "",
    holding_period: str = "",
    execution_style: str = "",
    market_regime: list[str] | None = None,
    capital_profile: str = "",
    data_requirements: list[str] | None = None,
    tags: list[str] | None = None,
    category: str = "",
    daily_required: bool | None = None,
    strict: bool = False,
    limit: int | None = None,
) -> list[dict[str, object]]:
    """Rank strategies by UI/agent-facing selection preferences."""
    criteria = {
        "risk_profile": risk_profile,
        "holding_period": holding_period,
        "execution_style": execution_style,
        "capital_profile": capital_profile,
        "category": category,
    }
    regimes = _normalized_values(market_regime)
    required_data = _normalized_values(data_requirements)
    required_tags = _normalized_values(tags)
    results: list[dict[str, object]] = []

    for info in list_strategies(strategies_dir):
        score = 0.0
        matched: list[str] = []
        missing: list[str] = []
        style = info.style or {}

        score += _match_single(
            criteria["risk_profile"],
            str(style.get("risk_profile") or ""),
            "risk_profile",
            3.0,
            matched,
            missing,
        )
        score += _match_single(
            criteria["holding_period"],
            str(style.get("holding_period") or ""),
            "holding_period",
            2.0,
            matched,
            missing,
        )
        score += _match_single(
            criteria["execution_style"],
            str(style.get("execution_style") or ""),
            "execution_style",
            2.0,
            matched,
            missing,
        )
        score += _match_single(
            criteria["capital_profile"],
            str(style.get("capital_profile") or ""),
            "capital_profile",
            1.0,
            matched,
            missing,
        )
        score += _match_single(
            criteria["category"],
            info.category,
            "category",
            1.5,
            matched,
            missing,
        )

        available_regimes = _normalized_values(style.get("market_regime", []))
        score += _match_many(regimes, available_regimes, "market_regime", 1.0, matched, missing)
        score += _match_many(
            required_data,
            _normalized_values(info.data_requirements),
            "data_requirement",
            1.0,
            matched,
            missing,
        )
        score += _match_many(required_tags, _normalized_values(info.tags), "tag", 1.0, matched, missing)
        if daily_required is not None:
            if bool(info.requires_daily_features) == daily_required:
                score += 1.0
                matched.append(f"daily_required:{str(daily_required).lower()}")
            else:
                missing.append(f"daily_required:{str(daily_required).lower()}")

        if strict and missing:
            continue
        results.append({
            "name": info.name,
            "display_name": info.display_name,
            "description": info.description,
            "version": info.version,
            "category": info.category,
            "tags": list(info.tags),
            "market_scope": list(info.market_scope),
            "style": dict(info.style),
            "data_requirements": list(info.data_requirements),
            "requires_daily_features": info.requires_daily_features,
            "required_snapshot_fields": list(info.required_snapshot_fields),
            "required_daily_fields": list(info.required_daily_fields),
            "factor_weights": dict(info.factor_weights),
            "active_filters": list(info.active_filters),
            "profile_keys": dict(info.profile_keys),
            "score": round(score, 2),
            "matched": matched,
            "missing": missing,
        })

    results.sort(key=lambda item: (-float(item["score"]), str(item["name"])))
    if limit is not None:
        eff_limit = safe_int(limit, default=len(results))
        results = results[:max(eff_limit, 0)]
    return results


def compare_strategies(
    base_name: str,
    target_name: str,
    strategies_dir: Path | None = None,
) -> dict[str, object]:
    """Compare two enabled strategies for strategy review and UI diff views."""
    from alphasift.config import Config
    from alphasift.filter import requires_daily_features

    if strategies_dir is None:
        strategies_dir = Config.from_env().strategies_dir
    strategies = load_all_strategies(strategies_dir)
    try:
        base = strategies[base_name]
        target = strategies[target_name]
    except KeyError as exc:
        missing = exc.args[0]
        raise ValueError(f"Strategy '{missing}' not found") from exc

    base_daily = requires_daily_features(base.screening.hard_filters)
    target_daily = requires_daily_features(target.screening.hard_filters)
    differences = {
        "identity": _mapping_diff(
            {
                "version": base.version,
                "category": base.category,
                "market_scope": list(base.screening.market_scope),
                "requires_daily_features": base_daily,
            },
            {
                "version": target.version,
                "category": target.category,
                "market_scope": list(target.screening.market_scope),
                "requires_daily_features": target_daily,
            },
        ),
        "tags": _list_diff(base.tags, target.tags),
        "style": _mapping_diff(_style_to_dict(base.style), _style_to_dict(target.style)),
        "data_requirements": _list_diff(
            _strategy_data_requirements(base, daily_required=base_daily),
            _strategy_data_requirements(target, daily_required=target_daily),
        ),
        "required_snapshot_fields": _list_diff(
            _required_snapshot_fields(base.screening.hard_filters),
            _required_snapshot_fields(target.screening.hard_filters),
        ),
        "required_daily_fields": _list_diff(
            _required_daily_fields(base.screening.hard_filters),
            _required_daily_fields(target.screening.hard_filters),
        ),
        "active_filters": _list_diff(
            _active_hard_filters(base.screening.hard_filters),
            _active_hard_filters(target.screening.hard_filters),
        ),
        "hard_filter_values": _mapping_diff(
            _active_filter_values(base.screening.hard_filters),
            _active_filter_values(target.screening.hard_filters),
        ),
        "factor_weights": _numeric_mapping_diff(
            base.screening.factor_weights,
            target.screening.factor_weights,
        ),
        "profile_keys": _nested_list_diff(
            _strategy_profile_keys(base.screening),
            _strategy_profile_keys(target.screening),
        ),
    }
    return {
        "base": _strategy_compare_summary(base, daily_required=base_daily),
        "target": _strategy_compare_summary(target, daily_required=target_daily),
        "differences": differences,
        "summary": _strategy_compare_summary_notes(differences),
    }


def _strategy_data_requirements(strategy: Strategy, *, daily_required: bool) -> list[str]:
    requirements = ["snapshot"]
    if daily_required:
        requirements.append("daily_k")
    factors = set(strategy.screening.factor_weights)
    if factors & {"theme_heat", "topic_alignment"}:
        requirements.append("industry_context")
    if strategy.screening.event_profile:
        requirements.append("event_context")
    return requirements


def _strategy_compare_summary(strategy: Strategy, *, daily_required: bool) -> dict[str, object]:
    return {
        "name": strategy.name,
        "display_name": strategy.display_name,
        "version": strategy.version,
        "category": strategy.category,
        "tags": list(strategy.tags),
        "style": _style_to_dict(strategy.style),
        "data_requirements": _strategy_data_requirements(strategy, daily_required=daily_required),
        "requires_daily_features": daily_required,
        "active_filters": _active_hard_filters(strategy.screening.hard_filters),
        "factor_weights": _clean_factor_weights(strategy.screening.factor_weights),
        "profile_keys": _strategy_profile_keys(strategy.screening),
    }


def _strategy_compare_summary_notes(differences: dict[str, object]) -> dict[str, object]:
    changed_sections = [
        name
        for name, value in differences.items()
        if _diff_has_changes(value)
    ]
    notes: list[str] = []
    data_diff = differences.get("data_requirements", {})
    if isinstance(data_diff, dict):
        added = data_diff.get("added", [])
        removed = data_diff.get("removed", [])
        if added:
            notes.append("target_requires_additional_data:" + ",".join(str(item) for item in added))
        if removed:
            notes.append("target_removes_data:" + ",".join(str(item) for item in removed))
    identity_diff = differences.get("identity", {})
    if isinstance(identity_diff, dict) and "requires_daily_features" in identity_diff.get("changed", {}):
        notes.append("daily_feature_requirement_changed")
    return {
        "changed_sections": changed_sections,
        "change_count": len(changed_sections),
        "compatibility_notes": notes,
    }


def _diff_has_changes(value: object) -> bool:
    if not isinstance(value, dict):
        return bool(value)
    for key in ("added", "removed", "changed"):
        item = value.get(key)
        if item:
            return True
    for item in value.values():
        if isinstance(item, dict) and _diff_has_changes(item):
            return True
    return False


def _active_filter_values(filters_config: HardFilterConfig) -> dict[str, object]:
    active = set(_active_hard_filters(filters_config))
    values = asdict(filters_config)
    return {
        key: value
        for key, value in values.items()
        if key in active
    }


def _list_diff(base: list[object], target: list[object]) -> dict[str, list[object]]:
    base_values = list(dict.fromkeys(base))
    target_values = list(dict.fromkeys(target))
    return {
        "shared": [item for item in base_values if item in target_values],
        "added": [item for item in target_values if item not in base_values],
        "removed": [item for item in base_values if item not in target_values],
    }


def _mapping_diff(base: dict[str, object], target: dict[str, object]) -> dict[str, object]:
    base_keys = set(base)
    target_keys = set(target)
    changed = {}
    for key in sorted(base_keys & target_keys):
        if base[key] != target[key]:
            changed[key] = {
                "base": base[key],
                "target": target[key],
            }
    return {
        "added": {key: target[key] for key in sorted(target_keys - base_keys)},
        "removed": {key: base[key] for key in sorted(base_keys - target_keys)},
        "changed": changed,
    }


def _numeric_mapping_diff(base: dict[str, object], target: dict[str, object]) -> dict[str, object]:
    diff = _mapping_diff(
        _clean_factor_weights(base),
        _clean_factor_weights(target),
    )
    changed = diff.get("changed", {})
    if isinstance(changed, dict):
        for item in changed.values():
            if isinstance(item, dict):
                t_val = finite_float(item.get("target"))
                b_val = finite_float(item.get("base"))
                if t_val is not None and b_val is not None:
                    item["delta"] = round(t_val - b_val, 6)
    return diff


def _nested_list_diff(
    base: dict[str, list[str]],
    target: dict[str, list[str]],
) -> dict[str, object]:
    keys = sorted(set(base) | set(target))
    return {
        key: _list_diff(base.get(key, []), target.get(key, []))
        for key in keys
    }


def _active_hard_filters(filters_config: HardFilterConfig) -> list[str]:
    active: list[str] = []
    defaults = HardFilterConfig()
    for item in fields(HardFilterConfig):
        name = item.name
        value = getattr(filters_config, name)
        default = getattr(defaults, name)
        if name == "exclude_st":
            if bool(value):
                active.append(name)
            continue
        if value != default and value is not None and value is not False:
            active.append(name)
    return active


def _required_snapshot_fields(filters_config: HardFilterConfig) -> list[str]:
    fields: list[str] = []
    if filters_config.exclude_st:
        fields.append("name")
    if filters_config.amount_min is not None:
        fields.append("amount")
    if filters_config.avg_amount_usd_min is not None:
        fields.append("avg_amount_usd")
    if filters_config.price_min is not None or filters_config.price_max is not None:
        fields.append("price")
    if filters_config.market_cap_min is not None or filters_config.market_cap_max is not None:
        fields.append("total_mv")
    if filters_config.pe_ttm_min is not None or filters_config.pe_ttm_max is not None:
        fields.append("pe_ratio")
    if filters_config.pb_min is not None or filters_config.pb_max is not None:
        fields.append("pb_ratio")
    if filters_config.volume_ratio_min is not None:
        fields.append("volume_ratio")
    if filters_config.turnover_rate_min is not None:
        fields.append("turnover_rate")
    if filters_config.change_pct_min is not None or filters_config.change_pct_max is not None:
        fields.append("change_pct")
    return list(dict.fromkeys(fields))


def _required_daily_fields(filters_config: HardFilterConfig) -> list[str]:
    checks = [
        ("change_60d", filters_config.change_60d_min is not None or filters_config.change_60d_max is not None),
        ("ma_bullish", filters_config.require_ma_bullish),
        ("price_above_ma20", filters_config.require_price_above_ma20),
        ("signal_score", filters_config.signal_score_min is not None),
        ("macd_status", bool(filters_config.macd_status_whitelist)),
        ("rsi_status", bool(filters_config.rsi_status_whitelist)),
        (
            "breakout_20d_pct",
            filters_config.breakout_20d_pct_min is not None
            or filters_config.breakout_20d_pct_max is not None,
        ),
        ("range_20d_pct", filters_config.range_20d_pct_max is not None),
        (
            "volume_ratio_20d",
            filters_config.volume_ratio_20d_min is not None
            or filters_config.volume_ratio_20d_max is not None,
        ),
        ("body_pct", filters_config.body_pct_min is not None or filters_config.body_pct_max is not None),
        (
            "pullback_to_ma20_pct",
            filters_config.pullback_to_ma20_pct_min is not None
            or filters_config.pullback_to_ma20_pct_max is not None,
        ),
        (
            "consolidation_days_20d",
            filters_config.consolidation_days_20d_min is not None
            or filters_config.consolidation_days_20d_max is not None,
        ),
        (
            "volatility_20d_pct",
            filters_config.volatility_20d_pct_min is not None
            or filters_config.volatility_20d_pct_max is not None,
        ),
        (
            "max_drawdown_20d_pct",
            filters_config.max_drawdown_20d_pct_min is not None
            or filters_config.max_drawdown_20d_pct_max is not None,
        ),
        ("atr_20_pct", filters_config.atr_20_pct_min is not None or filters_config.atr_20_pct_max is not None),
    ]
    return [field for field, enabled in checks if enabled]


def _strategy_profile_keys(screening: ScreeningConfig) -> dict[str, list[str]]:
    profile_values = {
        "scoring": screening.scoring_profile,
        "risk": screening.risk_profile,
        "portfolio": screening.portfolio_profile,
        "scorecard": screening.scorecard_profile,
        "event": screening.event_profile,
    }
    return {
        name: sorted(value)
        for name, value in profile_values.items()
        if value
    }


def _strategy_style(data: dict, filepath: Path) -> StrategyStyle:
    raw = data.get("style", {})
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError(f"Invalid style section in strategy file: {filepath}")
    _raise_unknown_keys(raw, _STYLE_KEYS, f"style section of {filepath.name}")
    inferred = _infer_strategy_style(
        category=safe_text(data.get("category")) or "trend",
        tags=_string_list(data.get("tags")),
    )
    return StrategyStyle(
        risk_profile=safe_text(raw.get("risk_profile")) or inferred.risk_profile,
        holding_period=safe_text(raw.get("holding_period")) or inferred.holding_period,
        execution_style=safe_text(raw.get("execution_style")) or inferred.execution_style,
        market_regime=_string_list(raw.get("market_regime") or inferred.market_regime),
        capital_profile=safe_text(raw.get("capital_profile")) or inferred.capital_profile,
        ui_badge=safe_text(raw.get("ui_badge")) or inferred.ui_badge,
    )


def _infer_strategy_style(*, category: str, tags: list[str]) -> StrategyStyle:
    tag_set = {tag.lower() for tag in tags}
    if category == "value" or "defensive" in tag_set:
        risk_profile = "defensive"
    elif category in {"momentum", "trend"}:
        risk_profile = "aggressive"
    else:
        risk_profile = "balanced"

    if "short_term" in tag_set or category == "momentum":
        holding_period = "short_term"
    elif "daily_k" in tag_set or "trend" in tag_set:
        holding_period = "swing"
    else:
        holding_period = "watchlist"

    if category == "value":
        execution_style = "mean_reversion"
    elif category == "reversal":
        execution_style = "reversal"
    elif category in {"momentum", "trend"}:
        execution_style = "trend_following"
    else:
        execution_style = "multi_factor"

    if risk_profile == "defensive":
        market_regime = ["risk_off", "range_bound"]
    elif execution_style == "trend_following":
        market_regime = ["risk_on", "trend"]
    elif execution_style == "reversal":
        market_regime = ["oversold_repair", "range_bound"]
    else:
        market_regime = ["neutral"]

    return StrategyStyle(
        risk_profile=risk_profile,
        holding_period=holding_period,
        execution_style=execution_style,
        market_regime=market_regime,
        capital_profile="medium_liquidity",
        ui_badge=category,
    )


def _style_to_dict(style: StrategyStyle) -> dict[str, object]:
    return {
        "risk_profile": style.risk_profile,
        "holding_period": style.holding_period,
        "execution_style": style.execution_style,
        "market_regime": list(style.market_regime),
        "capital_profile": style.capital_profile,
        "ui_badge": style.ui_badge,
    }


def _string_list(value: object) -> list[str]:
    if isinstance(value, (list, tuple, set)):
        return [cleaned for item in value if (cleaned := safe_text(item))]
    if isinstance(value, str):
        return [cleaned for item in value.split(",") if (cleaned := safe_text(item))]
    return []


def _normalized_values(values: object) -> list[str]:
    raw = _string_list(values)
    normalized = []
    seen = set()
    for item in raw:
        token = item.strip().lower()
        if not token or token in seen:
            continue
        normalized.append(token)
        seen.add(token)
    return normalized


def _match_single(
    expected: str,
    actual: str,
    label: str,
    weight: float,
    matched: list[str],
    missing: list[str],
) -> float:
    expected_normalized = expected.strip().lower()
    if not expected_normalized:
        return 0.0
    if actual.strip().lower() == expected_normalized:
        matched.append(f"{label}:{expected_normalized}")
        return weight
    missing.append(f"{label}:{expected_normalized}")
    return 0.0


def _match_many(
    expected: list[str],
    actual: list[str],
    label: str,
    weight: float,
    matched: list[str],
    missing: list[str],
) -> float:
    if not expected:
        return 0.0
    actual_set = set(actual)
    score = 0.0
    for item in expected:
        if item in actual_set:
            matched.append(f"{label}:{item}")
            score += weight
        else:
            missing.append(f"{label}:{item}")
    return score


def _validate_strategy_dir_sync(strategies_dir: Path) -> None:
    """Fail fast if bundled strategy mirrors drift apart from built-in repo files."""
    resolved = strategies_dir.resolve()
    repo_dir = (_PROJECT_ROOT / "strategies").resolve()
    bundled_dir = _BUNDLED_STRATEGIES_DIR.resolve()
    if resolved != repo_dir or not bundled_dir.is_dir():
        return

    repo_files = {f.name: f for f in repo_dir.glob("*.yaml")}
    bundled_files = {f.name: f for f in bundled_dir.glob("*.yaml")}
    missing_from_repo = bundled_files.keys() - repo_files.keys()
    if missing_from_repo:
        raise RuntimeError(
            "Strategy directories are out of sync: bundled strategies are missing from "
            f"strategies/: {', '.join(sorted(missing_from_repo))}."
        )

    for name, bundled_file in bundled_files.items():
        repo_file = repo_files[name]
        if repo_file.read_bytes() != bundled_files[name].read_bytes():
            raise RuntimeError(
                "Strategy directories are out of sync: "
                f"strategies/{name} does not match alphasift/strategies/{name}."
            )


def _raise_unknown_keys(data: dict, allowed_keys: set[str], context: str) -> None:
    unknown_keys = sorted(set(data.keys()) - allowed_keys)
    if unknown_keys:
        raise ValueError(
            f"Unknown keys in {context}: {', '.join(unknown_keys)}"
        )


def _validate_max_output(screening_data: dict, filepath: Path) -> int:
    if "max_output" not in screening_data or screening_data["max_output"] is None:
        return 5
    raw = screening_data["max_output"]
    if isinstance(raw, bool) or not isinstance(raw, int) or raw < 1:
        raise ValueError(
            f"Invalid screening.max_output in {filepath.name}: {raw!r} (expected integer >= 1)"
        )
    return raw


def _validate_tech_weight(screening_data: dict, filepath: Path) -> float:
    if "tech_weight" not in screening_data or screening_data["tech_weight"] is None:
        return 0.35
    raw = screening_data["tech_weight"]
    val = finite_float(raw)
    if val is None or not (0.0 <= val <= 1.0):
        raise ValueError(
            f"Invalid screening.tech_weight in {filepath.name}: {raw!r} "
            "(expected finite float between 0.0 and 1.0)"
        )
    return val


def _validate_factor_weights(screening_data: dict, filepath: Path) -> dict[str, float]:
    raw = screening_data.get("factor_weights", {})
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError(f"Invalid factor_weights section in strategy file: {filepath}")
    cleaned: dict[str, float] = {}
    for key, value in raw.items():
        num = finite_float(value)
        if num is None:
            raise ValueError(
                f"Invalid screening.factor_weights.{key} in {filepath.name}: {value!r} "
                "(expected finite float)"
            )
        cleaned[str(key)] = num
    return cleaned


def _scoring_profile(screening_data: dict, filepath: Path) -> dict:
    profile = _optional_mapping(
        screening_data, "scoring_profile", filepath, allowed_keys=_SCORING_PROFILE_KEYS
    )
    if "factor_rank_blend" in profile:
        raw = profile["factor_rank_blend"]
        err = (
            f"Invalid scoring_profile.factor_rank_blend in {filepath.name}: {raw!r} "
            "(expected finite float between 0.0 and 1.0)"
        )
        if isinstance(raw, bool):
            raise ValueError(err)
        try:
            val = float(raw)
        except (TypeError, ValueError) as exc:
            raise ValueError(err) from exc
        if not math.isfinite(val) or not (0.0 <= val <= 1.0):
            raise ValueError(err)
    return profile


def _portfolio_profile(screening_data: dict, filepath: Path) -> dict:
    profile = _optional_mapping(
        screening_data, "portfolio_profile", filepath, allowed_keys=_PORTFOLIO_PROFILE_KEYS
    )
    mode = str(profile.get("mode", "soft")).strip().lower()
    if mode not in _PORTFOLIO_MODES:
        raise ValueError(
            f"Invalid portfolio_profile.mode in {filepath.name}: {profile.get('mode')!r} "
            f"(expected one of: {', '.join(sorted(_PORTFOLIO_MODES))})"
        )
    return profile


def _optional_mapping(
    data: dict,
    key: str,
    filepath: Path,
    *,
    allowed_keys: set[str],
) -> dict:
    value = data.get(key, {})
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"Invalid {key} section in strategy file: {filepath}")
    _raise_unknown_keys(value, allowed_keys, f"{key} section of {filepath.name}")
    return value


_OVERRIDE_NUMERIC_FILTERS = {
    "price_min",
    "price_max",
    "amount_min",
    "avg_amount_usd_min",
    "market_cap_min",
    "market_cap_max",
    "pe_ttm_min",
    "pe_ttm_max",
    "pb_min",
    "pb_max",
    "volume_ratio_min",
    "turnover_rate_min",
    "change_pct_min",
    "change_pct_max",
    "change_60d_min",
    "change_60d_max",
}
_OVERRIDE_BOOL_FILTERS = {"exclude_st", "require_ma_bullish", "require_price_above_ma20"}
_ALLOWED_OVERRIDE_KEYS = {"hard_filters", "factor_weights", "max_same_bucket", "tech_weight"}


def apply_strategy_overrides(strat: Strategy, overrides: dict[str, Any] | None) -> Strategy:
    """Return a deep-copied Strategy with strictly validated in-memory parameter overrides."""
    if not overrides:
        return strat
    if not isinstance(overrides, dict):
        raise ValueError("strategy_overrides must be a JSON object")
    unknown_top = sorted(set(overrides.keys()) - _ALLOWED_OVERRIDE_KEYS)
    if unknown_top:
        raise ValueError(f"Unknown strategy_overrides keys: {', '.join(unknown_top)}")

    cloned = copy.deepcopy(strat)
    hf = cloned.screening.hard_filters

    if "hard_filters" in overrides and overrides["hard_filters"] is not None:
        raw_hf = overrides["hard_filters"]
        if not isinstance(raw_hf, dict):
            raise ValueError("strategy_overrides.hard_filters must be an object")
        allowed_hf = _OVERRIDE_NUMERIC_FILTERS | _OVERRIDE_BOOL_FILTERS
        unknown_hf = sorted(set(raw_hf.keys()) - allowed_hf)
        if unknown_hf:
            raise ValueError(f"Unsupported hard_filters override(s): {', '.join(unknown_hf)}")
        for k, v in raw_hf.items():
            if k in _OVERRIDE_BOOL_FILTERS:
                if not isinstance(v, bool):
                    raise ValueError(f"hard_filters.{k} override must be a boolean")
                setattr(hf, k, v)
            else:
                if v is None or v == "":
                    setattr(hf, k, None)
                else:
                    num = finite_float(v)
                    if num is None:
                        raise ValueError(f"hard_filters.{k} override must be a finite number or null")
                    setattr(hf, k, num)

    if "factor_weights" in overrides and overrides["factor_weights"] is not None:
        raw_fw = overrides["factor_weights"]
        if not isinstance(raw_fw, dict):
            raise ValueError("strategy_overrides.factor_weights must be an object")
        merged_fw = dict(cloned.screening.factor_weights or {})
        for k, v in raw_fw.items():
            key_txt = safe_text(k, max_len=48)
            if not key_txt or isinstance(k, bool):
                raise ValueError(f"Invalid factor_weights key: {k!r}")
            num = finite_float(v)
            if num is None or num < 0.0 or num > 100.0:
                raise ValueError(f"factor_weights.{key_txt} must be a finite number between 0 and 100")
            merged_fw[key_txt] = round(num, 4)
        cloned.screening.factor_weights = merged_fw

    if "tech_weight" in overrides and overrides["tech_weight"] is not None:
        tw = finite_float(overrides["tech_weight"])
        if tw is None or tw < 0.0 or tw > 1.0:
            raise ValueError("strategy_overrides.tech_weight must be between 0.0 and 1.0")
        cloned.screening.tech_weight = round(tw, 4)

    if "max_same_bucket" in overrides and overrides["max_same_bucket"] is not None:
        raw_mb = overrides["max_same_bucket"]
        if isinstance(raw_mb, bool) or not isinstance(raw_mb, int) or raw_mb < 1 or raw_mb > 10:
            raise ValueError("strategy_overrides.max_same_bucket must be an integer between 1 and 10")
        profile = dict(cloned.screening.portfolio_profile or {})
        profile["max_same_bucket"] = raw_mb
        if "mode" not in profile:
            profile["mode"] = "hard_cap"
        cloned.screening.portfolio_profile = profile

    return cloned


def strategy_to_yaml(strat: Strategy, *, custom_name: str | None = None) -> str:
    """Serialize a Strategy (including any in-memory overrides) to valid AlphaSift strategy YAML."""
    name = safe_text(custom_name, max_len=64) if custom_name else strat.name
    hf_dict = {
        k: v
        for k, v in asdict(strat.screening.hard_filters).items()
        if v is not None and not (k in {"require_ma_bullish", "require_price_above_ma20"} and v is False)
    }
    screening_payload: dict[str, Any] = {
        "enabled": bool(strat.screening.enabled),
        "market_scope": list(strat.screening.market_scope or ["cn"]),
        "hard_filters": hf_dict,
        "tech_weight": float(strat.screening.tech_weight),
        "factor_weights": dict(strat.screening.factor_weights or {}),
    }
    for prof_key in ("scoring_profile", "risk_profile", "portfolio_profile", "scorecard_profile", "event_profile"):
        prof_val = getattr(strat.screening, prof_key, None)
        if prof_val:
            screening_payload[prof_key] = prof_val
    if strat.screening.ranking_hints:
        screening_payload["ranking_hints"] = strat.screening.ranking_hints
    screening_payload["max_output"] = int(strat.screening.max_output)

    doc: dict[str, Any] = {
        "name": name,
        "display_name": strat.display_name,
        "description": strat.description,
        "version": str(strat.version),
        "category": strat.category,
        "tags": list(strat.tags or []),
        "style": {k: v for k, v in asdict(strat.style).items() if v},
        "screening": screening_payload,
    }
    return yaml.safe_dump(doc, allow_unicode=True, sort_keys=False)

