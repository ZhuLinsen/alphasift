import json
import time
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from alphasift.snapshot import (
    _SOURCE_HEALTH,
    _configure_tushare_client,
    _eastmoney_get,
    _fetch_sina,
    _normalize,
    _prepare_tushare_snapshot,
    _record_source_failure,
    _record_source_success,
    _source_disabled_reason,
    fetch_cn_snapshot,
    fetch_snapshot_with_fallback,
    snapshot_source_health_snapshot,
)


@pytest.fixture(autouse=True)
def clear_snapshot_source_health():
    _SOURCE_HEALTH.clear()
    yield
    _SOURCE_HEALTH.clear()


def test_normalize_efinance_maps_pb_ratio():
    df = pd.DataFrame(
        [
            {
                "股票代码": "000001",
                "股票名称": "平安银行",
                "最新价": "10.00",
                "涨跌幅": "1.23",
                "成交额": "123456789",
                "总市值": "1000000000",
                "流通市值": "800000000",
                "动态市盈率": "5.2",
                "市净率": "0.8",
                "量比": "1.1",
                "换手率": "2.5",
                "所属行业": "银行",
                "概念题材": "中特估,低估值",
            }
        ]
    )

    normalized = _normalize(df, source="efinance")

    assert normalized.loc[0, "pb_ratio"] == 0.8
    assert normalized.loc[0, "pe_ratio"] == 5.2
    assert normalized.loc[0, "industry"] == "银行"
    assert normalized.loc[0, "concepts"] == "中特估,低估值"


def test_normalize_sina_maps_valuation_and_turnover_fields():
    df = pd.DataFrame([
        {
            "code": "000001",
            "name": "平安银行",
            "trade": "10.00",
            "changepercent": "1.23",
            "amount": "123456789",
            "mktcap": "1000000000",
            "nmc": "800000000",
            "per": "5.2",
            "pb": "0.8",
            "turnoverratio": "2.5",
        }
    ])

    normalized = _normalize(df, source="sina")

    assert normalized.loc[0, "code"] == "000001"
    assert normalized.loc[0, "price"] == 10.0
    assert normalized.loc[0, "change_pct"] == 1.23
    assert normalized.loc[0, "amount"] == pytest.approx(123456789)
    assert normalized.loc[0, "total_mv"] == pytest.approx(1000000000)
    assert normalized.loc[0, "circ_mv"] == pytest.approx(800000000)
    assert normalized.loc[0, "pe_ratio"] == 5.2
    assert normalized.loc[0, "pb_ratio"] == 0.8
    assert normalized.loc[0, "turnover_rate"] == 2.5
    assert normalized.attrs["snapshot_source"] == "sina"


def test_fetch_sina_paginates_and_normalizes_market_cap_units(monkeypatch):
    calls = []

    class FakeResponse:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    def fake_get(url, **kwargs):
        calls.append(kwargs)
        page = kwargs["params"]["page"]
        if page == 1:
            return FakeResponse([
                {
                    "code": "000001",
                    "name": "平安银行",
                    "trade": "10.00",
                    "changepercent": "1.23",
                    "amount": "123456789",
                    "mktcap": "100000",
                    "nmc": "80000",
                    "per": "5.2",
                    "pb": "0.8",
                    "turnoverratio": "2.5",
                }
            ])
        return FakeResponse([])

    monkeypatch.setattr("alphasift.snapshot.requests.get", fake_get)

    normalized = _fetch_sina()

    assert calls[0]["params"]["node"] == "hs_a"
    assert calls[0]["headers"]["Referer"] == "https://vip.stock.finance.sina.com.cn/mkt/"
    assert normalized.loc[0, "total_mv"] == pytest.approx(1000000000)
    assert normalized.loc[0, "circ_mv"] == pytest.approx(800000000)


def test_eastmoney_get_reuses_session_and_throttles(monkeypatch):
    events = []

    class FakeResponse:
        def raise_for_status(self):
            events.append("raise")

    class FakeSession:
        def get(self, url, **kwargs):
            events.append((url, kwargs))
            return FakeResponse()

    times = iter([100.0, 100.1, 100.4])
    monkeypatch.setattr("alphasift.snapshot._EM_SESSION", FakeSession())
    monkeypatch.setattr("alphasift.snapshot._EM_LAST_REQUEST_AT", 99.95)
    monkeypatch.setattr("alphasift.snapshot.time.monotonic", lambda: next(times))
    monkeypatch.setattr("alphasift.snapshot.time.sleep", lambda seconds: events.append(("sleep", seconds)))
    monkeypatch.setattr("alphasift.snapshot.random.uniform", lambda start, end: 0.0)

    response = _eastmoney_get("https://example.test", params={"p": 1})

    assert isinstance(response, FakeResponse)
    assert events[0][0] == "sleep"
    assert events[0][1] == pytest.approx(0.95)
    assert events[1] == ("https://example.test", {"params": {"p": 1}})
    assert events[2] == "raise"


def test_prepare_tushare_snapshot_maps_fields_and_units():
    daily = pd.DataFrame(
        [
            {
                "ts_code": "000001.SZ",
                "trade_date": "20260430",
                "close": "10.00",
                "pct_chg": "1.23",
                "amount": "123456.789",
            }
        ]
    )
    daily_basic = pd.DataFrame(
        [
            {
                "ts_code": "000001.SZ",
                "turnover_rate": "2.5",
                "volume_ratio": "1.1",
                "pe": "5.2",
                "pb": "0.8",
                "total_mv": "100000",
                "circ_mv": "80000",
            }
        ]
    )
    stock_basic = pd.DataFrame(
        [
            {
                "ts_code": "000001.SZ",
                "symbol": "000001",
                "name": "平安银行",
                "industry": "银行",
            }
        ]
    )

    normalized = _prepare_tushare_snapshot(daily, daily_basic, stock_basic)

    assert normalized.loc[0, "code"] == "000001"
    assert normalized.loc[0, "name"] == "平安银行"
    assert normalized.loc[0, "price"] == 10.0
    assert normalized.loc[0, "change_pct"] == 1.23
    assert normalized.loc[0, "amount"] == pytest.approx(123456789)
    assert normalized.loc[0, "total_mv"] == pytest.approx(1000000000)
    assert normalized.loc[0, "circ_mv"] == pytest.approx(800000000)
    assert normalized.loc[0, "pe_ratio"] == 5.2
    assert normalized.loc[0, "pb_ratio"] == 0.8
    assert normalized.loc[0, "volume_ratio"] == 1.1
    assert normalized.loc[0, "turnover_rate"] == 2.5
    assert normalized.loc[0, "industry"] == "银行"
    assert normalized.attrs["snapshot_source"] == "tushare"
    assert normalized.attrs["quote_date"] == "2026-04-30"


def test_fetch_tushare_requires_token(monkeypatch):
    monkeypatch.delenv("TUSHARE_TOKEN", raising=False)
    monkeypatch.delenv("TUSHARE_API_TOKEN", raising=False)

    with pytest.raises(RuntimeError, match="TUSHARE_TOKEN"):
        fetch_cn_snapshot("tushare")


def test_configure_tushare_client_reads_http_url(monkeypatch):
    class FakePro:
        pass

    monkeypatch.setenv("TUSHARE_API_URL", "http://example.test")
    pro = FakePro()

    _configure_tushare_client(pro, token="token")

    assert pro._DataApi__token == "token"
    assert pro._DataApi__http_url == "http://example.test"


def test_fetch_snapshot_with_fallback_attaches_source_errors(monkeypatch):
    def fake_fetch(source):
        if source == "bad":
            raise RuntimeError("bad source")
        return pd.DataFrame([{"code": "000001", "name": "示例", "price": 10.0}])

    monkeypatch.setattr("alphasift.snapshot.fetch_cn_snapshot", fake_fetch)

    df = fetch_snapshot_with_fallback(["bad", "good"])

    assert df.attrs["source_errors"] == ["bad: bad source"]


def test_snapshot_source_health_temporarily_disables_repeated_failures(monkeypatch):
    monkeypatch.setattr("alphasift.snapshot.time.monotonic", lambda: 200.0)

    _record_source_failure("sina")
    _record_source_failure("sina")
    assert _source_disabled_reason("sina") is None
    _record_source_failure("sina")

    assert "temporarily disabled" in str(_source_disabled_reason("sina"))
    _record_source_success("sina")
    assert _source_disabled_reason("sina") is None


def test_fetch_snapshot_with_fallback_skips_disabled_sources(monkeypatch):
    calls = []

    def fake_fetch(source):
        calls.append(source)
        return pd.DataFrame([{"code": "000001", "name": "示例", "price": 10.0}])

    monkeypatch.setattr("alphasift.snapshot.fetch_cn_snapshot", fake_fetch)
    monkeypatch.setattr("alphasift.snapshot.time.monotonic", lambda: 200.0)
    _record_source_failure("sina")
    _record_source_failure("sina")
    _record_source_failure("sina")

    df = fetch_snapshot_with_fallback(["sina", "efinance"])

    assert calls == ["efinance"]
    assert df.attrs["source_errors"][0].startswith("sina: temporarily disabled")


def test_snapshot_wrapper_timeout_falls_back_to_next_source(monkeypatch):
    def slow_efinance():
        time.sleep(0.05)
        return pd.DataFrame([{"code": "000001", "name": "慢源", "price": 10.0}])

    def fast_akshare():
        return pd.DataFrame([{"code": "000001", "name": "快源", "price": 11.0}])

    monkeypatch.setenv("ALPHASIFT_SNAPSHOT_CALL_TIMEOUT_SEC", "0.001")
    monkeypatch.setattr("alphasift.snapshot._fetch_efinance", slow_efinance)
    monkeypatch.setattr("alphasift.snapshot._fetch_akshare_em", fast_akshare)

    df = fetch_snapshot_with_fallback(["efinance", "akshare_em"])
    health = snapshot_source_health_snapshot(["efinance", "akshare_em"])

    assert df.loc[0, "name"] == "快源"
    assert df.attrs["snapshot_source"] == "akshare_em"
    assert df.attrs["source_errors"][0].startswith("efinance: snapshot source efinance timed out")
    assert health["efinance"]["failures"] == 1.0
    assert "timed out" in health["efinance"]["last_error"]
    assert health["akshare_em"]["successes"] == 1.0
    assert health["akshare_em"]["last_rows"] == 1.0


def test_fetch_snapshot_with_fallback_skips_missing_required_columns(monkeypatch):
    def fake_fetch(source):
        if source == "missing_pb":
            return pd.DataFrame([{"code": "000001", "name": "示例", "price": 10.0}])
        return pd.DataFrame([{
            "code": "000001",
            "name": "示例",
            "price": 10.0,
            "pb_ratio": 0.8,
        }])

    monkeypatch.setattr("alphasift.snapshot.fetch_cn_snapshot", fake_fetch)

    df = fetch_snapshot_with_fallback(
        ["missing_pb", "complete"],
        required_columns=["price", "pb_ratio"],
    )

    assert df.attrs["source_errors"] == [
        "missing_pb: missing required columns pb_ratio"
    ]
    assert df.loc[0, "pb_ratio"] == 0.8


def test_fetch_snapshot_with_fallback_saves_last_good_cache_on_live_success(
    monkeypatch,
    tmp_path,
):
    cache_path = tmp_path / "snapshot.last_good.json"

    def fake_fetch(source):
        df = pd.DataFrame([{
            "code": "000001",
            "name": "示例",
            "price": 10.0,
            "pb_ratio": 0.8,
        }])
        df.attrs["snapshot_source"] = source
        return df

    monkeypatch.setattr("alphasift.snapshot.fetch_cn_snapshot", fake_fetch)

    df = fetch_snapshot_with_fallback(
        ["good"],
        required_columns=["price", "pb_ratio"],
        fallback_snapshot_path=cache_path,
    )

    assert df.attrs["snapshot_source"] == "good"
    assert df.attrs["fallback_used"] is False
    assert cache_path.is_file()
    payload = json.loads(cache_path.read_text(encoding="utf-8"))
    assert payload["metadata"]["snapshot_source"] == "good"
    assert payload["metadata"]["row_count"] == 1

    monkeypatch.setattr(
        "alphasift.snapshot.fetch_cn_snapshot",
        lambda source: (_ for _ in ()).throw(RuntimeError("offline")),
    )

    cached = fetch_snapshot_with_fallback(
        ["good"],
        required_columns=["price", "pb_ratio"],
        fallback_snapshot_path=cache_path,
    )

    assert cached.loc[0, "code"] == "000001"
    assert cached.loc[0, "pb_ratio"] == 0.8


def test_fetch_snapshot_with_fallback_uses_last_good_cache_after_all_sources_fail(
    monkeypatch,
    tmp_path,
):
    cache_path = tmp_path / "snapshot.last_good.json"
    live = pd.DataFrame([{
        "code": "000001",
        "name": "示例",
        "price": 10.0,
        "pb_ratio": 0.8,
    }])
    live.attrs["snapshot_source"] = "good"
    monkeypatch.setattr("alphasift.snapshot.fetch_cn_snapshot", lambda source: live)
    fetch_snapshot_with_fallback(
        ["good"],
        required_columns=["price", "pb_ratio"],
        fallback_snapshot_path=cache_path,
    )

    def fail(source):
        raise RuntimeError(f"{source} unavailable")

    monkeypatch.setattr("alphasift.snapshot.fetch_cn_snapshot", fail)

    cached = fetch_snapshot_with_fallback(
        ["efinance", "akshare_em"],
        required_columns=["price", "pb_ratio"],
        fallback_snapshot_path=cache_path,
    )

    assert cached.attrs["snapshot_source"] == "last_good_cache"
    assert cached.attrs["fallback_used"] is True
    assert cached.attrs["source_errors"] == [
        "efinance: efinance unavailable",
        "akshare_em: akshare_em unavailable",
    ]
    assert cached.loc[0, "code"] == "000001"


def test_snapshot_fallback_marks_stale_source_metadata(monkeypatch, tmp_path):
    cache_path = tmp_path / "snapshot.last_good.json"
    live = pd.DataFrame([{
        "code": "000001",
        "name": "示例",
        "price": 10.0,
    }])
    live.attrs["snapshot_source"] = "good"
    monkeypatch.setattr("alphasift.snapshot.fetch_cn_snapshot", lambda source: live)
    fetch_snapshot_with_fallback(["good"], fallback_snapshot_path=cache_path)

    created_at = (datetime.now(timezone.utc) - timedelta(hours=3)).isoformat()
    payload = json.loads(cache_path.read_text(encoding="utf-8"))
    payload["created_at"] = created_at
    cache_path.write_text(json.dumps(payload), encoding="utf-8")

    monkeypatch.setattr(
        "alphasift.snapshot.fetch_cn_snapshot",
        lambda source: (_ for _ in ()).throw(RuntimeError("offline")),
    )

    cached = fetch_snapshot_with_fallback(
        ["efinance"],
        fallback_snapshot_path=cache_path,
    )

    assert cached.attrs["snapshot_source"] == "last_good_cache"
    assert cached.attrs["fallback_used"] is True
    assert cached.attrs["stale"] is True
    assert cached.attrs["stale_age_hours"] == pytest.approx(3.0, abs=0.1)
    assert cached.attrs["source_errors"] == ["efinance: offline"]


def test_snapshot_fallback_rejects_cache_older_than_max_age(monkeypatch, tmp_path):
    cache_path = tmp_path / "snapshot.last_good.json"
    live = pd.DataFrame([{"code": "000001", "name": "示例", "price": 10.0}])
    live.attrs["snapshot_source"] = "good"
    monkeypatch.setattr("alphasift.snapshot.fetch_cn_snapshot", lambda source: live)
    fetch_snapshot_with_fallback(["good"], fallback_snapshot_path=cache_path)

    created_at = (datetime.now(timezone.utc) - timedelta(hours=3)).isoformat()
    payload = json.loads(cache_path.read_text(encoding="utf-8"))
    payload["created_at"] = created_at
    cache_path.write_text(json.dumps(payload), encoding="utf-8")

    monkeypatch.setattr(
        "alphasift.snapshot.fetch_cn_snapshot",
        lambda source: (_ for _ in ()).throw(RuntimeError("offline")),
    )

    with pytest.raises(RuntimeError, match="last_good_cache: cache stale_age_hours=.*exceeds max_age_hours=1"):
        fetch_snapshot_with_fallback(
            ["efinance"],
            fallback_snapshot_path=cache_path,
            fallback_max_age_hours=1,
        )


def test_fetch_snapshot_with_fallback_raises_all_errors(monkeypatch):
    monkeypatch.setattr(
        "alphasift.snapshot.fetch_cn_snapshot",
        lambda source: (_ for _ in ()).throw(RuntimeError(source)),
    )

    with pytest.raises(RuntimeError, match="a: a; b: b"):
        fetch_snapshot_with_fallback(["a", "b"])


def test_fetch_us_snapshot_single_ticker_with_multiindex(monkeypatch):
    import sys
    import types

    closes = [150.0 + i for i in range(20)]
    multi_cols = pd.MultiIndex.from_tuples([
        ("Close", "AAPL"), ("High", "AAPL"), ("Low", "AAPL"),
        ("Open", "AAPL"), ("Volume", "AAPL"),
    ], names=["Price", "Ticker"])
    hist_df = pd.DataFrame(
        {
            ("Close", "AAPL"): closes,
            ("High", "AAPL"): [c + 1 for c in closes],
            ("Low", "AAPL"): [c - 1 for c in closes],
            ("Open", "AAPL"): [c - 0.5 for c in closes],
            ("Volume", "AAPL"): [1_000_000] * 20,
        },
        index=pd.date_range("2026-05-01", periods=20),
    )
    hist_df.columns = multi_cols

    class FakeFastInfo:
        market_cap = 3_000_000_000_000
        shares = 15_000_000_000

    class FakeTicker:
        def __init__(self, ticker):
            self.fast_info = FakeFastInfo()

    download_kwargs: dict = {}

    def fake_download(*args, **kwargs):
        download_kwargs.update(kwargs)
        return hist_df

    fake_yf = types.ModuleType("yfinance")
    fake_yf.download = fake_download
    fake_yf.Ticker = FakeTicker
    monkeypatch.setitem(sys.modules, "yfinance", fake_yf)

    from alphasift.snapshot_us import fetch_us_snapshot
    df = fetch_us_snapshot(["AAPL"])

    assert len(df) == 1
    assert df.iloc[0]["code"] == "AAPL"
    assert df.iloc[0]["price"] > 0
    assert df.attrs["market"] == "us"
    assert df.attrs["quote_date"] == "2026-05-20"
    assert download_kwargs["end"] > pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d")


def test_fetch_us_snapshot_scrubs_nan_inf_volumes_and_failing_fast_info(monkeypatch):
    import sys
    import types

    multi_cols = pd.MultiIndex.from_tuples(
        [
            ("AAPL", "Close"),
            ("AAPL", "Volume"),
            ("BADINF", "Close"),
            ("BADINF", "Volume"),
        ],
        names=["Ticker", "Price"],
    )
    hist_df = pd.DataFrame(
        {
            ("AAPL", "Close"): [100.0, 102.0],
            ("AAPL", "Volume"): [float("nan"), float("nan")],
            ("BADINF", "Close"): [50.0, float("inf")],
            ("BADINF", "Volume"): [1_000.0, 1_000.0],
        },
        index=pd.date_range("2026-05-19", periods=2),
    )
    hist_df.columns = multi_cols

    class FlakyFastInfo:
        @property
        def market_cap(self):
            raise RuntimeError("fast_info unavailable")

        @property
        def shares(self):
            return float("nan")

    class FakeTicker:
        def __init__(self, ticker):
            self.fast_info = FlakyFastInfo()
            self.info = {
                "trailingPE": float("inf"),
                "priceToBook": float("nan"),
                "industry": None,
                "shortName": None,
            }

    fake_yf = types.ModuleType("yfinance")
    fake_yf.download = lambda *args, **kwargs: hist_df
    fake_yf.Ticker = FakeTicker
    monkeypatch.setitem(sys.modules, "yfinance", fake_yf)

    from alphasift.snapshot_us import fetch_us_snapshot

    df = fetch_us_snapshot(["AAPL", "BADINF"])

    assert list(df["code"]) == ["AAPL"]
    row = df.iloc[0]
    assert row["price"] == 102.0
    assert row["change_pct"] == 2.0
    assert row["amount"] == 0.0
    assert row["avg_amount"] == 0.0
    assert row["volume_ratio"] == 1.0
    assert row["total_mv"] == 0.0
    assert row["turnover_rate"] == 0.0
    assert pd.isna(row["pe_ratio"])
    assert row["industry"] == ""
    assert row["name"] == "AAPL"


def test_fetch_us_snapshot_and_daily_history_guard_malformed_inputs(monkeypatch):
    import sys
    import types

    closes = [100.0, 101.0, 102.0]
    multi_cols = pd.MultiIndex.from_tuples(
        [("Close", "AAPL"), ("Volume", "AAPL")],
    )  # unnamed MultiIndex levels
    hist_df = pd.DataFrame(
        {
            ("Close", "AAPL"): closes,
            ("Volume", "AAPL"): [500_000, 600_000, 700_000],
        },
        index=pd.date_range("2026-05-18", periods=3),
    )
    hist_df.columns = multi_cols

    class FakeTicker:
        def __init__(self, ticker):
            self.fast_info = types.SimpleNamespace(market_cap=1e11, shares=1e9)
            self.info = {
                "trailingPE": 25.0,
                "priceToBook": 5.0,
                "industry": float("nan"),
                "shortName": "N/A",
            }

    fake_yf = types.ModuleType("yfinance")
    fake_yf.download = lambda *args, **kwargs: hist_df
    fake_yf.Ticker = FakeTicker
    monkeypatch.setitem(sys.modules, "yfinance", fake_yf)

    from alphasift.snapshot_us import fetch_daily_history_yfinance, fetch_us_snapshot

    # Bare string tickers + zero/bool max_workers + unnamed MultiIndex + NaN/N/A info fields
    df = fetch_us_snapshot("aapl, ", max_workers=0)
    assert list(df["code"]) == ["AAPL"]
    assert df.iloc[0]["industry"] == ""
    assert df.iloc[0]["name"] == "AAPL"

    # Empty ticker list or None download raises clean RuntimeError rather than AttributeError
    with pytest.raises(RuntimeError):
        fetch_us_snapshot(["", "nan"])
    fake_yf.download = lambda *args, **kwargs: None
    with pytest.raises(RuntimeError):
        fetch_us_snapshot(["AAPL"])

    # Daily history scrubs +/-Inf & non-positive closes and guards bool lookback_days
    raw_daily = pd.DataFrame(
        {
            "Open": [10.0, 11.0, 12.0],
            "High": [10.5, 11.5, float("inf")],
            "Low": [9.5, 10.5, 11.5],
            "Close": [10.0, -5.0, float("inf")],
            "Volume": [100, 200, 300],
        },
        index=pd.date_range("2026-05-18", periods=3),
    )
    fake_yf.download = lambda *args, **kwargs: raw_daily
    cleaned = fetch_daily_history_yfinance("AAPL", lookback_days=True)  # type: ignore[arg-type]
    assert list(cleaned["收盘"]) == [10.0]


def test_fetch_sina_stops_when_snapshot_budget_is_spent(monkeypatch):
    import alphasift.snapshot as snapshot_module

    clock = {"now": 1000.0}
    timeouts = []

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return [{"code": f"{len(timeouts):06d}", "name": "x", "trade": "1"}] * 80

    def fake_get(url, **kwargs):
        timeouts.append(kwargs["timeout"])
        clock["now"] += 4.0  # each page takes 4s; the budget is 10s
        return FakeResponse()

    monkeypatch.setenv("ALPHASIFT_SNAPSHOT_CALL_TIMEOUT_SEC", "10")
    monkeypatch.setattr(snapshot_module.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr("alphasift.snapshot.requests.get", fake_get)

    with pytest.raises(TimeoutError, match="sina exceeded 10s snapshot budget after 3 pages"):
        _fetch_sina()

    # Read timeouts shrink with the remaining budget, connect timeout stays short.
    assert timeouts[0] == (5.0, 10.0)
    assert timeouts[2][1] == pytest.approx(2.0)


def test_page_budget_can_be_disabled(monkeypatch):
    from alphasift.snapshot import _PageBudget

    monkeypatch.setenv("ALPHASIFT_SNAPSHOT_CALL_TIMEOUT_SEC", "off")
    budget = _PageBudget("sina", per_request_timeout=15.0)

    assert budget.request_timeout() == (5.0, 15.0)


def test_fetch_em_datacenter_requests_ohlcv_bse_and_quote_date(monkeypatch):
    from alphasift.snapshot import _fetch_em_datacenter

    captured: list[dict] = []

    class FakeResp:
        def json(self):
            return {
                "success": True,
                "result": {
                    "count": 2,
                    "data": [
                        {
                            "SECUCODE": "000001.SZ",
                            "SECURITY_CODE": "000001",
                            "SECURITY_NAME_ABBR": "平安银行",
                            "NEW_PRICE": 11.2,
                            "OPEN_PRICE": 11.0,
                            "HIGH_PRICE": 11.3,
                            "LOW_PRICE": 10.95,
                            "PRE_CLOSE_PRICE": 11.05,
                            "VOLUME": 500000,
                            "CHANGE_RATE": 1.36,
                            "VOLUME_RATIO": 1.2,
                            "DEAL_AMOUNT": 560000000.0,
                            "TURNOVERRATE": 0.8,
                            "PE9": 5.5,
                            "PBNEWMRQ": 0.6,
                            "TOTAL_MARKET_CAP": 2.1e11,
                            "FREE_CAP": 2.0e11,
                            "INDUSTRY": "银行",
                            "MAX_TRADE_DATE": "2026-11-20",
                        },
                        {
                            "SECUCODE": "920000.BJ",
                            "SECURITY_CODE": "920000",
                            "SECURITY_NAME_ABBR": "安徽凤凰",
                            "NEW_PRICE": 22.5,
                            "OPEN_PRICE": 22.0,
                            "HIGH_PRICE": 22.9,
                            "LOW_PRICE": 21.8,
                            "PRE_CLOSE_PRICE": 21.9,
                            "VOLUME": 12000,
                            "CHANGE_RATE": 2.74,
                            "VOLUME_RATIO": 1.4,
                            "DEAL_AMOUNT": 27000000.0,
                            "TURNOVERRATE": 2.1,
                            "PE9": 18.0,
                            "PBNEWMRQ": 2.4,
                            "TOTAL_MARKET_CAP": 2.0e9,
                            "FREE_CAP": 1.2e9,
                            "INDUSTRY": "汽车零部件",
                            "MAX_TRADE_DATE": "2026-11-20",
                        },
                    ],
                },
            }

    def fake_em_get(url, *, params, headers, timeout):
        captured.append(params)
        return FakeResp()

    monkeypatch.setattr("alphasift.snapshot._eastmoney_get", fake_em_get)
    df = _fetch_em_datacenter()

    assert len(captured) == 1
    sty = captured[0]["sty"]
    for field in (
        "OPEN_PRICE",
        "HIGH_PRICE",
        "LOW_PRICE",
        "PRE_CLOSE_PRICE",
        "VOLUME",
        "FREE_CAP",
        "MAX_TRADE_DATE",
    ):
        assert field in sty
    assert "北京证券交易所" in captured[0]["filter"]
    assert df.attrs["snapshot_source"] == "em_datacenter"
    assert df.attrs["quote_date"] == "2026-11-20"
    assert df["code"].tolist() == ["000001", "920000"]
    assert df.loc[0, "OPEN_PRICE"] == 11.0
    assert df.loc[0, "circ_mv"] == pytest.approx(2.0e11)
    assert df.loc[1, "PRE_CLOSE_PRICE"] == 21.9
    assert df.loc[1, "circ_mv"] == pytest.approx(1.2e9)


def test_eastmoney_request_interval_ignores_nonfinite_and_invalid_env(monkeypatch):
    import math
    from alphasift.snapshot import (
        _EM_REQUEST_JITTER_SECONDS,
        _EM_REQUEST_MIN_INTERVAL_SECONDS,
        _eastmoney_request_interval_seconds,
        _float_env,
    )

    monkeypatch.setenv("ALPHASIFT_EASTMONEY_MIN_INTERVAL_SEC", "nan")
    monkeypatch.setenv("ALPHASIFT_EASTMONEY_JITTER_SEC", "-inf")
    assert _float_env("ALPHASIFT_EASTMONEY_MIN_INTERVAL_SEC", 1.5) == 1.5
    assert _float_env("ALPHASIFT_EASTMONEY_JITTER_SEC", 0.4) == 0.4

    delay = _eastmoney_request_interval_seconds()
    assert math.isfinite(delay)
    assert delay >= _EM_REQUEST_MIN_INTERVAL_SECONDS
    assert delay <= _EM_REQUEST_MIN_INTERVAL_SECONDS + _EM_REQUEST_JITTER_SECONDS

    monkeypatch.setenv("ALPHASIFT_EASTMONEY_MIN_INTERVAL_SEC", "bad-float")
    monkeypatch.setenv("ALPHASIFT_EASTMONEY_JITTER_SEC", "inf")
    assert _float_env("ALPHASIFT_EASTMONEY_MIN_INTERVAL_SEC", 2.0) == 2.0
    assert _float_env("ALPHASIFT_EASTMONEY_JITTER_SEC", 0.5) == 0.5
    assert math.isfinite(_eastmoney_request_interval_seconds())


def test_snapshot_health_and_persisted_health_scrub_nonfinite_and_bool(tmp_path):
    import json
    from alphasift.snapshot import (
        _SOURCE_HEALTH,
        _load_persisted_source_health,
        _order_sources_by_persisted_health,
        _record_persisted_outcome,
        _record_source_failure,
        _record_source_success,
        _save_persisted_source_health,
        _source_disabled_reason,
        snapshot_source_health_snapshot,
    )

    _SOURCE_HEALTH.clear()
    try:
        _SOURCE_HEALTH["em"] = {
            "successes": float("nan"),
            "failures": float("inf"),
            "total_failures": True,  # type: ignore[dict-item]
            "disabled_until": float("nan"),
            "last_rows": "bad",  # type: ignore[dict-item]
            "avg_rows": -10.0,
            "last_success_at": float("-inf"),
            "last_failure_at": True,  # type: ignore[dict-item]
        }
        assert _source_disabled_reason("em") is None
        _record_source_success("em", rows=float("nan"))  # type: ignore[arg-type]
        _record_source_success("em", rows=True)  # type: ignore[arg-type]
        _record_source_success("em", rows=25)
        _record_source_failure("sina", error="timeout")

        snap = snapshot_source_health_snapshot(["em", "sina"])
        assert snap["em"]["successes"] == 3.0
        assert snap["em"]["last_rows"] == 25.0
        assert snap["em"]["avg_rows"] == 25.0
        assert snap["sina"]["failures"] == 1.0
        json.dumps(snap, allow_nan=False)

        health_path = tmp_path / "snapshot_health.json"
        health_path.write_text(
            json.dumps(
                {
                    "version": 1,
                    "sources": {
                        "em": {
                            "last_success_at": float("nan"),
                            "last_failure_at": float("inf"),
                            "consecutive_failures": True,
                            "last_duration_sec": float("nan"),
                        },
                        "sina": {
                            "last_success_at": -5.0,
                            "last_failure_at": 100.0,
                            "consecutive_failures": 2,
                            "last_duration_sec": 1.25,
                        },
                    },
                },
                allow_nan=True,
            ),
            encoding="utf-8",
        )
        loaded = _load_persisted_source_health(health_path)
        assert loaded["em"]["last_success_at"] == 0.0
        assert loaded["em"]["last_failure_at"] == 0.0
        assert loaded["em"]["consecutive_failures"] == 0
        assert "last_duration_sec" not in loaded["em"]
        assert loaded["sina"]["last_success_at"] == 0.0
        assert loaded["sina"]["consecutive_failures"] == 2

        ordered, _ = _order_sources_by_persisted_health(["sina", "em"], loaded, now=150.0)
        assert ordered == ["em", "sina"]

        _record_persisted_outcome(loaded, "em", ok=False, started=float("nan"), error="bad")
        assert loaded["em"]["last_duration_sec"] == 0.0
        assert loaded["em"]["consecutive_failures"] == 1
        _save_persisted_source_health(health_path, loaded, touched={"em"})
        json.dumps(json.loads(health_path.read_text(encoding="utf-8")), allow_nan=False)
    finally:
        _SOURCE_HEALTH.clear()


def test_snapshot_guards_scalar_sources_bool_blank_paths_nonfinite_prices_and_malformed_em(
    monkeypatch, tmp_path
):
    from alphasift.snapshot import (
        _fetch_em_datacenter,
        _load_persisted_source_health,
        _normalize,
        _read_last_good_snapshot,
        _save_persisted_source_health,
        _write_last_good_snapshot,
        fetch_snapshot_with_fallback,
        market_snapshot_cache_path,
    )

    # Blank and bool paths are ignored cleanly without touching "." or raising TypeError.
    assert market_snapshot_cache_path("", "us") is None
    assert market_snapshot_cache_path("   ", "us") is None
    assert market_snapshot_cache_path(True, "us") is None  # type: ignore[arg-type]
    assert _load_persisted_source_health("") == {}
    assert _load_persisted_source_health(True) == {}  # type: ignore[arg-type]
    _save_persisted_source_health("", {"sina": {"failures": 1}})
    _save_persisted_source_health(True, {"sina": {"failures": 1}})  # type: ignore[arg-type]
    assert _read_last_good_snapshot("", required_columns=[], source_errors=[]) is None
    assert _read_last_good_snapshot(True, required_columns=[], source_errors=[]) is None  # type: ignore[arg-type]
    _write_last_good_snapshot("", pd.DataFrame([{"code": "000001", "price": 10.0}]))
    _write_last_good_snapshot(True, pd.DataFrame([{"code": "000001", "price": 10.0}]))  # type: ignore[arg-type]

    # Duplicate mapped columns and non-finite (inf) prices are cleaned cleanly.
    dup_df = pd.DataFrame([
        {"代码": "000001", "名称": "平安", "最新价": float("inf"), "price": 99.0, "日期": "2026-11-28"},
        {"代码": "000002", "名称": "万科", "最新价": "12.5", "price": 88.0, "日期": "2026-11-29"},
    ])
    normalized = _normalize(dup_df, source="akshare_em")
    assert normalized["code"].tolist() == ["000002"]
    assert normalized["price"].tolist() == [12.5]
    assert normalized.attrs["quote_date"] == "2026-11-29"

    monkeypatch.setattr("alphasift.snapshot.fetch_cn_snapshot", lambda src: normalized if src == "sina" else (_ for _ in ()).throw(RuntimeError("bad")))
    res = fetch_snapshot_with_fallback(
        sources="sina, unknown",  # type: ignore[arg-type]
        required_columns="code, price",  # type: ignore[arg-type]
        fallback_snapshot_path="",
        source_health_path=True,  # type: ignore[arg-type]
    )
    assert res["code"].tolist() == ["000002"]

    bad_cache = tmp_path / "bad_cache.json"
    bad_cache.write_text("[]", encoding="utf-8")
    cache_errs: list[str] = []
    assert (
        _read_last_good_snapshot(
            bad_cache,
            required_columns="code",  # type: ignore[arg-type]
            source_errors=cache_errs,
            max_age_hours=float("nan"),
        )
        is None
    )
    assert any("malformed cache payload" in err for err in cache_errs)

    class _MalformedEmResp:
        def json(self):
            return ["unexpected-list"]

    monkeypatch.setattr("alphasift.snapshot._eastmoney_get", lambda *a, **kw: _MalformedEmResp())
    with pytest.raises(RuntimeError, match="malformed payload"):
        _fetch_em_datacenter()

    class _BadCountEmResp:
        def json(self):
            return {
                "success": True,
                "result": {
                    "count": "not-an-int",
                    "data": [
                        {"SECURITY_CODE": "000001", "SECURITY_NAME_ABBR": "平安", "NEW_PRICE": 10.5}
                    ],
                },
            }

    monkeypatch.setattr("alphasift.snapshot._eastmoney_get", lambda *a, **kw: _BadCountEmResp())
    em_df = _fetch_em_datacenter()
    assert em_df["code"].tolist() == ["000001"]


def test_snapshot_us_guards_universe_price_ticker_multiindex_bool_closes_and_dup_cols(monkeypatch):
    import sys
    import types
    from alphasift.snapshot_us import fetch_daily_history_yfinance, fetch_us_snapshot, fetch_us_universe

    monkeypatch.setenv("ALPHASIFT_US_TICKERS", " aapl, N/A, -, AAPL, msft ")
    assert fetch_us_universe(" env ") == ["AAPL", "MSFT"]
    assert fetch_us_universe(None) == ["AAPL", "MSFT"]  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Unknown US universe source"):
        fetch_us_universe(True)  # type: ignore[arg-type]

    # Multi-ticker download with (Price, Ticker) MultiIndex and boolean Close row
    multi_df = pd.DataFrame(
        {
            ("Close", "AAPL"): [100.0, 102.0, True],
            ("Volume", "AAPL"): [500_000, 600_000, 700_000],
            ("Close", "MSFT"): [True, True, False],
            ("Volume", "MSFT"): [100_000, 100_000, 100_000],
        },
        index=pd.date_range("2026-05-18", periods=3),
    )
    multi_df.columns = pd.MultiIndex.from_tuples(multi_df.columns, names=["Price", "Ticker"])

    class FakeTicker:
        def __init__(self, ticker):
            self.fast_info = types.SimpleNamespace(market_cap=1e11, shares=1e9)
            self.info = {"trailingPE": 25.0, "priceToBook": 5.0, "industry": "Tech", "shortName": ticker}

    fake_yf = types.ModuleType("yfinance")
    fake_yf.download = lambda *args, **kwargs: multi_df
    fake_yf.Ticker = FakeTicker
    monkeypatch.setitem(sys.modules, "yfinance", fake_yf)

    snap = fetch_us_snapshot(["AAPL", "MSFT"])
    assert list(snap["code"]) == ["AAPL"]
    # True in last Close slot must be filtered out rather than yielding price=1.0
    assert float(snap.iloc[0]["price"]) == 102.0

    # Duplicate Close columns + bool Close row + whitespace ticker in fetch_daily_history_yfinance
    dup_hist = pd.concat(
        [
            pd.DataFrame(
                {"Open": [10.0, 11.0], "High": [10.5, 11.5], "Low": [9.5, 10.5], "Close": [10.0, True], "Volume": [100, 200]},
                index=pd.date_range("2026-05-18", periods=2),
            ),
            pd.DataFrame({"Close": [999.0, 999.0]}, index=pd.date_range("2026-05-18", periods=2)),
        ],
        axis=1,
    )
    seen_downloads: list[object] = []
    fake_yf.download = lambda ticker, *args, **kwargs: seen_downloads.append(ticker) or dup_hist
    daily_df = fetch_daily_history_yfinance(" aapl ")
    assert seen_downloads == ["AAPL"]
    assert list(daily_df["收盘"]) == [10.0]

    for bad_ticker in ("", "N/A", True):
        with pytest.raises(RuntimeError, match="Invalid US ticker"):
            fetch_daily_history_yfinance(bad_ticker)  # type: ignore[arg-type]

