# -*- coding: utf-8 -*-
"""Context assembly for LLM ranking."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path

import numpy as np
import pandas as pd

from alphasift.jsonutil import finite_float, safe_int
from alphasift.normalize import normalize_code, safe_text


def _dedupe_columns(df: pd.DataFrame) -> pd.DataFrame:
    if df.columns.has_duplicates:
        return df.loc[:, ~df.columns.duplicated(keep="first")].copy()
    return df


def _finite_series(series: pd.Series | pd.DataFrame) -> pd.Series:
    if isinstance(series, pd.DataFrame):
        series = series.iloc[:, 0]
    if pd.api.types.is_bool_dtype(series):
        return pd.Series(dtype="float64")
    if series.dtype == object:
        series = series.where(~series.map(lambda v: isinstance(v, (bool, np.bool_))))
    return (
        pd.to_numeric(series, errors="coerce")
        .replace([float("inf"), float("-inf")], float("nan"))
        .dropna()
    )


def _normalize_code(value: object) -> str:
    # Candidate rows carry structured codes; non-CN tickers must survive.
    return normalize_code(value, allow_ticker=True)


_CONTEXT_TRIM_MARKER = "[context_trimmed]"
_CANDIDATE_CONTEXT_COLUMNS = {
    "news": "新闻",
    "announcement": "公告",
    "announcements": "公告",
    "fund_flow": "资金流",
    "fundflow": "资金流",
    "quote": "行情估值",
    "summary": "摘要",
    "context": "上下文",
    "context_summary": "压缩摘要",
    "text": "文本",
    "risk": "风险",
    "catalyst": "催化",
    "source_count": "来源数",
    "source_confidence": "来源置信度",
    "source_weight_score": "来源权重分",
    "event_tags": "事件标签",
    "announcement_categories": "公告类别",
    "negative_event_flags": "负面风险",
}


@dataclass(frozen=True)
class _ContextSection:
    text: str
    kind: str
    priority: int
    min_chars: int
    weight: int
    line_aware: bool = False


def build_llm_context(
    *,
    base_context: str = "",
    context_files: list[str | Path] | None = None,
    candidate_context_files: list[str | Path] | None = None,
    candidate_context_rows: list[dict[str, object]] | None = None,
    snapshot_df: pd.DataFrame | None = None,
    candidate_df: pd.DataFrame | None = None,
    event_profile: dict[str, object] | None = None,
    max_chars: int = 4000,
    degradation: list[str] | None = None,
) -> str:
    """Build bounded context text for the LLM soft ranker."""
    sections: list[_ContextSection] = []
    cleaned_base = safe_text(base_context)
    if cleaned_base:
        sections.append(_section(
            "【人工上下文】\n" + cleaned_base,
            kind="market_context",
            priority=5,
            min_chars=80,
            weight=1,
            line_aware=True,
        ))

    file_context = _read_context_files(_normalize_paths(context_files))
    if file_context:
        sections.append(_section(
            "【上下文文件】\n" + file_context,
            kind="market_files",
            priority=5,
            min_chars=80,
            weight=1,
            line_aware=True,
        ))

    event_profile_context = summarize_event_profile(event_profile)
    if event_profile_context:
        sections.append(_section(
            event_profile_context,
            kind="event_profile",
            priority=2,
            min_chars=160,
            weight=2,
            line_aware=True,
        ))

    candidate_identity = summarize_candidate_identity(candidate_df)
    if candidate_identity:
        sections.append(_section(
            candidate_identity,
            kind="candidate_identity",
            priority=0,
            min_chars=360,
            weight=4,
            line_aware=True,
        ))

    candidate_external_context = _read_candidate_context_files(
        _normalize_paths(candidate_context_files),
        candidate_df,
    )
    if candidate_external_context:
        sections.append(_section(
            "【候选外部线索】\n" + candidate_external_context,
            kind="candidate_external_context",
            priority=1,
            min_chars=320,
            weight=4,
            line_aware=True,
        ))

    collected_candidate_context = _format_candidate_context_rows(
        candidate_context_rows or [],
        candidate_df,
    )
    if collected_candidate_context:
        sections.append(_section(
            "【候选抓取线索】\n" + collected_candidate_context,
            kind="candidate_collected_context",
            priority=1,
            min_chars=360,
            weight=4,
            line_aware=True,
        ))

    snapshot_context = summarize_snapshot_context(snapshot_df, title="全市场快照")
    if snapshot_context:
        sections.append(_section(
            snapshot_context,
            kind="market_snapshot",
            priority=4,
            min_chars=160,
            weight=2,
            line_aware=True,
        ))

    candidate_context = summarize_snapshot_context(candidate_df, title="候选池快照")
    if candidate_context:
        sections.append(_section(
            candidate_context,
            kind="candidate_snapshot",
            priority=2,
            min_chars=180,
            weight=2,
            line_aware=True,
        ))

    candidate_profile = summarize_candidate_profile(candidate_df)
    if candidate_profile:
        sections.append(_section(
            candidate_profile,
            kind="candidate_profile",
            priority=2,
            min_chars=240,
            weight=3,
            line_aware=True,
        ))

    return _join_bounded_context_sections(sections, max_chars=max_chars, degradation=degradation)


def summarize_snapshot_context(df: pd.DataFrame | None, *, title: str) -> str:
    """Summarize breadth, activity and extremes from a snapshot DataFrame."""
    if df is None or df.empty:
        return ""
    df = _dedupe_columns(df)
    if not df.index.is_unique:
        df = df.reset_index(drop=True)

    lines = [f"【{title}】", f"样本数: {len(df)}"]
    if "change_pct" in df.columns:
        change = _finite_series(df["change_pct"])
        if not change.empty:
            positive_ratio = (change > 0).mean() * 100
            lines.append(
                "涨跌分布: "
                f"上涨占比 {positive_ratio:.1f}%, "
                f"中位涨跌幅 {change.median():.2f}%, "
                f"平均涨跌幅 {change.mean():.2f}%"
            )
            extremes = _format_extremes(df, change, ascending=False)
            if extremes:
                lines.append("涨跌极值: " + extremes)
    if "amount" in df.columns:
        amount = _finite_series(df["amount"])
        if not amount.empty:
            lines.append(f"成交额中位数: {amount.median():.0f}")
    if "volume_ratio" in df.columns:
        volume_ratio = _finite_series(df["volume_ratio"])
        if not volume_ratio.empty:
            hot_ratio = (volume_ratio >= 2).mean() * 100
            lines.append(f"量比>=2占比: {hot_ratio:.1f}%")
    return "\n".join(lines)


def summarize_candidate_profile(df: pd.DataFrame | None) -> str:
    """Summarize factor conflicts and leadership inside the candidate pool."""
    if df is None or df.empty:
        return ""
    df = _dedupe_columns(df)
    if not df.index.is_unique:
        df = df.reset_index(drop=True)

    lines = ["【候选池结构】"]
    factor_cols = {
        "价值": "factor_value_score",
        "流动性": "factor_liquidity_score",
        "动量": "factor_momentum_score",
        "反转": "factor_reversal_score",
        "活跃度": "factor_activity_score",
        "稳定性": "factor_stability_score",
        "市值容量": "factor_size_score",
        "主题热度": "factor_theme_heat_score",
    }
    available = {label: col for label, col in factor_cols.items() if col in df.columns}
    if available:
        averages = []
        for label, col in available.items():
            series = _finite_series(df[col])
            if not series.empty:
                averages.append(f"{label}{series.mean():.1f}")
        if averages:
            lines.append("因子均值: " + "，".join(averages))

        leaders = []
        columns = [col for col in ("code", "name") if col in df.columns]
        for label, col in available.items():
            series = _finite_series(df[col])
            if series.empty or not columns:
                continue
            pos = int(series.argmax())
            idx = series.index[pos]
            val = float(series.iloc[pos])
            row = _first_row_at(df, idx)
            code = _safe_context_value(row.get("code"), max_len=24)
            name = _safe_context_value(row.get("name"), max_len=40)
            leaders.append(f"{label}:{code}{name}({val:.1f})")
        if leaders:
            lines.append("因子领先: " + "，".join(leaders[:8]))

    if "screen_score" in df.columns:
        screen_score = _finite_series(df["screen_score"])
        if not screen_score.empty:
            lines.append(
                f"主评分分布: 最高{screen_score.max():.1f}，"
                f"中位{screen_score.median():.1f}，最低{screen_score.min():.1f}"
            )

    industry_summary = _summarize_label_distribution(df, "industry")
    if industry_summary:
        lines.append("行业分布: " + industry_summary)
    concept_summary = _summarize_label_distribution(df, "concepts")
    if concept_summary:
        lines.append("概念线索: " + concept_summary)
    heat_summary = _summarize_board_heat(df)
    if heat_summary:
        lines.append("板块/主题热度: " + heat_summary)

    return "\n".join(lines) if len(lines) > 1 else ""


def summarize_candidate_identity(df: pd.DataFrame | None, *, limit: int = 30) -> str:
    """Summarize top candidate identities and key ranking fields."""
    if df is None or df.empty or not ({"code", "代码"} & set(df.columns)):
        return ""

    df = _dedupe_columns(df)
    limit_n = max(safe_int(limit, default=30), 1)
    lines = ["【候选身份】"]
    for _, row in df.head(limit_n).iterrows():
        code = _normalize_code(row.get("code", row.get("代码", "")))
        if not code:
            continue
        name = _first_clean_value(row, "name", "名称", "股票名称", max_len=40)
        fields = []
        score = _safe_context_value(row.get("screen_score"), max_len=24)
        if score:
            fields.append(f"screen_score={score}")
        industry = _first_clean_value(row, "industry", "行业", max_len=40)
        if industry:
            fields.append(f"industry={industry}")
        concepts = _first_clean_value(row, "concepts", "概念", max_len=80)
        if concepts:
            fields.append(f"concepts={concepts}")
        heat = _safe_context_value(row.get("board_heat_score"), max_len=24)
        if heat:
            fields.append(f"board_heat_score={heat}")
        suffix = ": " + ", ".join(fields) if fields else ""
        lines.append(f"- {code} {name}{suffix}")
    if len(df) > limit_n:
        lines.append(f"...[candidate_identity_omitted:{len(df) - limit_n}]")
    return "\n".join(lines) if len(lines) > 1 else ""


def summarize_event_profile(event_profile: dict[str, object] | None) -> str:
    """Summarize strategy-level event preferences for the LLM."""
    if not isinstance(event_profile, dict) or not event_profile:
        return ""
    lines = ["【策略事件偏好】"]
    field_labels = {
        "preferred_event_tags": "偏好事件标签",
        "avoided_event_tags": "规避事件标签",
        "preferred_announcement_categories": "偏好公告类别",
        "avoided_announcement_categories": "规避公告类别",
        "notes": "事件备注",
    }
    for field, label in field_labels.items():
        value = _format_profile_value(event_profile.get(field))
        if value:
            lines.append(f"{label}: {value}")
    source_weights = event_profile.get("source_weights")
    if isinstance(source_weights, dict) and source_weights:
        items = []
        for source, weight in source_weights.items():
            text = _safe_context_value(source, max_len=40)
            if not text:
                continue
            parsed_w = finite_float(weight)
            if parsed_w is not None:
                items.append(f"{text}={parsed_w:.2f}")
        if items:
            lines.append("来源权重: " + "，".join(items))
    return "\n".join(lines) if len(lines) > 1 else ""


def _read_context_files(paths: list[str | Path]) -> str:
    chunks: list[str] = []
    for path_like in paths:
        path = Path(path_like)
        if not path.is_file():
            raise FileNotFoundError(f"Context file not found: {path}")
        text = path.read_text(encoding="utf-8").strip()
        if text:
            chunks.append(f"# {path.name}\n{text}")
    return "\n\n".join(chunks)


def _read_candidate_context_files(
    paths: list[str | Path],
    candidate_df: pd.DataFrame | None,
) -> str:
    if (
        not paths
        or candidate_df is None
        or candidate_df.empty
        or not ({"code", "代码"} & set(candidate_df.columns))
    ):
        return ""

    candidate_names, candidate_order = _candidate_maps(candidate_df)
    candidate_codes = set(candidate_names)
    chunks: list[tuple[int, int, str]] = []
    row_position = 0
    for path_like in paths:
        path = Path(path_like)
        if not path.is_file():
            raise FileNotFoundError(f"Candidate context file not found: {path}")
        rows = _load_candidate_context_rows(path)
        for row in rows:
            code = _normalize_code(row.get("code", row.get("代码", "")))
            item = _format_candidate_context_row(row, candidate_codes, candidate_names)
            if item:
                chunks.append((candidate_order.get(code, len(candidate_order)), row_position, item))
            row_position += 1
    return "\n".join(item for _, _, item in sorted(chunks))


def _format_candidate_context_rows(
    rows: list[dict[str, object]],
    candidate_df: pd.DataFrame | None,
) -> str:
    if (
        not isinstance(rows, (list, tuple))
        or not rows
        or candidate_df is None
        or candidate_df.empty
        or not ({"code", "代码"} & set(candidate_df.columns))
    ):
        return ""
    candidate_names, candidate_order = _candidate_maps(candidate_df)
    candidate_codes = set(candidate_names)
    chunks = []
    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        code = _normalize_code(row.get("code", row.get("代码", "")))
        item = _format_candidate_context_row(row, candidate_codes, candidate_names)
        if item:
            chunks.append((candidate_order.get(code, len(candidate_order)), idx, item))
    return "\n".join(item for _, _, item in sorted(chunks))


def _candidate_maps(candidate_df: pd.DataFrame) -> tuple[dict[str, str], dict[str, int]]:
    candidate_df = _dedupe_columns(candidate_df)
    candidate_names: dict[str, str] = {}
    candidate_order: dict[str, int] = {}
    for idx, (_, row) in enumerate(candidate_df.iterrows()):
        code = _normalize_code(row.get("code", row.get("代码", "")))
        if not code:
            continue
        candidate_names[code] = _safe_context_value(
            row.get("name") if "name" in row else row.get("名称"),
            max_len=40,
        )
        candidate_order.setdefault(code, idx)
    return candidate_names, candidate_order


def _format_candidate_context_row(
    row: dict[str, object],
    candidate_codes: set[str],
    candidate_names: dict[str, str],
) -> str:
    code = _normalize_code(row.get("code", row.get("代码", "")))
    if code not in candidate_codes:
        return ""
    fields = []
    for column, label in _CANDIDATE_CONTEXT_COLUMNS.items():
        value = _safe_context_value(row.get(column))
        if value:
            fields.append(f"{label}:{value}")
    if not fields:
        return ""
    name = _first_clean_value(row, "name", "名称") or candidate_names.get(code, "")
    return f"- {code} {name}: " + "；".join(fields)


def _load_candidate_context_rows(path: Path) -> list[dict[str, object]]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path, dtype=str).fillna("").to_dict(orient="records")
    if suffix == ".jsonl":
        rows = []
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                item = json.loads(line)
                if isinstance(item, dict):
                    rows.append(item)
        return rows
    if suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
        if isinstance(data, dict):
            items = data.get("items") or data.get("data")
            if isinstance(items, list):
                return [item for item in items if isinstance(item, dict)]
            rows = []
            for code, value in data.items():
                if isinstance(value, dict):
                    rows.append({"code": code, **value})
                elif isinstance(value, str):
                    rows.append({"code": code, "text": value})
            return rows
    raise ValueError(f"Unsupported candidate context file format: {path}")


_EMPTY_CONTEXT_TOKENS = frozenset(
    {"nan", "none", "<na>", "na", "n/a", "null", "inf", "-inf", "+inf", "infinity", "-infinity", "+infinity", "nat"}
)


def _normalize_paths(paths: list[str | Path] | str | Path | None) -> list[str | Path]:
    if paths is None or isinstance(paths, (bool, dict)):
        return []
    if isinstance(paths, Path):
        return [paths] if str(paths).strip() else []
    if isinstance(paths, str):
        cleaned = safe_text(paths)
        return [cleaned] if cleaned else []
    if not isinstance(paths, (list, tuple, set)):
        return []
    out: list[str | Path] = []
    for item in paths:
        if isinstance(item, Path):
            if str(item).strip():
                out.append(item)
        elif isinstance(item, str):
            cleaned = safe_text(item)
            if cleaned:
                out.append(cleaned)
    return out


def _first_clean_value(row: object, *keys: str, max_len: int = 280) -> str:
    for key in keys:
        val = row.get(key) if hasattr(row, "get") else None
        cleaned = _safe_context_value(val, max_len=max_len)
        if cleaned:
            return cleaned
    return ""


def _safe_context_value(value: object, *, max_len: int = 280) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and finite_float(value) is None:
        return ""
    if isinstance(value, (list, tuple)):
        items = [cleaned for item in value if (cleaned := _safe_context_value(item, max_len=max_len))]
        text = ",".join(items)
    else:
        text = str(value).strip()
    if not text or text.lower() in _EMPTY_CONTEXT_TOKENS:
        return ""
    return text[:max_len]


def _format_profile_value(value: object) -> str:
    if isinstance(value, list):
        return "，".join(
            item
            for item in (_safe_context_value(raw, max_len=80) for raw in value)
            if item
        )
    return _safe_context_value(value, max_len=280)


def _section(
    text: str,
    *,
    kind: str,
    priority: int,
    min_chars: int,
    weight: int,
    line_aware: bool = False,
) -> _ContextSection:
    return _ContextSection(
        text=text.strip(),
        kind=kind,
        priority=priority,
        min_chars=max(safe_int(min_chars, default=0), 0),
        weight=max(safe_int(weight, default=1), 1),
        line_aware=line_aware,
    )


def _join_bounded_context_sections(
    sections: list[_ContextSection],
    *,
    max_chars: int,
    degradation: list[str] | None,
) -> str:
    effective_max = (
        4000
        if isinstance(max_chars, bool) or finite_float(max_chars) is None
        else max(safe_int(max_chars, default=4000), 0)
    )
    if effective_max <= 0:
        return ""
    sections = [section for section in sections if section.text.strip()]
    combined = "\n\n".join(section.text for section in sections).strip()
    if not combined:
        return ""
    if len(combined) <= effective_max:
        return combined

    marker_line = f"【上下文降级】{_CONTEXT_TRIM_MARKER} low-priority context trimmed."
    budget = max(effective_max - len(marker_line) - 2, 0)
    if budget <= 0:
        return marker_line[:effective_max]

    allocations = _allocate_section_budgets(sections, budget)
    chunks: list[str] = []
    trimmed_kinds: list[str] = []
    for section, limit in zip(sections, allocations, strict=False):
        trimmed = _trim_section(section, limit)
        if trimmed:
            chunks.append(trimmed)
        if len(trimmed) < len(section.text):
            trimmed_kinds.append(section.kind)

    result = "\n\n".join(chunks).strip()
    if trimmed_kinds:
        trimmed_labels = ",".join(dict.fromkeys(trimmed_kinds))
        marker_line = (
            f"【上下文降级】{_CONTEXT_TRIM_MARKER} "
            f"trimmed={trimmed_labels}"
        )
        result = _append_marker_within_limit(result, marker_line, max_chars=effective_max)
        if degradation is not None:
            degradation.append(f"LLM context truncated: trimmed={trimmed_labels}")
    return result[:effective_max]


def _allocate_section_budgets(sections: list[_ContextSection], budget: int) -> list[int]:
    separator_budget = max(len(sections) - 1, 0) * 2
    body_budget = max(budget - separator_budget, 0)
    minimums = [min(len(section.text), section.min_chars) for section in sections]
    minimum_total = sum(minimums)
    if minimum_total > body_budget:
        return _priority_floor_allocations(sections, body_budget)

    allocations = list(minimums)
    remaining = body_budget - minimum_total
    while remaining > 0:
        expandable = [
            idx
            for idx, section in enumerate(sections)
            if allocations[idx] < len(section.text)
        ]
        if not expandable:
            break
        total_weight = sum(sections[idx].weight for idx in expandable)
        progressed = False
        for idx in expandable:
            section = sections[idx]
            extra = len(section.text) - allocations[idx]
            share = max(1, int(remaining * section.weight / max(total_weight, 1)))
            take = min(extra, share, remaining)
            if take <= 0:
                continue
            allocations[idx] += take
            remaining -= take
            progressed = True
            if remaining <= 0:
                break
        if not progressed:
            break
    return allocations


def _priority_floor_allocations(sections: list[_ContextSection], budget: int) -> list[int]:
    allocations = [0] * len(sections)
    remaining = max(int(budget), 0)
    for idx in sorted(range(len(sections)), key=lambda item: sections[item].priority):
        if remaining <= 0:
            break
        section = sections[idx]
        floor = min(len(section.text), max(section.min_chars, 80))
        take = min(floor, remaining)
        allocations[idx] = take
        remaining -= take
    return allocations


def _trim_section(section: _ContextSection, limit: int) -> str:
    if limit <= 0:
        return ""
    text = section.text
    if len(text) <= limit:
        return text

    marker = f"\n...{_CONTEXT_TRIM_MARKER}:{section.kind}"
    if limit <= len(marker) + 8:
        return text[:limit].rstrip()
    content_limit = limit - len(marker)
    if not section.line_aware:
        return text[:content_limit].rstrip() + marker

    kept: list[str] = []
    for line in text.splitlines():
        candidate = "\n".join([*kept, line]).rstrip() + marker
        if len(candidate) > limit:
            prefix = "\n".join(kept).rstrip()
            separator = "\n" if prefix else ""
            remaining = limit - len(prefix) - len(separator) - len(marker)
            if remaining > 8:
                kept.append(line[:remaining].rstrip())
            break
        kept.append(line)
    if not kept:
        return text[:content_limit].rstrip() + marker
    return "\n".join(kept).rstrip() + marker


def _append_marker_within_limit(text: str, marker: str, *, max_chars: int) -> str:
    if not text:
        return marker[:max_chars]
    candidate = f"{text}\n{marker}"
    if len(candidate) <= max_chars:
        return candidate
    keep = max(max_chars - len(marker) - 1, 0)
    if keep <= 0:
        return marker[:max_chars]
    return text[:keep].rstrip() + "\n" + marker


def _first_row_at(df: pd.DataFrame, idx: object) -> pd.Series:
    row = df.loc[idx]
    return row.iloc[0] if isinstance(row, pd.DataFrame) else row


def _format_extremes(df: pd.DataFrame, change: pd.Series, *, ascending: bool) -> str:
    columns = [col for col in ("code", "name") if col in df.columns]
    if not columns:
        return ""
    ordered = change.sort_values(ascending=ascending).head(3)
    items = []
    seen_pos: set[int] = set()
    for pos, (idx, pct_val) in enumerate(zip(ordered.index, ordered.to_numpy(), strict=False)):
        val = finite_float(pct_val)
        if val is None or pos in seen_pos:
            continue
        seen_pos.add(pos)
        row = _first_row_at(df, idx)
        code = _safe_context_value(row.get("code"), max_len=24)
        name = _safe_context_value(row.get("name"), max_len=40)
        items.append(f"{code}{name}({val:.2f}%)")
    return ", ".join(items)


def _summarize_label_distribution(df: pd.DataFrame, column: str) -> str:
    if column not in df.columns:
        return ""
    labels: list[str] = []
    for raw in df[column].dropna().astype(str):
        for item in raw.replace("，", ",").replace("、", ",").split(","):
            label = item.strip()
            if label and label.lower() not in (_EMPTY_CONTEXT_TOKENS | {"-"}):
                labels.append(label)
    if not labels:
        return ""
    counts = pd.Series(labels).value_counts().head(6)
    return "，".join(f"{label}{count}" for label, count in counts.items())


def _summarize_board_heat(df: pd.DataFrame, *, limit: int = 5) -> str:
    if "board_heat_score" not in df.columns:
        return ""
    values = _finite_series(df["board_heat_score"])
    if values.empty:
        return ""
    limit_n = max(safe_int(limit, default=5), 1)
    items = []
    top_series = values.sort_values(ascending=False).head(limit_n)
    for idx, heat_val in zip(top_series.index, top_series.to_numpy(), strict=False):
        row = _first_row_at(df, idx)
        code = _safe_context_value(row.get("code"), max_len=24)
        name = _safe_context_value(row.get("name"), max_len=40)
        label = _safe_context_value(row.get("board_heat_summary"), max_len=60) or _safe_context_value(
            row.get("industry"), max_len=60
        )
        trend = _safe_context_value(row.get("board_heat_trend_score"), max_len=20)
        persistence = _safe_context_value(row.get("board_heat_persistence_score"), max_len=20)
        cooling = _safe_context_value(row.get("board_heat_cooling_score"), max_len=20)
        state = _safe_context_value(row.get("board_heat_state"), max_len=20)
        trend_text = f",trend={trend}" if trend else ""
        persistence_text = f",persist={persistence}" if persistence else ""
        cooling_text = f",cooling={cooling}" if cooling else ""
        state_text = f",state={state}" if state else ""
        items.append(
            f"{code}{name}:{float(heat_val):.1f}"
            f"{trend_text}{persistence_text}{cooling_text}{state_text}({label[:60]})"
        )
    return "，".join(items)
