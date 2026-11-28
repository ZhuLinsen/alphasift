# -*- coding: utf-8 -*-
"""US equity snapshot via yfinance.

Pluggable adapter for AlphaSift's L1 pipeline. Fetches a configurable
equity universe and returns the standard snapshot DataFrame schema.

Since the market registry, US runs use the Yahoo screener
(``snapshot_yahoo``) first; this per-ticker adapter is the fallback, and the
only path when ``ALPHASIFT_US_TICKERS`` pins an explicit list.
"""

import logging
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime
import pandas as pd

from alphasift.jsonutil import finite_float, safe_int
from alphasift.normalize import safe_text

logger = logging.getLogger(__name__)

_SP500_WIKI_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"

_DEFAULT_US_UNIVERSE = [
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "BRK-B",
    "AVGO", "JPM", "LLY", "V", "MA", "UNH", "XOM", "COST", "HD", "PG",
    "JNJ", "ABBV", "WMT", "NFLX", "BAC", "KO", "CRM", "CVX", "MRK",
    "PEP", "AMD", "TMO", "LIN", "ACN", "CSCO", "MCD", "ABT", "ADBE",
    "WFC", "GE", "DHR", "TXN", "PM", "ISRG", "MS", "NEE", "INTU",
    "DIS", "QCOM", "CAT", "NOW",
]


def fetch_us_universe(source: str = "auto") -> list[str]:
    """Return a list of US equity tickers.

    Sources:
        sp500   — scrape S&P 500 from Wikipedia
        env     — read ALPHASIFT_US_TICKERS (comma-separated)
        default — hardcoded top-50 US large-caps
        auto    — try sp500 → env → default
    """
    src = source.lower()
    if src == "auto":
        for s in ("sp500", "env", "default"):
            try:
                tickers = fetch_us_universe(s)
                if tickers:
                    logger.info("US universe from %s: %d tickers", s, len(tickers))
                    return tickers
            except Exception as e:
                logger.debug("US universe source %s failed: %s", s, e)
        return list(_DEFAULT_US_UNIVERSE)

    if src == "sp500":
        return _fetch_sp500_tickers()
    elif src == "env":
        raw = os.getenv("ALPHASIFT_US_TICKERS", "").strip()
        if not raw:
            raise ValueError("ALPHASIFT_US_TICKERS not set")
        return [t.strip() for t in raw.split(",") if t.strip()]
    elif src == "default":
        return list(_DEFAULT_US_UNIVERSE)
    else:
        raise ValueError(f"Unknown US universe source: {source}")


def _fetch_sp500_tickers() -> list[str]:
    tables = pd.read_html(_SP500_WIKI_URL)
    for tbl in tables:
        if "Symbol" in tbl.columns:
            return sorted(tbl["Symbol"].dropna().str.strip().str.replace(".", "-", regex=False).tolist())
    raise RuntimeError("Could not find Symbol column in S&P 500 Wikipedia table")


def _clean_label(value: object) -> str:
    text = safe_text(value)
    return "" if text.lower() in {"n/a", "-"} else text


def _normalize_tickers(tickers: object) -> list[str]:
    if isinstance(tickers, str):
        raw_items = [part for part in tickers.split(",")]
    elif isinstance(tickers, (list, tuple, set)):
        raw_items = list(tickers)
    else:
        return []
    cleaned = [safe_text(item).upper() for item in raw_items]
    return list(dict.fromkeys(item for item in cleaned if item))


def _flatten_single_ticker_columns(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    if isinstance(out.columns, pd.MultiIndex):
        if "Ticker" in out.columns.names:
            out.columns = out.columns.droplevel("Ticker")
        elif out.columns.nlevels > 1:
            out.columns = out.columns.droplevel(1)
    return out


def fetch_us_snapshot(
    tickers: list[str] | str | None = None,
    *,
    universe_source: str = "auto",
    max_workers: int = 8,
) -> pd.DataFrame:
    """Fetch US equity snapshot in AlphaSift standard schema.

    Uses yfinance to fetch current data for each ticker. Returns a
    DataFrame matching the standard snapshot columns: code, name, price,
    change_pct, amount, total_mv, pe_ratio, pb_ratio, volume_ratio,
    turnover_rate, industry.
    """
    import yfinance as yf

    if tickers is None:
        tickers = fetch_us_universe(universe_source)
    tickers = _normalize_tickers(tickers)
    if not tickers:
        raise RuntimeError("No valid US tickers provided")
    workers = max(1, safe_int(max_workers, default=8))

    logger.info("Fetching US snapshot for %d tickers", len(tickers))

    hist_end = pd.Timestamp.now(tz="UTC").normalize().tz_localize(None) + pd.Timedelta(days=2)
    hist_start = hist_end - pd.Timedelta(days=32)
    data = yf.download(
        tickers,
        start=hist_start.strftime("%Y-%m-%d"),
        end=hist_end.strftime("%Y-%m-%d"),
        group_by="ticker",
        auto_adjust=True,
        progress=False,
        threads=True,
    )
    if data is None or getattr(data, "empty", True):
        raise RuntimeError("yfinance returned no valid data for any ticker")

    rows = []
    quote_dates: list[str] = []

    def _process_ticker(ticker: str) -> tuple[dict, str] | None:
        try:
            if len(tickers) == 1:
                hist = _flatten_single_ticker_columns(data)
            else:
                if not isinstance(data.columns, pd.MultiIndex) or ticker not in data.columns.get_level_values(0):
                    return None
                hist = data[ticker].copy()
            if hist.empty or "Close" not in hist.columns:
                return None

            close_vals = pd.to_numeric(hist["Close"], errors="coerce").replace(
                [float("inf"), float("-inf")],
                pd.NA,
            )
            hist = hist[close_vals.notna() & (close_vals > 0)]
            if len(hist) < 2:
                return None

            raw_idx = hist.index[-1]
            bar_date = ""
            if isinstance(raw_idx, (pd.Timestamp, datetime, date)) or (
                isinstance(raw_idx, str) and raw_idx.strip()
            ):
                latest_ts = pd.to_datetime(raw_idx, errors="coerce")
                if pd.notna(latest_ts):
                    if getattr(latest_ts, "tzinfo", None) is not None:
                        latest_ts = latest_ts.tz_convert("America/New_York")
                    bar_date = latest_ts.strftime("%Y-%m-%d")

            latest = hist.iloc[-1]
            prev = hist.iloc[-2]
            price = finite_float(latest["Close"])
            prev_close = finite_float(prev["Close"])
            if price is None or price <= 0:
                return None
            change_pct = (
                ((price - prev_close) / prev_close * 100.0)
                if (prev_close is not None and prev_close > 0)
                else 0.0
            )

            if "Volume" in hist.columns:
                raw_vol = finite_float(latest["Volume"])
                volume = raw_vol if (raw_vol is not None and raw_vol >= 0) else 0.0
                vol_series = (
                    pd.to_numeric(hist["Volume"], errors="coerce")
                    .replace([float("inf"), float("-inf")], pd.NA)
                    .dropna()
                )
                vol_series = vol_series[vol_series >= 0]
                vol_20d = finite_float(vol_series.tail(20).mean()) or 0.0
                vol_10d = finite_float(vol_series.tail(10).mean()) or 0.0
            else:
                volume = 0.0
                vol_20d = 0.0
                vol_10d = 0.0
            volume_ratio = (volume / vol_20d) if vol_20d > 0 else 1.0

            market_cap = 0.0
            shares = 0.0
            try:
                info = yf.Ticker(ticker).fast_info
                mc_val = finite_float(getattr(info, "market_cap", None))
                if mc_val is not None and mc_val > 0:
                    market_cap = mc_val
                sh_val = finite_float(getattr(info, "shares", None))
                if sh_val is not None and sh_val > 0:
                    shares = sh_val
            except Exception as exc:
                logger.debug("fast_info failed for %s: %s", ticker, exc)
            turnover_rate = (volume / shares * 100.0) if shares > 0 else 0.0

            return (
                {
                    "code": ticker,
                    "name": ticker,
                    "price": price,
                    "change_pct": round(change_pct, 2),
                    "amount": round(volume * price, 0),
                    "avg_amount": round(vol_10d * price, 0),
                    "avg_amount_usd": round(vol_10d * price, 0),
                    "total_mv": market_cap,
                    "circ_mv": market_cap,
                    "pe_ratio": None,
                    "pb_ratio": None,
                    "volume_ratio": round(volume_ratio, 2),
                    "turnover_rate": round(turnover_rate, 4),
                    "industry": "",
                },
                bar_date,
            )
        except Exception as e:
            logger.debug("Failed to process %s: %s", ticker, e)
            return None

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_process_ticker, t): t for t in tickers}
        for future in as_completed(futures):
            result = future.result()
            if result:
                row, bar_date = result
                rows.append(row)
                if bar_date:
                    quote_dates.append(bar_date)

    if not rows:
        raise RuntimeError("yfinance returned no valid data for any ticker")

    df = pd.DataFrame(rows)

    numeric_cols = [
        "price", "change_pct", "amount", "avg_amount", "avg_amount_usd", "total_mv", "circ_mv",
        "pe_ratio", "pb_ratio", "volume_ratio", "turnover_rate",
    ]
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").replace(
                [float("inf"), float("-inf")],
                pd.NA,
            )

    df = df.dropna(subset=["price"])
    df = df[df["price"] > 0]

    _enrich_info_fields(df)

    df.attrs["snapshot_source"] = "yfinance"
    df.attrs["market"] = "us"
    if quote_dates:
        df.attrs["quote_date"] = max(quote_dates)
    logger.info("US snapshot: %d rows from yfinance", len(df))
    return df


def _enrich_info_fields(df: pd.DataFrame) -> None:
    """Best-effort enrichment of pe_ratio, pb_ratio, industry from yfinance info."""
    if df.empty:
        return

    import yfinance as yf

    from alphasift.snapshot_yahoo import sanitize_yahoo_pb

    needs_pe = df["pe_ratio"].isna().sum() > len(df) * 0.5
    if not needs_pe:
        return

    for idx in df.index:
        ticker = df.at[idx, "code"]
        try:
            info = yf.Ticker(ticker).info or {}
            if not isinstance(info, dict):
                continue
            if pd.isna(df.at[idx, "pe_ratio"]) or df.at[idx, "pe_ratio"] == 0:
                pe_val = finite_float(info.get("trailingPE"))
                if pe_val is not None:
                    df.at[idx, "pe_ratio"] = pe_val
            if pd.isna(df.at[idx, "pb_ratio"]) or df.at[idx, "pb_ratio"] == 0:
                trading_currency = _clean_label(info.get("currency"))
                financial_currency = _clean_label(info.get("financialCurrency")) or trading_currency
                df.at[idx, "pb_ratio"] = sanitize_yahoo_pb(
                    info.get("priceToBook"),
                    trading_currency=trading_currency,
                    financial_currency=financial_currency,
                )
            if not _clean_label(df.at[idx, "industry"]):
                industry = _clean_label(info.get("industry"))
                if industry:
                    df.at[idx, "industry"] = industry
            cur_name = _clean_label(df.at[idx, "name"])
            if not cur_name or cur_name == ticker:
                short_name = _clean_label(info.get("shortName"))
                if short_name:
                    df.at[idx, "name"] = short_name
        except Exception:
            pass


def fetch_daily_history_yfinance(
    ticker: str,
    *,
    lookback_days: int = 120,
) -> pd.DataFrame:
    """Fetch daily OHLCV history for a US ticker via yfinance.

    Returns a DataFrame with columns: date, open, high, low, close, volume
    matching the schema expected by alphasift.daily's enrichment logic.
    """
    import yfinance as yf

    days = max(1, safe_int(lookback_days, default=120))
    # yfinance's end is exclusive: ask through tomorrow (UTC) so a session
    # that has already closed is included. Callers drop in-progress bars.
    end = pd.Timestamp.now(tz="UTC").normalize().tz_localize(None) + pd.Timedelta(days=2)
    start = end - pd.Timedelta(days=max(days * 2, 180))
    hist = yf.download(
        ticker,
        start=start.strftime("%Y-%m-%d"),
        end=end.strftime("%Y-%m-%d"),
        auto_adjust=True,
        progress=False,
    )
    if hist is None or hist.empty:
        raise RuntimeError(f"yfinance daily history empty for {ticker}")

    hist = _flatten_single_ticker_columns(hist)

    hist = hist.tail(max(days, 30)).copy()
    hist = hist.rename(columns={
        "Open": "开盘", "High": "最高", "Low": "最低",
        "Close": "收盘", "Volume": "成交量",
    })
    for col in ("开盘", "最高", "最低", "收盘", "成交量"):
        if col in hist.columns:
            hist[col] = pd.to_numeric(hist[col], errors="coerce").replace(
                [float("inf"), float("-inf")],
                pd.NA,
            )
    if "收盘" in hist.columns:
        hist = hist[hist["收盘"].notna() & (hist["收盘"] > 0)].copy()
        if hist.empty:
            raise RuntimeError(f"yfinance daily history has no positive finite closes for {ticker}")
    hist.index.name = "日期"
    hist = hist.reset_index()
    return hist
