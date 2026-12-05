# -*- coding: utf-8 -*-
"""Single-stock 3D diagnostic engine (fundamentals, K-line, strategy audit, patterns, risk & history)."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from alphasift.candidate_context import collect_candidate_context
from alphasift.config import Config
from alphasift.daily import fetch_daily_history
from alphasift.daily_brief import resolve_strategy_display_names
from alphasift.filter import _not_st_mask
from alphasift.jsonutil import finite_float, json_safe, safe_int
from alphasift.markets import get_market
from alphasift.models import HardFilterConfig, Strategy
from alphasift.normalize import normalize_code, safe_bool, safe_text
from alphasift.pack import DailyPack, PackError, load_pack, pack_dir
from alphasift.pack_features import compute_pack_daily_features
from alphasift.patterns import scan_patterns
from alphasift.snapshot import fetch_snapshot_with_fallback
from alphasift.store import list_saved_runs, load_screen_result
from alphasift.strategy import load_all_strategies

USAGE_POLICY = "research_only_not_investment_advice"


def _clean_code(code: object, *, market_id: str) -> str:
    if isinstance(code, bool) or not isinstance(code, (str, int)):
        raise ValueError(f"Invalid stock code: {code!r}")
    raw = str(code).strip()
    if not raw or len(raw) > 24 or any(ord(ch) < 32 for ch in raw) or "/" in raw or "\\" in raw:
        raise ValueError(f"Invalid stock code: {code!r}")
    norm = normalize_code(raw, allow_ticker=(market_id != "cn"))
    if not norm:
        raise ValueError(f"Could not normalize stock code: {code!r}")
    return norm


def _clamp_param(val: object, *, default: int, minimum: int, maximum: int, name: str) -> int:
    if val is None:
        return default
    if isinstance(val, bool) or not isinstance(val, int):
        raise ValueError(f"{name} must be an integer")
    return max(minimum, min(val, maximum))


def _resolve_pack(
    config: Config,
    market_id: str,
    daily_pack: DailyPack | None,
    *,
    pack_dir_override: Path | None = None,
) -> tuple[DailyPack | None, str | None]:
    if daily_pack is not None:
        return daily_pack, None
    if market_id != "cn":
        return None, None
    target_dir = Path(pack_dir_override) if pack_dir_override is not None else pack_dir(config)
    if not target_dir.is_dir():
        return None, None
    try:
        return load_pack(target_dir), None
    except (PackError, OSError, ValueError) as exc:
        return None, f"pack_load_failed:{type(exc).__name__}"


def _extract_pack_profile(
    pack: DailyPack,
    norm_code: str,
    *,
    bars_limit: int = 20,
) -> tuple[dict[str, Any], list[list[float]], list[str], float | None]:
    codes = [normalize_code(c, allow_ticker=False) or str(c) for c in pack.codes]
    if norm_code not in codes:
        return {}, [], [], None
    col_idx = codes.index(norm_code)
    dates = [str(d).strip() for d in pack.dates]
    if not dates:
        return {}, [], [], None

    open_arr = np.asarray(pack.matrices["open"][:, col_idx], dtype=np.float64)
    high_arr = np.asarray(pack.matrices["high"][:, col_idx], dtype=np.float64)
    low_arr = np.asarray(pack.matrices["low"][:, col_idx], dtype=np.float64)
    close_arr = np.asarray(pack.matrices["close"][:, col_idx], dtype=np.float64)
    pre_arr = np.asarray(pack.matrices.get("pre_close", np.full_like(close_arr, np.nan))[:, col_idx], dtype=np.float64)
    vol_arr = np.asarray(pack.matrices.get("volume", np.full_like(close_arr, np.nan))[:, col_idx], dtype=np.float64)
    amt_arr = np.asarray(pack.matrices.get("amount", np.full_like(close_arr, np.nan))[:, col_idx], dtype=np.float64)

    valid_idx = [i for i in range(len(dates)) if np.isfinite(close_arr[i]) and close_arr[i] > 0]
    if not valid_idx:
        return {}, [], [], None

    last_i = valid_idx[-1]
    price = finite_float(close_arr[last_i])
    prev_c = finite_float(pre_arr[last_i])
    if prev_c is None and len(valid_idx) >= 2:
        prev_c = finite_float(close_arr[valid_idx[-2]])
    change_pct = None
    if price is not None and prev_c is not None and prev_c > 0:
        change_pct = round(((price / prev_c) - 1.0) * 100.0, 2)

    tail_idx = valid_idx[-bars_limit:]
    bars: list[list[float]] = []
    bar_dates: list[str] = []
    for idx in tail_idx:
        o = finite_float(open_arr[idx]) or finite_float(close_arr[idx])
        h = finite_float(high_arr[idx]) or finite_float(close_arr[idx])
        lo = finite_float(low_arr[idx]) or finite_float(close_arr[idx])
        c = finite_float(close_arr[idx])
        v = finite_float(vol_arr[idx]) or 0.0
        if o is None or h is None or lo is None or c is None:
            continue
        bars.append([round(o, 4), round(h, 4), round(lo, 4), round(c, 4), round(max(0.0, v), 2)])
        bar_dates.append(dates[idx])

    # Trailing 60-bar overhead supply ratio: share of volume traded at closes above current close
    overhead_pct: float | None = None
    trail_60 = valid_idx[-60:]
    if price is not None and len(trail_60) >= 5:
        c60 = close_arr[trail_60]
        v60 = np.where(np.isfinite(vol_arr[trail_60]) & (vol_arr[trail_60] > 0), vol_arr[trail_60], 0.0)
        with np.errstate(over="ignore", invalid="ignore"):
            total_v = float(v60.sum())
            if np.isfinite(total_v) and total_v > 0:
                above_v = float(v60[c60 > price * 1.005].sum())
                if np.isfinite(above_v):
                    overhead_pct = round((above_v / total_v) * 100.0, 2)

    profile: dict[str, Any] = {
        "code": norm_code,
        "trade_date": dates[last_i],
        "price": round(price, 4) if price is not None else None,
        "change_pct": change_pct,
        "amount": finite_float(amt_arr[last_i]),
        "volume": finite_float(vol_arr[last_i]),
        "source": "cn_daily_pack",
    }

    if pack.meta is not None and not pack.meta.empty and "code" in pack.meta.columns:
        meta_codes = pack.meta["code"].map(lambda x: normalize_code(x, allow_ticker=False) or safe_text(x))
        matched_meta = pack.meta.loc[meta_codes == norm_code]
        if not matched_meta.empty:
            row = matched_meta.iloc[0]
            profile["name"] = safe_text(row.get("name")) if not isinstance(row.get("name"), bool) else ""
            profile["industry"] = safe_text(row.get("industry")) if not isinstance(row.get("industry"), bool) else ""
            profile["pe_ratio"] = finite_float(row.get("pe_ratio"))
            profile["pb_ratio"] = finite_float(row.get("pb_ratio"))
            circ_mv = finite_float(row.get("circ_mv"))
            total_mv = finite_float(row.get("total_mv"))
            mv = circ_mv if circ_mv is not None and circ_mv > 0 else total_mv
            profile["market_cap"] = mv
            profile["market_cap_yi"] = round(mv / 1e8, 2) if mv is not None and mv > 1e5 else (round(mv, 2) if mv is not None else None)
            st_flag = safe_bool(row.get("is_st"))
            profile["is_st"] = (st_flag is True) or ("ST" in str(profile.get("name") or "").upper())

    try:
        feat_df = compute_pack_daily_features(pack, codes=[norm_code])
        if feat_df is not None and not feat_df.empty:
            frow = feat_df.iloc[0]
            for col in (
                "ma5",
                "ma10",
                "ma20",
                "ma60",
                "change_60d",
                "breakout_20d_pct",
                "range_20d_pct",
                "volume_ratio_20d",
                "body_pct",
                "pullback_to_ma20_pct",
                "volatility_20d_pct",
                "max_drawdown_20d_pct",
                "atr_20_pct",
                "consolidation_days_20d",
            ):
                if col in frow.index:
                    val = finite_float(frow.get(col))
                    if val is not None:
                        profile[col] = round(val, 3)
            for bcol in ("ma_bullish", "price_above_ma20"):
                if bcol in frow.index:
                    bval = safe_bool(frow.get(bcol))
                    if bval is not None:
                        profile[bcol] = bval
            if "signal_score" in frow.index and finite_float(frow.get("signal_score")) is not None:
                profile["signal_score"] = safe_int(frow.get("signal_score"), default=0)
    except Exception:  # noqa: BLE001
        pass

    return profile, bars, bar_dates, overhead_pct


def _extract_snapshot_row(df: pd.DataFrame, norm_code: str, *, market_id: str) -> dict[str, Any]:
    if df is None or df.empty or "code" not in df.columns:
        return {}
    codes = df["code"].map(lambda x: normalize_code(x, allow_ticker=(market_id != "cn")))
    matched = df.loc[codes == norm_code]
    if matched.empty:
        return {}
    row = matched.iloc[0]
    mv = finite_float(row.get("market_cap"))
    if mv is None:
        mv = finite_float(row.get("circ_mv")) or finite_float(row.get("total_mv"))
    mv_yi = finite_float(row.get("market_cap_yi"))
    if mv_yi is None and mv is not None:
        mv_yi = round(mv / 1e8, 2) if mv > 1e5 else round(mv, 2)
    name_raw = row.get("name")
    ind_raw = row.get("industry")
    name = "" if isinstance(name_raw, bool) else safe_text(name_raw)
    industry = "" if isinstance(ind_raw, bool) else safe_text(ind_raw)
    out: dict[str, Any] = {
        "code": norm_code,
        "name": name,
        "industry": industry,
        "price": finite_float(row.get("price")) or finite_float(row.get("close")),
        "change_pct": finite_float(row.get("change_pct")),
        "pe_ratio": finite_float(row.get("pe_ratio")) or finite_float(row.get("pe_ttm")),
        "pb_ratio": finite_float(row.get("pb_ratio")) or finite_float(row.get("pb")),
        "market_cap": mv,
        "market_cap_yi": mv_yi,
        "amount": finite_float(row.get("amount")),
        "avg_amount_usd": finite_float(row.get("avg_amount_usd")),
        "turnover_rate": finite_float(row.get("turnover_rate")),
        "volume_ratio": finite_float(row.get("volume_ratio")),
        "change_60d": finite_float(row.get("change_60d")),
        "is_st": (safe_bool(row.get("is_st")) is True) or ("ST" in name.upper()),
        "source": "snapshot",
    }
    return {k: v for k, v in out.items() if v is not None and v != ""}


def _audit_single_strategy(profile: dict[str, Any], strat: Strategy) -> dict[str, Any]:
    hf: HardFilterConfig = strat.screening.hard_filters
    failed: list[str] = []
    missing: list[str] = []

    if hf.exclude_st:
        name_txt = str(profile.get("name") or "")
        is_st = bool(profile.get("is_st")) or (bool(name_txt) and not bool(_not_st_mask(pd.Series([name_txt])).iloc[0]))
        if is_st:
            failed.append("exclude_st (ST / risk-warning stock)")

    mv_raw = finite_float(profile.get("market_cap"))
    if mv_raw is None:
        mv_yi = finite_float(profile.get("market_cap_yi"))
        if mv_yi is not None:
            mv_raw = mv_yi * 1e8

    numeric_checks: list[tuple[str, float | None, str, float | None, str]] = [
        ("price_min", hf.price_min, ">=", finite_float(profile.get("price")), ""),
        ("price_max", hf.price_max, "<=", finite_float(profile.get("price")), ""),
        ("amount_min", hf.amount_min, ">=", finite_float(profile.get("amount")), ""),
        ("avg_amount_usd_min", hf.avg_amount_usd_min, ">=", finite_float(profile.get("avg_amount_usd")), " USD"),
        ("market_cap_min", hf.market_cap_min, ">=", mv_raw, ""),
        ("market_cap_max", hf.market_cap_max, "<=", mv_raw, ""),
        ("pe_ttm_min", hf.pe_ttm_min, ">=", finite_float(profile.get("pe_ratio")), ""),
        ("pe_ttm_max", hf.pe_ttm_max, "<=", finite_float(profile.get("pe_ratio")), ""),
        ("pb_min", hf.pb_min, ">=", finite_float(profile.get("pb_ratio")), ""),
        ("pb_max", hf.pb_max, "<=", finite_float(profile.get("pb_ratio")), ""),
        ("volume_ratio_min", hf.volume_ratio_min, ">=", finite_float(profile.get("volume_ratio")), ""),
        ("turnover_rate_min", hf.turnover_rate_min, ">=", finite_float(profile.get("turnover_rate")), "%"),
        ("change_pct_min", hf.change_pct_min, ">=", finite_float(profile.get("change_pct")), "%"),
        ("change_pct_max", hf.change_pct_max, "<=", finite_float(profile.get("change_pct")), "%"),
        ("change_60d_min", hf.change_60d_min, ">=", finite_float(profile.get("change_60d")), "%"),
        ("change_60d_max", hf.change_60d_max, "<=", finite_float(profile.get("change_60d")), "%"),
        ("breakout_20d_pct_min", hf.breakout_20d_pct_min, ">=", finite_float(profile.get("breakout_20d_pct")), "%"),
        ("breakout_20d_pct_max", hf.breakout_20d_pct_max, "<=", finite_float(profile.get("breakout_20d_pct")), "%"),
        ("range_20d_pct_max", hf.range_20d_pct_max, "<=", finite_float(profile.get("range_20d_pct")), "%"),
        ("volume_ratio_20d_min", hf.volume_ratio_20d_min, ">=", finite_float(profile.get("volume_ratio_20d")), ""),
        ("volume_ratio_20d_max", hf.volume_ratio_20d_max, "<=", finite_float(profile.get("volume_ratio_20d")), ""),
        ("pullback_to_ma20_pct_min", hf.pullback_to_ma20_pct_min, ">=", finite_float(profile.get("pullback_to_ma20_pct")), "%"),
        ("pullback_to_ma20_pct_max", hf.pullback_to_ma20_pct_max, "<=", finite_float(profile.get("pullback_to_ma20_pct")), "%"),
        ("volatility_20d_pct_min", hf.volatility_20d_pct_min, ">=", finite_float(profile.get("volatility_20d_pct")), "%"),
        ("volatility_20d_pct_max", hf.volatility_20d_pct_max, "<=", finite_float(profile.get("volatility_20d_pct")), "%"),
        ("max_drawdown_20d_pct_min", hf.max_drawdown_20d_pct_min, ">=", finite_float(profile.get("max_drawdown_20d_pct")), "%"),
        ("max_drawdown_20d_pct_max", hf.max_drawdown_20d_pct_max, "<=", finite_float(profile.get("max_drawdown_20d_pct")), "%"),
        ("atr_20_pct_min", hf.atr_20_pct_min, ">=", finite_float(profile.get("atr_20_pct")), "%"),
        ("atr_20_pct_max", hf.atr_20_pct_max, "<=", finite_float(profile.get("atr_20_pct")), "%"),
        ("signal_score_min", float(hf.signal_score_min) if hf.signal_score_min is not None else None, ">=", finite_float(profile.get("signal_score")), ""),
    ]

    for label, bound, op, actual, unit in numeric_checks:
        if bound is None:
            continue
        if actual is None:
            missing.append(label)
            continue
        ok = (actual >= bound) if op == ">=" else (actual <= bound)
        if not ok:
            if label.startswith("market_cap") and abs(bound) >= 1e7:
                failed.append(f"{label} {op} {bound / 1e8:.1f}亿 (actual {actual / 1e8:.1f}亿)")
            elif label == "amount_min" and abs(bound) >= 1e6:
                failed.append(f"{label} {op} {bound / 1e8:.2f}亿 (actual {actual / 1e8:.2f}亿)")
            else:
                failed.append(f"{label} {op} {bound:g}{unit} (actual {actual:.2f}{unit})")

    if hf.require_ma_bullish:
        mb = safe_bool(profile.get("ma_bullish"))
        if mb is None:
            missing.append("ma_bullish")
        elif not mb:
            failed.append("require_ma_bullish (MA5/MA20/MA60 not aligned)")

    if hf.require_price_above_ma20:
        above = safe_bool(profile.get("price_above_ma20"))
        if above is None:
            missing.append("price_above_ma20")
        elif not above:
            failed.append("require_price_above_ma20 (close below MA20)")

    if failed:
        status = "fail"
    elif missing:
        status = "partial_pass"
    else:
        status = "pass"

    return {
        "strategy": strat.name,
        "display_name": strat.display_name,
        "category": strat.category,
        "status": status,
        "passed_hard_filters": status == "pass",
        "failed_filters": failed,
        "missing_fields": missing,
    }


def diagnose_stock(
    code: str,
    *,
    market: str = "cn",
    config: Config | None = None,
    daily_pack: DailyPack | None = None,
    pack_dir_override: Path | None = None,
    snapshot_df: pd.DataFrame | None = None,
    include_announcements: bool = False,
    allow_live_fetch: bool = True,
    runs_limit: int = 30,
    bars_limit: int = 20,
) -> dict[str, Any]:
    """Run an auditable single-stock 3D diagnostic across quote, K-line, strategies, patterns, risk & history."""
    cfg = config or Config.from_env()
    market_spec = get_market(market)
    market_id = market_spec.id
    norm_code = _clean_code(code, market_id=market_id)
    eff_runs_limit = _clamp_param(runs_limit, default=30, minimum=0, maximum=100, name="runs_limit")
    eff_bars_limit = _clamp_param(bars_limit, default=20, minimum=5, maximum=60, name="bars_limit")
    degradation: list[str] = []

    profile: dict[str, Any] = {"code": norm_code, "market": market_id}
    kline_bars: list[list[float]] = []
    kline_dates: list[str] = []
    overhead_pct: float | None = None

    # 1. CN DailyPack (fast offline source for bars, meta & daily features)
    pack_obj, pack_warn = _resolve_pack(cfg, market_id, daily_pack, pack_dir_override=pack_dir_override)
    if pack_warn:
        degradation.append(pack_warn)
    if pack_obj is not None:
        pack_prof, kline_bars, kline_dates, overhead_pct = _extract_pack_profile(
            pack_obj, norm_code, bars_limit=eff_bars_limit
        )
        profile.update({k: v for k, v in pack_prof.items() if v is not None and v != ""})

    # 2. Supplied or live snapshot
    if snapshot_df is not None and not snapshot_df.empty:
        snap_prof = _extract_snapshot_row(snapshot_df, norm_code, market_id=market_id)
        for k, v in snap_prof.items():
            if k not in profile or profile.get(k) in (None, ""):
                profile[k] = v
            elif k in ("price", "change_pct", "pe_ratio", "pb_ratio", "turnover_rate", "volume_ratio", "amount", "avg_amount_usd"):
                profile[k] = v

    # 3. Historical saved runs appearances (also fills missing metadata offline)
    recent_appearances: list[dict[str, Any]] = []
    run_risk_flags: set[str] = set()
    run_ann_flags: set[str] = set()
    display_map = resolve_strategy_display_names(cfg.strategies_dir)
    if eff_runs_limit > 0:
        for run_meta in list_saved_runs(data_dir=cfg.data_dir, limit=eff_runs_limit, market=market_id):
            run_path = run_meta.get("path")
            if not run_path:
                continue
            try:
                res = load_screen_result(run_path, data_dir=cfg.data_dir)
            except (OSError, ValueError):
                continue
            for pk in res.picks:
                pk_code = normalize_code(pk.code, allow_ticker=(market_id != "cn"))
                if pk_code != norm_code:
                    continue
                track = res.track or ("ai" if res.llm_ranked else "rules")
                ann_flags_raw = getattr(pk, "announcement_risk_flags", None) or []
                recent_appearances.append({
                    "run_id": res.run_id,
                    "date": str(res.created_at or "")[:10],
                    "strategy": res.strategy,
                    "strategy_display_name": display_map.get(res.strategy, res.strategy),
                    "track": track,
                    "rank": pk.rank,
                    "final_score": finite_float(pk.final_score),
                    "ranking_reason": safe_text(pk.ranking_reason, max_len=160),
                    "risk_level": safe_text(pk.risk_level),
                    "risk_flags": list(pk.risk_flags or []),
                    "announcement_risk_flags": list(ann_flags_raw),
                })
                run_risk_flags.update(str(f) for f in (pk.risk_flags or []) if safe_text(f))
                run_ann_flags.update(str(f) for f in ann_flags_raw if safe_text(f))
                if not profile.get("name") and pk.name:
                    profile["name"] = pk.name
                if not profile.get("industry") and pk.industry:
                    profile["industry"] = pk.industry
                if profile.get("price") is None and finite_float(pk.price) is not None:
                    profile["price"] = finite_float(pk.price)
                if profile.get("pe_ratio") is None and finite_float(pk.pe_ratio) is not None:
                    profile["pe_ratio"] = finite_float(pk.pe_ratio)
                if profile.get("pb_ratio") is None and finite_float(pk.pb_ratio) is not None:
                    profile["pb_ratio"] = finite_float(pk.pb_ratio)
                pk_mv_yi = finite_float(getattr(pk, "market_cap_yi", None))
                if profile.get("market_cap_yi") is None and pk_mv_yi is not None:
                    profile["market_cap_yi"] = pk_mv_yi
                break

    # 4. Best-effort live fallback if offline sources had no price/bars
    if allow_live_fetch and profile.get("price") is None:
        try:
            live_df = fetch_snapshot_with_fallback(market=market_id, config=cfg)
            snap_prof = _extract_snapshot_row(live_df, norm_code, market_id=market_id)
            for k, v in snap_prof.items():
                if k not in profile or profile.get(k) in (None, ""):
                    profile[k] = v
        except Exception as exc:  # noqa: BLE001
            degradation.append(f"live_snapshot_unavailable:{type(exc).__name__}")

    if allow_live_fetch and not kline_bars and market_id == "cn":
        try:
            hist_df = fetch_daily_history(norm_code, days=max(60, eff_bars_limit + 5))
            if hist_df is not None and not hist_df.empty and "close" in hist_df.columns:
                tail_df = hist_df.tail(eff_bars_limit)
                for idx_row, hrow in tail_df.iterrows():
                    c = finite_float(hrow.get("close"))
                    if c is None or c <= 0:
                        continue
                    o = finite_float(hrow.get("open")) or c
                    h = finite_float(hrow.get("high")) or c
                    lo = finite_float(hrow.get("low")) or c
                    v = finite_float(hrow.get("volume")) or 0.0
                    kline_bars.append([round(o, 4), round(h, 4), round(lo, 4), round(c, 4), round(max(0.0, v), 2)])
                    kline_dates.append(safe_text(hrow.get("date")) or str(idx_row)[:10])
        except Exception as exc:  # noqa: BLE001
            degradation.append(f"live_kline_unavailable:{type(exc).__name__}")

    if overhead_pct is not None:
        profile["overhead_supply_pct"] = overhead_pct

    # 5. Strategy hard-filter eligibility audit across all strategies supporting this market
    strategies = load_all_strategies(cfg.strategies_dir)
    strategy_audit: list[dict[str, Any]] = []
    for strat in strategies.values():
        if market_id not in (strat.screening.market_scope or ["cn"]):
            continue
        strategy_audit.append(_audit_single_strategy(profile, strat))
    rank_order = {"pass": 0, "partial_pass": 1, "fail": 2}
    strategy_audit.sort(key=lambda x: (rank_order.get(x["status"], 9), len(x["failed_filters"]), x["strategy"]))

    # 6. Stateless pattern hits on CN DailyPack
    pattern_hits: list[dict[str, Any]] = []
    if pack_obj is not None and norm_code in {normalize_code(c, allow_ticker=False) or str(c) for c in pack_obj.codes}:
        try:
            scan_res = scan_patterns(pack_obj, include_experimental=True)
            for res_item in scan_res.results:
                for sig in res_item.signals:
                    sig_code = normalize_code(sig.code, allow_ticker=False) or sig.code
                    if sig_code == norm_code:
                        pattern_hits.append({
                            "pattern": res_item.pattern,
                            "display_name": res_item.display_name,
                            "status": res_item.status,
                            "is_experimental": res_item.status != "active",
                            "trade_date": sig.trade_date,
                            "metrics": asdict(sig).get("metrics") if hasattr(sig, "metrics") else {},
                        })
        except Exception as exc:  # noqa: BLE001
            degradation.append(f"pattern_scan_failed:{type(exc).__name__}")

    # 7. Announcement & red-flag risk audit
    live_ann_flags: list[str] = []
    ann_summary = ""
    if include_announcements and market_id == "cn":
        try:
            cand_df = pd.DataFrame([{"code": norm_code, "name": profile.get("name", ""), "industry": profile.get("industry", "")}])
            rows, ctx_deg = collect_candidate_context(
                cand_df,
                max_rows=1,
                providers=["announcement"],
                announcement_limit=3,
                cache_dir=cfg.llm_candidate_context_cache_dir or (cfg.data_dir / "candidate_context_cache"),
            )
            degradation.extend(ctx_deg)
            if rows:
                row0 = rows[0]
                raw_neg = row0.get("negative_event_flags")
                if isinstance(raw_neg, (list, tuple)):
                    live_ann_flags = [txt for f in raw_neg if not isinstance(f, bool) and (txt := safe_text(f))]
                ann_summary = safe_text(row0.get("announcement_summary"), max_len=240)
        except Exception as exc:  # noqa: BLE001
            degradation.append(f"announcement_scan_failed:{type(exc).__name__}")

    all_ann_flags = sorted(run_ann_flags | set(live_ann_flags))
    all_risk_flags = sorted(run_risk_flags)
    is_st = bool(profile.get("is_st"))
    red_flag_cap = is_st or bool(all_ann_flags)
    risk_level = "high" if red_flag_cap else ("medium" if all_risk_flags else "low")

    passed_count = sum(1 for item in strategy_audit if item["status"] == "pass")
    partial_count = sum(1 for item in strategy_audit if item["status"] == "partial_pass")

    payload = {
        "schema_version": 1,
        "usage_policy": USAGE_POLICY,
        "code": norm_code,
        "market": market_id,
        "market_name": market_spec.name,
        "currency": market_spec.currency,
        "found": profile.get("price") is not None or bool(recent_appearances),
        "profile": profile,
        "kline_bars": kline_bars,
        "kline_dates": kline_dates,
        "strategy_summary": {
            "total": len(strategy_audit),
            "passed": passed_count,
            "partial_pass": partial_count,
            "failed": len(strategy_audit) - passed_count - partial_count,
        },
        "strategy_audit": strategy_audit,
        "pattern_hits": pattern_hits,
        "risk_audit": {
            "risk_level": risk_level,
            "is_st": is_st,
            "red_flag_cap_triggered": red_flag_cap,
            "cap_rule": "llm_score <= 35 when unresolved major negative announcement or ST flag applies",
            "announcement_risk_flags": all_ann_flags,
            "announcement_summary": ann_summary,
            "run_risk_flags": all_risk_flags,
            "announcements_checked": bool(include_announcements and market_id == "cn"),
        },
        "recent_appearances": recent_appearances[:20],
        "degradation": degradation,
    }
    return json_safe(payload)


def render_diagnosis_markdown(diag: dict[str, Any]) -> str:
    """Format a compact terminal / Markdown report from ``diagnose_stock`` output."""
    prof = diag.get("profile") if isinstance(diag.get("profile"), dict) else {}
    name = safe_text(prof.get("name")) or "-"
    code = safe_text(diag.get("code")) or "-"
    mkt = safe_text(diag.get("market")).upper() or "CN"
    price = finite_float(prof.get("price"))
    chg = finite_float(prof.get("change_pct"))
    pe = finite_float(prof.get("pe_ratio"))
    pb = finite_float(prof.get("pb_ratio"))
    mv_yi = finite_float(prof.get("market_cap_yi"))
    overhead = finite_float(prof.get("overhead_supply_pct"))

    lines = [
        f"## AlphaSift 3D Stock Diagnosis · {name} ({code} · {mkt})",
        f"- **Quote**: price={f'{price:.2f}' if price is not None else '-'} | chg={f'{chg:+.2f}%' if chg is not None else '-'} | PE={f'{pe:.1f}' if pe is not None else '-'} | PB={f'{pb:.2f}' if pb is not None else '-'} | MV={f'{mv_yi:.1f}亿' if mv_yi is not None else '-'} | Overhead(60d)={f'{overhead:.1f}%' if overhead is not None else '-'}",
    ]
    risk = diag.get("risk_audit") if isinstance(diag.get("risk_audit"), dict) else {}
    cap_txt = "TRIGGERED (<=35 cap)" if risk.get("red_flag_cap_triggered") else "clear"
    flags_txt = ", ".join(risk.get("announcement_risk_flags") or []) or "none"
    lines.append(f"- **Risk / Red-Flag**: level=`{risk.get('risk_level', 'low')}` | cap=`{cap_txt}` | flags={flags_txt}")

    ssum = diag.get("strategy_summary") if isinstance(diag.get("strategy_summary"), dict) else {}
    lines.append(
        f"- **Strategies**: {ssum.get('passed', 0)} pass / {ssum.get('partial_pass', 0)} partial / {ssum.get('failed', 0)} fail (total {ssum.get('total', 0)})"
    )
    for item in (diag.get("strategy_audit") or [])[:8]:
        status = str(item.get("status") or "")
        badge = "PASS" if status == "pass" else ("PARTIAL" if status == "partial_pass" else "FAIL")
        reason = "; ".join((item.get("failed_filters") or [])[:2])
        if not reason and item.get("missing_fields"):
            reason = "missing: " + ", ".join((item.get("missing_fields") or [])[:3])
        lines.append(f"  - [{badge}] `{item.get('strategy')}` ({item.get('display_name')})" + (f" — {reason}" if reason else ""))

    pats = diag.get("pattern_hits") or []
    if pats:
        pat_txt = ", ".join(f"{p.get('display_name')}[{p.get('status')}]" for p in pats)
        lines.append(f"- **Pattern Hits**: {pat_txt}")
    apps = diag.get("recent_appearances") or []
    if apps:
        lines.append(f"- **Recent Saved Run Appearances ({len(apps)})**:")
        for app in apps[:5]:
            lines.append(
                f"  - {app.get('date')} · `{app.get('strategy')}` ({app.get('track')}) rank #{app.get('rank')} score={app.get('final_score')}"
            )
    lines.append("- *Research benchmark only — not investment advice.*")
    return "\n".join(lines)
