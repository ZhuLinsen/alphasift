# -*- coding: utf-8 -*-
"""T+N evaluation for saved screening runs."""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from math import isclose, isfinite
from pathlib import Path
import time as _time
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from alphasift.config import Config
from alphasift.daily import fetch_daily_history
from alphasift.jsonutil import safe_int
from alphasift.markets import get_market
from alphasift.models import EvaluationResult, PickEvaluation, ScreenResult
from alphasift.normalize import normalize_code
from alphasift.snapshot import fetch_snapshot_with_fallback
from alphasift.snapshot_yahoo import fetch_yahoo_quotes
from alphasift.store import list_saved_runs, load_screen_result
from alphasift.timeutil import now_iso, parse_timestamp


def _normalize_code(value: object) -> str:
    # Stored picks and snapshot code columns are structured fields, so
    # US tickers may pass through (see normalize_code docstring).
    return normalize_code(value, allow_ticker=True)


def evaluate_saved_run(
    run_ref: str | Path | ScreenResult,
    *,
    config: Config | None = None,
    current_snapshot: pd.DataFrame | None = None,
    cost_bps: float | None = None,
    follow_through_pct: float | None = None,
    failed_breakout_pct: float | None = None,
    price_paths: dict[str, pd.DataFrame] | None = None,
    with_price_path: bool | None = None,
    price_path_lookback_days: int | None = None,
    horizon_days: int | None = None,
    benchmark_paths: dict[str, pd.DataFrame] | None = None,
    entry_mode: str = "close",
) -> EvaluationResult:
    """Evaluate saved picks or an in-memory set from the same signal time.

    By default each pick's return is measured to the latest snapshot price.
    With ``horizon_days``, both modes target the close of the Nth available
    stock bar strictly after ``entry_cutoff_date``. Close mode enters at the
    latest close on or before the cutoff. Next-open mode enters at the first
    post-cutoff bar's open and counts that bar as T+1, including its high and
    low in the path. Missing stock sessions are skipped. CN one-price
    limit-ups at entry are excluded, and one-price limit-downs at exit defer
    the exit to a later bar.
    Incomplete windows are pending. Next-open excess uses the benchmark open
    and close on the pick's actual entry and exit dates, respectively.
    ``benchmark_paths`` caches benchmark history by market across runs.
    """
    _validate_entry_mode(entry_mode, horizon_days)
    if config is None:
        config = Config.from_env()

    run = run_ref if isinstance(run_ref, ScreenResult) else load_screen_result(run_ref, data_dir=config.data_dir)
    if current_snapshot is None:
        # Must fetch the snapshot for the run's own market — a CN-default
        # snapshot can't resolve US tickers (or vice versa), which silently
        # marks every pick "missing" instead of evaluating it.
        current_snapshot = _fetch_current_snapshot(
            config, run.market, optional=horizon_days is not None
        )
        current_snapshot = _fill_missing_quotes(
            current_snapshot, run.market, [pick.code for pick in run.picks]
        )
    if cost_bps is None:
        cost_bps = config.evaluation_cost_bps
    if follow_through_pct is None:
        follow_through_pct = config.evaluation_follow_through_pct
    if failed_breakout_pct is None:
        failed_breakout_pct = config.evaluation_failed_breakout_pct
    if with_price_path is None:
        with_price_path = config.evaluation_price_path_enabled
    if price_path_lookback_days is None:
        price_path_lookback_days = config.evaluation_price_path_lookback_days
    cost_bps_val = _safe_finite_float(cost_bps)
    if cost_bps_val is None:
        cost_bps_val = _safe_finite_float(config.evaluation_cost_bps) or 0.0
    follow_through_val = _safe_finite_float(follow_through_pct)
    if follow_through_val is None:
        follow_through_val = _safe_finite_float(config.evaluation_follow_through_pct) or 3.0
    failed_breakout_val = _safe_finite_float(failed_breakout_pct)
    if failed_breakout_val is None:
        failed_breakout_val = _safe_finite_float(config.evaluation_failed_breakout_pct) or -3.0
    lookback_default = max(safe_int(config.evaluation_price_path_lookback_days, default=90), 1)
    lookback_val = max(safe_int(price_path_lookback_days, default=lookback_default), 1)
    if isinstance(horizon_days, bool):
        horizon_days = None
    if horizon_days is not None:
        horizon_days = max(safe_int(horizon_days, default=1), 1)
        with_price_path = True
        # Cover entry -> today; the window is cut from the post-entry bars.
        elapsed = _elapsed_days(run) or 0
        lookback_val = max(lookback_val, elapsed + 10)
    price_path_lookback_days = lookback_val

    snapshot_source = str(current_snapshot.attrs.get("snapshot_source", ""))
    source_errors = [str(item) for item in current_snapshot.attrs.get("source_errors", [])]
    by_code = _snapshot_by_code(current_snapshot)
    evaluations: list[PickEvaluation] = []
    returns: list[float] = []
    missing_codes: list[str] = []
    path_errors: list[str] = []
    effective_price_paths = _normalize_price_path_mapping(price_paths)
    if with_price_path:
        # Same market-aware default as pipeline.py: config.daily_source's
        # "auto" chain is CN-only and cannot resolve Yahoo symbols.
        effective_daily_source = (
            "yfinance" if run.market != "cn" and config.daily_source in ("auto", "")
            else config.daily_source
        )
        fetched_paths, path_errors = _fetch_price_paths(
            run,
            existing=effective_price_paths,
            lookback_days=price_path_lookback_days,
            source=effective_daily_source,
            retries=config.daily_fetch_retries,
            max_workers=config.daily_fetch_max_workers,
            cache_dir=_daily_history_cache_dir(config),
            cache_ttl_seconds=_daily_history_cache_ttl_seconds(config),
        )
        effective_price_paths.update(fetched_paths)

    excess_returns: list[float] = []
    pending_count = 0
    untradable_count = 0
    benchmark_errors: list[str] = []
    benchmark_label = ""
    benchmark_return_pct: float | None = None
    benchmark_curve: pd.Series | None = None
    benchmark_bars: pd.DataFrame | None = None
    if horizon_days is not None and entry_mode == "next_open":
        benchmark_return_pct, benchmark_label, benchmark_errors, benchmark_bars = _next_open_benchmark(
            run,
            horizon_days=horizon_days,
            lookback_days=int(price_path_lookback_days),
            cache=benchmark_paths,
        )
    elif horizon_days is not None:
        benchmark_return_pct, benchmark_label, benchmark_errors, benchmark_curve = _benchmark_return(
            run,
            horizon_days=horizon_days,
            lookback_days=int(price_path_lookback_days),
            cache=benchmark_paths,
        )

    for pick in run.picks:
        code = _normalize_code(pick.code)
        current_price = by_code.get(code)
        entry_price = _safe_positive_float(pick.price)
        path_metrics = _price_path_metrics(
            effective_price_paths.get(code),
            entry_price=pick.price,
            created_at=run.created_at,
            cost_bps=cost_bps_val,
            market=run.market,
            horizon_days=horizon_days,
            entry_mode=entry_mode,
            pick_code=code,
            pick_name=pick.name,
        )
        path_status = path_metrics["path_status"]
        entry_open = path_metrics.get("entry_open")
        entry_date = path_metrics.get("entry_date")
        exit_date = path_metrics.get("path_end_date")
        tradability_flags = path_metrics.get("tradability_flags", [])
        if (
            entry_open is not None
            and benchmark_bars is not None
            and not benchmark_bars.empty
            and benchmark_bars.index[0] < entry_date
        ):
            tradability_flags.append("entry_delayed_missing_bar")
        status = "ok"
        return_pct = None
        excess_return_pct = None
        pick_benchmark_pct = None
        if horizon_days is not None:
            if entry_mode == "close" and entry_price is None:
                status = "bad_entry_price"
            elif path_status == "ok":
                ret_val = _safe_finite_float(path_metrics["path_end_return_pct"])
                if ret_val is not None:
                    return_pct = ret_val
                    returns.append(ret_val)
                    if benchmark_bars is not None:
                        pick_benchmark_pct, error = _benchmark_open_return(
                            benchmark_bars, entry_date, exit_date.normalize(), benchmark_label
                        )
                        if error and error not in benchmark_errors:
                            benchmark_errors.append(error)
                    else:
                        pick_benchmark_pct = _benchmark_return_through(benchmark_curve, exit_date)
                    if pick_benchmark_pct is not None:
                        excess_return_pct = _safe_round(ret_val - pick_benchmark_pct)
                        if excess_return_pct is not None:
                            excess_returns.append(excess_return_pct)
            elif path_status == "pending":
                status = "pending"
                pending_count += 1
            elif path_status == "untradable_limit_up":
                status = "untradable_limit_up"
                untradable_count += 1
            else:
                status = "missing"
                missing_codes.append(pick.code)
        elif current_price is None:
            status = "missing"
            missing_codes.append(pick.code)
        elif entry_price is None:
            status = "bad_entry_price"
        else:
            raw_ret = _compute_snapshot_return_pct(current_price, entry_price, cost_bps_val)
            if raw_ret is not None:
                return_pct = raw_ret
                returns.append(raw_ret)
            else:
                status = "bad_entry_price"
        shape_status, shape_tags = _classify_shape_status(
            pick,
            return_pct,
            follow_through_pct=follow_through_val,
            failed_breakout_pct=failed_breakout_val,
        )
        safe_raw_entry = _safe_finite_float(pick.price)
        safe_final_score = _safe_finite_float(pick.final_score)
        evaluations.append(PickEvaluation(
            code=pick.code,
            name=pick.name,
            rank=pick.rank,
            entry_price=0.0 if safe_raw_entry is None else safe_raw_entry,
            current_price=current_price,
            return_pct=_safe_round(return_pct),
            final_score=0.0 if safe_final_score is None else safe_final_score,
            status=status,
            llm_sector=pick.llm_sector or pick.industry,
            llm_theme=pick.llm_theme,
            llm_tags=list(pick.llm_tags),
            llm_catalysts=list(pick.llm_catalysts),
            llm_risks=list(pick.llm_risks),
            post_analysis_tags=list(pick.post_analysis_tags),
            risk_level=pick.risk_level,
            risk_flags=list(pick.risk_flags),
            portfolio_flags=list(pick.portfolio_flags),
            shape_status=shape_status,
            shape_tags=shape_tags,
            path_status=path_status,
            path_days=path_metrics["path_days"],
            path_end_return_pct=path_metrics["path_end_return_pct"],
            max_drawdown_pct=path_metrics["max_drawdown_pct"],
            max_runup_pct=path_metrics["max_runup_pct"],
            horizon_days=horizon_days,
            benchmark_return_pct=pick_benchmark_pct,
            excess_return_pct=excess_return_pct,
            entry_mode=entry_mode,
            entry_open=entry_open,
            entry_date=entry_date.date().isoformat() if entry_date is not None else None,
            exit_date=exit_date.date().isoformat() if entry_mode == "next_open" and exit_date is not None else None,
            tradability_flags=tradability_flags,
        ))

    run_daily_sources, run_daily_flags = _extract_run_daily_quality_counts(run)
    return EvaluationResult(
        run_id=run.run_id,
        strategy=run.strategy,
        market=run.market,
        created_at=run.created_at,
        elapsed_days=_elapsed_days(run),
        snapshot_source=snapshot_source,
        source_errors=source_errors,
        picks=evaluations,
        average_return_pct=_safe_round(sum(returns) / len(returns)) if returns else None,
        median_return_pct=_safe_round(float(pd.Series(returns).median())) if returns else None,
        win_rate=_safe_round(sum(1 for item in returns if item > 0) / len(returns) * 100) if returns else None,
        missing_codes=missing_codes,
        degradation=[
            *[
                (f"Missing T+{horizon_days} price path for {code}" if horizon_days else f"Missing current quote for {code}")
                for code in missing_codes
            ],
            *path_errors,
            *benchmark_errors,
        ],
        horizon_days=horizon_days,
        benchmark=benchmark_label,
        benchmark_return_pct=benchmark_return_pct if horizon_days is not None else None,
        average_excess_return_pct=(
            _safe_round(sum(excess_returns) / len(excess_returns)) if excess_returns else None
        ),
        pending_count=pending_count,
        entry_mode=entry_mode,
        untradable_count=untradable_count,
        untradable_share_pct=_untradable_share_pct(untradable_count, len(evaluations)),
        run_snapshot_source=run.snapshot_source,
        run_source_errors=list(run.source_errors),
        run_degradation=list(run.degradation),
        daily_source_counts=run_daily_sources,
        daily_quality_flag_counts=run_daily_flags,
    )


def evaluate_result_against_snapshot(
    run: ScreenResult,
    snapshot: pd.DataFrame,
    *,
    cost_bps: float = 0.0,
    follow_through_pct: float = 3.0,
    failed_breakout_pct: float = -3.0,
    price_paths: dict[str, pd.DataFrame] | None = None,
) -> EvaluationResult:
    """Convenience helper for tests and custom integrations."""
    by_code = _snapshot_by_code(snapshot)
    cost_bps_val = _safe_finite_float(cost_bps) or 0.0
    follow_through_val = _safe_finite_float(follow_through_pct)
    if follow_through_val is None:
        follow_through_val = 3.0
    failed_breakout_val = _safe_finite_float(failed_breakout_pct)
    if failed_breakout_val is None:
        failed_breakout_val = -3.0
    picks = []
    returns = []
    missing = []
    effective_price_paths = _normalize_price_path_mapping(price_paths)
    for pick in run.picks:
        code = _normalize_code(pick.code)
        current_price = by_code.get(code)
        entry_price = _safe_positive_float(pick.price)
        return_pct = None
        status = "missing"
        if current_price is not None and entry_price is not None:
            raw_ret = _compute_snapshot_return_pct(current_price, entry_price, cost_bps_val)
            if raw_ret is not None:
                return_pct = raw_ret
                returns.append(raw_ret)
                status = "ok"
            else:
                status = "bad_entry_price"
        elif current_price is not None:
            status = "bad_entry_price"
        else:
            missing.append(pick.code)
        shape_status, shape_tags = _classify_shape_status(
            pick,
            return_pct,
            follow_through_pct=follow_through_val,
            failed_breakout_pct=failed_breakout_val,
        )
        path_metrics = _price_path_metrics(
            effective_price_paths.get(code),
            entry_price=pick.price,
            created_at=run.created_at,
            cost_bps=cost_bps_val,
            market=run.market,
        )
        safe_raw_entry = _safe_finite_float(pick.price)
        safe_final_score = _safe_finite_float(pick.final_score)
        picks.append(PickEvaluation(
            code=pick.code,
            name=pick.name,
            rank=pick.rank,
            entry_price=0.0 if safe_raw_entry is None else safe_raw_entry,
            current_price=current_price,
            return_pct=_safe_round(return_pct),
            final_score=0.0 if safe_final_score is None else safe_final_score,
            status=status,
            llm_sector=pick.llm_sector or pick.industry,
            llm_theme=pick.llm_theme,
            llm_tags=list(pick.llm_tags),
            llm_catalysts=list(pick.llm_catalysts),
            llm_risks=list(pick.llm_risks),
            post_analysis_tags=list(pick.post_analysis_tags),
            risk_level=pick.risk_level,
            risk_flags=list(pick.risk_flags),
            portfolio_flags=list(pick.portfolio_flags),
            shape_status=shape_status,
            shape_tags=shape_tags,
            path_status=path_metrics["path_status"],
            path_days=path_metrics["path_days"],
            path_end_return_pct=path_metrics["path_end_return_pct"],
            max_drawdown_pct=path_metrics["max_drawdown_pct"],
            max_runup_pct=path_metrics["max_runup_pct"],
        ))
    run_daily_sources, run_daily_flags = _extract_run_daily_quality_counts(run)
    return EvaluationResult(
        run_id=run.run_id,
        strategy=run.strategy,
        market=run.market,
        created_at=run.created_at,
        elapsed_days=_elapsed_days(run),
        snapshot_source=str(snapshot.attrs.get("snapshot_source", "")),
        source_errors=[str(item) for item in snapshot.attrs.get("source_errors", [])],
        picks=picks,
        average_return_pct=_safe_round(sum(returns) / len(returns)) if returns else None,
        median_return_pct=_safe_round(float(pd.Series(returns).median())) if returns else None,
        win_rate=_safe_round(sum(1 for item in returns if item > 0) / len(returns) * 100) if returns else None,
        missing_codes=missing,
        degradation=[f"Missing current quote for {code}" for code in missing],
        run_snapshot_source=run.snapshot_source,
        run_source_errors=list(run.source_errors),
        run_degradation=list(run.degradation),
        daily_source_counts=run_daily_sources,
        daily_quality_flag_counts=run_daily_flags,
    )


def evaluate_saved_runs(
    *,
    config: Config | None = None,
    current_snapshot: pd.DataFrame | None = None,
    limit: int = 20,
    strategy: str | None = None,
    market: str = "cn",
    cost_bps: float | None = None,
    follow_through_pct: float | None = None,
    failed_breakout_pct: float | None = None,
    with_price_path: bool | None = None,
    price_path_lookback_days: int | None = None,
    failure_sample_limit: int = 5,
    horizon_days: int | None = None,
    benchmark_paths: dict[str, pd.DataFrame] | None = None,
    entry_mode: str = "close",
) -> dict[str, object]:
    """Evaluate multiple saved runs with one current snapshot and aggregate stats.

    A batch evaluates runs from a single market at a time: all runs share one
    freshly-fetched snapshot, and a CN snapshot can't resolve US tickers (or
    vice versa), so mixed-market batches would silently mark every pick from
    the other market "missing". Runs are filtered to `market` accordingly.
    """
    _validate_entry_mode(entry_mode, horizon_days)
    if config is None:
        config = Config.from_env()
    market = get_market(market).id  # saved runs store the lowercase id
    fetched_snapshot = current_snapshot is None
    if current_snapshot is None:
        current_snapshot = _fetch_current_snapshot(config, market, optional=horizon_days is not None)
    if cost_bps is None:
        cost_bps = config.evaluation_cost_bps
    if follow_through_pct is None:
        follow_through_pct = config.evaluation_follow_through_pct
    if failed_breakout_pct is None:
        failed_breakout_pct = config.evaluation_failed_breakout_pct
    if with_price_path is None:
        with_price_path = config.evaluation_price_path_enabled
    if price_path_lookback_days is None:
        price_path_lookback_days = config.evaluation_price_path_lookback_days

    eff_cost_bps = _safe_finite_float(cost_bps)
    if eff_cost_bps is None:
        eff_cost_bps = _safe_finite_float(config.evaluation_cost_bps) or 0.0
    eff_follow_through = _safe_finite_float(follow_through_pct)
    if eff_follow_through is None:
        eff_follow_through = _safe_finite_float(config.evaluation_follow_through_pct) or 3.0
    eff_failed_breakout = _safe_finite_float(failed_breakout_pct)
    if eff_failed_breakout is None:
        eff_failed_breakout = _safe_finite_float(config.evaluation_failed_breakout_pct) or -3.0
    eff_lookback = max(
        safe_int(
            price_path_lookback_days,
            default=max(safe_int(config.evaluation_price_path_lookback_days, default=90), 1),
        ),
        1,
    )
    eff_limit = max(safe_int(limit, default=20), 1)
    if isinstance(horizon_days, bool):
        horizon_days = None
    elif horizon_days is not None:
        horizon_days = max(safe_int(horizon_days, default=1), 1)

    run_items = list_saved_runs(
        data_dir=config.data_dir,
        limit=eff_limit,
        strategy=strategy,
        market=market,
    )
    if fetched_snapshot:
        current_snapshot = _fill_missing_quotes(
            current_snapshot, market, _saved_pick_codes(run_items, config)
        )

    shared_benchmark_paths = benchmark_paths if benchmark_paths is not None else {}
    evaluations: list[EvaluationResult] = []
    for item in run_items:
        try:
            evaluations.append(
                evaluate_saved_run(
                    str(item["path"]),
                    config=config,
                    current_snapshot=current_snapshot,
                    cost_bps=eff_cost_bps,
                    follow_through_pct=eff_follow_through,
                    failed_breakout_pct=eff_failed_breakout,
                    with_price_path=with_price_path,
                    price_path_lookback_days=eff_lookback,
                    horizon_days=horizon_days,
                    benchmark_paths=shared_benchmark_paths,
                    entry_mode=entry_mode,
                )
            )
        except Exception as exc:
            evaluations.append(EvaluationResult(
                run_id=str(item.get("run_id", "")),
                strategy=str(item.get("strategy", "")),
                market=str(item.get("market", "")),
                created_at=str(item.get("created_at", "")),
                snapshot_source=str(current_snapshot.attrs.get("snapshot_source", "")),
                source_errors=[str(err) for err in current_snapshot.attrs.get("source_errors", [])],
                degradation=[f"Failed to evaluate run: {exc}"],
                entry_mode=entry_mode,
                run_snapshot_source=str(item.get("snapshot_source", "") or ""),
                run_source_errors=[str(err) for err in (item.get("source_errors") or [])],
                run_degradation=[str(deg) for deg in (item.get("degradation") or [])],
                daily_source_counts=dict(item.get("daily_source_counts") or {}),
                daily_quality_flag_counts=dict(item.get("daily_quality_flag_counts") or {}),
            ))

    summary = _aggregate_evaluations(evaluations)
    portfolio_summary = _aggregate_portfolios(evaluations)
    by_strategy = {
        name: _aggregate_evaluations(items)
        for name, items in _group_by_strategy(evaluations).items()
    }
    portfolio_by_strategy = {
        name: _aggregate_portfolios(items)
        for name, items in _group_by_strategy(evaluations).items()
    }
    strategy_summaries = _strategy_summaries(evaluations)
    dimensions = {
        "by_sector": _aggregate_by_pick_label(evaluations, "llm_sector"),
        "by_theme": _aggregate_by_pick_label(evaluations, "llm_theme"),
        "by_tag": _aggregate_by_pick_multi_label(evaluations, "llm_tags"),
        "by_llm_catalyst": _aggregate_by_pick_multi_label(evaluations, "llm_catalysts"),
        "by_llm_risk": _aggregate_by_pick_multi_label(evaluations, "llm_risks"),
        "by_post_analysis_tag": _aggregate_by_pick_multi_label(evaluations, "post_analysis_tags"),
        "by_risk_flag": _aggregate_by_pick_multi_label(evaluations, "risk_flags"),
        "by_portfolio_flag": _aggregate_by_pick_multi_label(evaluations, "portfolio_flags"),
        "by_holding_period": _aggregate_by_holding_period(evaluations),
        "by_shape_status": _aggregate_by_pick_label(evaluations, "shape_status"),
        "by_shape_tag": _aggregate_by_pick_multi_label(evaluations, "shape_tags"),
        "by_path_status": _aggregate_by_pick_label(evaluations, "path_status"),
    }
    return {
        "evaluated_at": now_iso(),
        "snapshot_source": str(current_snapshot.attrs.get("snapshot_source", "")),
        "source_errors": [str(item) for item in current_snapshot.attrs.get("source_errors", [])],
        "limit": eff_limit,
        "strategy_filter": strategy or "",
        "cost_bps": eff_cost_bps,
        "follow_through_pct": eff_follow_through,
        "failed_breakout_pct": eff_failed_breakout,
        "with_price_path": bool(with_price_path),
        "price_path_lookback_days": eff_lookback,
        "horizon_days": horizon_days,
        "entry_mode": entry_mode,
        "summary": summary,
        "portfolio_summary": portfolio_summary,
        "by_strategy": by_strategy,
        "portfolio_by_strategy": portfolio_by_strategy,
        "strategy_summaries": strategy_summaries,
        "dimensions": dimensions,
        "data_quality_review": _data_quality_review(evaluations),
        "event_signal_review": _event_signal_review(evaluations),
        "failure_review": _failure_review(
            evaluations,
            sample_limit=failure_sample_limit,
        ),
        "runs": [_evaluation_brief(item) for item in evaluations],
    }



def _validate_entry_mode(entry_mode: str, horizon_days: int | None) -> None:
    if entry_mode not in ("close", "next_open"):
        raise ValueError("entry_mode must be 'close' or 'next_open'")
    if entry_mode == "next_open" and horizon_days is None:
        raise ValueError("next_open requires a T+N window")


def _normalize_price_windows(windows: object) -> list[int]:
    if windows is None or isinstance(windows, bool):
        return []
    if isinstance(windows, (int, float)):
        val = _safe_positive_int(windows)
        return [val] if val > 0 else []
    if isinstance(windows, str):
        raw_items: list[object] = [part.strip() for part in windows.split(",") if part.strip()]
    elif isinstance(windows, (list, tuple, set)):
        raw_items = list(windows)
    else:
        return []
    seen: set[int] = set()
    for window in raw_items:
        value = _safe_positive_int(window)
        if value > 0:
            seen.add(value)
    return sorted(seen)


def evaluate_saved_runs_by_windows(
    *,
    windows: list[int],
    config: Config | None = None,
    current_snapshot: pd.DataFrame | None = None,
    limit: int = 20,
    strategy: str | None = None,
    market: str = "cn",
    cost_bps: float | None = None,
    follow_through_pct: float | None = None,
    failed_breakout_pct: float | None = None,
    failure_sample_limit: int = 5,
    entry_mode: str = "close",
) -> dict[str, Any]:
    """Evaluate fixed T+N windows using the entry rules of ``evaluate_saved_run``."""
    normalized_windows = _normalize_price_windows(windows)
    if not normalized_windows:
        normalized_windows = [30]
    _validate_entry_mode(entry_mode, normalized_windows[0])

    if config is None:
        config = Config.from_env()

    if current_snapshot is None:
        # One live snapshot for every window instead of one per window.
        current_snapshot = _fetch_current_snapshot(config, get_market(market).id, optional=True)
    window_results: list[dict[str, Any]] = []
    benchmark_paths: dict[str, pd.DataFrame] = {}
    for window_days in normalized_windows:
        window_results.append(
            evaluate_saved_runs(
                config=config,
                current_snapshot=current_snapshot,
                limit=limit,
                strategy=strategy,
                market=market,
                cost_bps=cost_bps,
                follow_through_pct=follow_through_pct,
                failed_breakout_pct=failed_breakout_pct,
                with_price_path=True,
                horizon_days=window_days,
                benchmark_paths=benchmark_paths,
                failure_sample_limit=failure_sample_limit,
                entry_mode=entry_mode,
            )
        )

    merged: dict[str, list[dict[str, Any]]] = {}
    for index, window_days in enumerate(normalized_windows):
        for summary in window_results[index].get("strategy_summaries", []):
            if not isinstance(summary, dict):
                continue
            strategy_name = str(summary.get("strategy", "unknown")) or "unknown"
            merged.setdefault(strategy_name, []).append(
                {
                    "window_days": window_days,
                    "average_return_pct": summary.get("average_return_pct"),
                    "win_rate": summary.get("win_rate"),
                    "average_max_drawdown_pct": summary.get("average_max_drawdown_pct"),
                    "average_max_runup_pct": summary.get("average_max_runup_pct"),
                    "evaluated_pick_count": summary.get("evaluated_pick_count", 0),
                    "pending_count": summary.get("pending_count", 0),
                    "untradable_count": summary.get("untradable_count", 0),
                    "untradable_share_pct": summary.get("untradable_share_pct"),
                    "tradability_flag_counts": summary.get("tradability_flag_counts", {}),
                    "benchmark": summary.get("benchmark", ""),
                    "benchmark_pick_count": summary.get("benchmark_pick_count", 0),
                    "average_matched_return_pct": summary.get("average_matched_return_pct"),
                    "average_benchmark_return_pct": summary.get("average_benchmark_return_pct"),
                    "average_excess_return_pct": summary.get("average_excess_return_pct"),
                    "beat_benchmark_rate": summary.get("beat_benchmark_rate"),
                    "benchmark_errors": summary.get("benchmark_errors", []),
                    "failed_breakout_count": (summary.get("shape_status_counts", {}) or {}).get("failed_breakout", 0),
                    "breakout_follow_through_count": (summary.get("shape_status_counts", {}) or {}).get("breakout_follow_through", 0),
                    "missing_count": summary.get("missing_count", 0),
                    "shape_status_counts": summary.get("shape_status_counts", {}),
                    "pick_status_counts": summary.get("pick_status_counts", {}),
                }
            )

    summary_by_strategy: list[dict[str, Any]] = []
    for strategy_name, window_summaries in sorted(merged.items(), key=lambda item: item[0]):
        window_summaries.sort(key=lambda item: int(item.get("window_days", 0)))
        summary_by_strategy.append(
            {
                "strategy": strategy_name,
                "window_count": len(window_summaries),
                "window_summaries": window_summaries,
            }
        )

    # Failures and event signals differ by horizon: a pick that is fine at T+5
    # can be a loser at T+20. Each window keeps its own reviews.
    window_reviews = [
        {
            "window_days": window_days,
            "data_quality_review": window_results[index].get("data_quality_review", {}),
            "event_signal_review": window_results[index].get("event_signal_review", {}),
            "failure_review": window_results[index].get("failure_review", {}),
        }
        for index, window_days in enumerate(normalized_windows)
    ]
    base_payload = window_results[0]
    return {
        **{k: base_payload[k] for k in base_payload if k != "strategy_summaries"},
        "strategy_summaries": summary_by_strategy,
        "price_path_window_days": normalized_windows,
        # Top-level summary, dimensions and reviews are those of the shortest window.
        "review_window_days": normalized_windows[0],
        "window_reviews": window_reviews,
        "with_price_path": True,
    }


def _fetch_current_snapshot(config: Config, market: str, *, optional: bool) -> pd.DataFrame:
    """Live snapshot for current prices.

    T+N returns come from historical closes; the current price is only shown
    alongside. With ``optional`` a snapshot outage leaves it empty instead
    of failing an evaluation whose windows have already completed.
    """
    try:
        return fetch_snapshot_with_fallback(
            config.snapshot_source_priority,
            fallback_snapshot_path=config.fallback_snapshot_path,
            fallback_max_age_hours=config.snapshot_fallback_max_age_hours,
            source_health_path=config.source_health_path,
            market=market,
        )
    except Exception as exc:
        if not optional:
            raise
        empty = pd.DataFrame(columns=["code", "price"])
        empty.attrs["snapshot_source"] = ""
        empty.attrs["source_errors"] = [f"current snapshot unavailable (T+N uses historical closes): {exc}"]
        return empty


def _fill_missing_quotes(
    snapshot: pd.DataFrame,
    market: str,
    codes: list[str],
) -> pd.DataFrame:
    """Add prices for saved non-CN picks that fell out of the screener universe.

    The Yahoo screener only returns names above the market's universe floor,
    so a pick that dropped below it would be marked missing and silently
    left out of returns. CN snapshots cover the whole market already.
    """
    if get_market(market).cn_rules:
        return snapshot
    have = set(_snapshot_by_code(snapshot))
    missing = [
        code for code in dict.fromkeys(_normalize_code(item) for item in codes)
        if code and code not in have
    ]
    if not missing:
        return snapshot
    attrs = dict(snapshot.attrs)
    errors = [str(item) for item in attrs.get("source_errors", [])]
    try:
        quotes = fetch_yahoo_quotes(missing)
    except Exception as exc:  # noqa: BLE001 - leave the picks missing, but say why
        errors.append(f"yahoo_quotes for {len(missing)} saved picks: {exc}")
        quotes = pd.DataFrame(columns=["code", "price"])
    unresolved = sorted(
        set(missing) - (set(quotes["code"]) if not quotes.empty and "code" in quotes.columns else set())
    )
    if unresolved:
        errors.append(f"yahoo_quotes: no price for {','.join(unresolved[:10])}")
    combined = pd.concat([snapshot, quotes], ignore_index=True) if not quotes.empty else snapshot.copy()
    combined.attrs = {**attrs, "source_errors": errors}
    return combined


def _saved_pick_codes(run_items: list[dict[str, Any]], config: Config) -> list[str]:
    codes: list[str] = []
    for item in run_items:
        try:
            run = load_screen_result(str(item["path"]), data_dir=config.data_dir)
        except Exception:  # noqa: BLE001 - the per-run loop reports load errors
            continue
        codes.extend(pick.code for pick in run.picks)
    return codes


def _snapshot_by_code(snapshot: pd.DataFrame) -> dict[str, float]:
    if snapshot is None or not isinstance(snapshot, pd.DataFrame) or snapshot.empty:
        return {}
    if "code" not in snapshot.columns or "price" not in snapshot.columns:
        return {}
    clean_snapshot = snapshot.loc[:, ~snapshot.columns.duplicated(keep="first")] if snapshot.columns.has_duplicates else snapshot
    result = {}
    for _, row in clean_snapshot.iterrows():
        price = _safe_positive_float(row.get("price"))
        if price is not None:
            code = _normalize_code(row.get("code", ""))
            if code:
                result[code] = price
    return result


def _normalize_price_path_mapping(
    price_paths: dict[str, pd.DataFrame] | None,
) -> dict[str, pd.DataFrame]:
    if not isinstance(price_paths, dict):
        return {}
    return {
        _normalize_code(code): path
        for code, path in price_paths.items()
        if _normalize_code(code) and isinstance(path, pd.DataFrame)
    }


def _fetch_price_paths(
    run: ScreenResult,
    *,
    existing: dict[str, pd.DataFrame],
    lookback_days: int,
    source: str,
    retries: int,
    max_workers: int = 1,
    cache_dir: str | Path | None = None,
    cache_ttl_seconds: float | None = None,
) -> tuple[dict[str, pd.DataFrame], list[str]]:
    paths: dict[str, pd.DataFrame] = {}
    errors: list[str] = []
    fetch_codes: list[str] = []
    seen_codes = set(existing)
    for pick in run.picks:
        code = _normalize_code(pick.code)
        if not code or code in seen_codes:
            continue
        seen_codes.add(code)
        fetch_codes.append(code)

    def fetch_one(code: str) -> tuple[str, pd.DataFrame | None, str | None]:
        try:
            return code, fetch_daily_history(
                code,
                lookback_days=lookback_days,
                source=source,
                retries=retries,
                cache_dir=cache_dir,
                cache_ttl_seconds=cache_ttl_seconds,
            ), None
        except Exception as exc:
            return code, None, f"Price path fetch failed for {code}: {exc}"

    if len(fetch_codes) <= 1:
        fetched_rows = [fetch_one(code) for code in fetch_codes]
    else:
        worker_limit = min(max(1, safe_int(max_workers, default=1)), len(fetch_codes))
        with ThreadPoolExecutor(max_workers=worker_limit) as executor:
            fetched_rows = list(executor.map(fetch_one, fetch_codes))

    for code, path, error in fetched_rows:
        if error:
            errors.append(error)
        elif path is not None:
            paths[code] = path
    return paths, errors


def _safe_path(path_like: object) -> Path | None:
    if path_like is None or isinstance(path_like, bool):
        return None
    if isinstance(path_like, Path):
        return path_like if path_like.parts else None
    if isinstance(path_like, str):
        text = path_like.strip()
        if not text:
            return None
        path = Path(text)
        return path if path.parts else None
    return None


def _daily_history_cache_dir(config: Config) -> Path | None:
    configured = _safe_path(getattr(config, "daily_history_cache_dir", None))
    if configured is not None:
        return configured
    data_dir = _safe_path(getattr(config, "data_dir", None))
    return (data_dir / "daily_history") if data_dir is not None else None


def _daily_history_cache_ttl_seconds(config: Config) -> float:
    hours = _safe_finite_float(getattr(config, "daily_history_cache_ttl_hours", 24))
    eff_hours = 24.0 if hours is None else hours
    return max(0.0, eff_hours) * 60 * 60


_EMPTY_PATH_METRICS = {
    "path_status": "",
    "path_days": None,
    "path_end_return_pct": None,
    "max_drawdown_pct": None,
    "max_runup_pct": None,
    "path_end_date": None,
}


def _price_path_metrics(
    path: pd.DataFrame | None,
    *,
    entry_price: float,
    created_at: str,
    cost_bps: float,
    market: str = "cn",
    horizon_days: int | None = None,
    now: datetime | None = None,
    entry_mode: str = "close",
    pick_code: str = "",
    pick_name: str = "",
) -> dict[str, object]:
    """Measure the first N completed post-cutoff bars for a fixed horizon.

    Next-open entry is on bar one, including that bar in the path. A CN
    limit-down exit can extend the path beyond N. Without a horizon, measure
    the path from the saved entry price to the latest available close.
    """
    empty = _EMPTY_PATH_METRICS
    if path is None:
        return empty.copy()
    if entry_mode == "next_open" and horizon_days is not None:
        return _next_open_path_metrics(
            path,
            created_at=created_at,
            cost_bps=cost_bps,
            market=market,
            horizon_days=horizon_days,
            as_of=now or _history_fetched_at(path),
            pick_code=pick_code,
            pick_name=pick_name,
        )
    valid_entry = _safe_positive_float(entry_price)
    if valid_entry is None:
        return {**empty, "path_status": "bad_entry_price"}
    entry_price = valid_entry
    as_of = now or _history_fetched_at(path)
    df = _normalize_price_path(path)
    if df.empty:
        return {**empty, "path_status": "no_path"}
    cutoff = entry_cutoff_date(created_at, market)
    if horizon_days:
        # T+N is close-to-close within one history. Without the entry
        # session's close the saved pick price (intraday, unadjusted) would
        # be compared with adjusted closes, so report it instead of guessing.
        entry_bars = (
            df[df["date"].dt.normalize() <= pd.Timestamp(cutoff)]
            if cutoff is not None and "date" in df.columns
            else df.iloc[0:0]
        )
        if entry_bars.empty or not float(entry_bars["close"].iloc[-1]) > 0:
            return {**empty, "path_status": "no_entry_close"}
        entry_price = float(entry_bars["close"].iloc[-1])
    df = _filter_path_after_entry(df, cutoff)
    # Only sessions that had closed when the history was fetched count; a bar
    # cached mid-session is not a close even after the session ends.
    df = _completed_sessions(df, market, now=as_of)
    if horizon_days:
        if len(df) < horizon_days:
            return {**empty, "path_status": "pending", "path_days": int(len(df))}
        df = df.head(int(horizon_days))
    if df.empty:
        return {**empty, "path_status": "no_path_after_entry"}

    return _summarize_price_path(df, entry_price, cost_bps)


def _positive_series(series: pd.Series) -> pd.Series:
    numeric = (
        pd.to_numeric(series, errors="coerce")
        .replace([float("inf"), float("-inf")], float("nan"))
        .dropna()
    )
    return numeric[numeric > 0]


def _summarize_price_path(df: pd.DataFrame, entry_price: float, cost_bps: float) -> dict[str, object]:
    valid_entry = _safe_positive_float(entry_price)
    if valid_entry is None:
        return {**_EMPTY_PATH_METRICS, "path_status": "bad_entry_price"}
    cost_bps_val = _safe_finite_float(cost_bps) or 0.0
    close = _positive_series(df["close"])
    high = _positive_series(df["high"])
    low = _positive_series(df["low"])
    if close.empty:
        return {**_EMPTY_PATH_METRICS, "path_status": "no_close"}

    end_return = (float(close.iloc[-1]) / valid_entry - 1.0) * 100 - cost_bps_val / 100.0
    max_runup = (float(high.max()) / valid_entry - 1.0) * 100 if not high.empty else None
    max_drawdown = (float(low.min()) / valid_entry - 1.0) * 100 if not low.empty else None
    return {
        "path_status": "ok",
        "path_end_date": df["date"].iloc[-1] if "date" in df.columns else None,
        "path_days": int(len(close)),
        "path_end_return_pct": _safe_round(end_return),
        "max_drawdown_pct": _safe_round(min(max_drawdown, 0.0)) if max_drawdown is not None else None,
        "max_runup_pct": _safe_round(max(max_runup, 0.0)) if max_runup is not None else None,
    }


def _next_open_path_metrics(
    path: pd.DataFrame,
    *,
    created_at: str,
    cost_bps: float,
    market: str,
    horizon_days: int,
    as_of: datetime | None,
    pick_code: str,
    pick_name: str,
) -> dict[str, object]:
    df = _normalize_price_path(path, fill_missing_extremes=False)
    cutoff = entry_cutoff_date(created_at, market)
    empty = _EMPTY_PATH_METRICS
    if df.empty or cutoff is None or "date" not in df.columns:
        return {**empty, "path_status": "no_path"}

    limit_pct = _cn_price_limit(pick_code, pick_name) if get_market(market or "cn").cn_rules else None
    volume = df.get("volume", df.get("成交量"))
    if limit_pct is not None and volume is not None:
        # Some histories retain a zero-volume bar while the stock is suspended.
        suspended = pd.to_numeric(volume, errors="coerce").eq(0).fillna(False)
        df = df.loc[~suspended].copy()
    df["previous_close"] = df["close"].shift()
    if "raw_pre_close" in df.columns:
        prev_raw = df["raw_close"].shift() if "raw_close" in df.columns else pd.Series(float("nan"), index=df.index)
        df["raw_previous_close"] = df["raw_pre_close"].where(df["raw_pre_close"].gt(0), prev_raw)
    elif "raw_close" in df.columns:
        df["raw_previous_close"] = df["raw_close"].shift()
    bars = _completed_sessions(_filter_path_after_entry(df, cutoff), market, now=as_of)
    if bars.empty:
        return {**empty, "path_status": "pending", "path_days": 0}

    entry = bars.iloc[0]
    opening = entry.get("open")
    flags: list[str] = []
    details: dict[str, object] = {"entry_date": entry["date"].normalize(), "tradability_flags": flags}
    if pd.isna(opening) or opening <= 0:
        return {**empty, **details, "path_status": "no_entry_open"}
    opening = float(opening)
    details["entry_open"] = opening

    if limit_pct is not None and _one_price_limit(entry, limit_pct, "low"):
        return {**empty, **details, "path_status": "untradable_limit_up"}

    exit_index = horizon_days - 1
    if limit_pct is not None and exit_index < len(bars):
        while exit_index < len(bars) and _one_price_limit(bars.iloc[exit_index], -limit_pct, "high"):
            exit_index += 1
        if exit_index >= horizon_days:
            flags.append("exit_delayed_limit_down")
    if exit_index >= len(bars):
        return {**empty, **details, "path_status": "pending", "path_days": len(bars)}
    return {**_summarize_price_path(bars.iloc[:exit_index + 1], opening, cost_bps), **details}


def _cn_price_limit(code: str, name: str) -> float:
    # ChiNext, STAR and Beijing keep their board limit for ST names; only main-board ST is 5%.
    if code.startswith(("300", "301", "688", "689")):
        return 0.20
    if code.startswith(("4", "8", "920")):
        return 0.30
    # The saved label approximates ST status at entry and exit.
    if (name or "").strip().upper().startswith(("ST", "*ST", "SST", "S*ST")):
        return 0.05
    return 0.10


def _one_price_limit(bar: pd.Series, change: float, extreme: str) -> bool:
    raw_edge_col = f"raw_{extreme}"
    if (
        "raw_open" in bar
        and "raw_previous_close" in bar
        and raw_edge_col in bar
        and pd.notna(bar["raw_open"])
        and pd.notna(bar["raw_previous_close"])
        and pd.notna(bar[raw_edge_col])
        and float(bar["raw_open"]) > 0
        and float(bar["raw_previous_close"]) > 0
    ):
        opening = float(bar["raw_open"])
        previous_close = float(bar["raw_previous_close"])
        edge = float(bar[raw_edge_col])
    else:
        opening, previous_close, edge = bar["open"], bar["previous_close"], bar[extreme]
    if pd.isna(opening) or pd.isna(previous_close) or pd.isna(edge):
        return False
    # Round half up before comparing so a quote one tick below the limit
    # cannot qualify when the theoretical limit falls exactly between ticks.
    limit = Decimal(str(previous_close)) * (1 + Decimal(str(change)))
    rounded_limit = float(limit.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    return (
        opening > 0
        and isclose(opening, rounded_limit, rel_tol=0, abs_tol=0.00500001)
        and isclose(opening, edge, rel_tol=0, abs_tol=1e-8)
    )


def entry_cutoff_date(created_at: str, market: str = "cn") -> date | None:
    """Return the last session date whose bar is at least partly pre-entry.

    ``created_at`` carries its UTC offset (older runs hold a naive local
    time, read as this machine's local time). It is converted to the
    exchange's timezone: a run created before the session open was priced off
    the previous close, so that day's bar is entirely post-entry; a run
    created during or after the session saw part of that day's bar, which must
    not count toward post-entry run-up or drawdown.
    """
    created = parse_timestamp(created_at)
    if created is None:
        return None
    try:
        spec = get_market(market or "cn")
    except ValueError:
        spec = get_market("cn")
    local = created.astimezone(ZoneInfo(spec.timezone))
    hour, minute = (int(part) for part in spec.session_open.split(":"))
    if local.time() < time(hour, minute):
        return local.date() - timedelta(days=1)
    return local.date()


def _completed_sessions(
    df: pd.DataFrame,
    market: str,
    *,
    now: datetime | None = None,
) -> pd.DataFrame:
    """Keep bars whose session had closed at ``now`` (default: the current time).

    Pass the history's fetch time as ``now`` so a bar captured mid-session is
    never treated as that session's close.
    """
    if "date" not in df.columns or df["date"].dropna().empty:
        return df
    try:
        spec = get_market(market or "cn")
    except ValueError:
        spec = get_market("cn")
    tz = ZoneInfo(spec.timezone)
    local_now = (now or datetime.now(tz)).astimezone(tz)
    hour, minute = (int(part) for part in spec.session_close.split(":"))
    dates = df["date"].dt.normalize()
    last_closed = pd.Timestamp(local_now.date())
    if local_now.time() < time(hour, minute):
        last_closed -= pd.Timedelta(days=1)
    return df[dates <= last_closed].copy()


def _history_fetched_at(path: pd.DataFrame) -> datetime | None:
    raw = getattr(path, "attrs", {}).get("fetched_at")
    if isinstance(raw, datetime):
        return raw
    try:
        return datetime.fromisoformat(str(raw)) if raw else None
    except ValueError:
        return None


def _filter_path_after_entry(df: pd.DataFrame, cutoff: date | None) -> pd.DataFrame:
    if cutoff is None or "date" not in df.columns or df["date"].dropna().empty:
        return df
    dates = df["date"]
    if getattr(dates.dt, "tz", None) is not None:
        dates = dates.dt.tz_localize(None)
    return df[dates.dt.normalize() > pd.Timestamp(cutoff)].copy()


def _load_benchmark_path(
    run: ScreenResult,
    *,
    lookback_days: int,
    cache: dict[str, pd.DataFrame] | None,
) -> tuple[pd.DataFrame | None, str, list[str]]:
    try:
        spec = get_market(run.market or "cn")
    except ValueError:
        return None, "", [f"Benchmark skipped: unsupported market {run.market!r}"]
    label = spec.benchmark_name or spec.benchmark
    if not spec.benchmark:
        return None, label, []
    cutoff = entry_cutoff_date(run.created_at, spec.id)
    path = cache.get(spec.id) if cache is not None else None
    if path is not None and not _path_reaches(path, cutoff):
        # Cached for a newer run with a shorter lookback; batches list runs
        # newest first, so older runs need a longer history.
        path = None
    if path is None:
        try:
            path = _fetch_benchmark_path(spec.id, lookback_days=lookback_days)
        except Exception as exc:
            return None, label, [f"Benchmark {label} fetch failed: {exc}"]
        if cache is not None:
            cache[spec.id] = path
    return path, label, []


def _benchmark_return(
    run: ScreenResult,
    *,
    horizon_days: int,
    lookback_days: int,
    cache: dict[str, pd.DataFrame] | None,
) -> tuple[float | None, str, list[str], pd.Series | None]:
    """Return the benchmark's close-based T+N return and post-cutoff return curve."""
    path, label, errors = _load_benchmark_path(run, lookback_days=lookback_days, cache=cache)
    if path is None:
        return None, label, errors, None
    market = run.market or "cn"
    cutoff = entry_cutoff_date(run.created_at, market)
    # Entry level = the benchmark close on the entry cutoff session, so the
    # benchmark and the picks share the same start and the same N bars.
    df = _normalize_price_path(path)
    if df.empty or cutoff is None or "date" not in df.columns:
        return None, label, [f"Benchmark {label} has no usable history"], None
    dates = df["date"].dt.normalize()
    before = df[dates <= pd.Timestamp(cutoff)]
    if before.empty:
        return None, label, [f"Benchmark {label} history does not reach the entry date"], None
    entry_level = float(before["close"].iloc[-1])
    metrics = _price_path_metrics(
        path,
        entry_price=entry_level,
        created_at=run.created_at,
        cost_bps=0.0,
        market=market,
        horizon_days=horizon_days,
    )
    after = _completed_sessions(
        _filter_path_after_entry(df, cutoff), market, now=_history_fetched_at(path)
    )
    curve = pd.Series(
        (after["close"].to_numpy(dtype=float) / entry_level - 1.0) * 100,
        index=after["date"].dt.normalize(),
    )
    return metrics["path_end_return_pct"], label, [], curve


def _benchmark_return_through(curve: pd.Series | None, end_date) -> float | None:
    """Benchmark return from the entry close to the last close on or before ``end_date``."""
    if curve is None or curve.empty or end_date is None:
        return None
    upto = curve[curve.index <= pd.Timestamp(end_date).normalize()]
    return _safe_round(float(upto.iloc[-1])) if not upto.empty else None


def _next_open_benchmark(
    run: ScreenResult,
    *,
    horizon_days: int,
    lookback_days: int,
    cache: dict[str, pd.DataFrame] | None,
) -> tuple[float | None, str, list[str], pd.DataFrame | None]:
    path, label, errors = _load_benchmark_path(run, lookback_days=lookback_days, cache=cache)
    if path is None:
        return None, label, errors, None
    bars = _normalize_price_path(path)
    cutoff = entry_cutoff_date(run.created_at, run.market)
    if bars.empty or cutoff is None or "date" not in bars.columns:
        return None, label, [f"Benchmark {label} has no usable history"], None
    bars = _completed_sessions(
        _filter_path_after_entry(bars, cutoff), run.market, now=_history_fetched_at(path)
    )
    bars["date"] = bars["date"].dt.normalize()
    bars = bars.drop_duplicates("date", keep="last").set_index("date")
    if "open" not in bars:
        return None, label, [f"Benchmark {label} history has no open column"], bars
    if len(bars) < horizon_days:
        return None, label, [], bars
    benchmark_return, error = _benchmark_open_return(
        bars, bars.index[0], bars.index[horizon_days - 1], label
    )
    return benchmark_return, label, [error] if error else [], bars


def _benchmark_open_return(
    bars: pd.DataFrame, entry_date: pd.Timestamp, exit_date: pd.Timestamp, label: str
) -> tuple[float | None, str]:
    """Match both endpoints of a pick's open-to-close window by date."""
    if "open" not in bars:
        return None, f"Benchmark {label} history has no open column"
    if entry_date not in bars.index or exit_date not in bars.index:
        return None, f"Benchmark {label} history lacks a matching entry or exit session"
    opening = bars.at[entry_date, "open"]
    if pd.isna(opening) or opening <= 0:
        return None, f"Benchmark {label} has no usable open on {entry_date.date().isoformat()}"
    return _safe_round((float(bars.at[exit_date, "close"]) / float(opening) - 1.0) * 100), ""


def _path_reaches(path: pd.DataFrame, cutoff: date | None) -> bool:
    """True when the history has a bar on or before the entry cutoff session."""
    if cutoff is None:
        return True
    df = _normalize_price_path(path)
    if df.empty or "date" not in df.columns:
        return False
    return bool((df["date"].dt.normalize() <= pd.Timestamp(cutoff)).any())


def _fetch_benchmark_path(market: str, *, lookback_days: int) -> pd.DataFrame:
    spec = get_market(market or "cn")
    if not spec.benchmark:
        raise RuntimeError(f"no benchmark configured for market {spec.id}")
    fetched_at = datetime.now().astimezone()
    if spec.id == "cn":
        from alphasift.daily import _fetch_daily_sina, _fetch_daily_tencent

        sources = (
            ("tencent", _fetch_daily_tencent),
            ("sina", _fetch_daily_sina),
        )
    else:
        from alphasift.snapshot_us import fetch_daily_history_yfinance

        sources = (("yfinance", fetch_daily_history_yfinance),)

    errors: list[str] = []
    path: pd.DataFrame | None = None
    for name, fetcher in sources:
        for attempt in range(2):
            try:
                candidate = fetcher(spec.benchmark, lookback_days=lookback_days)
                if candidate is None or candidate.empty:
                    raise RuntimeError(f"{name} benchmark history empty for {spec.benchmark}")
                norm = _normalize_price_path(candidate)
                if norm.empty or "date" not in norm.columns:
                    raise RuntimeError(
                        f"{name} benchmark history has no valid dated closes for {spec.benchmark}"
                    )
                path = norm
                break
            except Exception as exc:  # noqa: BLE001 - retry / fall through to backup benchmark source
                errors.append(f"{name}[{attempt + 1}]: {exc}")
                if attempt == 0:
                    _time.sleep(0.4)
        if path is not None:
            break

    if path is None:
        raise RuntimeError("; ".join(errors))
    path.attrs["fetched_at"] = fetched_at.isoformat()
    return path


def _normalize_price_path(path: pd.DataFrame, *, fill_missing_extremes: bool = True) -> pd.DataFrame:
    rename_map = {
        "日期": "date",
        "收盘": "close",
        "开盘": "open",
        "最高": "high",
        "最低": "low",
    }
    df = path.rename(columns=rename_map).copy()
    if "close" not in df.columns:
        return pd.DataFrame()
    price_columns = ("close", "high", "low", "open") if "open" in df.columns else ("close", "high", "low")
    for column in price_columns:
        if column not in df.columns:
            df[column] = df["close"] if fill_missing_extremes else float("nan")
        df[column] = pd.to_numeric(df[column], errors="coerce").replace(
            [float("inf"), float("-inf")], float("nan")
        )
    for raw_col in ("raw_open", "raw_high", "raw_low", "raw_close", "raw_pre_close"):
        if raw_col in df.columns:
            df[raw_col] = pd.to_numeric(df[raw_col], errors="coerce").replace(
                [float("inf"), float("-inf")], float("nan")
            )
    valid = df["close"].notna() & (df["close"] > 0)
    if "date" in df.columns:
        try:
            parsed_dates = pd.to_datetime(df["date"], format="mixed", errors="coerce")
        except (TypeError, ValueError):
            parsed_dates = pd.to_datetime(df["date"], errors="coerce")
        if not pd.api.types.is_datetime64_any_dtype(parsed_dates):
            parsed_dates = pd.to_datetime(
                df["date"], errors="coerce", utc=True
            ).dt.tz_localize(None)
        elif getattr(parsed_dates.dt, "tz", None) is not None:
            parsed_dates = parsed_dates.dt.tz_localize(None)
        df["date"] = parsed_dates
        valid &= df["date"].notna()
        df = df.loc[valid].sort_values("date")
    else:
        df = df.loc[valid]
    return df.copy()


def _classify_shape_status(
    pick,
    return_pct: float | None,
    *,
    follow_through_pct: float,
    failed_breakout_pct: float,
) -> tuple[str, list[str]]:
    tags: list[str] = []
    status = ""
    ret = _safe_finite_float(return_pct)
    breakout = _safe_finite_float(pick.breakout_20d_pct)
    pullback = _safe_finite_float(pick.pullback_to_ma20_pct)
    consolidation = _safe_finite_float(pick.consolidation_days_20d)

    if breakout is not None and breakout >= -1.5:
        tags.append("breakout_setup")
        if ret is None:
            status = "breakout_pending"
        elif ret >= follow_through_pct:
            status = "breakout_follow_through"
        elif ret <= failed_breakout_pct:
            status = "failed_breakout"
        else:
            status = "breakout_unconfirmed"

    if pullback is not None and -3.0 <= pullback <= 6.0:
        tags.append("ma20_pullback_setup")
        if not status:
            if ret is None:
                status = "pullback_pending"
            elif ret > 0:
                status = "pullback_rebound"
            else:
                status = "pullback_failed"

    if consolidation is not None and consolidation >= 8:
        tags.append("consolidation_setup")

    return status, tags


def _aggregate_evaluations(evaluations: list[EvaluationResult]) -> dict[str, object]:
    returns = [
        value
        for evaluation in evaluations
        for pick in evaluation.picks
        if (value := _safe_finite_float(pick.return_pct)) is not None
    ]
    drawdowns = [
        value
        for evaluation in evaluations
        for pick in evaluation.picks
        if (value := _safe_finite_float(pick.max_drawdown_pct)) is not None
    ]
    runups = [
        value
        for evaluation in evaluations
        for pick in evaluation.picks
        if (value := _safe_finite_float(pick.max_runup_pct)) is not None
    ]
    excess = [
        value
        for evaluation in evaluations
        for pick in evaluation.picks
        if (value := _safe_finite_float(pick.excess_return_pct)) is not None
    ]
    # Benchmark and excess cover only picks with benchmark data for their own
    # window. The matched return average is over the same picks, so
    # matched_return - bench == excess even when coverage is partial; the
    # all-pick average_return_pct can differ from it.
    matched = [
        (ret, bench)
        for evaluation in evaluations
        for pick in evaluation.picks
        if _safe_finite_float(pick.excess_return_pct) is not None
        and (bench := _safe_finite_float(pick.benchmark_return_pct)) is not None
        and (ret := _safe_finite_float(pick.return_pct)) is not None
    ]
    benchmark_returns = [bench for _, bench in matched]
    benchmarks = sorted({evaluation.benchmark for evaluation in evaluations if evaluation.benchmark})
    benchmark_errors = _dedupe_strings(
        item
        for evaluation in evaluations
        for item in evaluation.degradation
        if str(item).startswith("Benchmark ")
    )
    pick_count = sum(len(evaluation.picks) for evaluation in evaluations)
    missing_count = sum(len(evaluation.missing_codes) for evaluation in evaluations)
    untradable_count = sum(evaluation.untradable_count for evaluation in evaluations)
    tradability_flag_counts = Counter(
        flag for evaluation in evaluations for pick in evaluation.picks for flag in pick.tradability_flags
    )
    return {
        "run_count": len(evaluations),
        "pick_count": pick_count,
        "evaluated_pick_count": len(returns),
        "missing_count": missing_count,
        "average_return_pct": _safe_round(sum(returns) / len(returns)) if returns else None,
        "median_return_pct": _safe_round(float(pd.Series(returns).median())) if returns else None,
        "win_rate": _safe_round(sum(1 for value in returns if value > 0) / len(returns) * 100)
        if returns else None,
        "path_pick_count": len(drawdowns),
        "average_max_drawdown_pct": _safe_round(sum(drawdowns) / len(drawdowns)) if drawdowns else None,
        "median_max_drawdown_pct": _safe_round(float(pd.Series(drawdowns).median())) if drawdowns else None,
        "average_max_runup_pct": _safe_round(sum(runups) / len(runups)) if runups else None,
        "median_max_runup_pct": _safe_round(float(pd.Series(runups).median())) if runups else None,
        "pending_count": sum(evaluation.pending_count for evaluation in evaluations),
        "untradable_count": untradable_count,
        "untradable_share_pct": _untradable_share_pct(untradable_count, pick_count),
        "tradability_flag_counts": dict(sorted(tradability_flag_counts.items())),
        "benchmark": ",".join(benchmarks),
        # Why bench/excess are empty when they are: fetch failures, short history.
        "benchmark_errors": benchmark_errors,
        "benchmark_pick_count": len(matched),
        "average_matched_return_pct": (
            _safe_round(sum(ret for ret, _ in matched) / len(matched)) if matched else None
        ),
        "average_benchmark_return_pct": (
            _safe_round(sum(benchmark_returns) / len(benchmark_returns)) if benchmark_returns else None
        ),
        "average_excess_return_pct": _safe_round(sum(excess) / len(excess)) if excess else None,
        "beat_benchmark_rate": (
            _safe_round(sum(1 for value in excess if value > 0) / len(excess) * 100) if excess else None
        ),
    }


def _aggregate_portfolios(evaluations: list[EvaluationResult]) -> dict[str, object]:
    returns: list[float] = []
    drawdowns: list[float] = []
    runups: list[float] = []
    evaluated_runs = 0
    for evaluation in evaluations:
        pick_returns = [
            value
            for pick in evaluation.picks
            if (value := _safe_finite_float(pick.return_pct)) is not None
        ]
        if pick_returns:
            evaluated_runs += 1
            returns.append(sum(pick_returns) / len(pick_returns))
        pick_drawdowns = [
            value
            for pick in evaluation.picks
            if (value := _safe_finite_float(pick.max_drawdown_pct)) is not None
        ]
        if pick_drawdowns:
            drawdowns.append(sum(pick_drawdowns) / len(pick_drawdowns))
        pick_runups = [
            value
            for pick in evaluation.picks
            if (value := _safe_finite_float(pick.max_runup_pct)) is not None
        ]
        if pick_runups:
            runups.append(sum(pick_runups) / len(pick_runups))
    return {
        "run_count": len(evaluations),
        "evaluated_run_count": evaluated_runs,
        "average_portfolio_return_pct": _safe_round(sum(returns) / len(returns)) if returns else None,
        "median_portfolio_return_pct": _safe_round(float(pd.Series(returns).median())) if returns else None,
        "portfolio_win_rate": _safe_round(sum(1 for value in returns if value > 0) / len(returns) * 100)
        if returns else None,
        "path_run_count": len(drawdowns),
        "average_portfolio_max_drawdown_pct": _safe_round(sum(drawdowns) / len(drawdowns)) if drawdowns else None,
        "median_portfolio_max_drawdown_pct": _safe_round(float(pd.Series(drawdowns).median()))
        if drawdowns else None,
        "average_portfolio_max_runup_pct": _safe_round(sum(runups) / len(runups)) if runups else None,
        "median_portfolio_max_runup_pct": _safe_round(float(pd.Series(runups).median()))
        if runups else None,
    }


def _group_by_strategy(evaluations: list[EvaluationResult]) -> dict[str, list[EvaluationResult]]:
    result: dict[str, list[EvaluationResult]] = {}
    for item in evaluations:
        result.setdefault(item.strategy or "unknown", []).append(item)
    return result


def _strategy_summaries(evaluations: list[EvaluationResult]) -> list[dict[str, object]]:
    """Return stable per-strategy evaluation summaries for reports/UI."""
    summaries: list[dict[str, object]] = []
    for strategy, items in _group_by_strategy(evaluations).items():
        aggregate = _aggregate_evaluations(items)
        portfolio = _aggregate_portfolios(items)
        shape_counts: dict[str, int] = {}
        status_counts: dict[str, int] = {}
        for evaluation in items:
            for pick in evaluation.picks:
                shape = str(pick.shape_status or "unknown")
                shape_counts[shape] = shape_counts.get(shape, 0) + 1
                status = str(pick.status or "unknown")
                status_counts[status] = status_counts.get(status, 0) + 1
        summaries.append({
            "strategy": strategy,
            "run_count": aggregate["run_count"],
            "pick_count": aggregate["pick_count"],
            "evaluated_pick_count": aggregate["evaluated_pick_count"],
            "missing_count": aggregate["missing_count"],
            "average_return_pct": aggregate["average_return_pct"],
            "median_return_pct": aggregate["median_return_pct"],
            "win_rate": aggregate["win_rate"],
            "average_max_drawdown_pct": aggregate["average_max_drawdown_pct"],
            "average_max_runup_pct": aggregate["average_max_runup_pct"],
            "pending_count": aggregate["pending_count"],
            "untradable_count": aggregate["untradable_count"],
            "untradable_share_pct": aggregate["untradable_share_pct"],
            "tradability_flag_counts": aggregate["tradability_flag_counts"],
            "benchmark": aggregate["benchmark"],
            "benchmark_pick_count": aggregate["benchmark_pick_count"],
            "average_matched_return_pct": aggregate["average_matched_return_pct"],
            "average_benchmark_return_pct": aggregate["average_benchmark_return_pct"],
            "average_excess_return_pct": aggregate["average_excess_return_pct"],
            "benchmark_errors": aggregate["benchmark_errors"],
            "beat_benchmark_rate": aggregate["beat_benchmark_rate"],
            "average_portfolio_return_pct": portfolio["average_portfolio_return_pct"],
            "portfolio_win_rate": portfolio["portfolio_win_rate"],
            "shape_status_counts": dict(sorted(shape_counts.items())),
            "pick_status_counts": dict(sorted(status_counts.items())),
            "outcome": _strategy_outcome(aggregate),
        })
    return sorted(
        summaries,
        key=lambda item: (
            item["average_return_pct"] is None,
            -(float(item["average_return_pct"]) if item["average_return_pct"] is not None else -999999.0),
            str(item["strategy"]),
        ),
    )


def _strategy_outcome(summary: dict[str, object]) -> str:
    avg = summary.get("average_return_pct")
    win_rate = summary.get("win_rate")
    if avg is None or win_rate is None:
        return "insufficient_data"
    avg_f = float(avg)
    win_f = float(win_rate)
    if avg_f > 0 and win_f >= 50:
        return "positive"
    if avg_f < 0 and win_f < 50:
        return "negative"
    return "mixed"


def _failure_review(
    evaluations: list[EvaluationResult],
    *,
    sample_limit: int = 5,
) -> dict[str, object]:
    samples = _failure_samples(evaluations)
    shown_samples = samples[:max(0, int(sample_limit))]
    dimensions = {
        "by_strategy": _aggregate_failure_dimension(samples, "strategy"),
        "by_sector": _aggregate_failure_dimension(samples, "llm_sector"),
        "by_theme": _aggregate_failure_dimension(samples, "llm_theme"),
        "by_risk_flag": _aggregate_failure_dimension(samples, "risk_flags", multi=True),
        "by_portfolio_flag": _aggregate_failure_dimension(samples, "portfolio_flags", multi=True),
        "by_shape_status": _aggregate_failure_dimension(samples, "shape_status"),
        "by_shape_tag": _aggregate_failure_dimension(samples, "shape_tags", multi=True),
        "by_llm_tag": _aggregate_failure_dimension(samples, "llm_tags", multi=True),
        "by_llm_catalyst": _aggregate_failure_dimension(samples, "llm_catalysts", multi=True),
        "by_llm_risk": _aggregate_failure_dimension(samples, "llm_risks", multi=True),
        "by_post_analysis_tag": _aggregate_failure_dimension(samples, "post_analysis_tags", multi=True),
        "by_event_signal": _aggregate_failure_dimension(samples, "event_signals", multi=True),
        "by_failure_reason": _aggregate_failure_dimension(samples, "failure_reasons", multi=True),
    }
    returns = [
        float(item["return_pct"])
        for item in samples
        if item.get("return_pct") is not None
    ]
    negative_returns = [value for value in returns if value < 0]
    summary = {
        "failure_count": len(samples),
        "shown_failure_count": len(shown_samples),
        "negative_pick_count": sum(1 for item in samples if _is_negative_sample(item)),
        "missing_count": sum(1 for item in samples if item.get("status") != "ok"),
        "failed_breakout_count": sum(
            1 for item in samples if item.get("shape_status") == "failed_breakout"
        ),
        "severe_drawdown_count": sum(
            1
            for item in samples
            if item.get("max_drawdown_pct") is not None
            and float(item["max_drawdown_pct"]) <= -8.0
        ),
        "average_negative_return_pct": (
            _safe_round(sum(negative_returns) / len(negative_returns)) if negative_returns else None
        ),
        "worst_return_pct": _safe_round(min(returns)) if returns else None,
    }
    return {
        "summary": summary,
        "failure_samples": shown_samples,
        "dimensions": dimensions,
        "recommendations": _failure_recommendations(summary, dimensions),
    }


def _event_signal_review(evaluations: list[EvaluationResult]) -> dict[str, object]:
    groups: dict[str, list[tuple[EvaluationResult, PickEvaluation]]] = {}
    signal_occurrences = 0
    for evaluation in evaluations:
        for pick in evaluation.picks:
            if pick.status in ("pending", "untradable_limit_up"):
                continue
            signals = [signal for signal in _event_signals(pick) if signal != "none"]
            for signal in signals:
                signal_occurrences += 1
                groups.setdefault(signal, []).append((evaluation, pick))

    signals = [
        _event_signal_stats(signal, items)
        for signal, items in groups.items()
    ]
    signals.sort(
        key=lambda item: (
            _event_signal_action_rank(str(item.get("action", ""))),
            item.get("average_return_pct") is None,
            -(
                float(item["average_return_pct"])
                if item.get("average_return_pct") is not None
                else -999999.0
            ),
            -int(item.get("pick_count", 0) or 0),
            str(item.get("signal", "")),
        )
    )
    summary = {
        "signal_count": len(signals),
        "signal_occurrence_count": signal_occurrences,
        "positive_signal_count": sum(1 for item in signals if item.get("action") == "prefer"),
        "negative_signal_count": sum(1 for item in signals if item.get("action") == "avoid"),
        "mixed_signal_count": sum(1 for item in signals if item.get("action") == "watch"),
    }
    patch_suggestions = _event_signal_strategy_patch_suggestions(evaluations)
    summary["patch_suggestion_count"] = len(patch_suggestions)
    return {
        "summary": summary,
        "signals": signals,
        "strategy_patch_suggestions": patch_suggestions,
        "recommendations": _event_signal_recommendations(signals),
    }


def _event_signal_stats(
    signal: str,
    items: list[tuple[EvaluationResult, PickEvaluation]],
) -> dict[str, object]:
    returns = [
        float(pick.return_pct)
        for _, pick in items
        if pick.return_pct is not None
    ]
    failures = [
        pick
        for _, pick in items
        if _failure_reasons(pick)
    ]
    strategies = _dedupe_strings(evaluation.strategy for evaluation, _ in items)
    sample_codes = _dedupe_strings(
        pick.code
        for _, pick in sorted(
            items,
            key=lambda item: (
                item[1].return_pct is None,
                float(item[1].return_pct or 0),
                item[0].strategy,
                item[1].rank,
            ),
        )
    )[:5]
    win_rate = (
        _safe_round(sum(1 for value in returns if value > 0) / len(returns) * 100)
        if returns
        else None
    )
    average = _safe_round(sum(returns) / len(returns)) if returns else None
    action = _event_signal_action(average, win_rate, len(failures), len(items))
    return {
        "signal": signal,
        "pick_count": len(items),
        "evaluated_pick_count": len(returns),
        "failure_count": len(failures),
        "failure_rate": _safe_round(len(failures) / len(items) * 100) if items else None,
        "average_return_pct": average,
        "median_return_pct": _safe_round(float(pd.Series(returns).median())) if returns else None,
        "win_rate": win_rate,
        "best_return_pct": _safe_round(max(returns)) if returns else None,
        "worst_return_pct": _safe_round(min(returns)) if returns else None,
        "strategies": strategies,
        "sample_codes": sample_codes,
        "action": action,
        "recommendation": _event_signal_action_text(signal, action),
    }


def _event_signal_action(
    average_return_pct: float | None,
    win_rate: float | None,
    failure_count: int,
    pick_count: int,
) -> str:
    if average_return_pct is None or win_rate is None:
        return "insufficient_data"
    failure_rate = failure_count / pick_count * 100 if pick_count else 0.0
    if average_return_pct > 0 and win_rate >= 50 and failure_rate < 50:
        return "prefer"
    if average_return_pct < 0 or win_rate < 50 or failure_rate >= 50:
        return "avoid"
    return "watch"


def _event_signal_action_text(signal: str, action: str) -> str:
    if action == "prefer":
        return f"Signal `{signal}` has positive follow-through; consider using it as a preferred event tag."
    if action == "avoid":
        return f"Signal `{signal}` has weak or negative follow-through; consider adding it to avoided_event_tags or risk penalties."
    if action == "watch":
        return f"Signal `{signal}` is mixed; keep collecting samples before changing strategy weights."
    return f"Signal `{signal}` has insufficient evaluated samples."


def _event_signal_action_rank(action: str) -> int:
    return {
        "avoid": 0,
        "prefer": 1,
        "watch": 2,
        "insufficient_data": 3,
    }.get(action, 4)


def _event_signal_recommendations(signals: list[dict[str, object]]) -> list[str]:
    recommendations: list[str] = []
    avoid = [item for item in signals if item.get("action") == "avoid"]
    prefer = [item for item in signals if item.get("action") == "prefer"]
    if avoid:
        labels = ", ".join(str(item.get("signal")) for item in avoid[:3])
        recommendations.append(f"Review avoided-event candidates first: {labels}.")
    if prefer:
        labels = ", ".join(str(item.get("signal")) for item in prefer[:3])
        recommendations.append(f"Preferred-event candidates with positive follow-through: {labels}.")
    if not recommendations:
        recommendations.append("No strong event-signal lessons yet; keep collecting saved runs and evaluations.")
    return recommendations


def _event_signal_strategy_patch_suggestions(
    evaluations: list[EvaluationResult],
) -> list[dict[str, object]]:
    groups: dict[tuple[str, str], list[tuple[EvaluationResult, PickEvaluation]]] = {}
    for evaluation in evaluations:
        strategy = evaluation.strategy or "unknown"
        for pick in evaluation.picks:
            if pick.status in ("pending", "untradable_limit_up"):
                continue
            for signal in _event_signals(pick):
                if signal == "none":
                    continue
                groups.setdefault((strategy, signal), []).append((evaluation, pick))

    by_strategy: dict[str, list[dict[str, object]]] = {}
    for (strategy, signal), items in groups.items():
        stats = _event_signal_stats(signal, items)
        if stats.get("action") not in {"prefer", "avoid"}:
            continue
        if not stats.get("evaluated_pick_count"):
            continue
        by_strategy.setdefault(strategy, []).append(stats)

    suggestions: list[dict[str, object]] = []
    for strategy, signals in by_strategy.items():
        signals.sort(
            key=lambda item: (
                _event_signal_action_rank(str(item.get("action", ""))),
                item.get("average_return_pct") is None,
                -(
                    float(item["average_return_pct"])
                    if item.get("average_return_pct") is not None
                    else -999999.0
                ),
                str(item.get("signal", "")),
            )
        )
        preferred = _event_signal_patch_values(
            [item for item in signals if item.get("action") == "prefer"]
        )
        avoided = _event_signal_patch_values(
            [item for item in signals if item.get("action") == "avoid"]
        )
        if not preferred and not avoided:
            continue
        field_changes = _event_signal_field_changes(preferred=preferred, avoided=avoided)
        suggestions.append({
            "strategy": strategy,
            "preferred_event_tags": preferred,
            "avoided_event_tags": avoided,
            "field_changes": field_changes,
            "evidence": [_event_signal_patch_evidence(item) for item in signals],
            "yaml_patch": _event_signal_yaml_patch(preferred=preferred, avoided=avoided),
            "recommendation": _event_signal_patch_recommendation(
                strategy,
                preferred=preferred,
                avoided=avoided,
            ),
        })

    suggestions.sort(
        key=lambda item: (
            -len(item.get("avoided_event_tags", []) or []),
            -len(item.get("preferred_event_tags", []) or []),
            str(item.get("strategy", "")),
        )
    )
    return suggestions


def _event_signal_patch_values(signals: list[dict[str, object]]) -> list[str]:
    return _dedupe_strings(
        _event_signal_patch_value(str(item.get("signal", "")))
        for item in signals
    )


def _event_signal_patch_value(signal: str) -> str:
    prefix, separator, label = signal.partition(":")
    if not separator:
        return signal
    label = label.strip()
    if prefix == "risk":
        return f"风险:{label}"
    if prefix == "catalyst":
        return f"催化:{label}"
    if prefix == "post":
        return f"后验:{label}"
    return label


def _event_signal_field_changes(
    *,
    preferred: list[str],
    avoided: list[str],
) -> list[dict[str, object]]:
    changes: list[dict[str, object]] = []
    if preferred:
        changes.append({
            "path": "screening.event_profile.preferred_event_tags",
            "operation": "append_unique",
            "add": preferred,
        })
    if avoided:
        changes.append({
            "path": "screening.event_profile.avoided_event_tags",
            "operation": "append_unique",
            "add": avoided,
        })
    return changes


def _event_signal_patch_evidence(item: dict[str, object]) -> dict[str, object]:
    return {
        "signal": item.get("signal"),
        "action": item.get("action"),
        "pick_count": item.get("pick_count"),
        "evaluated_pick_count": item.get("evaluated_pick_count"),
        "average_return_pct": item.get("average_return_pct"),
        "win_rate": item.get("win_rate"),
        "failure_count": item.get("failure_count"),
        "failure_rate": item.get("failure_rate"),
        "sample_codes": item.get("sample_codes", []),
    }


def _event_signal_yaml_patch(
    *,
    preferred: list[str],
    avoided: list[str],
) -> str:
    lines = [
        "screening:",
        "  event_profile:",
    ]
    if preferred:
        lines.append("    preferred_event_tags:")
        lines.extend(f"      - {value}" for value in preferred)
    if avoided:
        lines.append("    avoided_event_tags:")
        lines.extend(f"      - {value}" for value in avoided)
    return "\n".join(lines)


def _event_signal_patch_recommendation(
    strategy: str,
    *,
    preferred: list[str],
    avoided: list[str],
) -> str:
    parts: list[str] = []
    if preferred:
        parts.append("prefer " + ", ".join(preferred[:3]))
    if avoided:
        parts.append("avoid " + ", ".join(avoided[:3]))
    return f"Review strategy `{strategy}` event_profile patch: {'; '.join(parts)}."


def _failure_samples(evaluations: list[EvaluationResult]) -> list[dict[str, object]]:
    samples: list[dict[str, object]] = []
    for evaluation in evaluations:
        for pick in evaluation.picks:
            reasons = _failure_reasons(pick)
            if not reasons:
                continue
            samples.append({
                "run_id": evaluation.run_id,
                "strategy": evaluation.strategy,
                "created_at": evaluation.created_at,
                "elapsed_days": evaluation.elapsed_days,
                "code": pick.code,
                "name": pick.name,
                "rank": pick.rank,
                "entry_price": pick.entry_price,
                "current_price": pick.current_price,
                "return_pct": pick.return_pct,
                "final_score": pick.final_score,
                "status": pick.status,
                "llm_sector": pick.llm_sector,
                "llm_theme": pick.llm_theme,
                "llm_tags": list(pick.llm_tags),
                "llm_catalysts": list(pick.llm_catalysts),
                "llm_risks": list(pick.llm_risks),
                "post_analysis_tags": list(pick.post_analysis_tags),
                "event_signals": _event_signals(pick),
                "risk_level": pick.risk_level,
                "risk_flags": list(pick.risk_flags),
                "portfolio_flags": list(pick.portfolio_flags),
                "shape_status": pick.shape_status,
                "shape_tags": list(pick.shape_tags),
                "path_status": pick.path_status,
                "max_drawdown_pct": pick.max_drawdown_pct,
                "max_runup_pct": pick.max_runup_pct,
                "failure_reasons": reasons,
            })
    return sorted(samples, key=_failure_sample_sort_key)


def _failure_reasons(pick: PickEvaluation) -> list[str]:
    if pick.status in ("pending", "untradable_limit_up"):
        return []
    reasons: list[str] = []
    if pick.status != "ok":
        reasons.append(f"quote_status:{pick.status}")
    if pick.return_pct is not None and pick.return_pct < 0:
        reasons.append("negative_return")
        if pick.return_pct <= -5:
            reasons.append("large_loss")
    if pick.shape_status in {"failed_breakout", "pullback_failed"}:
        reasons.append(f"shape_status:{pick.shape_status}")
    elif pick.shape_status in {"breakout_unconfirmed"}:
        reasons.append("shape_status:breakout_unconfirmed")
    if pick.max_drawdown_pct is not None and pick.max_drawdown_pct <= -8:
        reasons.append("path_drawdown_breach")
    if pick.path_status and pick.path_status != "ok":
        reasons.append(f"path_status:{pick.path_status}")
    if not reasons:
        return []
    for flag in pick.risk_flags:
        reasons.append(f"risk_flag:{flag}")
    for flag in pick.portfolio_flags:
        reasons.append(f"portfolio_flag:{flag}")
    for risk in pick.llm_risks:
        reasons.append(f"llm_risk:{risk}")
    return _dedupe_strings(reasons)


def _failure_sample_sort_key(item: dict[str, object]) -> tuple[object, ...]:
    return_pct = item.get("return_pct")
    if return_pct is not None:
        return (0, float(return_pct), str(item.get("strategy", "")), int(item.get("rank", 0) or 0))
    return (1, str(item.get("status", "")), str(item.get("strategy", "")), int(item.get("rank", 0) or 0))


def _aggregate_failure_dimension(
    samples: list[dict[str, object]],
    field: str,
    *,
    multi: bool = False,
) -> dict[str, dict[str, object]]:
    groups: dict[str, list[dict[str, object]]] = {}
    for sample in samples:
        labels = _sample_labels(sample.get(field), multi=multi)
        for label in labels:
            groups.setdefault(label, []).append(sample)
    result: dict[str, dict[str, object]] = {}
    for label, items in groups.items():
        returns = [
            float(item["return_pct"])
            for item in items
            if item.get("return_pct") is not None
        ]
        result[label] = {
            "failure_count": len(items),
            "evaluated_failure_count": len(returns),
            "average_return_pct": _safe_round(sum(returns) / len(returns)) if returns else None,
            "worst_return_pct": _safe_round(min(returns)) if returns else None,
            "sample_codes": _dedupe_strings(
                str(item.get("code", ""))
                for item in sorted(items, key=_failure_sample_sort_key)
                if item.get("code")
            )[:3],
        }
    return dict(
        sorted(
            result.items(),
            key=lambda item: (
                -int(item[1]["failure_count"]),
                item[1]["worst_return_pct"] is None,
                float(item[1]["worst_return_pct"] or 0),
                item[0],
            ),
        )
    )


def _sample_labels(value: object, *, multi: bool) -> list[str]:
    if multi:
        return _normalize_labels(value or ["none"])
    text = str(value or "unknown").strip()
    return [text or "unknown"]


def _failure_recommendations(
    summary: dict[str, object],
    dimensions: dict[str, dict[str, dict[str, object]]],
) -> list[str]:
    if int(summary.get("failure_count", 0) or 0) == 0:
        return ["No evaluated failure samples yet; keep collecting saved runs before tuning strategy thresholds."]
    recommendations: list[str] = []
    if int(summary.get("missing_count", 0) or 0) > 0:
        recommendations.append(
            "Missing or bad current quotes appeared in failure samples; check snapshot source coverage before tuning strategy logic."
        )
    if int(summary.get("failed_breakout_count", 0) or 0) > 0:
        recommendations.append(
            "Failed breakout samples appeared; review breakout filters such as volume confirmation, MA20 position, and consolidation quality."
        )
    if int(summary.get("severe_drawdown_count", 0) or 0) > 0:
        recommendations.append(
            "Price-path drawdown breaches appeared; review stop-loss assumptions or tighten volatility and drawdown filters."
        )
    risk_item = _top_dimension_label(dimensions.get("by_risk_flag", {}), exclude={"none"})
    if risk_item:
        recommendations.append(
            f"Risk flag `{risk_item}` repeats in failure samples; consider adjusting risk_profile thresholds or penalties."
        )
    portfolio_item = _top_dimension_label(dimensions.get("by_portfolio_flag", {}), exclude={"none"})
    if portfolio_item:
        recommendations.append(
            f"Portfolio flag `{portfolio_item}` repeats in failure samples; review portfolio_profile concentration rules."
        )
    llm_risk_item = _top_dimension_label(dimensions.get("by_llm_risk", {}), exclude={"none"})
    if llm_risk_item:
        recommendations.append(
            f"LLM risk `{llm_risk_item}` repeats in failure samples; consider adding it to avoided_event_tags or risk_profile penalties."
        )
    event_item = _top_dimension_label(dimensions.get("by_event_signal", {}), exclude={"none"})
    if event_item:
        recommendations.append(
            f"Event signal `{event_item}` repeats in failure samples; compare its win/loss history before using it as a positive catalyst."
        )
    shape_item = _top_dimension_label(dimensions.get("by_shape_status", {}), exclude={"unknown", ""})
    if shape_item:
        recommendations.append(
            f"Shape outcome `{shape_item}` is a recurring failure bucket; compare it against strategy intent before raising exposure."
        )
    return _dedupe_strings(recommendations)


def _top_dimension_label(
    items: dict[str, dict[str, object]],
    *,
    exclude: set[str],
) -> str:
    for label, stats in items.items():
        if label in exclude:
            continue
        if int(stats.get("failure_count", 0) or 0) <= 0:
            continue
        return label
    return ""


def _is_negative_sample(item: dict[str, object]) -> bool:
    return item.get("return_pct") is not None and float(item["return_pct"]) < 0


def _event_signals(pick: PickEvaluation) -> list[str]:
    return _dedupe_strings([
        *[f"tag:{item}" for item in pick.llm_tags],
        *[f"catalyst:{item}" for item in pick.llm_catalysts],
        *[f"risk:{item}" for item in pick.llm_risks],
        *[f"post:{item}" for item in pick.post_analysis_tags],
    ]) or ["none"]


def _dedupe_strings(values) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        text = str(value or "").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        result.append(text)
    return result


def _safe_finite_float(value: object) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        parsed = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return None
    return parsed if isfinite(parsed) else None


def _safe_positive_float(value: object) -> float | None:
    parsed = _safe_finite_float(value)
    return parsed if parsed is not None and parsed > 0 else None


def _compute_snapshot_return_pct(
    current_price: float, entry_price: float, cost_bps: float
) -> float | None:
    raw = (current_price / entry_price - 1.0) * 100 - cost_bps / 100.0
    return raw if isfinite(raw) else None


def _safe_positive_int(value: object) -> int:
    if isinstance(value, bool):
        return 0
    if isinstance(value, float) and not isfinite(value):
        return 0
    try:
        parsed = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return 0
    return parsed if parsed > 0 else 0


def _extract_run_daily_quality_counts(run: ScreenResult) -> tuple[dict[str, int], dict[str, int]]:
    """Return persisted or pick-derived daily source and quality flag counts."""
    sources: dict[str, int] = {}
    if isinstance(run.daily_source_counts, dict) and run.daily_source_counts:
        for key, count in run.daily_source_counts.items():
            name = str(key or "").strip()
            parsed = _safe_positive_int(count)
            if name and parsed > 0:
                sources[name] = parsed
    else:
        for pick in run.picks:
            src = str(pick.daily_source or "").strip()
            if src:
                sources[src] = sources.get(src, 0) + 1

    flags: dict[str, int] = {}
    if isinstance(run.daily_quality_flag_counts, dict) and run.daily_quality_flag_counts:
        for key, count in run.daily_quality_flag_counts.items():
            name = str(key or "").strip()
            parsed = _safe_positive_int(count)
            if name and parsed > 0:
                flags[name] = parsed
    else:
        for pick in run.picks:
            raw = str(pick.daily_quality_flags or "")
            for part in raw.replace(";", ",").replace("|", ",").replace("/", ",").split(","):
                flag = part.strip()
                if flag and flag not in {"none", "ok"}:
                    flags[flag] = flags.get(flag, 0) + 1

    return dict(sorted(sources.items())), dict(sorted(flags.items()))


def _data_quality_review(evaluations: list[EvaluationResult]) -> dict[str, object]:
    """Aggregate saved-run source/quality metadata and correlate clean vs degraded returns."""
    snapshot_source_counts: dict[str, int] = {}
    daily_source_counts: dict[str, int] = {}
    daily_quality_flag_counts: dict[str, int] = {}
    degraded_reason_counts: dict[str, int] = {}
    clean_runs = 0
    degraded_runs = 0
    clean_returns: list[float] = []
    degraded_returns: list[float] = []

    for evaluation in evaluations:
        snap_src = str(evaluation.run_snapshot_source or "").strip()
        if snap_src:
            snapshot_source_counts[snap_src] = snapshot_source_counts.get(snap_src, 0) + 1
        src_map = evaluation.daily_source_counts if isinstance(evaluation.daily_source_counts, dict) else {}
        for src, cnt in src_map.items():
            src_name = str(src or "").strip()
            cnt_val = _safe_positive_int(cnt)
            if src_name and cnt_val > 0:
                daily_source_counts[src_name] = daily_source_counts.get(src_name, 0) + cnt_val
        flags = evaluation.daily_quality_flag_counts if isinstance(evaluation.daily_quality_flag_counts, dict) else {}
        for flag, cnt in flags.items():
            flag_name = str(flag or "").strip()
            cnt_val = _safe_positive_int(cnt)
            if flag_name and cnt_val > 0:
                daily_quality_flag_counts[flag_name] = daily_quality_flag_counts.get(flag_name, 0) + cnt_val

        reasons: set[str] = set()
        for flag, cnt in flags.items():
            flag_name = str(flag or "").strip()
            if not flag_name or _safe_positive_int(cnt) <= 0:
                continue
            if flag_name == "stale_cache":
                reasons.add("stale_cache")
            elif flag_name in {"fetch_failed", "fallback_errors"}:
                reasons.add("fetch_failed")
            elif flag_name in {"invalid_ohlc", "missing_in_pack"}:
                reasons.add(flag_name)
            else:
                reasons.add("daily_quality_flags")
        run_src = snap_src.lower()
        raw_run_deg = evaluation.run_degradation if isinstance(evaluation.run_degradation, (list, tuple)) else []
        run_deg = " | ".join(str(x) for x in raw_run_deg).lower()
        if "stale" in run_src or "stale" in run_deg:
            reasons.add("stale_cache")
        if "fetch_failed" in run_deg or "enrichment skipped" in run_deg or "row errors" in run_deg:
            reasons.add("fetch_failed")
        if "fallback" in run_src or "cache" in run_src or "fallback" in run_deg:
            reasons.add("fallback_source")
        raw_run_errs = evaluation.run_source_errors if isinstance(evaluation.run_source_errors, (list, tuple)) else []
        if raw_run_errs:
            reasons.add("source_errors")
        raw_eval_deg = evaluation.degradation if isinstance(evaluation.degradation, (list, tuple)) else []
        if any(str(deg).startswith("Failed to evaluate run:") for deg in raw_eval_deg):
            reasons.add("evaluation_error")

        pick_returns = [
            ret
            for p in (evaluation.picks or [])
            if (ret := _safe_finite_float(p.return_pct)) is not None
        ]
        if reasons:
            degraded_runs += 1
            degraded_returns.extend(pick_returns)
            for reason in reasons:
                degraded_reason_counts[reason] = degraded_reason_counts.get(reason, 0) + 1
        else:
            clean_runs += 1
            clean_returns.extend(pick_returns)

    clean_stats = _return_stats(clean_returns)
    degraded_stats = _return_stats(degraded_returns)
    clean_avg = clean_stats.get("average_return_pct")
    degraded_avg = degraded_stats.get("average_return_pct")
    gap = (
        _safe_round(float(degraded_avg) - float(clean_avg))
        if clean_avg is not None and degraded_avg is not None
        else None
    )

    hints: list[str] = []
    if not evaluations:
        hints.append("No saved runs evaluated yet.")
    elif degraded_runs == 0:
        hints.append(
            "No degraded saved runs detected in this sample; strategy differences reflect rule/universe behavior rather than cached or failed feeds."
        )
    else:
        reasons_text = ", ".join(f"{k}={v}" for k, v in sorted(degraded_reason_counts.items()))
        if gap is not None and float(gap) < 0:
            hints.append(
                f"Degraded saved runs ({degraded_runs}/{len(evaluations)}; {reasons_text}) "
                f"underperformed clean runs by {abs(float(gap)):.2f}% avg return; inspect feed/cache degradation before retuning rules."
            )
        elif clean_avg is not None and float(clean_avg) < 0 and (degraded_avg is None or float(clean_avg) <= float(degraded_avg)):
            hints.append(
                f"Clean runs also averaged {float(clean_avg):.2f}% despite {degraded_runs} degraded run(s) ({reasons_text}); negative return reflects strategy/market conditions rather than feed degradation alone."
            )
        else:
            hints.append(
                f"{degraded_runs}/{len(evaluations)} evaluated runs had data-quality degradation ({reasons_text}); compare clean vs degraded subsets before concluding."
            )

    return {
        "run_count": len(evaluations),
        "clean_run_count": clean_runs,
        "degraded_run_count": degraded_runs,
        "snapshot_source_counts": dict(sorted(snapshot_source_counts.items())),
        "daily_source_counts": dict(sorted(daily_source_counts.items())),
        "daily_quality_flag_counts": dict(sorted(daily_quality_flag_counts.items())),
        "degraded_reason_counts": dict(sorted(degraded_reason_counts.items())),
        "clean_vs_degraded": {
            "clean": {"run_count": clean_runs, **clean_stats},
            "degraded": {"run_count": degraded_runs, **degraded_stats},
            "return_gap_pct": gap,
        },
        "hints": hints,
    }


def _aggregate_by_pick_label(
    evaluations: list[EvaluationResult],
    field: str,
) -> dict[str, dict[str, object]]:
    groups: dict[str, list[float]] = {}
    for evaluation in evaluations:
        for pick in evaluation.picks:
            value = str(getattr(pick, field, "") or "unknown").strip() or "unknown"
            if (ret := _safe_finite_float(pick.return_pct)) is not None:
                groups.setdefault(value, []).append(ret)
            else:
                groups.setdefault(value, [])
    return {
        label: _return_stats(values)
        for label, values in sorted(groups.items())
    }


def _aggregate_by_pick_multi_label(
    evaluations: list[EvaluationResult],
    field: str,
) -> dict[str, dict[str, object]]:
    groups: dict[str, list[float]] = {}
    for evaluation in evaluations:
        for pick in evaluation.picks:
            labels = _normalize_labels(getattr(pick, field, []) or ["none"])
            for label in labels:
                key = str(label or "none").strip() or "none"
                if (ret := _safe_finite_float(pick.return_pct)) is not None:
                    groups.setdefault(key, []).append(ret)
                else:
                    groups.setdefault(key, [])
    return {
        label: _return_stats(values)
        for label, values in sorted(groups.items())
    }


def _normalize_labels(value: object) -> list[str]:
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()] or ["none"]
    if isinstance(value, (list, tuple, set)):
        cleaned = [
            str(item).strip()
            for item in value
            if item is not None and not isinstance(item, bool) and str(item).strip()
        ]
        return cleaned or ["none"]
    return ["none"]


def _aggregate_by_holding_period(evaluations: list[EvaluationResult]) -> dict[str, dict[str, object]]:
    groups: dict[str, list[float]] = {}
    for evaluation in evaluations:
        bucket = _holding_period_bucket(evaluation.elapsed_days)
        for pick in evaluation.picks:
            if (ret := _safe_finite_float(pick.return_pct)) is not None:
                groups.setdefault(bucket, []).append(ret)
            else:
                groups.setdefault(bucket, [])
    return {
        label: _return_stats(values)
        for label, values in sorted(groups.items())
    }


def _return_stats(values: list[float]) -> dict[str, object]:
    clean = [
        value
        for item in values
        if (value := _safe_finite_float(item)) is not None
    ]
    return {
        "pick_count": len(clean),
        "average_return_pct": _safe_round(sum(clean) / len(clean)) if clean else None,
        "median_return_pct": _safe_round(float(pd.Series(clean).median())) if clean else None,
        "win_rate": _safe_round(sum(1 for value in clean if value > 0) / len(clean) * 100)
        if clean else None,
    }


def _holding_period_bucket(days: int | None) -> str:
    if days is None:
        return "unknown"
    if days <= 1:
        return "T+0_1"
    if days <= 5:
        return "T+2_5"
    if days <= 20:
        return "T+6_20"
    return "T+20_plus"


def _evaluation_brief(evaluation: EvaluationResult) -> dict[str, object]:
    drawdowns = [
        value
        for pick in evaluation.picks
        if (value := _safe_finite_float(pick.max_drawdown_pct)) is not None
    ]
    return {
        "run_id": evaluation.run_id,
        "strategy": evaluation.strategy,
        "created_at": evaluation.created_at,
        "elapsed_days": evaluation.elapsed_days,
        "pick_count": len(evaluation.picks),
        "average_return_pct": evaluation.average_return_pct,
        "median_return_pct": evaluation.median_return_pct,
        "win_rate": evaluation.win_rate,
        "portfolio_return_pct": evaluation.average_return_pct,
        "path_pick_count": sum(1 for pick in evaluation.picks if pick.path_status == "ok"),
        "average_max_drawdown_pct": _safe_round(sum(drawdowns) / len(drawdowns)) if drawdowns else None,
        "missing_count": len(evaluation.missing_codes),
        "horizon_days": evaluation.horizon_days,
        "entry_mode": evaluation.entry_mode,
        "pending_count": evaluation.pending_count,
        "untradable_count": evaluation.untradable_count,
        "untradable_share_pct": evaluation.untradable_share_pct,
        "benchmark": evaluation.benchmark,
        "benchmark_return_pct": evaluation.benchmark_return_pct,
        "average_excess_return_pct": evaluation.average_excess_return_pct,
        "degradation": evaluation.degradation,
    }


def _elapsed_days(run: ScreenResult) -> int | None:
    created = parse_timestamp(run.created_at)
    if created is None:
        return None
    return (datetime.now(timezone.utc) - created).days


def _untradable_share_pct(count: int, pick_count: int) -> float | None:
    return _safe_round(count / pick_count * 100) if pick_count else None


def _safe_round(value: float | None) -> float | None:
    finite = _safe_finite_float(value)
    if finite is None:
        return None
    return round(finite, 4)
