# -*- coding: utf-8 -*-
"""Market snapshot fetcher.

Fetches full-market real-time snapshots for screening.
This is separate from single-stock realtime quotes.
"""

import json
import logging
import math
import os
import random
import threading
import time
from datetime import date, datetime, timezone, timedelta
from pathlib import Path

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from alphasift.markets import MarketSpec, get_market
from alphasift.snapshot_yahoo import fetch_yahoo_snapshot
from alphasift.source_guard import call_with_timeout, parse_source_timeout_seconds
from alphasift.jsonutil import atomic_write_strict_json, finite_float, safe_int

logger = logging.getLogger(__name__)

_SNAPSHOT_CACHE_VERSION = 1
_DEFAULT_TUSHARE_HTTP_URL = "http://api.waditu.com"
_EM_REQUEST_MIN_INTERVAL_SECONDS = 1.0
_EM_REQUEST_JITTER_SECONDS = 0.3
_SOURCE_HEALTH_FAILURE_THRESHOLD = 3
_SOURCE_HEALTH_COOLDOWN_SECONDS = 5 * 60
_SNAPSHOT_CALL_TIMEOUT_SECONDS = 60.0
_DIRECT_CONNECT_TIMEOUT_SECONDS = 5.0
_EM_SESSION: requests.Session | None = None
_EM_LAST_REQUEST_AT = 0.0
_EM_LOCK = threading.Lock()
_SOURCE_HEALTH: dict[str, dict[str, object]] = {}
_SOURCE_HEALTH_LOCK = threading.Lock()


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
    if isinstance(path_like, os.PathLike):
        text = str(os.fspath(path_like)).strip()
        if not text:
            return None
        path = Path(text)
        return path if path.parts else None
    return None


def _normalize_str_list(value: object) -> list[str]:
    if value is None or isinstance(value, bool):
        return []
    if isinstance(value, str):
        raw_items: list[object] = [value]
    elif isinstance(value, (list, tuple, set)):
        raw_items = list(value)
    else:
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in raw_items:
        if item is None or isinstance(item, bool):
            continue
        text = item if isinstance(item, str) else str(item)
        for part in text.split(","):
            cleaned = part.strip()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                result.append(cleaned)
    return result


def fetch_cn_snapshot(source: str = "efinance") -> pd.DataFrame:
    """Fetch A-share full-market snapshot.

    Returns a DataFrame with columns:
        code, name, price, change_pct, amount, total_mv, circ_mv,
        pe_ratio, pb_ratio, volume_ratio, turnover_rate

    Raises RuntimeError if the source is unavailable.
    """
    clean_source = source.strip() if isinstance(source, str) else source
    if clean_source == "sina":
        return _fetch_sina()
    elif clean_source == "efinance":
        return _call_snapshot_wrapper(_fetch_efinance, source=clean_source)
    elif clean_source == "akshare_em":
        return _call_snapshot_wrapper(_fetch_akshare_em, source=clean_source)
    elif clean_source == "em_datacenter":
        return _fetch_em_datacenter()
    elif clean_source == "tushare":
        return _call_snapshot_wrapper(_fetch_tushare, source=clean_source)
    else:
        raise ValueError(f"Unknown snapshot source: {source}")


def fetch_snapshot_with_fallback(
    sources: list[str],
    *,
    required_columns: list[str] | None = None,
    fallback_snapshot_path: str | Path | None = None,
    fallback_max_age_hours: float | None = None,
    market: str = "cn",
    source_health_path: str | Path | None = None,
) -> pd.DataFrame:
    """Try live sources, optionally falling back to the last-good snapshot.

    When ``source_health_path`` is set, per-source outcomes are persisted there
    so the next process tries recently healthy sources first. CLI runs are one
    process each, so in-memory health alone never helps them.
    """
    spec = get_market(market)
    required = _normalize_str_list(required_columns)
    if not spec.cn_rules:
        return _fetch_yahoo_market_snapshot(
            spec,
            required_columns=required,
            fallback_snapshot_path=market_snapshot_cache_path(fallback_snapshot_path, spec.id),
            fallback_max_age_hours=fallback_max_age_hours,
        )

    errors = []
    source_list = _normalize_str_list(sources)
    persisted_health = _load_persisted_source_health(source_health_path)
    touched: set[str] = set()
    ordered_sources, order_notes = _order_sources_by_persisted_health(source_list, persisted_health)
    for source in ordered_sources:
        disabled_reason = _source_disabled_reason(source)
        if disabled_reason:
            errors.append(f"{source}: {disabled_reason}")
            continue
        started = time.monotonic()
        try:
            df = fetch_cn_snapshot(source)
            if not df.empty:
                missing = _missing_required_columns(df, required)
                if missing:
                    # A strategy-specific capability gap, not an outage: do not
                    # demote the source for strategies that don't need the column.
                    errors.append(
                        f"{source}: missing required columns {','.join(missing)}"
                    )
                    continue
                df.attrs.setdefault("snapshot_source", source)
                df.attrs["market"] = spec.id
                df.attrs["source_errors"] = list(errors)
                df.attrs["source_order_notes"] = list(order_notes)
                df.attrs["fallback_used"] = False
                df.attrs["stale"] = False
                df.attrs["stale_age_hours"] = None
                _write_last_good_snapshot(fallback_snapshot_path, df)
                _record_source_success(source, rows=len(df))
                _record_persisted_outcome(persisted_health, source, ok=True, started=started)
                touched.add(source)
                _save_persisted_source_health(source_health_path, persisted_health, touched)
                logger.info("Snapshot fetched from %s: %d rows", source, len(df))
                return df
            errors.append(f"{source}: returned empty data")
            _record_source_failure(source, "returned empty data")
            _record_persisted_outcome(
                persisted_health, source, ok=False, started=started, error="returned empty data",
            )
            touched.add(source)
        except Exception as e:
            errors.append(f"{source}: {e}")
            _record_source_failure(source, e)
            _record_persisted_outcome(persisted_health, source, ok=False, started=started, error=e)
            touched.add(source)
            logger.warning("Snapshot source %s failed: %s", source, e)

    _save_persisted_source_health(source_health_path, persisted_health, touched)

    cached = _read_last_good_snapshot(
        fallback_snapshot_path,
        required_columns=required,
        source_errors=errors,
        max_age_hours=fallback_max_age_hours,
    )
    if cached is not None:
        cached.attrs["market"] = spec.id
        return cached

    raise RuntimeError(f"All snapshot sources failed: {'; '.join(errors)}")


def market_snapshot_cache_path(
    fallback_snapshot_path: str | Path | None,
    market: str,
) -> Path | None:
    """Per-market last-good cache; CN keeps the original file name."""
    path = _safe_path(fallback_snapshot_path)
    if path is None:
        return None
    if market == "cn":
        return path
    return path.with_name(f"snapshot.{market}.last_good.json")


def _fetch_yahoo_market_snapshot(
    spec: MarketSpec,
    *,
    required_columns: list[str],
    fallback_snapshot_path: Path | None,
    fallback_max_age_hours: float | None,
) -> pd.DataFrame:
    """Yahoo screener first; for US also the legacy per-ticker path.

    ``ALPHASIFT_US_TICKERS`` keeps its meaning: an explicit US ticker list
    goes straight to the legacy yfinance adapter.
    """
    attempts: list[tuple[str, object]] = []
    if spec.id == "us" and os.getenv("ALPHASIFT_US_TICKERS", "").strip():
        attempts.append(("yfinance_tickers", _fetch_us_legacy_snapshot))
    else:
        attempts.append(("yahoo_screener", lambda: fetch_yahoo_snapshot(spec.id)))
        if spec.id == "us":
            attempts.append(("yfinance_tickers", _fetch_us_legacy_snapshot))

    errors: list[str] = []
    for name, fetch in attempts:
        try:
            df = fetch()
        except Exception as exc:  # noqa: BLE001 - fall through to next source / cache
            errors.append(f"{name}: {exc}")
            logger.warning("Snapshot source %s failed for market %s: %s", name, spec.id, exc)
            continue
        if df.empty:
            errors.append(f"{name}: returned empty data")
            continue
        missing = _missing_required_columns(df, required_columns)
        if missing:
            errors.append(f"{name}: missing required columns {','.join(missing)}")
            continue
        df.attrs.setdefault("snapshot_source", name)
        df.attrs["market"] = spec.id
        df.attrs["currency"] = spec.currency
        df.attrs["source_errors"] = [*errors, *df.attrs.get("source_errors", [])]
        df.attrs["fallback_used"] = False
        df.attrs["stale"] = False
        df.attrs["stale_age_hours"] = None
        if df.attrs.get("partial"):
            # Some sectors failed: use the live rows, but keep the complete
            # last-good cache instead of replacing it with a partial universe.
            logger.warning("Snapshot for market %s is partial; last-good cache kept", spec.id)
        else:
            _write_last_good_snapshot(fallback_snapshot_path, df)
        return df

    cached = _read_last_good_snapshot(
        fallback_snapshot_path,
        required_columns=required_columns,
        source_errors=errors,
        max_age_hours=fallback_max_age_hours,
    )
    if cached is not None:
        cached.attrs["market"] = spec.id
        cached.attrs["currency"] = spec.currency
        return cached
    raise RuntimeError(f"All snapshot sources failed for market {spec.id}: {'; '.join(errors)}")


def _fetch_us_legacy_snapshot() -> pd.DataFrame:
    from alphasift.snapshot_us import fetch_us_snapshot

    # An explicit ALPHASIFT_US_TICKERS list wins; "auto" would try the S&P 500
    # scrape first and ignore it whenever Wikipedia is reachable.
    universe = "env" if os.getenv("ALPHASIFT_US_TICKERS", "").strip() else "auto"
    df = fetch_us_snapshot(universe_source=universe)
    df.attrs["snapshot_source"] = "yfinance_tickers"
    return df


def _missing_required_columns(df: pd.DataFrame, required_columns: list[str]) -> list[str]:
    missing: list[str] = []
    for col in required_columns:
        if col not in df.columns:
            missing.append(col)
            continue
        series = df[col]
        if isinstance(series, pd.DataFrame):
            if series.dropna(how="all").empty:
                missing.append(col)
        elif series.dropna().empty:
            missing.append(col)
    return missing


def _call_snapshot_wrapper(fetcher, *, source: str) -> pd.DataFrame:
    return call_with_timeout(
        fetcher,
        timeout_sec=_snapshot_call_timeout_seconds(),
        label=f"snapshot source {source}",
    )


def _snapshot_call_timeout_seconds() -> float | None:
    return parse_source_timeout_seconds(
        "ALPHASIFT_SNAPSHOT_CALL_TIMEOUT_SEC",
        default=_SNAPSHOT_CALL_TIMEOUT_SECONDS,
    )


class _PageBudget:
    """Cooperative wall-clock budget for paged direct-HTTP snapshot sources.

    Wrapper sources run under ``call_with_timeout``; sina and em_datacenter
    page through plain requests instead, so they check this before each page
    and cap each request's read timeout by the remaining time.
    """

    def __init__(self, source: str, *, per_request_timeout: float):
        self.source = source
        self.per_request_timeout = per_request_timeout
        self.budget = _snapshot_call_timeout_seconds()
        self.started = time.monotonic()
        self.pages = 0

    def request_timeout(self) -> tuple[float, float]:
        if self.budget is None:
            return (_DIRECT_CONNECT_TIMEOUT_SECONDS, self.per_request_timeout)
        remaining = self.budget - (time.monotonic() - self.started)
        if remaining <= 0:
            raise TimeoutError(
                f"{self.source} exceeded {self.budget:.0f}s snapshot budget after {self.pages} pages"
            )
        read = max(min(self.per_request_timeout, remaining), 1.0)
        return (min(_DIRECT_CONNECT_TIMEOUT_SECONDS, read), read)


def _non_negative_float(value: object, default: float = 0.0) -> float:
    parsed = finite_float(value)
    return max(parsed, 0.0) if parsed is not None else default


def _source_disabled_reason(source: str) -> str | None:
    now = time.monotonic()
    with _SOURCE_HEALTH_LOCK:
        state = _SOURCE_HEALTH.get(source)
        if not state:
            return None
        disabled_until = _non_negative_float(state.get("disabled_until", 0.0))
        if disabled_until <= now:
            if state.get("disabled_until"):
                state["disabled_until"] = 0.0
            return None
        return f"temporarily disabled for {disabled_until - now:.1f}s after repeated failures"


def _record_source_success(source: str, *, rows: int | None = None) -> None:
    with _SOURCE_HEALTH_LOCK:
        state = _SOURCE_HEALTH.setdefault(source, {"failures": 0.0, "disabled_until": 0.0})
        successes = _non_negative_float(state.get("successes", 0.0)) + 1.0
        state["successes"] = successes
        state["failures"] = 0.0
        state["disabled_until"] = 0.0
        state["last_success_at"] = time.time()
        parsed_rows = finite_float(rows)
        if parsed_rows is not None and parsed_rows >= 0:
            state["last_rows"] = parsed_rows
            prev_avg = finite_float(state.get("avg_rows"))
            if prev_avg is None or prev_avg < 0:
                state["avg_rows"] = parsed_rows
            else:
                state["avg_rows"] = prev_avg + (parsed_rows - prev_avg) / successes


def _record_source_failure(source: str, error: object | None = None) -> None:
    now = time.monotonic()
    with _SOURCE_HEALTH_LOCK:
        state = _SOURCE_HEALTH.setdefault(source, {"failures": 0.0, "disabled_until": 0.0})
        failures = _non_negative_float(state.get("failures", 0.0)) + 1.0
        state["failures"] = failures
        state["total_failures"] = _non_negative_float(state.get("total_failures", 0.0)) + 1.0
        state["last_failure_at"] = time.time()
        if error is not None:
            state["last_error"] = " ".join(str(error).split())
        if failures >= _SOURCE_HEALTH_FAILURE_THRESHOLD:
            state["disabled_until"] = now + _SOURCE_HEALTH_COOLDOWN_SECONDS


_PERSISTED_HEALTH_VERSION = 1
_PERSISTED_FAILURE_TTL_SECONDS = 36 * 60 * 60


def _load_persisted_source_health(path: str | Path | None) -> dict[str, dict[str, object]]:
    """Read persisted health, dropping malformed entries.

    Health is advisory: a corrupt or hand-edited file must never block a run.
    """
    target = _safe_path(path)
    if target is None:
        return {}
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(payload, dict) or payload.get("version") != _PERSISTED_HEALTH_VERSION:
        return {}
    sources = payload.get("sources")
    if not isinstance(sources, dict):
        return {}
    cleaned: dict[str, dict[str, object]] = {}
    for name, raw in sources.items():
        if not isinstance(raw, dict):
            continue
        entry: dict[str, object] = {
            "last_success_at": _non_negative_float(raw.get("last_success_at", 0.0)),
            "last_failure_at": _non_negative_float(raw.get("last_failure_at", 0.0)),
            "consecutive_failures": max(safe_int(raw.get("consecutive_failures"), default=0), 0),
        }
        dur = finite_float(raw.get("last_duration_sec"))
        if dur is not None and dur >= 0:
            entry["last_duration_sec"] = dur
        if raw.get("last_error"):
            entry["last_error"] = str(raw["last_error"])[:300]
        cleaned[str(name)] = entry
    return cleaned


def _save_persisted_source_health(
    path: str | Path | None,
    health: dict[str, dict[str, object]],
    touched: set[str] | None = None,
) -> None:
    """Write health atomically, keeping other runs' updates for untouched sources."""
    target = _safe_path(path)
    if target is None:
        return
    merged = _load_persisted_source_health(target)
    for name in (touched if touched is not None else health.keys()):
        if name in health:
            merged[name] = health[name]
    try:
        atomic_write_strict_json(
            target,
            {"version": _PERSISTED_HEALTH_VERSION, "sources": merged},
            indent=2,
        )
    except OSError as exc:
        logger.debug("Could not persist snapshot source health to %s: %s", target, exc)


def _record_persisted_outcome(
    health: dict[str, dict[str, object]],
    source: str,
    *,
    ok: bool,
    started: float,
    error: object | None = None,
) -> None:
    state = health.setdefault(source, {})
    now = time.time()
    started_val = finite_float(started)
    state["last_duration_sec"] = (
        round(max(time.monotonic() - started_val, 0.0), 2)
        if started_val is not None
        else 0.0
    )
    if ok:
        state["last_success_at"] = now
        state["consecutive_failures"] = 0
        state.pop("last_error", None)
    else:
        state["last_failure_at"] = now
        state["consecutive_failures"] = max(safe_int(state.get("consecutive_failures"), default=0), 0) + 1
        if error is not None:
            state["last_error"] = " ".join(str(error).split())[:300]


def _order_sources_by_persisted_health(
    sources: list[str],
    health: dict[str, dict[str, object]],
    *,
    now: float | None = None,
) -> tuple[list[str], list[str]]:
    """Move sources whose latest attempt failed recently behind the others.

    Demoted sources are still tried, only later, so a recovered source comes
    back automatically once its failure ages out of the TTL window.
    """
    if not health:
        return list(sources), []
    parsed_now = finite_float(now)
    current = time.time() if parsed_now is None else parsed_now
    healthy: list[str] = []
    demoted: list[str] = []
    for source in sources:
        state = health.get(source) or {}
        last_failure = _non_negative_float(state.get("last_failure_at", 0.0))
        last_success = _non_negative_float(state.get("last_success_at", 0.0))
        recently_failing = (
            max(safe_int(state.get("consecutive_failures"), default=0), 0) > 0
            and last_failure > last_success
            and current - last_failure < _PERSISTED_FAILURE_TTL_SECONDS
        )
        (demoted if recently_failing else healthy).append(source)
    if not demoted or not healthy:
        return list(sources), []
    ordered = healthy + demoted
    note = (
        "Snapshot source order adjusted by recent health: "
        f"{','.join(ordered)} (recently failed: {','.join(demoted)})"
    )
    return ordered, [note]


def snapshot_source_health_snapshot(
    sources: list[str] | tuple[str, ...] | None = None,
) -> dict[str, dict[str, float | bool | str]]:
    """Return in-process snapshot-source health without exposing credentials."""
    now = time.monotonic()
    requested = tuple(sources or tuple(_SOURCE_HEALTH))
    with _SOURCE_HEALTH_LOCK:
        snapshot: dict[str, dict[str, float | bool | str]] = {}
        for source in requested:
            state = dict(_SOURCE_HEALTH.get(source, {}))
            disabled_until = _non_negative_float(state.get("disabled_until", 0.0))
            cooldown_remaining = max(disabled_until - now, 0.0)
            snapshot[source] = {
                "successes": _non_negative_float(state.get("successes", 0.0)),
                "failures": _non_negative_float(state.get("failures", 0.0)),
                "total_failures": _non_negative_float(state.get("total_failures", 0.0)),
                "last_rows": _non_negative_float(state.get("last_rows", 0.0)),
                "avg_rows": _non_negative_float(state.get("avg_rows", 0.0)),
                "disabled": disabled_until > now,
                "cooldown_remaining_seconds": round(cooldown_remaining, 4),
                "last_success_at": _non_negative_float(state.get("last_success_at", 0.0)),
                "last_failure_at": _non_negative_float(state.get("last_failure_at", 0.0)),
                "last_error": str(state.get("last_error", "")),
            }
    return snapshot


def _write_last_good_snapshot(
    path_like: str | Path | None,
    df: pd.DataFrame,
) -> None:
    path = _safe_path(path_like)
    if path is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": _SNAPSHOT_CACHE_VERSION,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "metadata": {
                "snapshot_source": str(df.attrs.get("snapshot_source", "")),
                "row_count": int(len(df)),
                "columns": list(df.columns),
            },
            "frame": json.loads(
                df.to_json(orient="split", date_format="iso", force_ascii=False)
            ),
        }
        atomic_write_strict_json(path, payload, indent=None)
    except Exception as exc:  # noqa: BLE001 - live snapshot should remain usable.
        logger.warning("Failed to write last-good snapshot cache %s: %s", path, exc)


def _read_last_good_snapshot(
    path_like: str | Path | None,
    *,
    required_columns: list[str],
    source_errors: list[str],
    max_age_hours: float | None = None,
) -> pd.DataFrame | None:
    path = _safe_path(path_like)
    if path is None:
        return None
    try:
        stat = path.stat()
    except OSError:
        return None

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("malformed cache payload")
        if payload.get("version") != _SNAPSHOT_CACHE_VERSION:
            raise ValueError("unsupported cache version")
        frame = payload.get("frame")
        if not isinstance(frame, dict):
            raise ValueError("missing cached frame")
        columns = frame.get("columns")
        data = frame.get("data")
        if not isinstance(columns, list) or not isinstance(data, list):
            raise ValueError("malformed cached frame")
        stale_age_hours = _cache_stale_age_hours(
            stat.st_mtime,
            created_at=str(payload.get("created_at", "")),
        )
        eff_max_age = finite_float(max_age_hours)
        if eff_max_age is not None and eff_max_age >= 0 and stale_age_hours > eff_max_age:
            raise ValueError(
                f"cache stale_age_hours={stale_age_hours:.4g} exceeds max_age_hours={eff_max_age:.4g}"
            )
        cached = pd.DataFrame(data, columns=columns)
        if cached.empty:
            raise ValueError("cached snapshot is empty")
        missing = _missing_required_columns(cached, _normalize_str_list(required_columns))
        if missing:
            raise ValueError(f"missing required columns {','.join(missing)}")
    except Exception as exc:  # noqa: BLE001 - invalid cache should not mask live errors.
        source_errors.append(f"last_good_cache: {exc}")
        return None

    cached.attrs["snapshot_source"] = "last_good_cache"
    cached.attrs["fallback_used"] = True
    cached.attrs["stale"] = True
    cached.attrs["stale_age_hours"] = stale_age_hours
    cached.attrs["source_errors"] = list(source_errors)
    metadata = payload.get("metadata")
    if isinstance(metadata, dict):
        cached.attrs["last_good_snapshot_source"] = str(
            metadata.get("snapshot_source", "")
        )
        cached.attrs["last_good_created_at"] = str(payload.get("created_at", ""))
    logger.warning(
        "Using last-good snapshot cache %s after live source failures: %s",
        path,
        "; ".join(source_errors),
    )
    return cached


def _cache_stale_age_hours(mtime: float, *, created_at: str = "") -> float:
    modified = _parse_created_at(created_at) or datetime.fromtimestamp(mtime, tz=timezone.utc)
    age_hours = (datetime.now(timezone.utc) - modified).total_seconds() / 3600.0
    return round(max(age_hours, 0.0), 4)


def _parse_created_at(value: str) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _fetch_efinance() -> pd.DataFrame:
    """Fetch via efinance."""
    import efinance as ef

    df = ef.stock.get_realtime_quotes()
    if df is None or df.empty:
        raise RuntimeError("efinance returned empty data")
    return _normalize(df, source="efinance")


def _fetch_akshare_em() -> pd.DataFrame:
    """Fetch via akshare (eastmoney)."""
    import akshare as ak

    df = ak.stock_zh_a_spot_em()
    if df is None or df.empty:
        raise RuntimeError("akshare returned empty data")
    return _normalize(df, source="akshare_em")


def _fetch_sina() -> pd.DataFrame:
    """Fetch A-share full-market snapshot directly from Sina Finance.

    Sina's market-center endpoint is a lightweight direct HTTP source with PE,
    PB, turnover and market-cap fields. It gives AlphaSift another non-wrapper,
    non-Eastmoney-first snapshot option before falling back to Eastmoney-heavy
    sources.
    """
    url = "https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeData"
    page = 1
    page_size = 80
    all_items = []
    budget = _PageBudget("sina", per_request_timeout=15.0)
    while True:
        request_timeout = budget.request_timeout()
        resp = requests.get(
            url,
            params={
                "page": page,
                "num": page_size,
                "sort": "symbol",
                "asc": 1,
                "node": "hs_a",
                "symbol": "",
                "_s_r_a": "page",
            },
            headers={
                "User-Agent": "Mozilla/5.0",
                "Referer": "https://vip.stock.finance.sina.com.cn/mkt/",
            },
            timeout=request_timeout,
        )
        budget.pages += 1
        resp.raise_for_status()
        items = resp.json()
        if not isinstance(items, list):
            raise RuntimeError("sina snapshot returned malformed data")
        if not items:
            break
        all_items.extend(items)
        if len(items) < page_size:
            break
        page += 1
    if not all_items:
        raise RuntimeError("sina returned empty data")
    df = pd.DataFrame(all_items)
    for col in ("mktcap", "nmc"):
        if col in df.columns:
            # Sina exposes market caps in ten-thousand yuan; normalize to yuan.
            df[col] = pd.to_numeric(df[col], errors="coerce") * 10000
    return _normalize(df, source="sina")


def _fetch_em_datacenter() -> pd.DataFrame:
    """Fetch via eastmoney datacenter xuangu API.

    This works even on weekends (returns last trading day data).
    """
    url = "https://data.eastmoney.com/dataapi/xuangu/list"
    all_items = []
    budget = _PageBudget("em_datacenter", per_request_timeout=30.0)
    page = 1
    # 2000 rows per page keeps a full A-share pull to ~3 throttled requests.
    # The endpoint rejects much larger pages (6000 returned a non-JSON body).
    page_size = 2000

    while True:
        params = {
            "st": "SECURITY_CODE",
            "sr": "1",
            "ps": str(page_size),
            "p": str(page),
            "sty": "SECUCODE,SECURITY_CODE,SECURITY_NAME_ABBR,NEW_PRICE,"
                   "OPEN_PRICE,HIGH_PRICE,LOW_PRICE,PRE_CLOSE_PRICE,VOLUME,"
                   "CHANGE_RATE,VOLUME_RATIO,DEAL_AMOUNT,TURNOVERRATE,"
                   "PE9,PBNEWMRQ,TOTAL_MARKET_CAP,FREE_CAP,INDUSTRY,"
                   "MAX_TRADE_DATE",
            "filter": '(MARKET+in+("上交所主板","深交所主板","深交所创业板","上交所科创板","北交所","北京证券交易所"))',
            "source": "SELECT_SECURITIES",
            "client": "WEB",
        }
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": "https://data.eastmoney.com/xuangu/",
        }

        resp = _eastmoney_get(url, params=params, headers=headers, timeout=budget.request_timeout())
        budget.pages += 1
        data = resp.json()
        if not isinstance(data, dict):
            raise RuntimeError("em_datacenter returned malformed payload")

        if not data.get("success"):
            raise RuntimeError(f"em_datacenter API error: {data.get('message', 'unknown')}")

        raw_result = data.get("result")
        result = raw_result if isinstance(raw_result, dict) else {}
        raw_items = result.get("data")
        items = raw_items if isinstance(raw_items, list) else []
        all_items.extend(items)

        total_count = max(safe_int(result.get("count"), default=0), 0)
        if not items or page * page_size >= total_count:
            break
        page += 1

    if not all_items:
        raise RuntimeError("em_datacenter returned no data")

    df = pd.DataFrame(all_items)
    return _normalize(df, source="em_datacenter")


def _eastmoney_get(url: str, **kwargs) -> requests.Response:
    """GET EastMoney endpoints through one throttled shared session.

    EastMoney endpoints are useful but more sensitive to bursty access than
    lightweight direct sources. Keeping all direct calls behind one retrying
    session, a process-wide interval, and a little jitter follows the same
    anti-ban pattern used by a-stock-data's ``em_get`` helper.
    """
    global _EM_LAST_REQUEST_AT, _EM_SESSION
    with _EM_LOCK:
        if _EM_SESSION is None:
            _EM_SESSION = _build_eastmoney_session()
        elapsed = time.monotonic() - _EM_LAST_REQUEST_AT
        interval = _eastmoney_request_interval_seconds()
        if elapsed < interval:
            time.sleep(interval - elapsed)
        response = _EM_SESSION.get(url, **kwargs)
        _EM_LAST_REQUEST_AT = time.monotonic()
    response.raise_for_status()
    return response


def _build_eastmoney_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=2,
        backoff_factor=0.5,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def _eastmoney_request_interval_seconds() -> float:
    min_interval = _float_env(
        "ALPHASIFT_EASTMONEY_MIN_INTERVAL_SEC",
        _EM_REQUEST_MIN_INTERVAL_SECONDS,
    )
    jitter = _float_env(
        "ALPHASIFT_EASTMONEY_JITTER_SEC",
        _EM_REQUEST_JITTER_SECONDS,
    )
    return max(min_interval, 0.0) + random.uniform(0.0, max(jitter, 0.0))


def _float_env(name: str, default: float) -> float:
    value = os.getenv(name, "").strip()
    if not value:
        return float(default)
    try:
        parsed = float(value)
    except ValueError:
        return float(default)
    return parsed if math.isfinite(parsed) else float(default)


def _fetch_tushare() -> pd.DataFrame:
    """Fetch latest available A-share snapshot via Tushare Pro.

    Tushare is not a real-time source here. It is used as a resilient fallback
    by joining the latest open trading day's daily quote and daily_basic data.
    """
    token = (
        os.getenv("TUSHARE_TOKEN", "").strip()
        or os.getenv("TUSHARE_API_TOKEN", "").strip()
    )
    if not token:
        raise RuntimeError("tushare requires TUSHARE_TOKEN")

    import tushare as ts

    pro = ts.pro_api(token)
    _configure_tushare_client(pro, token=token)
    trade_date = _resolve_tushare_trade_date(pro)
    daily = pro.daily(
        trade_date=trade_date,
        fields="ts_code,trade_date,close,pct_chg,amount",
    )
    daily_basic = pro.daily_basic(
        trade_date=trade_date,
        fields="ts_code,turnover_rate,volume_ratio,pe,pb,total_mv,circ_mv",
    )
    stock_basic = pro.stock_basic(
        exchange="",
        list_status="L",
        fields="ts_code,symbol,name,industry",
    )

    if daily is None or daily.empty:
        raise RuntimeError(f"tushare daily returned empty data for {trade_date}")
    if daily_basic is None or daily_basic.empty:
        raise RuntimeError(f"tushare daily_basic returned empty data for {trade_date}")

    return _prepare_tushare_snapshot(daily, daily_basic, stock_basic)


def _configure_tushare_client(pro: object, *, token: str) -> None:
    try:
        setattr(pro, "_DataApi__token", token)
    except Exception:
        pass

    http_url = (
        os.getenv("TUSHARE_API_URL", "").strip()
        or os.getenv("TUSHARE_HTTP_URL", "").strip()
        or _DEFAULT_TUSHARE_HTTP_URL
    )
    try:
        setattr(pro, "_DataApi__http_url", http_url)
    except Exception:
        pass


def _resolve_tushare_trade_date(pro) -> str:
    """Return the latest open trade date for Tushare requests."""
    explicit = os.getenv("TUSHARE_TRADE_DATE", "").strip()
    if explicit:
        return explicit

    end = date.today()
    start = end - timedelta(days=30)
    calendar = pro.trade_cal(
        exchange="",
        start_date=start.strftime("%Y%m%d"),
        end_date=end.strftime("%Y%m%d"),
        is_open="1",
        fields="cal_date,is_open",
    )
    if calendar is None or calendar.empty or "cal_date" not in calendar.columns:
        raise RuntimeError("tushare trade_cal returned no open trading days")
    return str(calendar["cal_date"].max())


def _prepare_tushare_snapshot(
    daily: pd.DataFrame,
    daily_basic: pd.DataFrame,
    stock_basic: pd.DataFrame | None,
) -> pd.DataFrame:
    """Join and unit-normalize Tushare tables into the common snapshot schema."""
    merged = daily.merge(daily_basic, on="ts_code", how="left")
    if stock_basic is not None and not stock_basic.empty:
        merged = merged.merge(stock_basic, on="ts_code", how="left")
    if "symbol" not in merged.columns:
        merged["symbol"] = merged["ts_code"].astype(str).str.split(".").str[0]
    else:
        fallback_symbol = merged["ts_code"].astype(str).str.split(".").str[0]
        merged["symbol"] = merged["symbol"].fillna(fallback_symbol)

    # Tushare units: amount is thousand yuan; market caps are ten-thousand yuan.
    for col, multiplier in {
        "amount": 1000,
        "total_mv": 10000,
        "circ_mv": 10000,
    }.items():
        if col in merged.columns:
            merged[col] = pd.to_numeric(merged[col], errors="coerce") * multiplier

    return _normalize(merged, source="tushare")


def _extract_cn_quote_date(df: pd.DataFrame) -> str | None:
    """Extract latest ISO trading date from common CN snapshot date columns."""
    for col in ("trade_date", "date", "日期", "MAX_TRADE_DATE"):
        if col not in df.columns:
            continue
        col_data = df[col]
        if isinstance(col_data, pd.DataFrame):
            col_data = col_data.iloc[:, 0]
        dates: list[str] = []
        for raw in col_data.dropna().astype(str):
            token = raw.strip()
            if len(token) == 8 and token.isdigit():
                token = f"{token[:4]}-{token[4:6]}-{token[6:8]}"
            else:
                token = token[:10]
            try:
                dates.append(date.fromisoformat(token).isoformat())
            except ValueError:
                continue
        if dates:
            return max(dates)
    return None


def _normalize(df: pd.DataFrame, source: str) -> pd.DataFrame:
    """Normalize column names to a standard schema.

    Standard columns: code, name, price, change_pct, amount, total_mv,
                      circ_mv, pe_ratio, pb_ratio, volume_ratio, turnover_rate
    """
    df = df.copy()

    if source == "efinance":
        standard_cols = {
            "code": ["股票代码", "代码"],
            "name": ["股票名称", "名称"],
            "price": ["最新价"],
            "change_pct": ["涨跌幅"],
            "amount": ["成交额"],
            "total_mv": ["总市值"],
            "circ_mv": ["流通市值"],
            "pe_ratio": ["动态市盈率", "市盈率(动)"],
            "pb_ratio": ["市净率"],
            "volume_ratio": ["量比"],
            "turnover_rate": ["换手率"],
            "industry": ["行业", "所属行业", "行业板块"],
            "concepts": ["概念", "概念题材", "题材"],
        }
    elif source == "akshare_em":
        standard_cols = {
            "code": ["代码"],
            "name": ["名称"],
            "price": ["最新价"],
            "change_pct": ["涨跌幅"],
            "amount": ["成交额"],
            "total_mv": ["总市值"],
            "circ_mv": ["流通市值"],
            "pe_ratio": ["市盈率-动态", "市盈率(动)"],
            "pb_ratio": ["市净率"],
            "volume_ratio": ["量比"],
            "turnover_rate": ["换手率"],
            "industry": ["行业", "所属行业", "行业板块"],
            "concepts": ["概念", "概念题材", "题材"],
        }
    elif source == "sina":
        standard_cols = {
            "code": ["code"],
            "name": ["name"],
            "price": ["trade"],
            "change_pct": ["changepercent"],
            "amount": ["amount"],
            "total_mv": ["mktcap"],
            "circ_mv": ["nmc"],
            "pe_ratio": ["per"],
            "pb_ratio": ["pb"],
            "turnover_rate": ["turnoverratio"],
        }
    elif source == "em_datacenter":
        standard_cols = {
            "code": ["SECURITY_CODE"],
            "name": ["SECURITY_NAME_ABBR"],
            "price": ["NEW_PRICE"],
            "change_pct": ["CHANGE_RATE"],
            "amount": ["DEAL_AMOUNT"],
            "total_mv": ["TOTAL_MARKET_CAP"],
            "circ_mv": ["FREE_CAP", "CIRCULATION_MARKET_CAP"],
            "pe_ratio": ["PE9"],
            "pb_ratio": ["PBNEWMRQ"],
            "volume_ratio": ["VOLUME_RATIO"],
            "turnover_rate": ["TURNOVERRATE"],
            "industry": ["INDUSTRY", "INDUSTRY_NAME", "BOARD_NAME"],
            "concepts": ["CONCEPT", "CONCEPT_NAME", "THEME_NAME"],
        }
    elif source == "tushare":
        standard_cols = {
            "code": ["symbol", "code"],
            "name": ["name"],
            "price": ["close"],
            "change_pct": ["pct_chg"],
            "amount": ["amount"],
            "total_mv": ["total_mv"],
            "circ_mv": ["circ_mv"],
            "pe_ratio": ["pe"],
            "pb_ratio": ["pb"],
            "volume_ratio": ["volume_ratio"],
            "turnover_rate": ["turnover_rate"],
            "industry": ["industry"],
            "concepts": ["concepts"],
        }
    else:
        standard_cols = {}

    df = _rename_standard_columns(df, standard_cols)
    if df.columns.has_duplicates:
        df = df.loc[:, ~df.columns.duplicated(keep="first")].copy()

    # Coerce numeric columns and strip non-finite values so inf prices cannot pass > 0
    numeric_cols = [
        "price", "change_pct", "amount", "total_mv", "circ_mv",
        "pe_ratio", "pb_ratio", "volume_ratio", "turnover_rate",
    ]
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").replace([math.inf, -math.inf], math.nan)

    # Drop rows without a valid price
    if "price" in df.columns:
        df = df.dropna(subset=["price"])
        df = df[df["price"] > 0]

    quote_date = _extract_cn_quote_date(df)
    if quote_date:
        df.attrs["quote_date"] = quote_date
    df.attrs["snapshot_source"] = source
    return df


def _rename_standard_columns(
    df: pd.DataFrame,
    standard_cols: dict[str, list[str]],
) -> pd.DataFrame:
    """Rename the first matching source column for each standard field."""
    rename_map: dict[str, str] = {}
    for standard_name, candidates in standard_cols.items():
        for candidate in candidates:
            if candidate in df.columns:
                rename_map[candidate] = standard_name
                break
    return df.rename(columns=rename_map)
