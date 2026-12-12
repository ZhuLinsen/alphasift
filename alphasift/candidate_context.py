# -*- coding: utf-8 -*-
"""Optional Top-K candidate news, announcement and fund-flow context."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
import inspect
import json
import math
from pathlib import Path
import re
import threading
import time

import pandas as pd
import requests

from alphasift.jsonutil import atomic_write_strict_json, finite_float, safe_int
from alphasift.market_news import _redact_text
from alphasift.source_guard import call_with_timeout
from alphasift.tushare_flow import fallback_fund_flow

_NEGATIVE_EVENT_KEYWORDS = {
    "减持": ("减持", "拟减持", "被动减持"),
    "监管": ("处罚", "立案", "监管函", "问询函", "警示函", "调查"),
    "业绩压力": ("预亏", "亏损", "业绩下滑", "业绩减少", "净利润下降"),
    "财务风险": (
        "债务违约",
        "债务逾期",
        "逾期",
        "违约",
        "债务危机",
        "债务纠纷",
        "重大债务",
        "资不抵债",
        "资金链断裂",
        "无法清偿",
        "商誉减值",
        "资产减值",
    ),
    "退市风险": ("退市", "终止上市", "风险警示"),
    "诉讼风险": ("诉讼", "涉诉", "仲裁"),
    "质押冻结": ("冻结", "质押"),
}
_ITEM_SPLIT_RE = re.compile(r"\s*\|\s*|[；。\n]+")
_NEGATION_REDUCTION_RE = re.compile(
    r"(?:承诺|决定|同意|提前)?(?:不|未|无|终止|取消|放弃)减持|提前终止减持(?:计划)?|减持时间届满且未减持"
)
_NEGATION_REGULATOR_RE = re.compile(
    r"不予处罚|免于处罚|未被立案|无监管处罚|不存在(?:被)?处罚|解除警示"
)
_NEGATION_EARNINGS_RE = re.compile(
    r"(?:不存在|无)(?:业绩下滑|亏损)|同比减亏|亏损收窄|扭亏为盈"
)
_BENIGN_FINANCE_RE = re.compile(
    r"(?:非金融企业)?债务融资工具|发行(?:公司|科技)?债券|科技创新债券|偿还债务|债务豁免|可转债"
)
_ROUTINE_IMPAIRMENT_RE = re.compile(r"计提(?:各项|信用|资产|信用及资产)?减值准备")
_SEVERE_IMPAIRMENT_CUES = ("商誉减值", "大额", "巨额", "预亏", "亏损", "净利润下降", "重大", "大幅")
_ST_SYMBOL_RE = re.compile(r"(?<![A-Za-z0-9])\*?ST(?![A-Za-z0-9])")
_NEGATION_DELIST_RE = re.compile(
    r"撤销(?:退市|其他)?风险警示|不存在退市风险|不触发退市|申请摘帽"
)
_NEGATION_PLEDGE_RE = re.compile(
    r"(?:部分|全部)?(?:股份|股权)?(?:解除|解押)(?:部分|全部)?(?:股份|股权)?(?:质押|冻结)"
    r"|(?:质押|冻结)(?:已)?解除|(?:银行)?账户(?:解除|解冻)|质押展期|已解押"
)
_NEGATION_LITIGATION_RE = re.compile(
    r"(?:诉讼|涉诉|仲裁)(?:事项)?(?:进展)?[^，；|]{0,12}(?:胜诉|撤诉|结案|和解|终结|驳回)"
    r"|(?:撤诉|胜诉|终结(?:执行)?|达成和解)[^，；|]{0,12}(?:诉讼|涉诉|仲裁)"
    r"|(?:不涉及|无|不存在)(?:重大)?(?:诉讼|涉诉|仲裁)"
)
_POSITIVE_EVENT_KEYWORDS = {
    "回购增持": ("回购", "增持"),
    "订单经营": ("中标", "合同", "订单", "定点", "合作"),
    "业绩改善": ("预增", "扭亏", "增长", "净利润增长"),
    "股东回报": ("分红", "派息"),
    "激励": ("股权激励", "员工持股"),
}
_ANNOUNCEMENT_CATEGORY_KEYWORDS = {
    "业绩": ("业绩", "利润", "营收", "预增", "预亏", "扭亏", "年报", "季报"),
    "回购增持": ("回购", "增持"),
    "减持": ("减持", "被动减持"),
    "监管问询": ("监管函", "问询函", "警示函", "立案", "调查", "处罚"),
    "重大合同": ("中标", "合同", "订单", "定点", "合作协议"),
    "分红融资": ("分红", "派息", "配股", "定增", "可转债", "融资"),
    "诉讼担保": ("诉讼", "仲裁", "担保", "冻结", "质押"),
    "股权激励": ("股权激励", "员工持股"),
}
_SOURCE_WEIGHTS = {
    "announcement": 1.0,
    "quote": 0.85,
    "news": 0.65,
    "fund_flow": 0.75,
}
_DEFAULT_MAX_WORKERS = 6
_PROVIDER_COOLDOWN_SEC = 300.0
_CN_TIMEZONE = timezone(timedelta(hours=8))
# Bound lock storage while serializing cache fills for the same stock in this process.
_CACHE_LOCKS = tuple(threading.Lock() for _ in range(64))
_RATE_LIMIT_ERROR_MARKERS = (
    "限流",
    "断开了连接",
    "remotedisconnected",
    "connection aborted",
    "connection reset",
    "too many requests",
    "429",
)
_PROVIDER_COOLDOWN_UNTIL: dict[str, float] = {}
_PROVIDER_COOLDOWN_LOCK = threading.Lock()
_FUND_FLOW_CALL_LOCK = threading.Lock()
_FUND_FLOW_COOLDOWN_SENTINEL = "fund_flow: skipped (provider cooldown active)"


def reset_provider_cooldowns() -> None:
    """Clear in-process provider rate-limit cooldown state (useful in tests)."""
    with _PROVIDER_COOLDOWN_LOCK:
        _PROVIDER_COOLDOWN_UNTIL.clear()


def _is_rate_limit_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(marker in msg for marker in _RATE_LIMIT_ERROR_MARKERS)


def _provider_in_cooldown(provider: str, *, now: float | None = None) -> bool:
    current = time.monotonic() if now is None else now
    with _PROVIDER_COOLDOWN_LOCK:
        until = _PROVIDER_COOLDOWN_UNTIL.get(provider, 0.0)
        if until > current:
            return True
        if provider in _PROVIDER_COOLDOWN_UNTIL:
            _PROVIDER_COOLDOWN_UNTIL.pop(provider, None)
        return False


def _trip_provider_cooldown(
    provider: str,
    *,
    cooldown_sec: float = _PROVIDER_COOLDOWN_SEC,
    now: float | None = None,
) -> None:
    parsed_now = finite_float(now)
    current = time.monotonic() if parsed_now is None else parsed_now
    parsed_cooldown = finite_float(cooldown_sec)
    cooldown = (
        max(parsed_cooldown, 0.0)
        if parsed_cooldown is not None
        else max(float(_PROVIDER_COOLDOWN_SEC), 0.0)
    )
    until = current + cooldown
    with _PROVIDER_COOLDOWN_LOCK:
        existing = finite_float(_PROVIDER_COOLDOWN_UNTIL.get(provider, 0.0))
        _PROVIDER_COOLDOWN_UNTIL[provider] = max(existing if existing is not None else 0.0, until)


def _format_provider_error(exc: Exception, *, max_len: int = 120) -> str:
    return _compress_text(_redact_text(str(exc)), max_len=max_len) or type(exc).__name__


def collect_candidate_context(
    candidate_df: pd.DataFrame,
    *,
    max_rows: int = 8,
    providers: list[str] | None = None,
    news_limit: int = 3,
    announcement_limit: int = 3,
    cache_dir: str | Path | None = None,
    cache_ttl_hours: int = 24,
    source_weights: dict[str, float] | None = None,
    trade_date: str | None = None,
) -> tuple[list[dict[str, object]], list[str]]:
    """Collect candidate-level context rows keyed by stock code.

    The function is optional and best-effort. It should never decide
    eligibility; it only supplies LLM research material for already shortlisted
    candidates. A verified session date also pins fund flow when the snapshot
    has no date of its own, and must agree with any per-stock date.
    """
    eff_max_rows = safe_int(max_rows, default=8)
    if candidate_df is None or candidate_df.empty or "code" not in candidate_df.columns or eff_max_rows <= 0:
        return [], []

    eff_news_limit = max(safe_int(news_limit, default=3), 1)
    eff_announcement_limit = max(safe_int(announcement_limit, default=3), 1)
    eff_ttl_hours = max(safe_int(cache_ttl_hours, default=24), 0)
    providers = _normalize_providers(providers or [])
    if not providers:
        return [], []
    tasks: list[dict[str, str]] = []
    for _, candidate in candidate_df.head(eff_max_rows).iterrows():
        code = _normalize_code(candidate.get("code", ""))
        if not code or code == "000000":
            continue
        tasks.append(
            {
                "code": code,
                "name": _safe_text(candidate.get("name", ""), max_len=120),
                "quote_date": _candidate_date(candidate, candidate_df),
                "trade_date": _safe_text(trade_date),
            }
        )

    if not tasks:
        return [], []

    results: list[tuple[dict[str, object] | None, list[str]] | None] = [None] * len(tasks)
    max_workers = min(_DEFAULT_MAX_WORKERS, len(tasks))
    if max_workers <= 1:
        for index, task in enumerate(tasks):
            results[index] = _collect_candidate_context_row(
                task,
                providers=providers,
                news_limit=eff_news_limit,
                announcement_limit=eff_announcement_limit,
                cache_dir=cache_dir,
                cache_ttl_hours=eff_ttl_hours,
                source_weights=source_weights,
            )
    else:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_index = {
                executor.submit(
                    _collect_candidate_context_row,
                    task,
                    providers=providers,
                    news_limit=eff_news_limit,
                    announcement_limit=eff_announcement_limit,
                    cache_dir=cache_dir,
                    cache_ttl_hours=eff_ttl_hours,
                    source_weights=source_weights,
                ): index
                for index, task in enumerate(tasks)
            }
            for future in as_completed(future_to_index):
                index = future_to_index[future]
                try:
                    results[index] = future.result()
                except Exception as exc:
                    results[index] = (None, [f"{tasks[index]['code']} context: {_format_provider_error(exc)}"])

    rows: list[dict[str, object]] = []
    raw_errors: list[str] = []
    for result in results:
        if result is None:
            continue
        row, row_errors = result
        raw_errors.extend(row_errors)
        if row is not None:
            rows.append(row)

    errors: list[str] = []
    cooldown_skipped = 0
    for err in raw_errors:
        if _FUND_FLOW_COOLDOWN_SENTINEL in err:
            cooldown_skipped += 1
            continue
        errors.append(err)
    if cooldown_skipped:
        errors.append(f"fund_flow: provider cooldown active (skipped {cooldown_skipped} candidates)")
    return rows, errors


def _candidate_date(candidate: pd.Series, df: pd.DataFrame) -> str:
    for field in ("trade_date", "MAX_TRADE_DATE", "quote_date", "date", "日期"):
        if field in candidate:
            return _row_text_value(candidate, field) or "unknown"
    return _safe_text(df.attrs.get("quote_date")) or _safe_text(df.attrs.get("trade_date"))


def _fetch_source(provider: str, code: str, name: str, limit: int) -> str:
    if provider == "news":
        if "name" in inspect.signature(fetch_stock_news_summary).parameters:
            return fetch_stock_news_summary(code, limit=limit, name=name)
        return fetch_stock_news_summary(code, limit=limit)
    if provider == "announcement":
        return fetch_stock_announcement_summary(code, limit=limit)
    if provider == "quote":
        return fetch_stock_quote_summary(code)
    if provider != "fund_flow":
        raise ValueError("Unknown context provider")
    return call_with_timeout(
        fetch_stock_fund_flow_summary, code, timeout_sec=6.0, label="fund_flow",
    )


def _matches_flow_date(text: str, quote_date: str) -> bool:
    if not quote_date:
        return True
    stamp = re.search(r"日期=(\d{4}-?\d{2}-?\d{2})", text)
    return bool(stamp and stamp.group(1).replace("-", "") == quote_date[:10].replace("-", ""))


def _candidate_source(
    candidate: dict[str, str], provider: str, limit: int, cache_path: Path | None,
    ttl_hours: int, legacy: dict[str, object], errors: list[str],
) -> tuple[str, str]:
    code = candidate["code"]
    quote_date = (candidate["trade_date"] or candidate["quote_date"]) if provider == "fund_flow" else ""
    cached = _read_cache(cache_path, ttl_hours)
    if cached:
        status, value = cached.get("status"), cached.get("text")
        if status == "ok" and isinstance(value, str) and value and _matches_flow_date(value, quote_date):
            return value, "ok"
        if status in ("error", "empty"):
            if status == "error":
                if provider == "fund_flow" and _provider_in_cooldown(provider):
                    errors.append(f"{code} {_FUND_FLOW_COOLDOWN_SENTINEL}")
                    return "", "cooldown"
                errors.append(f"{code} {provider}: cached error (retry deferred)")
            return "", status
    previous = legacy.get(provider)
    if isinstance(previous, str) and previous.strip() and _matches_flow_date(previous, quote_date):
        return previous, "ok"

    with _FUND_FLOW_CALL_LOCK if provider == "fund_flow" else nullcontext():
        if provider == "fund_flow" and _provider_in_cooldown(provider):
            errors.append(f"{code} {_FUND_FLOW_COOLDOWN_SENTINEL}")
            return "", "cooldown"
        try:
            value = _fetch_source(provider, code, candidate["name"], limit)
            if value and not _matches_flow_date(value, quote_date):
                raise ValueError("date mismatch")
            status = "ok" if value else "empty"
        except Exception as exc:
            if provider == "fund_flow" and (isinstance(exc, TimeoutError) or _is_rate_limit_error(exc)):
                _trip_provider_cooldown(provider)
            errors.append(f"{code} {provider}: {_format_provider_error(exc)}")
            value, status = "", "error"
    if cache_path is not None:
        try:
            atomic_write_strict_json(cache_path, {
                "cached_at": _cn_now().isoformat(), "status": status, "text": value,
            })
        except Exception as exc:
            errors.append(f"{code} cache: {_format_provider_error(exc)}")
    return value, status


def _collect_candidate_context_row(
    candidate: dict[str, str],
    *,
    providers: list[str],
    news_limit: int,
    announcement_limit: int,
    cache_dir: str | Path | None,
    cache_ttl_hours: int,
    source_weights: dict[str, float] | None,
) -> tuple[dict[str, object] | None, list[str]]:
    code = candidate["code"]
    errors: list[str] = []
    limits = {"news": news_limit, "announcement": announcement_limit}
    row: dict[str, object] = {"code": code, "name": candidate.get("name", "")}
    statuses: dict[str, str] = {}
    try:
        base = _cache_path(cache_dir, code, providers) if cache_ttl_hours > 0 else None
        with _CACHE_LOCKS[int(code) % len(_CACHE_LOCKS)] if base else nullcontext():
            # Read pre-upgrade rows only for the original default limits. Rebuild
            # derived fields from the actual source texts and this strategy's weights.
            legacy = {}
            if base and all(limits.get(src, 3) == 3 for src in providers):
                old_row = (_read_cache(base, cache_ttl_hours) or {}).get("row")
                if isinstance(old_row, dict) and _normalize_code(old_row.get("code")) == code:
                    legacy = old_row
            for provider in providers:
                if provider not in _SOURCE_WEIGHTS:
                    continue
                if (
                    provider == "fund_flow" and candidate["trade_date"] and candidate["quote_date"]
                    and candidate["trade_date"][:10].replace("-", "") != candidate["quote_date"][:10].replace("-", "")
                ):
                    # Do not contaminate another session's cache or try a fallback for a stale stock.
                    errors.append(f"{code} fund_flow: snapshot date mismatch")
                    statuses[provider] = "error"
                    continue
                limit = limits.get(provider, 0)
                path = base.parent / "sources" / f"{code}_{provider}_{limit}.json" if base else None
                text, status = _candidate_source(
                    candidate, provider, limit, path, cache_ttl_hours, legacy, errors,
                )
                if provider == "fund_flow" and not text:
                    try:
                        text = fallback_fund_flow(code, candidate["trade_date"] or candidate["quote_date"], _cn_now())
                    except Exception:
                        # Keep valid news/filings even if the optional provider is unavailable.
                        errors.append(f"{code} fund_flow: Tushare fallback unavailable")
                    if text:
                        status = "fallback"
                statuses[provider] = status
                if text:
                    row[provider] = text
        successful_sources = _successful_sources_from_row(row)
        if not successful_sources:
            return None, errors
        row["source_count"] = len(successful_sources)
        row["source_status"] = statuses
        _ensure_context_row_enrichment(
            row, requested_sources=providers, successful_sources=successful_sources,
            source_weights=source_weights,
        )
        return row, errors
    except Exception as exc:
        return None, [*errors, f"{code} context: {_format_provider_error(exc)}"]


def _fetch_stock_news_search_fallback(code: str, *, limit: int = 3, name: str = "") -> str:
    norm_code = str(code).zfill(6)
    eff_limit = max(safe_int(limit, default=3), 1)
    clean_name = _safe_text(name, max_len=120)
    query = f'"{clean_name}" {norm_code} 股票 最新新闻' if clean_name else f"{norm_code} 股票 最新新闻 公告"
    try:
        from alphasift.market_news import search_stock_news_via_web

        items = search_stock_news_via_web(query, limit=max(eff_limit * 2, 4))
    except Exception:  # noqa: BLE001
        return ""
    cur_year = datetime.now().year
    stale_years = tuple(f"{y}年" for y in range(2020, cur_year))
    lines: list[str] = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        title = _safe_text(item.get("title"), max_len=240)
        if not title:
            continue
        # Reject index/quote-page SEO boilerplate (e.g. 上证指数 000001 or stale historical snapshots)
        if ("实时行情" in title and "股价" in title) or ("上证指数" in title and "银行" in clean_name):
            continue
        if any(sy in title for sy in stale_years):
            continue
        published_at = _safe_text(item.get("published_at"), max_len=40)
        source = _safe_text(item.get("source"), max_len=60)
        line = " ".join(x for x in (published_at, source, title) if x)
        if line:
            lines.append(line)
        if len(lines) >= eff_limit:
            break
    return _compress_text(" | ".join(_dedupe(lines)), max_len=520)


def fetch_stock_news_summary(code: str, *, limit: int = 3, name: str = "") -> str:
    norm_code = str(code).zfill(6)
    eff_limit = max(safe_int(limit, default=3), 1)
    clean_name = _safe_text(name, max_len=120)
    items: list[str] = []
    try:
        import akshare as ak

        df = call_with_timeout(
            ak.stock_news_em,
            symbol=norm_code,
            timeout_sec=4.0,
            label=f"stock_news_em:{norm_code}",
        )
        if df is not None and not df.empty:
            for _, row in df.head(eff_limit).iterrows():
                title = _first_value(row, ["新闻标题", "标题", "title"])
                published_at = _first_value(row, ["发布时间", "时间", "date"])
                source = _first_value(row, ["文章来源", "来源", "source"])
                text = " ".join(item for item in [published_at, source, title] if item)
                if text:
                    items.append(text)
    except Exception:  # noqa: BLE001
        items = []

    if not items:
        fallback = _fetch_stock_news_search_fallback(norm_code, limit=eff_limit, name=clean_name)
        if fallback:
            return fallback
        return ""
    return _compress_text(" | ".join(_dedupe(items)), max_len=520)


def fetch_stock_announcement_summary(code: str, *, limit: int = 3) -> str:
    import akshare as ak

    eff_limit = max(safe_int(limit, default=3), 1)
    end = datetime.now().strftime("%Y%m%d")
    start = (datetime.now() - timedelta(days=45)).strftime("%Y%m%d")
    df = ak.stock_zh_a_disclosure_report_cninfo(
        symbol=str(code).zfill(6),
        market="沪深京",
        start_date=start,
        end_date=end,
    )
    if df is None or df.empty:
        return ""
    dated_items: list[tuple[str, str]] = []
    for _, row in df.iterrows():
        title = _first_value(row, ["公告标题", "标题", "announcementTitle", "title"])
        date = _first_value(row, ["公告时间", "公告日期", "date"])
        if title:
            dated_items.append((date, " ".join(item for item in [date, title] if item)))
    # Ensure newest disclosures appear first before slicing to `eff_limit`.
    dated_items.sort(key=lambda pair: pair[0], reverse=True)
    items = [text for _, text in dated_items[:eff_limit]]
    return _compress_text(" | ".join(_dedupe(items)), max_len=520)


def fetch_stock_fund_flow_summary(code: str) -> str:
    import akshare as ak

    market = _market_for_code(code)
    if not market:
        return ""
    stock_code = str(code).zfill(6)
    hist_fn = getattr(ak, "stock_fund_flow_individual_hist_em", None)
    if callable(hist_fn):
        try:
            params = inspect.signature(hist_fn).parameters
        except (TypeError, ValueError):
            params = {}
        if "symbol" in params and "market" in params:
            df = hist_fn(symbol=stock_code, market=market)
        elif "symbol" in params or not params:
            df = hist_fn(symbol=stock_code)
        else:
            df = hist_fn(stock=stock_code, market=market)
    else:
        df = ak.stock_individual_fund_flow(stock=stock_code, market=market)
    if df is None or df.empty:
        return ""
    if "日期" not in df.columns:
        return ""
    dates = pd.to_datetime(df.loc[:, df.columns == "日期"].iloc[:, 0].astype(str), errors="coerce")
    if dates.isna().all():
        return ""
    row = df.iloc[dates.argmax()]
    fields = [f"日期={dates.max().date().isoformat()}"]
    seen_columns: set[str] = set()
    for column in df.columns:
        name = str(column)
        if name in seen_columns:
            continue
        seen_columns.add(name)
        if any(keyword in name for keyword in ["主力净流入", "超大单净流入", "大单净流入", "净占比"]):
            value = _row_text_value(row, column)
            if value and value not in {"-", "--"}:
                fields.append(f"{name}={value}")
    return _compress_text("，".join(fields[:8]), max_len=420) if len(fields) > 1 else ""


def fetch_stock_quote_summary(code: str) -> str:
    """Fetch lightweight Tencent quote/fundamental context for one candidate."""
    symbol = _tencent_symbol_for_code(code)
    if not symbol:
        return ""
    resp = requests.get(
        f"https://qt.gtimg.cn/q={symbol}",
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=8,
    )
    resp.raise_for_status()
    text = resp.text or ""
    if "=\"" not in text:
        return ""
    body = text.split("=\"", 1)[1].split("\";", 1)[0]
    parts = body.split("~")
    if len(parts) < 46:
        return ""
    fields = [
        ("名称", _part(parts, 1)),
        ("现价", _part(parts, 3)),
        ("涨跌幅", _part(parts, 32)),
        ("最高", _part(parts, 33)),
        ("最低", _part(parts, 34)),
        ("成交额万元", _part(parts, 37)),
        ("换手率", _part(parts, 38)),
        ("市盈率", _part(parts, 39)),
        ("总市值亿元", _part(parts, 45)),
        ("流通市值亿元", _part(parts, 44)),
    ]
    return _compress_text(
        "，".join(f"{name}={value}" for name, value in fields if value),
        max_len=360,
    )


def _classify_negative_clause(clause: str) -> list[str]:
    flags: list[str] = []
    if not clause:
        return flags

    red_text = _NEGATION_REDUCTION_RE.sub("", clause)
    if any(kw in red_text for kw in _NEGATIVE_EVENT_KEYWORDS["减持"]):
        flags.append("减持")

    reg_text = _NEGATION_REGULATOR_RE.sub("", clause)
    if any(kw in reg_text for kw in _NEGATIVE_EVENT_KEYWORDS["监管"]):
        flags.append("监管")

    earn_text = _NEGATION_EARNINGS_RE.sub("", clause)
    if any(kw in earn_text for kw in _NEGATIVE_EVENT_KEYWORDS["业绩压力"]):
        flags.append("业绩压力")

    fin_text = _BENIGN_FINANCE_RE.sub("", clause)
    if _ROUTINE_IMPAIRMENT_RE.search(fin_text) and not any(cue in fin_text for cue in _SEVERE_IMPAIRMENT_CUES):
        fin_text = _ROUTINE_IMPAIRMENT_RE.sub("", fin_text)
    if any(kw in fin_text for kw in _NEGATIVE_EVENT_KEYWORDS["财务风险"]):
        flags.append("财务风险")

    delist_text = _NEGATION_DELIST_RE.sub("", clause)
    if any(kw in delist_text for kw in _NEGATIVE_EVENT_KEYWORDS["退市风险"]) or _ST_SYMBOL_RE.search(delist_text):
        flags.append("退市风险")

    lit_text = _NEGATION_LITIGATION_RE.sub("", clause)
    if any(kw in lit_text for kw in _NEGATIVE_EVENT_KEYWORDS["诉讼风险"]):
        flags.append("诉讼风险")

    pledge_text = _NEGATION_PLEDGE_RE.sub("", clause)
    if any(kw in pledge_text for kw in _NEGATIVE_EVENT_KEYWORDS["质押冻结"]):
        flags.append("质押冻结")

    return flags


def classify_negative_text(text: str) -> list[str]:
    """Classify negative event flags across piped/punctuated clauses with negation disambiguation."""
    flags: list[str] = []
    for clause in _ITEM_SPLIT_RE.split(str(text or "")):
        cleaned = clause.strip()
        if cleaned:
            flags.extend(_classify_negative_clause(cleaned))
    return _dedupe(flags)


def classify_context_events(row: dict[str, object]) -> list[str]:
    """Return coarse event tags from already collected candidate context."""
    text = _row_text(row)
    tags: list[str] = []
    for label, keywords in _POSITIVE_EVENT_KEYWORDS.items():
        if any(keyword in text for keyword in keywords):
            tags.append(label)
    for label in classify_negative_text(text):
        tags.append(f"风险:{label}")
    return _dedupe(tags)


def classify_negative_events(row: dict[str, object]) -> list[str]:
    """Return negative event categories detected in candidate context."""
    return classify_negative_text(_row_text(row))


def classify_announcement_categories(row: dict[str, object]) -> list[str]:
    """Return coarse announcement categories from candidate context."""
    text = " ".join(
        cleaned
        for key in ("announcement", "announcements")
        if (cleaned := _clean_field_text(row.get(key), max_len=1600))
    )
    categories = [
        label
        for label, keywords in _ANNOUNCEMENT_CATEGORY_KEYWORDS.items()
        if any(keyword in text for keyword in keywords)
    ]
    return _dedupe(categories)


def _ensure_context_row_enrichment(
    row: dict[str, object],
    *,
    requested_sources: list[str] | None = None,
    successful_sources: list[str] | None = None,
    source_weights: dict[str, float] | None = None,
) -> None:
    successful_sources = successful_sources or _successful_sources_from_row(row)
    requested_sources = requested_sources or successful_sources
    if source_weights is not None or finite_float(row.get("source_weight_score")) is None:
        row["source_weight_score"] = _source_weight_score(
            successful_sources,
            requested_sources,
            source_weights=source_weights,
        )
    if finite_float(row.get("source_confidence")) is None:
        row["source_confidence"] = _source_confidence(successful_sources, requested_sources)
    for key, classifier in (
        ("announcement_categories", classify_announcement_categories),
        ("event_tags", classify_context_events),
        ("negative_event_flags", classify_negative_events),
    ):
        existing = row.get(key)
        row[key] = _clean_str_list(existing) if isinstance(existing, list) else classifier(row)
    summary = _safe_text(row.get("context_summary"), max_len=600)
    needs_summary = not summary
    if isinstance(row.get("event_tags"), list) and row["event_tags"] and "事件标签:" not in summary:
        needs_summary = True
    if (
        isinstance(row.get("announcement_categories"), list)
        and row["announcement_categories"]
        and "公告类别:" not in summary
    ):
        needs_summary = True
    if (
        isinstance(row.get("negative_event_flags"), list)
        and row["negative_event_flags"]
        and "负面风险:" not in summary
    ):
        needs_summary = True
    if needs_summary:
        row["context_summary"] = _summarize_row_context(row)


def _market_for_code(code: str) -> str:
    code = _normalize_code(code)
    if code.startswith("6"):
        return "sh"
    if code.startswith(("0", "3")):
        return "sz"
    return ""


def _tencent_symbol_for_code(code: str) -> str:
    code = _normalize_code(code)
    if code.startswith(("6", "5", "9")):
        return f"sh{code}"
    if code.startswith(("0", "3")):
        return f"sz{code}"
    if code.startswith(("4", "8", "920")):
        return f"bj{code}"
    return ""


def _part(parts: list[str], index: int) -> str:
    return _safe_text(parts[index] if index < len(parts) else "", max_len=80)


def _row_text_value(row: pd.Series, column: object) -> str:
    raw = row.get(column)
    if isinstance(raw, pd.Series):
        for elem in raw.tolist():
            cleaned = _safe_text(elem)
            if cleaned:
                return cleaned
        return ""
    return _safe_text(raw)


def _first_value(row: pd.Series, columns: list[str]) -> str:
    for column in columns:
        if column in row.index:
            value = _row_text_value(row, column)
            if value:
                return value
    return ""


def _safe_text(value: object, *, max_len: int = 240) -> str:
    eff_max_len = max(safe_int(max_len, default=240), 0)
    if value is None or eff_max_len <= 0:
        return ""
    if isinstance(value, float) and not math.isfinite(value):
        return ""
    if not isinstance(value, (list, tuple, set, dict, pd.Series, pd.DataFrame)):
        try:
            if pd.isna(value):
                return ""
        except (TypeError, ValueError):
            pass
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "<na>", "nat", "null", "inf", "-inf"}:
        return ""
    return text[:eff_max_len]


def _normalize_code(value: object) -> str:
    text = _safe_text(value, max_len=80)
    if not text:
        return ""
    if text.endswith(".0") and text[:-2].isdigit():
        text = text[:-2]
    if text.isdigit():
        return text.zfill(6)[-6:]
    match = re.search(r"(?<!\d)(\d{6})(?!\d)", text)
    if match:
        return match.group(1)
    digits = "".join(ch for ch in text if ch.isdigit())
    return digits.zfill(6)[-6:] if digits else ""


def _normalize_providers(providers: object) -> list[str]:
    if providers is None or isinstance(providers, bool):
        return []
    if isinstance(providers, str):
        raw_items = [providers]
    elif isinstance(providers, (list, tuple, set)):
        raw_items = list(providers)
    else:
        return []
    aliases = {"announcements": "announcement", "fundflow": "fund_flow"}
    result = []
    seen = set()
    for item in raw_items:
        if isinstance(item, bool):
            continue
        cleaned_item = _safe_text(item, max_len=200)
        if not cleaned_item:
            continue
        for part in cleaned_item.split(","):
            cleaned = _safe_text(part, max_len=40).lower()
            key = aliases.get(cleaned, cleaned)
            if key and key not in seen:
                seen.add(key)
                result.append(key)
    return result


def _source_confidence(successful_sources: list[str], requested_sources: list[str]) -> float:
    requested = set(requested_sources)
    if not requested:
        return 0.0
    coverage = len(set(successful_sources)) / len(requested)
    return round(min(1.0, max(0.0, coverage)), 4)


def _source_weight_score(
    successful_sources: list[str],
    requested_sources: list[str],
    *,
    source_weights: dict[str, float] | None = None,
) -> float:
    requested = _normalize_providers(requested_sources)
    successful = set(_normalize_providers(successful_sources))
    weights = _normalized_source_weights(source_weights)
    total = sum(weights.get(source, 0.5) for source in requested)
    if total <= 0:
        return 0.0
    score = sum(weights.get(source, 0.5) for source in successful if source in requested) / total
    return round(min(1.0, max(0.0, score)), 4)


def _normalized_source_weights(source_weights: dict[str, float] | None) -> dict[str, float]:
    result = dict(_SOURCE_WEIGHTS)
    if not isinstance(source_weights, dict):
        return result
    for key, value in source_weights.items():
        normalized = _normalize_providers([str(key)])
        if not normalized:
            continue
        parsed = finite_float(value)
        if parsed is None:
            continue
        result[normalized[0]] = max(parsed, 0.0)
    return result


def _clean_field_text(value: object, *, max_len: int = 800) -> str:
    eff_max = max(safe_int(max_len, default=800), 0)
    if value is None or isinstance(value, bool) or eff_max <= 0:
        return ""
    if isinstance(value, (list, tuple, set)):
        parts = [
            cleaned
            for item in value
            if not isinstance(item, bool) and (cleaned := _safe_text(item, max_len=eff_max))
        ]
        return " ".join(parts)[:eff_max]
    return _safe_text(value, max_len=eff_max)


def _clean_str_list(items: object, *, max_len: int = 80) -> list[str]:
    if not isinstance(items, (list, tuple, set)):
        return []
    cleaned = [
        text
        for item in items
        if not isinstance(item, bool) and (text := _safe_text(item, max_len=max_len))
    ]
    return _dedupe(cleaned)


def _summarize_row_context(row: dict[str, object]) -> str:
    parts = []
    for key, label in (
        ("news", "新闻"),
        ("announcement", "公告"),
        ("fund_flow", "资金流"),
        ("quote", "行情估值"),
    ):
        value = _compress_text(_clean_field_text(row.get(key), max_len=400), max_len=180)
        if value:
            parts.append(f"{label}:{value}")
    for key, label in (
        ("event_tags", "事件标签"),
        ("announcement_categories", "公告类别"),
        ("negative_event_flags", "负面风险"),
    ):
        cleaned_tags = _clean_str_list(row.get(key))
        if cleaned_tags:
            parts.append(f"{label}:" + ",".join(cleaned_tags[:6]))
    return _compress_text("；".join(parts), max_len=520)


def _row_text(row: dict[str, object]) -> str:
    fields = []
    for key in ("news", "announcement", "announcements", "fund_flow", "quote", "summary", "context", "text"):
        cleaned = _clean_field_text(row.get(key), max_len=1600)
        if cleaned:
            fields.append(cleaned)
    return " ".join(fields)


def _successful_sources_from_row(row: dict[str, object]) -> list[str]:
    sources = []
    if _clean_field_text(row.get("news")):
        sources.append("news")
    if _clean_field_text(row.get("announcement")) or _clean_field_text(row.get("announcements")):
        sources.append("announcement")
    if _clean_field_text(row.get("fund_flow")) or _clean_field_text(row.get("fundflow")):
        sources.append("fund_flow")
    if _clean_field_text(row.get("quote")):
        sources.append("quote")
    return sources


def _compress_text(value: object, *, max_len: int) -> str:
    eff_max = max(safe_int(max_len, default=240), 0)
    if eff_max <= 0:
        return ""
    text = _safe_text(value, max_len=max(eff_max * 2, 240))
    if not text:
        return ""
    text = " ".join(text.replace("\n", " ").split())
    if len(text) <= eff_max:
        return text
    cut = text[:eff_max]
    for delimiter in (" | ", "；", "。", "，", " "):
        idx = cut.rfind(delimiter)
        if idx >= eff_max * 0.55:
            return cut[:idx].rstrip() + "..."
    return cut.rstrip() + "..."


def _cache_path(cache_dir: str | Path | None, code: str, providers: list[str]) -> Path | None:
    if cache_dir is None or isinstance(cache_dir, bool) or not str(cache_dir).strip():
        return None
    norm_code = _normalize_code(code)
    if norm_code:
        code_stem = norm_code
    else:
        code_stem = re.sub(r"[^A-Za-z0-9_-]+", "_", _safe_text(code, max_len=40)).strip("_") or "unknown"
    safe_parts = [
        cleaned
        for item in providers
        if (cleaned := re.sub(r"[^A-Za-z0-9_-]+", "_", _safe_text(item, max_len=40)).strip("_"))
    ]
    key = "_".join(safe_parts) or "none"
    return Path(cache_dir) / f"{code_stem}_{key}.json"


def _cn_now() -> datetime:
    return datetime.now(_CN_TIMEZONE)


def _read_cache(path: Path | None, ttl_hours: int) -> dict[str, object] | None:
    if path is None or ttl_hours <= 0:
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return None
        # Old cache timestamps without an offset used the host's local time.
        cached_at = datetime.fromisoformat(str(data.get("cached_at", ""))).astimezone(_CN_TIMEZONE)
        now = _cn_now()
        if cached_at > now or cached_at.date() != now.date():
            return None
        ttl = ttl_hours * 3600
        if data.get("status") in ("empty", "error"):
            ttl = min(ttl, _PROVIDER_COOLDOWN_SEC)
        if (now - cached_at).total_seconds() >= ttl:
            return None
        return data
    except (OSError, ValueError, OverflowError):
        return None


def _dedupe(items: list[str]) -> list[str]:
    seen = set()
    result = []
    for item in items:
        if isinstance(item, bool):
            continue
        key = _safe_text(item, max_len=1000)
        if key and key not in seen:
            seen.add(key)
            result.append(key)
    return result
