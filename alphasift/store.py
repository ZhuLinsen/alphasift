# -*- coding: utf-8 -*-
"""Persistence helpers for screen runs and evaluations."""

from __future__ import annotations

import json
from dataclasses import asdict, fields
from pathlib import Path

from alphasift.jsonutil import (
    atomic_write_strict_json,
    atomic_write_text,
    dumps_strict_json,
    finite_float,
    safe_int,
)
from alphasift.models import EvaluationResult, Pick, PickEvaluation, ScreenResult
from alphasift.normalize import safe_bool, safe_text

_RUN_METADATA_SUFFIX = ".meta"
_RUN_SOURCE_ERROR_SAMPLE_LIMIT = 5
_RUN_DEGRADATION_SAMPLE_LIMIT = 8


def _safe_run_id_for_path(run_id: object) -> str:
    if isinstance(run_id, bool):
        raise ValueError(f"Invalid run_id for persistence: {run_id!r}")
    clean = safe_text(run_id)
    if (
        not clean
        or any(ord(ch) < 32 for ch in clean)
        or "/" in clean
        or "\\" in clean
        or clean in {".", ".."}
        or ".." in Path(clean).parts
    ):
        raise ValueError(f"Invalid run_id for persistence: {run_id!r}")
    return clean


def save_screen_result(
    result: ScreenResult,
    *,
    data_dir: Path,
    path: str | Path | None = None,
    jsonl: bool = False,
) -> Path:
    """Persist a screen result and return the written path."""
    output_path = Path(path) if path is not None else data_dir / "runs" / f"{_safe_run_id_for_path(result.run_id)}.json"
    result.saved_path = str(output_path)
    if jsonl:
        atomic_write_text(output_path, "\n".join(screen_result_to_jsonl(result)) + "\n")
    else:
        atomic_write_strict_json(output_path, asdict(result), indent=2)
    _write_screen_result_metadata(result, output_path)
    return output_path


def load_screen_result(run_ref: str | Path, *, data_dir: Path) -> ScreenResult:
    """Load a saved screen result by run_id or path."""
    path = resolve_run_path(run_ref, data_dir=data_dir)
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Invalid saved run JSON in {path}: expected JSON object")
    raw_picks = data.get("picks")
    pick_items = raw_picks if isinstance(raw_picks, list) else []
    pick_fields = {field.name for field in fields(Pick)}
    result_fields = {field.name for field in fields(ScreenResult)}
    data["picks"] = [
        Pick(**{key: value for key, value in item.items() if key in pick_fields})
        for item in pick_items
        if isinstance(item, dict)
    ]
    filtered = {key: value for key, value in data.items() if key in result_fields}
    # Runs without a market predate multi-market support and were A-share.
    filtered["market"] = (safe_text(filtered.get("market")) or "cn").lower()
    filtered["llm_ranked"] = safe_bool(filtered.get("llm_ranked")) is True
    filtered["daily_enriched"] = safe_bool(filtered.get("daily_enriched")) is True
    if not safe_text(filtered.get("track")):
        filtered["track"] = "ai" if filtered["llm_ranked"] else "rules"
    filtered["source_errors"] = _string_list(filtered.get("source_errors"))
    filtered["degradation"] = _string_list(filtered.get("degradation"))
    filtered["post_analyzers"] = _string_list(filtered.get("post_analyzers"))
    filtered["llm_parse_errors"] = _string_list(filtered.get("llm_parse_errors"))
    filtered["daily_source_counts"] = _int_count_dict(filtered.get("daily_source_counts"))
    filtered["daily_quality_flag_counts"] = _int_count_dict(filtered.get("daily_quality_flag_counts"))
    loaded = ScreenResult(**filtered)
    loaded.saved_path = str(path)
    return loaded


def save_evaluation_result(
    result: EvaluationResult,
    *,
    data_dir: Path,
    path: str | Path | None = None,
    jsonl: bool = False,
) -> Path:
    output_path = Path(path) if path is not None else data_dir / "evaluations" / f"{_safe_run_id_for_path(result.run_id)}.json"
    result.saved_path = str(output_path)
    if jsonl:
        atomic_write_text(output_path, "\n".join(evaluation_result_to_jsonl(result)) + "\n")
    else:
        atomic_write_strict_json(output_path, asdict(result), indent=2)
    return output_path


def list_saved_runs(
    *,
    data_dir: Path,
    limit: int = 20,
    strategy: str | None = None,
    market: str | None = None,
) -> list[dict[str, object]]:
    runs_dir = data_dir / "runs"
    if not runs_dir.is_dir():
        return []
    limit_val = max(safe_int(limit, default=0), 0)
    if limit_val <= 0:
        return []
    strategy_filter = safe_text(strategy)
    market_filter = safe_text(market).lower()
    items = []
    for path in sorted(runs_dir.glob("*.json"), key=_safe_mtime, reverse=True):
        metadata = _read_run_metadata(path)
        if metadata is None:
            continue
        if strategy_filter and metadata.get("strategy") != strategy_filter:
            continue
        if market_filter and metadata.get("market") != market_filter:
            continue
        items.append(metadata)
        if len(items) >= limit_val:
            break
    return items


def _safe_mtime(path: Path) -> float:
    try:
        return float(path.stat().st_mtime)
    except OSError:
        return -1.0


def _write_screen_result_metadata(result: ScreenResult, output_path: Path) -> None:
    metadata_path = _run_metadata_path(output_path)
    source_errors = _string_list(result.source_errors)
    degradation = _string_list(result.degradation)
    post_analyzers = _string_list(result.post_analyzers)
    picks = result.picks if isinstance(result.picks, list) else []
    metadata = {
        "schema_version": 3,
        "run_id": safe_text(result.run_id) or output_path.stem,
        "strategy": safe_text(result.strategy),
        "market": (safe_text(result.market) or "cn").lower(),
        "strategy_version": safe_text(result.strategy_version),
        "strategy_category": safe_text(result.strategy_category),
        "created_at": safe_text(result.created_at),
        "picks": len(picks),
        "snapshot_count": _non_neg_int(result.snapshot_count),
        "after_filter_count": _non_neg_int(result.after_filter_count),
        "snapshot_source": safe_text(result.snapshot_source),
        "source_error_count": len(source_errors),
        "source_errors": source_errors[:_RUN_SOURCE_ERROR_SAMPLE_LIMIT],
        "degradation_count": len(degradation),
        "degradation": degradation[:_RUN_DEGRADATION_SAMPLE_LIMIT],
        "llm_ranked": safe_bool(result.llm_ranked) is True,
        "llm_coverage": finite_float(result.llm_coverage),
        "daily_enriched": safe_bool(result.daily_enriched) is True,
        "daily_enrich_count": _non_neg_int(result.daily_enrich_count),
        "daily_source_counts": _int_count_dict(result.daily_source_counts),
        "daily_quality_flag_counts": _int_count_dict(result.daily_quality_flag_counts),
        "post_analyzers": post_analyzers,
        "path": str(output_path),
        "report_path": str(output_path.with_suffix(".md")),
    }
    atomic_write_strict_json(metadata_path, metadata, indent=2)


def _run_metadata_path(run_path: Path) -> Path:
    return run_path.with_suffix(run_path.suffix + _RUN_METADATA_SUFFIX)


def _read_run_metadata(path: Path) -> dict[str, object] | None:
    metadata_path = _run_metadata_path(path)
    if metadata_path.is_file():
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            if isinstance(metadata, dict):
                return _normalize_run_metadata(metadata, path)
        except Exception:
            pass
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    return _normalize_run_metadata(data, path)


def _non_neg_int(value: object, *, default: int = 0) -> int:
    return max(safe_int(value, default=default), 0)


def _normalize_run_metadata(data: dict, path: Path) -> dict[str, object]:
    picks = data.get("picks", [])
    pick_count = len(picks) if isinstance(picks, list) else _non_neg_int(picks)
    source_errors = _string_list(data.get("source_errors", []))
    degradation = _string_list(data.get("degradation", []))
    return {
        "schema_version": safe_int(_metadata_value(data, "schema_version", 1), default=1) or 1,
        "run_id": safe_text(data.get("run_id")) or path.stem,
        "strategy": safe_text(data.get("strategy")),
        "market": (safe_text(data.get("market")) or "cn").lower(),
        "strategy_version": safe_text(data.get("strategy_version")),
        "strategy_category": safe_text(data.get("strategy_category")),
        "created_at": safe_text(data.get("created_at")),
        "picks": pick_count,
        "snapshot_count": _non_neg_int(_metadata_value(data, "snapshot_count", 0)),
        "after_filter_count": _non_neg_int(_metadata_value(data, "after_filter_count", 0)),
        "snapshot_source": safe_text(data.get("snapshot_source")),
        "source_error_count": _non_neg_int(
            _metadata_value(data, "source_error_count", len(source_errors))
        ),
        "source_errors": source_errors[:_RUN_SOURCE_ERROR_SAMPLE_LIMIT],
        "degradation_count": _non_neg_int(
            _metadata_value(data, "degradation_count", len(degradation))
        ),
        "degradation": degradation[:_RUN_DEGRADATION_SAMPLE_LIMIT],
        "llm_ranked": safe_bool(data.get("llm_ranked")) is True,
        "llm_coverage": finite_float(data.get("llm_coverage")),
        "daily_enriched": safe_bool(data.get("daily_enriched")) is True,
        "daily_enrich_count": _non_neg_int(_metadata_value(data, "daily_enrich_count", 0)),
        "daily_source_counts": _int_count_dict(data.get("daily_source_counts")),
        "daily_quality_flag_counts": _int_count_dict(data.get("daily_quality_flag_counts")),
        "post_analyzers": _string_list(data.get("post_analyzers", [])),
        "path": str(path),
        "report_path": safe_text(data.get("report_path")) or str(path.with_suffix(".md")),
    }


def _int_count_dict(value: object) -> dict[str, int]:
    if not isinstance(value, dict):
        return {}
    result: dict[str, int] = {}
    for key, count in value.items():
        name = safe_text(key)
        if not name:
            continue
        parsed = safe_int(count, default=0)
        if parsed > 0:
            result[name] = parsed
    return result


def _metadata_value(data: dict, key: str, default: object) -> object:
    value = data.get(key, default)
    return default if value is None else value


def _string_list(value: object) -> list[str]:
    if isinstance(value, (list, tuple, set)):
        return [text for item in value if (text := safe_text(item))]
    if isinstance(value, str) and value:
        return [text for item in value.split(",") if (text := safe_text(item))]
    return []


def resolve_run_path(run_ref: str | Path, *, data_dir: Path) -> Path:
    if run_ref is None or isinstance(run_ref, bool):
        raise FileNotFoundError(f"Saved run not found: {run_ref}")
    if isinstance(run_ref, Path):
        if run_ref.is_file():
            return run_ref
        raise FileNotFoundError(f"Saved run not found: {run_ref}")
    raw = safe_text(run_ref)
    if not raw:
        raise FileNotFoundError(f"Saved run not found: {run_ref}")
    is_bare = "/" not in raw and "\\" not in raw and raw not in {".", ".."}
    candidate = data_dir / "runs" / f"{raw}.json"
    # Prefer data_dir/runs/<id>.json over same-named CWD files when given a bare run ID.
    if is_bare and candidate.is_file():
        return candidate
    path = Path(raw)
    if path.is_file():
        return path
    raise FileNotFoundError(f"Saved run not found: {run_ref}")


def screen_result_to_jsonl(result: ScreenResult) -> list[str]:
    data = asdict(result)
    picks = data.pop("picks", [])
    lines = [dumps_strict_json({"type": "run", **data}, indent=None)]
    for pick in picks:
        lines.append(dumps_strict_json({"type": "pick", "run_id": result.run_id, **pick}, indent=None))
    return lines


def evaluation_result_to_jsonl(result: EvaluationResult) -> list[str]:
    data = asdict(result)
    picks = data.pop("picks", [])
    lines = [dumps_strict_json({"type": "evaluation", **data}, indent=None)]
    for pick in picks:
        lines.append(dumps_strict_json({"type": "pick_evaluation", "run_id": result.run_id, **pick}, indent=None))
    return lines


def evaluation_from_dict(data: dict) -> EvaluationResult:
    if not isinstance(data, dict):
        raise ValueError("Evaluation payload must be a JSON object.")
    pick_fields = {field.name for field in fields(PickEvaluation)}
    result_fields = {field.name for field in fields(EvaluationResult)}
    data = dict(data)
    raw_picks = data.get("picks")
    pick_items = raw_picks if isinstance(raw_picks, list) else []
    data["picks"] = [
        PickEvaluation(**{key: value for key, value in item.items() if key in pick_fields})
        for item in pick_items
        if isinstance(item, dict)
    ]
    data["market"] = (safe_text(data.get("market")) or "cn").lower()
    data["source_errors"] = _string_list(data.get("source_errors"))
    data["degradation"] = _string_list(data.get("degradation"))
    data["missing_codes"] = _string_list(data.get("missing_codes"))
    data["run_snapshot_source"] = safe_text(data.get("run_snapshot_source"))
    data["run_source_errors"] = _string_list(data.get("run_source_errors"))
    data["run_degradation"] = _string_list(data.get("run_degradation"))
    data["daily_source_counts"] = _int_count_dict(data.get("daily_source_counts"))
    data["daily_quality_flag_counts"] = _int_count_dict(data.get("daily_quality_flag_counts"))
    return EvaluationResult(**{key: value for key, value in data.items() if key in result_fields})
