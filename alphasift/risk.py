# -*- coding: utf-8 -*-
"""Independent risk overlay for shortlisted picks."""

from __future__ import annotations

from alphasift.jsonutil import finite_float, safe_int
from alphasift.models import Pick
from alphasift.normalize import safe_bool, safe_text

_DEFAULT_RISK_PROFILE = {
    "chase_change_pct": 8.0,
    "chase_points": 4.0,
    "breakdown_change_pct": -7.0,
    "breakdown_points": 3.5,
    "abnormal_volume_ratio": 6.0,
    "abnormal_volume_ratio_points": 3.0,
    "high_turnover_rate": 15.0,
    "high_turnover_points": 3.0,
    "invalid_pe_points": 3.0,
    "high_pb": 8.0,
    "high_pb_points": 2.0,
    "weak_signal_score": 45.0,
    "weak_signal_points": 2.5,
    "macd_bearish_points": 2.0,
    "rsi_overbought_points": 1.5,
    "low_llm_confidence": 0.35,
    "low_llm_confidence_points": 1.5,
    "llm_risk_points": 1.2,
    "llm_risk_points_cap": 4.0,
    "deep_risk_points": 1.5,
    "deep_risk_points_cap": 4.5,
    "low_daily_quality_score": 70.0,
    "low_daily_quality_points": 2.0,
    "bad_daily_quality_flag_points": 3.0,
    "stale_daily_cache_points": 2.5,
    "fallback_daily_errors_points": 1.5,
    "fetch_failed_daily_points": 6.0,
}
_DEFAULT_PORTFOLIO_BUCKETS = {
    "金融": ("券商", "银行", "保险", "金融"),
    "地产链": ("地产", "房地产", "建材", "家居", "物业"),
    "新能源": ("新能源", "光伏", "锂电", "电池", "储能"),
    "AI算力": ("AI算力", "算力", "数据中心", "服务器", "光模块"),
    "消费": ("白酒", "食品", "家电", "零售", "消费"),
    "医药": ("医药", "医疗", "创新药"),
    "半导体": ("半导体", "芯片"),
}


def _finite_or_default(value: object, default: float) -> float:
    num = finite_float(value)
    return default if num is None else num


def apply_risk_overlay(
    picks: list[Pick],
    *,
    max_penalty: float = 12.0,
    veto_high_risk: bool = False,
    profile: dict[str, object] | None = None,
) -> tuple[list[Pick], list[str]]:
    """Attach risk flags and subtract a bounded penalty from final_score."""
    if not picks:
        return picks, []

    max_penalty = max(_finite_or_default(max_penalty, 12.0), 0.0)
    degradation: list[str] = []
    kept: list[Pick] = []
    risk_profile = _risk_profile(profile)

    eff_veto = safe_bool(veto_high_risk) is True
    for pick in picks:
        points, flags = assess_pick_risk(pick, profile=risk_profile)
        penalty = min(points, max_penalty)
        pick.risk_penalty = round(penalty, 4)
        pick.risk_score = round(0.0 if max_penalty == 0 else min(points / max_penalty * 100, 100), 4)
        pick.risk_level = _risk_level(points, max_penalty)
        pick.risk_flags = _unique([*_clean_string_items(pick.risk_flags), *flags])
        base_score = _finite_or_default(pick.final_score, 0.0)
        pick.final_score = round(base_score - penalty, 4)
        pick.excluded_by_risk = eff_veto and pick.risk_level == "high"
        if pick.excluded_by_risk:
            degradation.append(f"Risk veto excluded {pick.code}: {', '.join(pick.risk_flags)}")
            continue
        kept.append(pick)

    kept.sort(key=lambda item: _finite_or_default(item.final_score, 0.0), reverse=True)
    for i, pick in enumerate(kept, start=1):
        pick.rank = i
    return kept, degradation


PORTFOLIO_DIVERSITY_SKIPPED_NOTE = (
    "Portfolio diversity skipped: no candidate has an industry or LLM sector label"
)


def apply_portfolio_overlay(
    picks: list[Pick],
    *,
    max_same_sector: int = 1,
    concentration_penalty: float = 4.0,
    profile: dict[str, object] | None = None,
) -> tuple[list[Pick], list[str]]:
    """Penalize repeated sectors so Top N is not only one crowded trade.

    ``portfolio_profile.mode`` selects how strict this is:

    - ``soft`` (default): bounded score penalties; a large score gap can still
      leave several picks from one bucket at the top.
    - ``hard_cap``: after penalties, picks beyond ``max_same_bucket`` per bucket
      move behind every within-cap pick, so they only reach Top N when there
      are not enough alternatives. Unlabelled picks are not capped.
    """
    if not picks:
        return picks, []

    portfolio_profile = profile if isinstance(profile, dict) else {}
    default_bucket = max(safe_int(max_same_sector, default=1), 1)
    max_same_sector = max(
        safe_int(portfolio_profile.get("max_same_bucket"), default=default_bucket),
        1,
    )
    default_step = max(_finite_or_default(concentration_penalty, 4.0), 0.0)
    penalty_step = max(
        _finite_or_default(portfolio_profile.get("concentration_penalty"), default_step),
        0.0,
    )
    hard_cap = str(portfolio_profile.get("mode", "soft")).strip().lower() == "hard_cap"
    if penalty_step == 0 and not hard_cap:
        return picks, []

    ordered = sorted(picks, key=lambda item: _finite_or_default(item.final_score, 0.0), reverse=True)
    if not any(_canonical_sector(_pick_sector(pick)) for pick in ordered):
        return ordered, [PORTFOLIO_DIVERSITY_SKIPPED_NOTE]

    bucket_counts: dict[str, int] = {}
    bucket_penalties: dict[str, list[tuple[str, str, float]]] = {}
    for pick in ordered:
        sector, bucket = _pick_bucket(pick, buckets=portfolio_profile.get("buckets"))
        if not sector:
            continue
        bucket_counts[bucket] = bucket_counts.get(bucket, 0) + 1
        excess = bucket_counts[bucket] - max_same_sector
        if excess <= 0:
            continue

        penalty = min(penalty_step * excess, penalty_step * 3)
        flag = f"portfolio_sector_concentration:{bucket}"
        cur_penalty = _finite_or_default(pick.portfolio_penalty, 0.0)
        cur_score = _finite_or_default(pick.final_score, 0.0)
        pick.portfolio_penalty = round(cur_penalty + penalty, 4)
        pick.portfolio_flags = _unique([*_clean_string_items(pick.portfolio_flags), flag])
        pick.risk_flags = _unique([*_clean_string_items(pick.risk_flags), flag])
        pick.final_score = round(cur_score - penalty, 4)
        bucket_penalties.setdefault(bucket, []).append((pick.code, sector, penalty))

    ordered.sort(key=lambda item: _finite_or_default(item.final_score, 0.0), reverse=True)
    notes = [
        (
            f"Portfolio concentration bucket={bucket}: "
            f"penalized={len(items)}, "
            f"codes={_format_penalty_codes(items)}"
        )
        for bucket, items in bucket_penalties.items()
    ]
    if hard_cap:
        ordered, cap_notes = _apply_bucket_hard_cap(
            ordered,
            max_same_bucket=max_same_sector,
            buckets=portfolio_profile.get("buckets"),
        )
        notes.extend(cap_notes)
    for i, pick in enumerate(ordered, start=1):
        pick.rank = i
    return ordered, notes


def _apply_bucket_hard_cap(
    ordered: list[Pick],
    *,
    max_same_bucket: int,
    buckets: object = None,
) -> tuple[list[Pick], list[str]]:
    within: list[Pick] = []
    overflow: list[Pick] = []
    counts: dict[str, int] = {}
    deferred: dict[str, list[str]] = {}
    for pick in ordered:
        sector, bucket = _pick_bucket(pick, buckets=buckets)
        if not sector:
            within.append(pick)
            continue
        counts[bucket] = counts.get(bucket, 0) + 1
        if counts[bucket] <= max_same_bucket:
            within.append(pick)
            continue
        flag = f"portfolio_sector_cap:{bucket}"
        pick.portfolio_flags = _unique([*_clean_string_items(pick.portfolio_flags), flag])
        overflow.append(pick)
        deferred.setdefault(bucket, []).append(pick.code)
    notes = [
        f"Portfolio hard cap bucket={bucket}: max={max_same_bucket}, deferred={','.join(codes)}"
        for bucket, codes in deferred.items()
    ]
    return within + overflow, notes


def assess_pick_risk(
    pick: Pick,
    *,
    profile: dict[str, float] | None = None,
) -> tuple[float, list[str]]:
    """Return risk points and human-readable flags for one pick."""
    profile = _risk_profile(profile)
    points = 0.0
    flags: list[str] = []

    change_pct = finite_float(pick.change_pct)
    if change_pct is not None:
        if change_pct >= profile["chase_change_pct"]:
            points += profile["chase_points"]
            flags.append("single_day_chase_risk")
        elif change_pct <= profile["breakdown_change_pct"]:
            points += profile["breakdown_points"]
            flags.append("single_day_breakdown_risk")

    volume_ratio = finite_float(pick.volume_ratio)
    if volume_ratio is not None and volume_ratio >= profile["abnormal_volume_ratio"]:
        points += profile["abnormal_volume_ratio_points"]
        flags.append("abnormal_volume_ratio")
    turnover_rate = finite_float(pick.turnover_rate)
    if turnover_rate is not None and turnover_rate >= profile["high_turnover_rate"]:
        points += profile["high_turnover_points"]
        flags.append("high_turnover")
    pe_ratio = finite_float(pick.pe_ratio)
    if pe_ratio is not None and pe_ratio <= 0:
        points += profile["invalid_pe_points"]
        flags.append("negative_or_invalid_pe")
    pb_ratio = finite_float(pick.pb_ratio)
    if pb_ratio is not None and pb_ratio >= profile["high_pb"]:
        points += profile["high_pb_points"]
        flags.append("high_pb")
    signal_score = finite_float(pick.signal_score)
    if signal_score is not None and signal_score < profile["weak_signal_score"]:
        points += profile["weak_signal_points"]
        flags.append("weak_daily_signal")
    if safe_text(pick.macd_status).lower() == "bearish":
        points += profile["macd_bearish_points"]
        flags.append("macd_bearish")
    if safe_text(pick.rsi_status).lower() == "overbought":
        points += profile["rsi_overbought_points"]
        flags.append("rsi_overbought")
    llm_confidence = finite_float(pick.llm_confidence)
    if llm_confidence is not None and llm_confidence < profile["low_llm_confidence"]:
        points += profile["low_llm_confidence_points"]
        flags.append("low_llm_confidence")

    daily_points, daily_flags = _assess_daily_data_risk(pick, profile)
    points += daily_points
    flags.extend(daily_flags)

    llm_risks = _clean_string_items(pick.llm_risks)
    if llm_risks:
        points += min(len(llm_risks) * profile["llm_risk_points"], profile["llm_risk_points_cap"])
        flags.extend(llm_risks)

    deep_risks = _clean_string_items(pick.deep_analysis_risk_flags)
    if deep_risks:
        points += min(
            len(deep_risks) * profile["deep_risk_points"],
            profile["deep_risk_points_cap"],
        )
        flags.extend(deep_risks)

    return points, _unique(flags)


def _assess_daily_data_risk(pick: Pick, profile: dict[str, float]) -> tuple[float, list[str]]:
    """Convert row-level daily-history quality metadata into risk points."""
    points = 0.0
    flags: list[str] = []

    daily_quality_score = finite_float(pick.daily_quality_score)
    if daily_quality_score is not None and daily_quality_score < profile["low_daily_quality_score"]:
        points += profile["low_daily_quality_points"]
        flags.append("low_daily_quality")

    quality_flags = _daily_quality_flag_set(pick.daily_quality_flags)
    if "fetch_failed" in quality_flags:
        points += profile["fetch_failed_daily_points"]
        flags.append("daily_fetch_failed")
    if "stale_cache" in quality_flags:
        points += profile["stale_daily_cache_points"]
        flags.append("daily_stale_cache")
    if "fallback_errors" in quality_flags:
        points += profile["fallback_daily_errors_points"]
        flags.append("daily_source_fallback_errors")

    severe_quality_flags = {"invalid_ohlc", "non_positive_price", "negative_volume"}
    if quality_flags & severe_quality_flags:
        points += profile["bad_daily_quality_flag_points"]
        flags.append("bad_daily_quality_flags")

    return points, flags


def _daily_quality_flag_set(value: object) -> set[str]:
    if isinstance(value, (list, tuple, set)):
        items = _clean_string_items(value)
        text = ";".join(items)
    else:
        text = _clean_text(value)
    if not text:
        return set()
    normalized = text
    for separator in (",", "，", "|", " "):
        normalized = normalized.replace(separator, ";")
    return {cleaned for item in normalized.split(";") if (cleaned := _clean_text(item))}


def _risk_level(points: float, max_penalty: float) -> str:
    if max_penalty <= 0:
        return "low"
    if points >= max_penalty * 0.66:
        return "high"
    if points >= max_penalty * 0.33:
        return "medium"
    return "low"


def summarize_portfolio_exposure(
    selected_picks: list[Pick],
    *,
    candidate_pool: list[Pick] | None = None,
    max_same_bucket: int = 1,
    buckets: object = None,
    replacement_limit: int = 5,
) -> tuple[dict[str, dict[str, object]], list[str], list[dict[str, object]]]:
    """Compute portfolio bucket concentration and non-overcrowded replacement candidates."""
    total = len(selected_picks)
    if total == 0:
        return {}, [], []

    limit = max(1, safe_int(max_same_bucket, default=1))
    bucket_picks: dict[str, list[Pick]] = {}
    selected_codes = {safe_text(p.code) or str(p.code) for p in selected_picks}
    for pick in selected_picks:
        _, bucket = _pick_bucket(pick, buckets=buckets)
        bucket_picks.setdefault(bucket, []).append(pick)

    exposure: dict[str, dict[str, object]] = {}
    overconcentrated: list[str] = []
    for bucket, group in sorted(bucket_picks.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        cnt = len(group)
        is_over = bucket != "unclassified" and cnt > limit
        exposure[bucket] = {
            "count": cnt,
            "share_pct": round(cnt / total * 100.0, 2),
            "codes": [p.code for p in group],
            "overconcentrated": is_over,
        }
        if is_over:
            overconcentrated.append(bucket)

    limit_count = max(0, safe_int(replacement_limit, default=5))
    replacements: list[dict[str, object]] = []
    if limit_count > 0:
        seen_codes = set(selected_codes)
        active_buckets = set(bucket_picks.keys()) - {"unclassified"}
        ordered_pool = sorted(
            candidate_pool or [],
            key=lambda p: (
                0 if _pick_bucket(p, buckets=buckets)[1] not in active_buckets else 1,
                -_finite_or_default(p.final_score, 0.0),
                safe_text(p.code) or str(p.code),
            ),
        )
        for cand in ordered_pool:
            cand_code = safe_text(cand.code) or str(cand.code)
            if cand_code in seen_codes:
                continue
            seen_codes.add(cand_code)
            c_sector, c_bucket = _pick_bucket(cand, buckets=buckets)
            if c_bucket in overconcentrated or (
                c_bucket != "unclassified" and len(bucket_picks.get(c_bucket, [])) >= limit
            ):
                continue
            replacements.append({
                "code": cand.code,
                "name": cand.name,
                "bucket": c_bucket,
                "sector": c_sector,
                "final_score": round(_finite_or_default(cand.final_score, 0.0), 4),
            })
            if len(replacements) >= limit_count:
                break

    return exposure, overconcentrated, replacements


def _clean_text(value: object, *, max_len: int | None = None) -> str:
    text = safe_text(value, max_len=max_len)
    return "" if text.lower() in {"n/a", "-"} else text


def _canonical_sector(label: object) -> str:
    cleaned = _clean_text(label, max_len=40)
    if not cleaned:
        return ""
    aliases = {
        "券商": ("券商", "证券"),
        "银行": ("银行",),
        "保险": ("保险",),
        "地产": ("地产", "房地产"),
        "医药": ("医药", "医疗", "创新药"),
        "白酒": ("白酒", "酿酒"),
        "半导体": ("半导体", "芯片"),
        "AI算力": ("AI算力", "算力", "数据中心"),
        "新能源": ("新能源", "光伏", "锂电", "电池"),
    }
    for canonical, needles in aliases.items():
        if any(needle in cleaned for needle in needles):
            return canonical
    return cleaned


def _pick_sector(pick: Pick) -> str:
    return _clean_text(pick.llm_sector, max_len=40) or _clean_text(pick.industry, max_len=40)


def _pick_bucket(pick: Pick, *, buckets: object = None) -> tuple[str, str]:
    sector = _canonical_sector(_pick_sector(pick))
    if not sector:
        return "", "unclassified"
    return sector, _portfolio_bucket(sector, pick.llm_theme, buckets=buckets)


def _risk_profile(profile: dict[str, object] | None) -> dict[str, float]:
    result = dict(_DEFAULT_RISK_PROFILE)
    if not isinstance(profile, dict):
        return result
    for key, value in profile.items():
        if key in result:
            num = finite_float(value)
            if num is not None:
                result[key] = num
    return result


def _portfolio_bucket(
    sector: str,
    theme: object = "",
    *,
    buckets: object = None,
) -> str:
    clean_theme = _clean_text(theme, max_len=80)
    text = f"{sector} {clean_theme}".strip()
    bucket_map = _portfolio_buckets(buckets)
    for bucket, needles in bucket_map.items():
        if any(needle in text for needle in needles):
            return bucket
    return sector


def _portfolio_buckets(custom_buckets: object = None) -> dict[str, tuple[str, ...]]:
    bucket_map = {key: tuple(value) for key, value in _DEFAULT_PORTFOLIO_BUCKETS.items()}
    if not isinstance(custom_buckets, dict):
        return bucket_map
    for bucket, needles in custom_buckets.items():
        bucket_name = _clean_text(bucket, max_len=40)
        if not bucket_name:
            continue
        items = _clean_string_items(needles)
        if items:
            bucket_map[bucket_name] = tuple(items)
    return bucket_map


def _format_penalty_codes(items: list[tuple[str, str, float]], limit: int = 5) -> str:
    shown = [
        f"{code}:{sector}(-{penalty:.1f})"
        for code, sector, penalty in items[:limit]
    ]
    if len(items) > limit:
        shown.append(f"+{len(items) - limit} more")
    return ",".join(shown)


def _clean_string_items(value: object) -> list[str]:
    if value is None or isinstance(value, (bool, dict)):
        return []
    if isinstance(value, str):
        text = _clean_text(value)
        return [text] if text else []
    if isinstance(value, (list, tuple, set)):
        return [text for item in value if (text := _clean_text(item))]
    return []


def _unique(items: object) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for key in _clean_string_items(items):
        if key not in seen:
            seen.add(key)
            result.append(key)
    return result
