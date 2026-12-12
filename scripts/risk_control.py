"""Prospective, same-session comparison of rules, pre-model risk caps and AI."""

from __future__ import annotations

import re
import statistics
from collections import defaultdict
from typing import Any, Sequence

from alphasift.jsonutil import finite_float, safe_int
from alphasift.models import Pick, ScreenResult
from alphasift.normalize import safe_text


def _codes(value: Any) -> bool:
    return (
        isinstance(value, list)
        and all(isinstance(code, str) and re.fullmatch(r"[0-9]{6}", code) for code in value)
        and len(set(value)) == len(value)
    )


def read_control(value: Any) -> dict:
    """Allow only the fields needed to attribute and evaluate an intact CN control."""
    if not isinstance(value, dict):
        return {}
    picks = value.get("picks")
    rules = value.get("rules_codes")
    flagged = value.get("flagged_codes")
    size = safe_int(value.get("candidate_count"), default=0)
    seen = safe_int(value.get("context_count"), default=0)
    weight = finite_float(value.get("rank_weight"))
    if weight is None or not 0 <= weight <= 1:
        return {}
    if not (0 < seen <= size and _codes(rules) and rules and _codes(flagged)):
        return {}
    if not isinstance(picks, list) or not picks or not all(isinstance(p, dict) for p in picks):
        return {}
    if not _codes([p.get("code") for p in picks]) or max(len(picks), len(rules), len(flagged)) > size:
        return {}
    cleaned = []
    for rank, p in enumerate(picks, start=1):
        numbers = {key: finite_float(p.get(key)) for key in ("price", "screen_score", "final_score")}
        if None in numbers.values() or numbers["price"] <= 0:
            return {}
        cleaned.append({"rank": rank, "code": p["code"], "name": safe_text(p.get("name")), **numbers})
    return {
        "picks": cleaned,
        "rank_weight": weight,
        "candidate_count": size,
        "context_count": seen,
        "flagged_codes": flagged,
        "rules_codes": rules,
    }


def control_result(ai: dict) -> ScreenResult:
    """Reuse the original cutoff and evaluator without creating another ledger file."""
    return ScreenResult(
        market=ai["market"],
        strategy=ai["strategy"],
        created_at=ai["created_at"],
        run_id=ai["run_id"],
        track="risk_control",
        picks=[Pick(**p) for p in ai["risk_control"]["picks"]],
    )


def _settled_mean(picks: list[dict], window: dict) -> float | None:
    outcomes = window.get("picks")
    if not isinstance(outcomes, dict) or not picks or len(picks) != len(outcomes):
        return None
    if {p["code"] for p in picks} != outcomes.keys():
        return None
    values = []
    for item in outcomes.values():
        if not isinstance(item, dict):
            return None
        if item.get("status") == "untradable_limit_up":
            continue
        excess = finite_float(item.get("excess_return_pct"))
        if item.get("status") != "ok" or excess is None:
            return None  # partial days can bias a three-way comparison
        values.append(excess)
    return statistics.fmean(values) if values else None


def _get_window(entry: Any, horizon: int) -> dict:
    windows = entry.get("windows") if isinstance(entry, dict) else None
    window = windows.get(str(horizon)) if isinstance(windows, dict) else None
    return window if isinstance(window, dict) else {}


def compare_controls(
    runs: list[dict],
    evaluations: dict,
    controls: dict,
    horizons: Sequence[int],
    min_days: int,
) -> list[dict]:
    """Use the latest runs on each date; never reconstruct a control for archived signals."""
    latest = {(r["strategy"], r["date"], r["track"]): r for r in runs if r["market"] == "cn"}
    groups = defaultdict(list)
    for (strategy, date, track), ai in latest.items():
        if track == "ai" and ai.get("risk_control"):
            groups[strategy].append((latest.get((strategy, date, "rules")), ai))

    result = []
    for strategy, days in sorted(groups.items()):
        windows = {}
        for horizon in horizons:
            rows = []
            for rules, ai in days:
                control = ai["risk_control"]
                if not rules or rules["strategy_version"] != ai["strategy_version"]:
                    continue
                if [p["code"] for p in rules["picks"]] != control["rules_codes"]:
                    continue
                entries = [
                    evaluations.get(rules["run_id"]),
                    controls.get(ai["run_id"]),
                    evaluations.get(ai["run_id"]),
                ]
                slices = [_get_window(e, horizon) for e in entries]
                if any(w.get("entry_mode") != "next_open" for w in slices):
                    continue
                if not slices[0].get("benchmark") or any(
                    w.get("benchmark") != slices[0]["benchmark"] for w in slices
                ):
                    continue
                means = [_settled_mean(run["picks"], w) for run, w in zip((rules, control, ai), slices)]
                if None not in means:
                    rows.append(means)

            sufficient = len(rows) >= min_days
            metrics = {"paired_days": len(rows), "min_paired_days": min_days, "sample_sufficient": sufficient}
            for i, field in enumerate(("rules", "risk_control", "ai")):
                metrics[field + "_excess_pct"] = (
                    round(statistics.fmean(row[i] for row in rows), 4) if rows else None
                )
            for i, field in enumerate(("risk_control_minus_rules_pct", "ai_minus_risk_control_pct")):
                metrics[field] = (
                    round(statistics.fmean(row[i + 1] - row[i] for row in rows), 4) if sufficient else None
                )
            windows[str(horizon)] = metrics
        result.append({"market": "cn", "strategy": strategy, "control_days": len(days), "windows": windows})
    return result
