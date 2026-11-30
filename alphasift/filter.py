# -*- coding: utf-8 -*-
"""L1 hard filter — apply strategy hard_filters to snapshot DataFrame."""

import logging
import math
from dataclasses import replace

import numpy as np
import pandas as pd

from alphasift.jsonutil import finite_float, safe_int
from alphasift.models import HardFilterConfig
from alphasift.normalize import safe_bool, safe_text

logger = logging.getLogger(__name__)
_DAILY_FILTER_DEFAULTS = {
    "change_60d_min": None,
    "change_60d_max": None,
    "require_ma_bullish": False,
    "require_price_above_ma20": False,
    "signal_score_min": None,
    "macd_status_whitelist": None,
    "rsi_status_whitelist": None,
    "breakout_20d_pct_min": None,
    "breakout_20d_pct_max": None,
    "range_20d_pct_max": None,
    "volume_ratio_20d_min": None,
    "volume_ratio_20d_max": None,
    "body_pct_min": None,
    "body_pct_max": None,
    "pullback_to_ma20_pct_min": None,
    "pullback_to_ma20_pct_max": None,
    "consolidation_days_20d_min": None,
    "consolidation_days_20d_max": None,
    "volatility_20d_pct_min": None,
    "volatility_20d_pct_max": None,
    "max_drawdown_20d_pct_min": None,
    "max_drawdown_20d_pct_max": None,
    "atr_20_pct_min": None,
    "atr_20_pct_max": None,
}


class SnapshotFieldMissingError(ValueError):
    """Raised when a configured hard filter cannot be evaluated safely."""


def _not_st_mask(names: pd.Series) -> pd.Series:
    """True for rows that are not A-share ST / delisting names.

    Matches CJK ST/delisting names as well as explicit asterisked romanized ST
    prefixes (e.g. ``*ST Alpha``, ``S*ST Beta``) or standalone ``ST``, while
    preserving ordinary English names like ``ST Engineering``, ``COST``,
    ``STERIS``, or ``FIRST SOLAR``.
    """
    text = names.astype("string").fillna("")
    has_cjk = text.str.contains(r"[\u4e00-\u9fff]", regex=True)
    cjk_st = has_cjk & text.str.contains(r"ST|退", regex=True)
    ascii_st_prefix = text.str.strip().str.contains(
        r"^(?:S?\*ST(?:\b|\s|[A-Za-z0-9_])|S?ST$)",
        case=True,
        regex=True,
    )
    return ~(cjk_st | ascii_st_prefix)


def apply_hard_filters(df: pd.DataFrame, filters: HardFilterConfig) -> pd.DataFrame:
    """Filter snapshot DataFrame by hard conditions. Returns filtered copy."""
    result = df.copy()
    if result.empty:
        return result

    mask = pd.Series(True, index=result.index)

    if safe_bool(filters.exclude_st) is True:
        name_col = _find_col(result, ["name", "股票名称", "名称"]) if mask.any() else None
        if not name_col:
            raise SnapshotFieldMissingError(
                "Missing required snapshot column for exclude_st filter: name"
            )
        mask &= _not_st_mask(_col_series(result, name_col))

    # Numeric filters — each is optional
    mask = _filter_min(result, mask, ["amount", "成交额"], filters.amount_min)
    mask = _filter_min(result, mask, ["avg_amount_usd"], filters.avg_amount_usd_min)
    mask = _filter_min(result, mask, ["price", "最新价", "现价"], filters.price_min)
    mask = _filter_max(result, mask, ["price", "最新价", "现价"], filters.price_max)
    mask = _filter_min(result, mask, ["total_mv", "总市值"], filters.market_cap_min)
    mask = _filter_max(result, mask, ["total_mv", "总市值"], filters.market_cap_max)
    mask = _filter_min(result, mask, ["pe_ratio", "市盈率"], filters.pe_ttm_min)
    mask = _filter_max(result, mask, ["pe_ratio", "市盈率"], filters.pe_ttm_max)
    mask = _filter_min(result, mask, ["pb_ratio", "市净率"], filters.pb_min)
    mask = _filter_max(result, mask, ["pb_ratio", "市净率"], filters.pb_max)
    mask = _filter_min(result, mask, ["volume_ratio", "量比"], filters.volume_ratio_min)
    mask = _filter_min(result, mask, ["turnover_rate", "换手率"], filters.turnover_rate_min)
    mask = _filter_min(result, mask, ["change_pct", "涨跌幅"], filters.change_pct_min)
    mask = _filter_max(result, mask, ["change_pct", "涨跌幅"], filters.change_pct_max)

    mask = _filter_min(result, mask, ["change_60d"], filters.change_60d_min)
    mask = _filter_max(result, mask, ["change_60d"], filters.change_60d_max)
    mask = _filter_bool_true(result, mask, "ma_bullish", filters.require_ma_bullish)
    mask = _filter_bool_true(result, mask, "price_above_ma20", filters.require_price_above_ma20)
    mask = _filter_min(result, mask, ["signal_score"], filters.signal_score_min)
    mask = _filter_in(result, mask, "macd_status", filters.macd_status_whitelist)
    mask = _filter_in(result, mask, "rsi_status", filters.rsi_status_whitelist)
    mask = _filter_min(result, mask, ["breakout_20d_pct"], filters.breakout_20d_pct_min)
    mask = _filter_max(result, mask, ["breakout_20d_pct"], filters.breakout_20d_pct_max)
    mask = _filter_max(result, mask, ["range_20d_pct"], filters.range_20d_pct_max)
    mask = _filter_min(result, mask, ["volume_ratio_20d"], filters.volume_ratio_20d_min)
    mask = _filter_max(result, mask, ["volume_ratio_20d"], filters.volume_ratio_20d_max)
    mask = _filter_min(result, mask, ["body_pct"], filters.body_pct_min)
    mask = _filter_max(result, mask, ["body_pct"], filters.body_pct_max)
    mask = _filter_min(result, mask, ["pullback_to_ma20_pct"], filters.pullback_to_ma20_pct_min)
    mask = _filter_max(result, mask, ["pullback_to_ma20_pct"], filters.pullback_to_ma20_pct_max)
    mask = _filter_min(result, mask, ["consolidation_days_20d"], filters.consolidation_days_20d_min)
    mask = _filter_max(result, mask, ["consolidation_days_20d"], filters.consolidation_days_20d_max)
    mask = _filter_min(result, mask, ["volatility_20d_pct"], filters.volatility_20d_pct_min)
    mask = _filter_max(result, mask, ["volatility_20d_pct"], filters.volatility_20d_pct_max)
    mask = _filter_min(result, mask, ["max_drawdown_20d_pct"], filters.max_drawdown_20d_pct_min)
    mask = _filter_max(result, mask, ["max_drawdown_20d_pct"], filters.max_drawdown_20d_pct_max)
    mask = _filter_min(result, mask, ["atr_20_pct"], filters.atr_20_pct_min)
    mask = _filter_max(result, mask, ["atr_20_pct"], filters.atr_20_pct_max)

    return result.loc[mask].copy()


def hard_filter_rejection_summary(
    df: pd.DataFrame,
    filters: HardFilterConfig,
    *,
    limit: int = 8,
) -> list[str]:
    """Return compact sequential hard-filter rejection counts."""
    effective_limit = safe_int(limit, default=8)
    if df.empty or effective_limit <= 0:
        return []

    mask = pd.Series(True, index=df.index)
    diagnostics: list[str] = []

    def record(label: str, next_mask: pd.Series) -> None:
        nonlocal mask
        before = int(mask.sum())
        after = int(next_mask.sum())
        removed = before - after
        if removed > 0 and len(diagnostics) < effective_limit:
            diagnostics.append(f"{label} removed {removed} ({before}->{after})")
        mask = next_mask

    if safe_bool(filters.exclude_st) is True:
        name_col = _find_col(df, ["name", "股票名称", "名称"]) if mask.any() else None
        if not name_col:
            raise SnapshotFieldMissingError(
                "Missing required snapshot column for exclude_st filter: name"
            )
        record("exclude_st", mask & _not_st_mask(_col_series(df, name_col)))

    def record_min(label: str, columns: list[str], value: float | None) -> None:
        if value is not None:
            record(label, _filter_min(df, mask, columns, value))

    def record_max(label: str, columns: list[str], value: float | None) -> None:
        if value is not None:
            record(label, _filter_max(df, mask, columns, value))

    record_min("amount_min", ["amount", "成交额"], filters.amount_min)
    record_min("avg_amount_usd_min", ["avg_amount_usd"], filters.avg_amount_usd_min)
    record_min("price_min", ["price", "最新价", "现价"], filters.price_min)
    record_max("price_max", ["price", "最新价", "现价"], filters.price_max)
    record_min("market_cap_min", ["total_mv", "总市值"], filters.market_cap_min)
    record_max("market_cap_max", ["total_mv", "总市值"], filters.market_cap_max)
    record_min("pe_ttm_min", ["pe_ratio", "市盈率"], filters.pe_ttm_min)
    record_max("pe_ttm_max", ["pe_ratio", "市盈率"], filters.pe_ttm_max)
    record_min("pb_min", ["pb_ratio", "市净率"], filters.pb_min)
    record_max("pb_max", ["pb_ratio", "市净率"], filters.pb_max)
    record_min("volume_ratio_min", ["volume_ratio", "量比"], filters.volume_ratio_min)
    record_min("turnover_rate_min", ["turnover_rate", "换手率"], filters.turnover_rate_min)
    record_min("change_pct_min", ["change_pct", "涨跌幅"], filters.change_pct_min)
    record_max("change_pct_max", ["change_pct", "涨跌幅"], filters.change_pct_max)
    record_min("change_60d_min", ["change_60d"], filters.change_60d_min)
    record_max("change_60d_max", ["change_60d"], filters.change_60d_max)

    if filters.require_ma_bullish:
        record("require_ma_bullish", _filter_bool_true(df, mask, "ma_bullish", True))
    if filters.require_price_above_ma20:
        record("require_price_above_ma20", _filter_bool_true(df, mask, "price_above_ma20", True))

    record_min("signal_score_min", ["signal_score"], filters.signal_score_min)
    if filters.macd_status_whitelist:
        record("macd_status_whitelist", _filter_in(df, mask, "macd_status", filters.macd_status_whitelist))
    if filters.rsi_status_whitelist:
        record("rsi_status_whitelist", _filter_in(df, mask, "rsi_status", filters.rsi_status_whitelist))
    record_min("breakout_20d_pct_min", ["breakout_20d_pct"], filters.breakout_20d_pct_min)
    record_max("breakout_20d_pct_max", ["breakout_20d_pct"], filters.breakout_20d_pct_max)
    record_max("range_20d_pct_max", ["range_20d_pct"], filters.range_20d_pct_max)
    record_min("volume_ratio_20d_min", ["volume_ratio_20d"], filters.volume_ratio_20d_min)
    record_max("volume_ratio_20d_max", ["volume_ratio_20d"], filters.volume_ratio_20d_max)
    record_min("body_pct_min", ["body_pct"], filters.body_pct_min)
    record_max("body_pct_max", ["body_pct"], filters.body_pct_max)
    record_min("pullback_to_ma20_pct_min", ["pullback_to_ma20_pct"], filters.pullback_to_ma20_pct_min)
    record_max("pullback_to_ma20_pct_max", ["pullback_to_ma20_pct"], filters.pullback_to_ma20_pct_max)
    record_min("consolidation_days_20d_min", ["consolidation_days_20d"], filters.consolidation_days_20d_min)
    record_max("consolidation_days_20d_max", ["consolidation_days_20d"], filters.consolidation_days_20d_max)
    record_min("volatility_20d_pct_min", ["volatility_20d_pct"], filters.volatility_20d_pct_min)
    record_max("volatility_20d_pct_max", ["volatility_20d_pct"], filters.volatility_20d_pct_max)
    record_min("max_drawdown_20d_pct_min", ["max_drawdown_20d_pct"], filters.max_drawdown_20d_pct_min)
    record_max("max_drawdown_20d_pct_max", ["max_drawdown_20d_pct"], filters.max_drawdown_20d_pct_max)
    record_min("atr_20_pct_min", ["atr_20_pct"], filters.atr_20_pct_min)
    record_max("atr_20_pct_max", ["atr_20_pct"], filters.atr_20_pct_max)

    return diagnostics


def _col_series(df: pd.DataFrame, col: str) -> pd.Series:
    series = df[col]
    return series.iloc[:, 0] if isinstance(series, pd.DataFrame) else series


def _finite_numeric_series(raw: pd.Series) -> pd.Series | None:
    """Coerce non-boolean values to finite float64, scrubbing bool and +/-Inf to NaN."""
    if isinstance(raw, pd.DataFrame):
        raw = raw.iloc[:, 0]
    if pd.api.types.is_bool_dtype(raw):
        return None
    if raw.dtype == object:
        non_bool = ~raw.map(lambda v: isinstance(v, (bool, np.bool_)))
        cleaned = raw.where(non_bool)
    else:
        cleaned = raw
    nums = pd.to_numeric(cleaned, errors="coerce").astype("float64")
    return nums.replace([float("inf"), float("-inf")], float("nan"))


def _step_quantiles(
    df: pd.DataFrame,
    active_mask: pd.Series,
    value_columns: list[str] | None,
) -> dict[str, float | int] | None:
    col = _find_col(df, list(value_columns or []))
    if not col or not active_mask.any():
        return None
    nums = _finite_numeric_series(_col_series(df.loc[active_mask], col))
    if nums is None:
        return None
    nums = nums.dropna()
    if nums.empty:
        return None
    q25, q50, q75 = nums.quantile([0.25, 0.50, 0.75]).tolist()
    return {
        "p25": round(float(q25), 4),
        "p50": round(float(q50), 4),
        "p75": round(float(q75), 4),
        "valid_count": int(len(nums)),
    }


def hard_filter_waterfall(
    df: pd.DataFrame,
    filters: HardFilterConfig,
    *,
    sample_limit: int = 3,
    include_quantiles: bool = False,
) -> list[dict[str, object]]:
    """Return sequential hard-filter counts plus optional quantile diagnostics and rejected row samples."""
    effective_sample_limit = max(0, safe_int(sample_limit, default=3))
    if df.empty:
        return []

    mask = pd.Series(True, index=df.index)
    steps: list[dict[str, object]] = []

    def record(
        label: str,
        next_mask: pd.Series,
        value_columns: list[str] | None = None,
        *,
        threshold: float | int | None = None,
        bound: str = "",
    ) -> None:
        nonlocal mask
        before = int(mask.sum())
        after = int(next_mask.sum())
        removed = before - after
        safe_thresh = threshold if finite_float(threshold) is not None else None
        quantiles = (
            _step_quantiles(df, mask, value_columns)
            if include_quantiles and safe_thresh is not None and before > 0 and value_columns
            else None
        )
        step: dict[str, object] = {
            "filter": label,
            "before": before,
            "after": after,
            "removed": removed,
            "removed_pct": round((removed / before * 100.0), 4) if before else 0.0,
        }
        if include_quantiles and safe_thresh is not None:
            step["threshold"] = safe_thresh
        if quantiles is not None:
            step["quantiles"] = quantiles
        if removed > 0 and effective_sample_limit > 0:
            step["samples"] = _rejection_samples(
                df.loc[mask & ~next_mask],
                value_columns=value_columns or [],
                limit=effective_sample_limit,
            )
        suggestion = _waterfall_suggestion(label, before, after, removed)
        if include_quantiles and before > 0 and (removed / before >= 0.90 or after == 0) and quantiles is not None and safe_thresh is not None:
            q_note = (
                f"分布 p25={quantiles['p25']}, p50={quantiles['p50']}, p75={quantiles['p75']} "
                f"(阈值 {bound or 'limit'}={safe_thresh})"
            )
            suggestion = f"{suggestion}; {q_note}" if suggestion else f"当前阈值过严: {q_note}"
        if suggestion:
            step["suggestion"] = suggestion
        steps.append(step)
        mask = next_mask

    if safe_bool(filters.exclude_st) is True:
        name_col = _find_col(df, ["name", "股票名称", "名称"]) if mask.any() else None
        if not name_col:
            raise SnapshotFieldMissingError(
                "Missing required snapshot column for exclude_st filter: name"
            )
        record("exclude_st", mask & _not_st_mask(_col_series(df, name_col)), [name_col])

    def record_min(label: str, columns: list[str], value: float | None) -> None:
        if value is not None:
            record(label, _filter_min(df, mask, columns, value), columns, threshold=value, bound="min")

    def record_max(label: str, columns: list[str], value: float | None) -> None:
        if value is not None:
            record(label, _filter_max(df, mask, columns, value), columns, threshold=value, bound="max")

    record_min("amount_min", ["amount", "成交额"], filters.amount_min)
    record_min("avg_amount_usd_min", ["avg_amount_usd"], filters.avg_amount_usd_min)
    record_min("price_min", ["price", "最新价", "现价"], filters.price_min)
    record_max("price_max", ["price", "最新价", "现价"], filters.price_max)
    record_min("market_cap_min", ["total_mv", "总市值"], filters.market_cap_min)
    record_max("market_cap_max", ["total_mv", "总市值"], filters.market_cap_max)
    record_min("pe_ttm_min", ["pe_ratio", "市盈率"], filters.pe_ttm_min)
    record_max("pe_ttm_max", ["pe_ratio", "市盈率"], filters.pe_ttm_max)
    record_min("pb_min", ["pb_ratio", "市净率"], filters.pb_min)
    record_max("pb_max", ["pb_ratio", "市净率"], filters.pb_max)
    record_min("volume_ratio_min", ["volume_ratio", "量比"], filters.volume_ratio_min)
    record_min("turnover_rate_min", ["turnover_rate", "换手率"], filters.turnover_rate_min)
    record_min("change_pct_min", ["change_pct", "涨跌幅"], filters.change_pct_min)
    record_max("change_pct_max", ["change_pct", "涨跌幅"], filters.change_pct_max)
    record_min("change_60d_min", ["change_60d"], filters.change_60d_min)
    record_max("change_60d_max", ["change_60d"], filters.change_60d_max)

    if filters.require_ma_bullish:
        record("require_ma_bullish", _filter_bool_true(df, mask, "ma_bullish", True), ["ma_bullish"])
    if filters.require_price_above_ma20:
        record("require_price_above_ma20", _filter_bool_true(df, mask, "price_above_ma20", True), ["price_above_ma20"])

    record_min("signal_score_min", ["signal_score"], filters.signal_score_min)
    if filters.macd_status_whitelist:
        record("macd_status_whitelist", _filter_in(df, mask, "macd_status", filters.macd_status_whitelist), ["macd_status"])
    if filters.rsi_status_whitelist:
        record("rsi_status_whitelist", _filter_in(df, mask, "rsi_status", filters.rsi_status_whitelist), ["rsi_status"])
    record_min("breakout_20d_pct_min", ["breakout_20d_pct"], filters.breakout_20d_pct_min)
    record_max("breakout_20d_pct_max", ["breakout_20d_pct"], filters.breakout_20d_pct_max)
    record_max("range_20d_pct_max", ["range_20d_pct"], filters.range_20d_pct_max)
    record_min("volume_ratio_20d_min", ["volume_ratio_20d"], filters.volume_ratio_20d_min)
    record_max("volume_ratio_20d_max", ["volume_ratio_20d"], filters.volume_ratio_20d_max)
    record_min("body_pct_min", ["body_pct"], filters.body_pct_min)
    record_max("body_pct_max", ["body_pct"], filters.body_pct_max)
    record_min("pullback_to_ma20_pct_min", ["pullback_to_ma20_pct"], filters.pullback_to_ma20_pct_min)
    record_max("pullback_to_ma20_pct_max", ["pullback_to_ma20_pct"], filters.pullback_to_ma20_pct_max)
    record_min("consolidation_days_20d_min", ["consolidation_days_20d"], filters.consolidation_days_20d_min)
    record_max("consolidation_days_20d_max", ["consolidation_days_20d"], filters.consolidation_days_20d_max)
    record_min("volatility_20d_pct_min", ["volatility_20d_pct"], filters.volatility_20d_pct_min)
    record_max("volatility_20d_pct_max", ["volatility_20d_pct"], filters.volatility_20d_pct_max)
    record_min("max_drawdown_20d_pct_min", ["max_drawdown_20d_pct"], filters.max_drawdown_20d_pct_min)
    record_max("max_drawdown_20d_pct_max", ["max_drawdown_20d_pct"], filters.max_drawdown_20d_pct_max)
    record_min("atr_20_pct_min", ["atr_20_pct"], filters.atr_20_pct_min)
    record_max("atr_20_pct_max", ["atr_20_pct"], filters.atr_20_pct_max)

    return steps


def requires_daily_features(filters: HardFilterConfig) -> bool:
    """Return whether a hard-filter config needs daily K-line features."""
    return any([
        filters.change_60d_min is not None,
        filters.change_60d_max is not None,
        filters.require_ma_bullish,
        filters.require_price_above_ma20,
        filters.signal_score_min is not None,
        bool(filters.macd_status_whitelist),
        bool(filters.rsi_status_whitelist),
        filters.breakout_20d_pct_min is not None,
        filters.breakout_20d_pct_max is not None,
        filters.range_20d_pct_max is not None,
        filters.volume_ratio_20d_min is not None,
        filters.volume_ratio_20d_max is not None,
        filters.body_pct_min is not None,
        filters.body_pct_max is not None,
        filters.pullback_to_ma20_pct_min is not None,
        filters.pullback_to_ma20_pct_max is not None,
        filters.consolidation_days_20d_min is not None,
        filters.consolidation_days_20d_max is not None,
        filters.volatility_20d_pct_min is not None,
        filters.volatility_20d_pct_max is not None,
        filters.max_drawdown_20d_pct_min is not None,
        filters.max_drawdown_20d_pct_max is not None,
        filters.atr_20_pct_min is not None,
        filters.atr_20_pct_max is not None,
    ])


def without_daily_filters(filters: HardFilterConfig) -> HardFilterConfig:
    """Return a copy with daily K-line filters disabled."""
    return replace(filters, **_DAILY_FILTER_DEFAULTS)


def _find_col(df: pd.DataFrame, candidates: list[str]) -> str | None:
    for c in candidates:
        if c in df.columns:
            return c
    return None


def _filter_bound(
    df: pd.DataFrame,
    mask: pd.Series,
    col_names: list[str],
    value: float | None,
    *,
    is_min: bool,
) -> pd.Series:
    if value is None or not mask.any():
        return mask
    col = _find_col(df, col_names)
    if not col:
        kind = "min" if is_min else "max"
        raise SnapshotFieldMissingError(
            f"Missing required snapshot column for {kind} filter {col_names}: "
            f"configured value={value}"
        )
    thresh = finite_float(value)
    series = _finite_numeric_series(_col_series(df, col))
    if thresh is None or series is None:
        return mask & False
    cmp = series.ge(thresh) if is_min else series.le(thresh)
    return mask & cmp & series.notna()


def _filter_min(
    df: pd.DataFrame,
    mask: pd.Series,
    col_names: list[str],
    value: float | None,
) -> pd.Series:
    return _filter_bound(df, mask, col_names, value, is_min=True)


def _filter_max(
    df: pd.DataFrame,
    mask: pd.Series,
    col_names: list[str],
    value: float | None,
) -> pd.Series:
    return _filter_bound(df, mask, col_names, value, is_min=False)


def _filter_bool_true(
    df: pd.DataFrame,
    mask: pd.Series,
    col_name: str,
    enabled: bool,
) -> pd.Series:
    if safe_bool(enabled) is not True:
        return mask
    if not mask.any():
        return mask
    if col_name not in df.columns:
        raise SnapshotFieldMissingError(
            f"Missing required daily feature column for bool filter: {col_name}"
        )
    raw = _col_series(df, col_name)
    if pd.api.types.is_bool_dtype(raw):
        truth = raw.fillna(False).astype(bool)
    else:
        truth = raw.map(lambda v: isinstance(v, (bool, np.bool_)) and bool(v)).astype(bool)
    return mask & truth


def _filter_in(
    df: pd.DataFrame,
    mask: pd.Series,
    col_name: str,
    allowed: list[str] | str | None,
) -> pd.Series:
    if not allowed or isinstance(allowed, bool):
        return mask
    if not mask.any():
        return mask
    if col_name not in df.columns:
        raise SnapshotFieldMissingError(
            f"Missing required daily feature column for whitelist filter: {col_name}"
        )
    if isinstance(allowed, str):
        raw_items: list[object] = [allowed]
    elif isinstance(allowed, (list, tuple, set)):
        raw_items = list(allowed)
    else:
        raw_items = []
    allowed_set = {cleaned for item in raw_items if (cleaned := safe_text(item))}
    if not allowed_set:
        return mask & False
    values = _col_series(df, col_name).astype("string").fillna("").str.strip()
    return mask & values.isin(allowed_set).fillna(False).astype(bool)


def _rejection_samples(
    df: pd.DataFrame,
    *,
    value_columns: list[str],
    limit: int,
) -> list[dict[str, object]]:
    samples: list[dict[str, object]] = []
    name_col = _find_col(df, ["name", "股票名称", "名称"])
    code_col = _find_col(df, ["code", "代码", "symbol"])
    value_col = _find_col(df, value_columns)
    for _, row in df.head(limit).iterrows():
        item: dict[str, object] = {}
        if code_col:
            raw_code = row.get(code_col, "")
            if isinstance(raw_code, pd.Series):
                raw_code = raw_code.iloc[0] if not raw_code.empty else ""
            item["code"] = safe_text(raw_code)
        if name_col:
            raw_name = row.get(name_col, "")
            if isinstance(raw_name, pd.Series):
                raw_name = raw_name.iloc[0] if not raw_name.empty else ""
            item["name"] = safe_text(raw_name)
        if value_col:
            value = row.get(value_col)
            if isinstance(value, pd.Series):
                value = value.iloc[0] if not value.empty else None
            if hasattr(value, "item") and callable(getattr(value, "item")):
                try:
                    value = value.item()
                except ValueError:
                    pass
            if isinstance(value, (list, tuple, dict, set, np.ndarray, pd.Series)):
                item["value"] = str(value)
            elif pd.isna(value):
                item["value"] = None
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                item["value"] = value if math.isfinite(float(value)) else None
            else:
                item["value"] = value
        samples.append(item)
    return samples


def _waterfall_suggestion(label: str, before: int, after: int, removed: int) -> str:
    if before <= 0 or removed <= 0:
        return ""
    if after == 0:
        return f"{label} eliminated all remaining candidates; inspect threshold or data availability."
    if removed / before >= 0.9:
        return f"{label} removed over 90% of remaining candidates; consider reviewing this threshold."
    return ""
