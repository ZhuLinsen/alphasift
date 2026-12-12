"""Optional, once-per-session backup for settled CN fund-flow observations."""

from __future__ import annotations

from datetime import datetime
import hashlib
import os
import re
import threading

import requests

from alphasift.jsonutil import finite_float
from alphasift.markets import latest_settled_close
from alphasift.source_guard import call_with_timeout

_URL = "https://api.tushare.pro"
_LOCK = threading.Lock()
# Share only within this process. Never persist the paid dataset or cache raw tokens.
_session: tuple[str, bytes, dict[str, str]] | None = None


def _daily_flows(day: str, token: str) -> dict[str, str]:
    response = requests.post(
        _URL,
        json={
            "api_name": "moneyflow_dc",
            "token": token,
            "params": {"trade_date": day},
            "fields": "trade_date,ts_code,net_amount,net_amount_rate",
        },
        timeout=5.0,
        allow_redirects=False,
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get("code") != 0:
        return {}
    data = payload["data"]
    fields = data["fields"]
    if not isinstance(fields, list) or len(set(fields)) != len(fields):
        return {}
    flows = {}
    for item in data["items"][:6000]:
        if not isinstance(item, list) or len(item) != len(fields):
            continue
        row = dict(zip(fields, item))
        symbol = str(row.get("ts_code"))
        if row.get("trade_date") != day or not re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", symbol):
            continue
        net = finite_float(row.get("net_amount"))
        if net is None:
            continue
        rate = finite_float(row.get("net_amount_rate"))
        text = f"Tushare moneyflow_dc 日期={day}，主力净流入-净额={net}万元"
        if rate is not None:
            text += f"，主力净流入-净占比={rate}%"
        flows[symbol] = text
    return flows


def fallback_fund_flow(code: str, quote_date: str, now: datetime) -> str:
    """Return a same-day DC observation, or no evidence if unavailable."""
    global _session
    if os.getenv("LLM_CANDIDATE_CONTEXT_TUSHARE_FALLBACK", "").strip().lower() not in {"1", "true", "yes", "on"}:
        return ""
    token = (
        os.getenv("TUSHARE_FLOW_TOKEN", "").strip()
        or os.getenv("TUSHARE_TOKEN", "").strip()
        or os.getenv("TUSHARE_API_TOKEN", "").strip()
    )
    # A custom gateway's token must never be forwarded to another host.
    endpoint = os.getenv("TUSHARE_API_URL", "").strip() or os.getenv("TUSHARE_HTTP_URL", "").strip()
    if not token or endpoint.rstrip("/") not in {"", _URL, "http://api.waditu.com"}:
        return ""
    settled = latest_settled_close("cn", now)
    if settled is None or settled[0] != now.date():
        return ""
    day = settled[0].strftime("%Y%m%d")
    pinned = os.getenv("TUSHARE_TRADE_DATE", "").strip()
    if (pinned and pinned != day) or (quote_date and quote_date[:10].replace("-", "") != day):
        return ""
    if code.startswith(("4", "8", "920")):
        market = "BJ"
    else:
        market = "SH" if code.startswith("6") else "SZ"
    identity = hashlib.sha256(token.encode()).digest()
    with _LOCK:
        if _session is None or _session[0] != day:
            try:
                rows = call_with_timeout(_daily_flows, day, token, timeout_sec=7.0, label="moneyflow_dc")
            except Exception:  # Never forward provider messages or credentials into run logs.
                rows = {}
            _session = day, identity, rows
            if not rows:
                raise RuntimeError("No usable moneyflow_dc observations")
        if _session[1] != identity:
            return ""
        return _session[2].get(f"{code}.{market}", "")
