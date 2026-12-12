from datetime import datetime, timedelta, timezone
import json
import threading
import time

import pandas as pd

import alphasift.candidate_context as candidate_context
from alphasift.candidate_context import (
    classify_announcement_categories,
    classify_negative_events,
    collect_candidate_context,
    fetch_stock_fund_flow_summary,
    fetch_stock_quote_summary,
    reset_provider_cooldowns,
)


def test_collect_candidate_context_uses_requested_providers(monkeypatch):
    class FakeAkshare:
        @staticmethod
        def stock_news_em(symbol):
            return pd.DataFrame([
                {"发布时间": "2026-04-28", "文章来源": "测试", "新闻标题": f"{symbol} 获资金关注"},
            ])

        @staticmethod
        def stock_individual_fund_flow(stock, market):
            return pd.DataFrame([
                {"日期": "2026-04-28", "主力净流入-净额": "1000万", "主力净流入-净占比": "3.5%"},
            ])

    monkeypatch.setitem(__import__("sys").modules, "akshare", FakeAkshare)
    candidates = pd.DataFrame([{"code": 1.0, "name": "平安银行"}])

    rows, errors = collect_candidate_context(
        candidates,
        providers=["news", "fund_flow"],
    )

    assert errors == []
    assert rows[0]["code"] == "000001"
    assert "获资金关注" in rows[0]["news"]
    assert "主力净流入" in rows[0]["fund_flow"]
    assert rows[0]["source_count"] == 2
    assert rows[0]["source_confidence"] == 1.0
    assert rows[0]["source_weight_score"] == 1.0
    assert "新闻:" in rows[0]["context_summary"]
    assert isinstance(rows[0]["event_tags"], list)
    assert isinstance(rows[0]["negative_event_flags"], list)


def test_fetch_stock_quote_summary_parses_tencent_quote(monkeypatch):
    captured = {}
    parts = [""] * 50
    parts[1] = "平安银行"
    parts[3] = "11.24"
    parts[32] = "2.74"
    parts[33] = "11.25"
    parts[34] = "10.88"
    parts[37] = "226304"
    parts[38] = "1.05"
    parts[39] = "5.07"
    parts[44] = "2181.19"
    parts[45] = "2181.23"

    class FakeResponse:
        text = 'v_sz000001="' + "~".join(parts) + '";'

        def raise_for_status(self):
            return None

    def fake_get(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return FakeResponse()

    monkeypatch.setattr("alphasift.candidate_context.requests.get", fake_get)

    summary = fetch_stock_quote_summary("1")

    assert captured["url"] == "https://qt.gtimg.cn/q=sz000001"
    assert captured["headers"]["User-Agent"] == "Mozilla/5.0"
    assert "现价=11.24" in summary
    assert "换手率=1.05" in summary
    assert "市盈率=5.07" in summary


def test_collect_candidate_context_supports_quote_provider(monkeypatch):
    monkeypatch.setattr(
        candidate_context,
        "fetch_stock_quote_summary",
        lambda code: "现价=11.24，市盈率=5.07，换手率=1.05",
    )
    candidates = pd.DataFrame([{"code": "000001", "name": "平安银行"}])

    rows, errors = collect_candidate_context(candidates, providers=["quote"])

    assert errors == []
    assert rows[0]["quote"] == "现价=11.24，市盈率=5.07，换手率=1.05"
    assert rows[0]["source_count"] == 1
    assert rows[0]["source_confidence"] == 1.0
    assert "行情估值:现价=11.24" in str(rows[0]["context_summary"])


def test_collect_candidate_context_concurrent_fetch_preserves_candidate_order(monkeypatch):
    barrier = threading.Barrier(2)

    def fake_news_summary(code, *, limit=3):
        barrier.wait(timeout=1)
        if code == "000001":
            time.sleep(0.05)
        return f"{code} 获资金关注"

    monkeypatch.setattr(candidate_context, "fetch_stock_news_summary", fake_news_summary)
    candidates = pd.DataFrame(
        [
            {"code": "000001", "name": "平安银行"},
            {"code": "000002", "name": "万科A"},
        ]
    )

    rows, errors = collect_candidate_context(candidates, providers=["news"])

    assert errors == []
    assert [row["code"] for row in rows] == ["000001", "000002"]
    assert rows[0]["news"] == "000001 获资金关注"
    assert rows[1]["news"] == "000002 获资金关注"


def test_collect_candidate_context_records_row_errors_without_aborting_other_candidates(monkeypatch):
    def fake_news_summary(code, *, limit=3):
        if code == "000001":
            raise ConnectionError("disconnect")
        return f"{code} 获资金关注"

    monkeypatch.setattr(candidate_context, "fetch_stock_news_summary", fake_news_summary)
    candidates = pd.DataFrame(
        [
            {"code": "000001", "name": "平安银行"},
            {"code": "000002", "name": "万科A"},
        ]
    )

    rows, errors = collect_candidate_context(candidates, providers=["news"])

    assert [row["code"] for row in rows] == ["000002"]
    assert errors == ["000001 news: disconnect"]


def test_collect_candidate_context_uses_cache(monkeypatch, tmp_path):
    calls = []
    calls_lock = threading.Lock()

    def fake_news_summary(code, *, limit=3):
        with calls_lock:
            calls.append(code)
        return f"{code} 首次抓取"

    monkeypatch.setattr(candidate_context, "fetch_stock_news_summary", fake_news_summary)
    candidates = pd.DataFrame(
        [
            {"code": "000001", "name": "平安银行"},
            {"code": "000002", "name": "万科A"},
        ]
    )

    first, _ = collect_candidate_context(
        candidates,
        providers=["news"],
        cache_dir=tmp_path,
    )
    second, _ = collect_candidate_context(
        candidates,
        providers=["news"],
        cache_dir=tmp_path,
    )

    assert sorted(calls) == ["000001", "000002"]
    assert second == first


def test_collect_candidate_context_enriches_legacy_cache(tmp_path):
    cache = tmp_path / "000001_news.json"
    cache.write_text(
        """
        {
          "cached_at": "CURRENT_TIME",
          "row": {
            "code": "000001",
            "name": "平安银行",
            "news": "公司公告回购计划，收到监管问询函",
            "context_summary": "新闻:旧摘要"
          }
        }
        """.replace("CURRENT_TIME", datetime.now().isoformat()),
        encoding="utf-8",
    )
    candidates = pd.DataFrame([{"code": "000001", "name": "平安银行"}])

    rows, errors = collect_candidate_context(
        candidates,
        providers=["news"],
        cache_dir=tmp_path,
    )

    assert errors == []
    assert "回购增持" in rows[0]["event_tags"]
    assert "监管" in rows[0]["negative_event_flags"]
    assert "负面风险:监管" in rows[0]["context_summary"]


def test_collect_candidate_context_partial_sources_have_partial_confidence(monkeypatch):
    class FakeAkshare:
        @staticmethod
        def stock_news_em(symbol):
            return pd.DataFrame([
                {"发布时间": "2026-04-28", "新闻标题": f"{symbol} 获资金关注"},
            ])

        @staticmethod
        def stock_individual_fund_flow(stock, market):
            return pd.DataFrame()

    monkeypatch.setitem(__import__("sys").modules, "akshare", FakeAkshare)
    candidates = pd.DataFrame([{"code": "000001", "name": "平安银行"}])

    rows, errors = collect_candidate_context(
        candidates,
        providers=["news", "fund_flow"],
    )

    assert errors == []
    assert rows[0]["source_count"] == 1
    assert rows[0]["source_confidence"] == 0.5
    assert rows[0]["source_weight_score"] == 0.4643


def test_collect_candidate_context_accepts_custom_source_weights(monkeypatch):
    class FakeAkshare:
        @staticmethod
        def stock_news_em(symbol):
            return pd.DataFrame([
                {"发布时间": "2026-04-28", "新闻标题": f"{symbol} 获资金关注"},
            ])

        @staticmethod
        def stock_zh_a_disclosure_report_cninfo(**kwargs):
            return pd.DataFrame()

    monkeypatch.setitem(__import__("sys").modules, "akshare", FakeAkshare)
    candidates = pd.DataFrame([{"code": "000001", "name": "平安银行"}])

    rows, errors = collect_candidate_context(
        candidates,
        providers=["news", "announcement"],
        source_weights={"news": 0.5, "announcement": 2.0},
    )

    assert errors == []
    assert rows[0]["source_confidence"] == 0.5
    assert rows[0]["source_weight_score"] == 0.2


def test_classify_negative_events_from_announcement_text():
    row = {
        "code": "000001",
        "announcement": "股东拟减持股份，公司收到监管问询函",
        "news": "公司公告回购计划",
    }

    flags = classify_negative_events(row)

    assert "减持" in flags
    assert "监管" in flags


def test_classify_announcement_categories_from_announcement_text():
    row = {
        "code": "000001",
        "announcement": "公司发布年度业绩预增公告，并披露股份回购方案",
    }

    categories = classify_announcement_categories(row)

    assert "业绩" in categories
    assert "回购增持" in categories


def test_classify_negative_events_disambiguates_false_positives_and_falls_back_to_search(monkeypatch):
    # Benign routine filings must NOT trigger false alarms
    benign_cases = [
        "2026-10-30 关于计提资产减值准备的公告",
        "2026-10-28 2026年度第一期科技创新债券发行结果公告",
        "2026-11-15 关于控股股东部分股份解除质押的公告",
        "2026-11-18 关于股东承诺不减持及提前终止减持计划的公告",
        "2026-11-12 关于收到诉讼胜诉判决及结案的公告",
        "2026-11-14 FIRST BEST STOCK LISTING announcement",
    ]
    for title in benign_cases:
        assert classify_negative_events({"announcement": title}) == [], f"false positive for: {title}"

    # Genuine severe or mixed cases MUST still trigger
    assert "财务风险" in classify_negative_events({"announcement": "关于大额计提资产减值准备并预计亏损的公告"})
    assert "业绩压力" in classify_negative_events({"announcement": "关于大额计提资产减值准备并预计亏损的公告"})
    assert "减持" in classify_negative_events({"announcement": "部分股东承诺不减持 | 实控人拟减持3%"})
    assert "退市风险" in classify_negative_events({"announcement": "关于公司股票被实施*ST退市风险警示的公告"})
    assert "诉讼风险" in classify_negative_events({"announcement": "2026-11-10 关于控股股东涉诉进展公告"})
    assert "质押冻结" in classify_negative_events({"announcement": "2026-11-07 华友钴业关于控股股东部分股份质押的公告"})
    assert "诉讼风险" not in classify_negative_events({"announcement": "2026-11-07 华友钴业关于控股股东部分股份质押的公告"})

    # fetch_stock_news_summary falls back to web search when akshare stock_news_em is empty
    class EmptyAkshare:
        @staticmethod
        def stock_news_em(symbol):
            return pd.DataFrame()

    monkeypatch.setitem(__import__("sys").modules, "akshare", EmptyAkshare)
    monkeypatch.setattr(
        "alphasift.market_news.search_stock_news_via_web",
        lambda query, *, limit=3: [{"published_at": "11-20", "source": "Tavily", "title": "601668 签重大工程合同"}],
    )
    out = candidate_context.fetch_stock_news_summary("601668", limit=2)
    assert "签重大工程合同" in out


def test_fetch_cn_market_news_dedupes_filters_noise_and_falls_back(monkeypatch, tmp_path):
    from alphasift.market_news import fetch_cn_market_news, search_stock_news_via_web

    class _Resp:
        def __init__(self, status_code: int, body: dict):
            self.status_code = status_code
            self._body = body

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                raise RuntimeError(f"HTTP {self.status_code} api_key=tvly-secret-12345")

        def json(self) -> dict:
            return self._body

    def fake_get(url: str, **kwargs):
        if "eastmoney.com" in url:
            return _Resp(200, {
                "data": {
                    "fastNewsList": [
                        {"title": "互动平台：某公司回复投资者提问", "summary": "", "showTime": "2026-11-20 15:05:00"},
                        {"title": "央行开展逆回购操作呵护月末流动性", "summary": "政策信号", "showTime": "2026-11-20 15:30:00"},
                        {"title": "证监会发布市值管理新规指引", "summary": "", "showTime": "2026-11-20 16:10:00"},
                    ]
                }
            })
        if "10jqka.com.cn" in url:
            return _Resp(200, {
                "data": {
                    "list": [
                        {"title": "央行开展逆回购操作呵护月末流动性", "digest": "dup", "rtime": "2026-11-20 15:31:00"},
                        {"title": "半导体国产替代板块尾盘异动", "digest": "板块拉升", "rtime": "2026-11-20 14:55:00"},
                    ]
                }
            })
        raise RuntimeError("offline")

    monkeypatch.setattr("alphasift.market_news.requests.get", fake_get)
    items, sources, errs = fetch_cn_market_news(limit=3, trade_date="2026-11-20", cache_dir=tmp_path)
    assert not errs
    assert "东方财富7x24" in sources
    titles = [x["title"] for x in items]
    # Duplicate excluded, low-signal 互动平台 deprioritized when sufficient clean headlines exist
    assert len(titles) == 3
    assert "互动平台：某公司回复投资者提问" not in titles
    assert "央行开展逆回购操作呵护月末流动性" in titles

    # Error redaction on Tavily web fallback
    def broken_post(url: str, **kwargs):
        raise RuntimeError("boom key=tvly-super-secret-xyz")

    monkeypatch.setattr("alphasift.market_news.requests.post", broken_post)
    monkeypatch.setenv("TAVILY_API_KEYS", "tvly-super-secret-xyz")
    assert search_stock_news_via_web("test query") == []


def test_market_news_handles_malformed_containers_timestamps_and_cache(monkeypatch, tmp_path):
    import json
    from datetime import datetime, timezone
    from alphasift.market_news import _format_pub_time, _read_news_cache, fetch_cn_market_news

    assert _format_pub_time("123") == ""
    assert _format_pub_time("²") == ""
    assert _format_pub_time("2026-11-27T08:30:00Z") == "11-27 08:30"
    epoch_out = _format_pub_time("1764201600000")
    assert "-" in epoch_out and ":" in epoch_out

    class _Resp:
        status_code = 200

        def __init__(self, body):
            self._body = body

        def raise_for_status(self) -> None:
            return None

        def json(self):
            return self._body

    def fake_get(url: str, **kwargs):
        if "eastmoney.com" in url:
            return _Resp({"data": ["unexpected-list"]})
        if "10jqka.com.cn" in url:
            return _Resp({"data": "unexpected-str"})
        return _Resp({"result": {"data": ["bad-feed-container"]}})

    monkeypatch.setattr("alphasift.market_news.requests.get", fake_get)
    items, sources, errs = fetch_cn_market_news(
        limit=3,
        trade_date="../escape",
        cache_dir=tmp_path,
        tavily_keys=[],
        serpapi_keys=[],
    )
    assert items == []
    assert sources == []
    assert errs == []

    # Cache validation with timezone-aware timestamp, bool TTL rejection, and corrupted payloads.
    cache_file = tmp_path / "market_news_cn_test.json"
    cache_file.write_text(
        json.dumps({
            "cached_at": datetime.now(timezone.utc).isoformat(),
            "items": [{"title": "Valid headline", "source": "Test"}],
            "sources": ["Test"],
        }),
        encoding="utf-8",
    )
    assert _read_news_cache(cache_file, ttl_hours=True) is None
    loaded = _read_news_cache(cache_file, ttl_hours=2)
    assert loaded is not None and loaded["items"][0]["title"] == "Valid headline"

    bad_cache = tmp_path / "market_news_cn_bad.json"
    bad_cache.write_text("[]", encoding="utf-8")
    assert _read_news_cache(bad_cache, ttl_hours=2) is None


def test_fetch_stock_fund_flow_summary_supports_akshare_1_20_rename(monkeypatch):
    seen_calls: list[tuple[str, dict[str, object]]] = []

    class FakeAkNew:
        @staticmethod
        def stock_fund_flow_individual_hist_em(symbol):
            seen_calls.append(("new", {"symbol": symbol}))
            return pd.DataFrame([
                {"日期": "2026-11-24", "主力净流入-净额": "2.1亿", "主力净流入-净占比": "6.2%"},
            ])

    monkeypatch.setitem(__import__("sys").modules, "akshare", FakeAkNew)
    summary_new = fetch_stock_fund_flow_summary("600519")
    assert seen_calls == [("new", {"symbol": "600519"})]
    assert "主力净流入-净额=2.1亿" in summary_new

    class FakeAkLegacy:
        @staticmethod
        def stock_individual_fund_flow(stock, market):
            seen_calls.append(("legacy", {"stock": stock, "market": market}))
            return pd.DataFrame([
                {"日期": "2026-11-24", "主力净流入-净额": "-800万"},
            ])

    monkeypatch.setitem(__import__("sys").modules, "akshare", FakeAkLegacy)
    summary_legacy = fetch_stock_fund_flow_summary("000001")
    assert seen_calls[-1] == ("legacy", {"stock": "000001", "market": "sz"})
    assert "主力净流入-净额=-800万" in summary_legacy


def test_fund_flow_rate_limit_trips_circuit_breaker_and_collapses_errors(monkeypatch):
    reset_provider_cooldowns()
    calls: list[str] = []

    def fake_news(code, *, limit=3):
        return f"{code} 新闻正常"

    def fake_fund_flow(code):
        calls.append(code)
        raise ConnectionError(
            "东方财富 push2 行情服务器断开了连接，通常是短时间内请求过多，当前 IP 被临时限流。"
            "首次限流一般约 5 分钟后恢复，反复触发后可能需要 40 分钟以上；等待期间不要重复调用东方财富的行情接口。"
        )

    monkeypatch.setattr(candidate_context, "fetch_stock_news_summary", fake_news)
    monkeypatch.setattr(candidate_context, "fetch_stock_fund_flow_summary", fake_fund_flow)
    candidates = pd.DataFrame([
        {"code": "600699", "name": "均胜电子"},
        {"code": "688308", "name": "欧科亿"},
        {"code": "002414", "name": "高德红外"},
        {"code": "000021", "name": "深科技"},
    ])
    try:
        rows, errors = collect_candidate_context(candidates, max_rows=4, providers=["news", "fund_flow"])
        assert len(calls) == 1
        assert len(rows) == 4
        assert len(errors) == 2
        assert len(errors[0]) <= 160
        assert "fund_flow:" in errors[0]
        assert errors[1] == "fund_flow: provider cooldown active (skipped 3 candidates)"

        # Subsequent batch in the same process should keep fund_flow skipped cleanly (0 calls)
        rows2, errors2 = collect_candidate_context(candidates.head(2), max_rows=2, providers=["news", "fund_flow"])
        assert len(calls) == 1
        assert len(rows2) == 2
        assert errors2 == ["fund_flow: provider cooldown active (skipped 2 candidates)"]

        # Resetting cooldown restores normal fund_flow calls immediately
        reset_provider_cooldowns()
        monkeypatch.setattr(candidate_context, "fetch_stock_fund_flow_summary", lambda code: f"{code} 主力净流入=500万")
        rows3, errors3 = collect_candidate_context(candidates.head(1), max_rows=1, providers=["news", "fund_flow"])
        assert errors3 == []
        assert "500万" in str(rows3[0]["fund_flow"])
    finally:
        reset_provider_cooldowns()


def test_fund_flow_non_rate_limit_error_does_not_trip_cooldown(monkeypatch):
    reset_provider_cooldowns()

    def fake_fund_flow(code):
        if code == "600001":
            raise ValueError("bad symbol payload")
        return f"{code} 主力净流入=100万"

    monkeypatch.setattr(candidate_context, "fetch_stock_fund_flow_summary", fake_fund_flow)
    candidates = pd.DataFrame([
        {"code": "600001", "name": "A"},
        {"code": "600002", "name": "B"},
    ])
    try:
        rows, errors = collect_candidate_context(candidates, max_rows=2, providers=["fund_flow"])
        assert errors == ["600001 fund_flow: bad symbol payload"]
        assert [row["code"] for row in rows] == ["600002"]
        assert "100万" in str(rows[0]["fund_flow"])
    finally:
        reset_provider_cooldowns()


def test_candidate_source_cache_recovers_partial_failure_without_extending_other_ttl(monkeypatch, tmp_path):
    now = datetime(2026, 11, 25, 17, tzinfo=timezone(timedelta(hours=8)))
    monkeypatch.setattr(candidate_context, "_cn_now", lambda: now)
    monkeypatch.delenv("LLM_CANDIDATE_CONTEXT_TUSHARE_FALLBACK", raising=False)
    calls = []

    def fake_news(code, *, limit):
        calls.append(("news", limit))
        return "公司有订单"

    def fake_announcement(code, *, limit):
        calls.append(("announcement", limit))
        if len(calls) == 2:
            raise RuntimeError("token=secret")
        return "股东拟减持3%"

    monkeypatch.setattr(candidate_context, "fetch_stock_news_summary", fake_news)
    monkeypatch.setattr(candidate_context, "fetch_stock_announcement_summary", fake_announcement)
    df = pd.DataFrame([{"code": "600001"}])
    options = dict(providers=["news", "announcements"], cache_dir=tmp_path, cache_ttl_hours=1)
    rows, errors = collect_candidate_context(df, **options)
    assert rows[0]["source_status"] == {"news": "ok", "announcement": "error"}
    assert rows[0]["negative_event_flags"] == []
    assert rows[0]["source_confidence"] == 0.5
    assert errors and "secret" not in str(errors)
    assert all("secret" not in p.read_text() for p in tmp_path.rglob("*.json"))
    now += timedelta(minutes=4)
    rows, errors = collect_candidate_context(df, **options, source_weights={"news": 1, "announcement": 3})
    assert rows[0]["source_weight_score"] == 0.25
    assert "announcement: cached error" in errors[0]
    assert len(calls) == 2
    now += timedelta(minutes=1)
    rows, errors = collect_candidate_context(df, **options)
    assert not errors
    assert calls == [("news", 3), ("announcement", 3), ("announcement", 3)]
    assert rows[0]["negative_event_flags"] == ["减持"]
    assert rows[0]["source_count"] == 2 and rows[0]["source_confidence"] == 1.0
    assert "负面风险:减持" in rows[0]["context_summary"]
    now += timedelta(minutes=55)
    collect_candidate_context(df, **options)
    assert calls[3:] == [("news", 3)]
    collect_candidate_context(df, providers=["announcement", "news"], cache_dir=tmp_path, news_limit=2)
    assert calls[4:] == [("news", 2)]


def test_candidate_source_cache_reuses_success_during_fund_flow_cooldown(monkeypatch, tmp_path):
    now = datetime(2026, 11, 25, 17, tzinfo=timezone(timedelta(hours=8)))
    monkeypatch.setattr(candidate_context, "_cn_now", lambda: now)
    monkeypatch.delenv("LLM_CANDIDATE_CONTEXT_TUSHARE_FALLBACK", raising=False)
    monkeypatch.setattr(candidate_context, "_PROVIDER_COOLDOWN_UNTIL", {})
    calls = []

    def fake_flow(code):
        calls.append(code)
        if len(calls) == 1:
            raise TimeoutError("backend timed out")
        return "主力净流入=5万"

    monkeypatch.setattr(candidate_context, "fetch_stock_fund_flow_summary", fake_flow)
    monkeypatch.setattr(candidate_context, "fetch_stock_news_summary", lambda code, limit: "新闻")
    df = pd.DataFrame([{"code": "600001"}, {"code": "600002"}])
    options = dict(providers=["news", "fund_flow"], cache_dir=tmp_path)
    rows, errors = collect_candidate_context(df, **options)
    assert {r["source_status"]["fund_flow"] for r in rows} == {"error", "cooldown"}
    assert len(errors) == 2 and len(calls) == 1
    rows, errors = collect_candidate_context(df, **options)
    assert all(r["source_status"]["fund_flow"] == "cooldown" for r in rows)
    assert errors == ["fund_flow: provider cooldown active (skipped 2 candidates)"]
    assert len(calls) == 1
    reset_provider_cooldowns()
    now += timedelta(minutes=6)
    rows, errors = collect_candidate_context(df, **options)
    assert not errors and len(calls) == 3
    assert all(r["source_status"]["fund_flow"] == "ok" for r in rows)
    candidate_context._trip_provider_cooldown("fund_flow")
    rows, errors = collect_candidate_context(df, providers=["fund_flow"], cache_dir=tmp_path)
    assert not errors and len(calls) == 3 and all(r["source_count"] == 1 for r in rows)


def test_candidate_cache_single_fill_empty_retry_and_cn_day_boundary(monkeypatch, tmp_path):
    now = datetime(2026, 11, 25, 23, 50, tzinfo=timezone(timedelta(hours=8)))
    monkeypatch.setattr(candidate_context, "_cn_now", lambda: now)
    calls = []

    def fake_news(code, *, limit):
        calls.append(code)
        time.sleep(0.01)
        return "" if len(calls) == 1 else "新闻"

    monkeypatch.setattr(candidate_context, "fetch_stock_news_summary", fake_news)
    df = pd.DataFrame([{"code": "600001"}] * 4)
    options = dict(providers=["news"], cache_dir=tmp_path)
    assert collect_candidate_context(df, **options) == ([], [])
    assert len(calls) == 1
    now += timedelta(minutes=6)
    rows, errors = collect_candidate_context(df, **options)
    assert not errors and len(rows) == 4 and len(calls) == 2
    now += timedelta(minutes=5)
    collect_candidate_context(df, **options)
    assert len(calls) == 3
    now -= timedelta(minutes=1)
    collect_candidate_context(df, **options)
    assert len(calls) == 4  # Reject future-dated observations even on the same day.
    collect_candidate_context(df.head(1), cache_ttl_hours=0, **options)
    assert len(calls) == 5


def test_candidate_legacy_partial_cache_only_reuses_available_text(monkeypatch, tmp_path):
    legacy = {
        "cached_at": datetime.now(timezone.utc).isoformat(),
        "row": {"code": "600001", "news": "回购", "fund_flow": "", "source_confidence": 0.5},
    }
    (tmp_path / "600001_news_fund_flow.json").write_text(json.dumps(legacy), encoding="utf-8")
    monkeypatch.setattr(candidate_context, "fetch_stock_news_summary", lambda *a, **kw: "unexpected")
    monkeypatch.setattr(candidate_context, "fetch_stock_fund_flow_summary", lambda code: "主力净流入=15万")
    rows, errors = collect_candidate_context(
        pd.DataFrame([{"code": "600001"}]), providers=["news", "fund_flow"], cache_dir=tmp_path,
    )
    assert not errors and rows[0]["news"] == "回购"
    assert rows[0]["fund_flow"] == "主力净流入=15万" and rows[0]["source_confidence"] == 1.0


def test_fund_flow_uses_latest_dated_observation_and_skips_empty_values(monkeypatch):
    data = pd.DataFrame([
        {"日期": "2026-12-10", "主力净流入-净额": "5万"},
        {"日期": "2026-12-09", "主力净流入-净额": "3万"},
    ])

    class FakeAk:
        @staticmethod
        def stock_fund_flow_individual_hist_em(symbol):
            return data

    monkeypatch.setitem(__import__("sys").modules, "akshare", FakeAk)
    assert fetch_stock_fund_flow_summary("600001") == "日期=2026-12-10，主力净流入-净额=5万"
    data.at[0, "主力净流入-净额"] = "--"
    assert fetch_stock_fund_flow_summary("600001") == ""


def test_fund_flow_mismatch_expires_early_and_revalidates_cached_date(monkeypatch, tmp_path):
    now = datetime(2026, 12, 10, 18, tzinfo=timezone(timedelta(hours=8)))
    monkeypatch.setattr(candidate_context, "_cn_now", lambda: now)
    monkeypatch.delenv("LLM_CANDIDATE_CONTEXT_TUSHARE_FALLBACK", raising=False)
    days = iter(["2026-12-09", "2026-12-09", "2026-12-10"])
    monkeypatch.setattr(candidate_context, "fetch_stock_fund_flow_summary",
                        lambda code: f"日期={next(days)}，主力净流入=4万")
    df = pd.DataFrame([{"code": "600001", "trade_date": "20261209"}])
    options = dict(providers=["fund_flow"], cache_dir=tmp_path)
    first, errors = collect_candidate_context(df, **options)
    assert not errors and "2026-12-09" in first[0]["fund_flow"]
    df.at[0, "trade_date"] = "20261210"
    assert collect_candidate_context(df, **options) == ([], ["600001 fund_flow: date mismatch"])
    assert "cached error" in collect_candidate_context(df, **options)[1][0]
    now += timedelta(minutes=5)
    retry, errors = collect_candidate_context(df, **options)
    assert not errors and "2026-12-10" in retry[0]["fund_flow"]


def test_verified_session_pins_undated_snapshots_and_rejects_stale_stocks(monkeypatch, tmp_path):
    monkeypatch.setattr(candidate_context, "_PROVIDER_COOLDOWN_UNTIL", {})
    monkeypatch.setattr(candidate_context, "fetch_stock_news_summary", lambda code, limit: "新闻")
    monkeypatch.setattr(candidate_context, "fetch_stock_fund_flow_summary",
                        lambda code: "日期=2026-12-09，主力净流入=7万")
    fallback_dates = []

    def fallback(code, quote_date, now):
        fallback_dates.append(quote_date)
        return ""

    monkeypatch.setattr(candidate_context, "fallback_fund_flow", fallback)
    df = pd.DataFrame([{"code": "600001"}])
    opts = dict(providers=["news", "fund_flow"], cache_dir=tmp_path)
    cached, _ = collect_candidate_context(df, **opts)
    assert "fund_flow" in cached[0]
    rows, errors = collect_candidate_context(df, **opts, trade_date="2026-12-10")
    assert errors == ["600001 fund_flow: date mismatch"]
    assert fallback_dates == ["2026-12-10"] and "fund_flow" not in rows[0]
    df["trade_date"] = "20261209"
    rows, errors = collect_candidate_context(df, **opts, trade_date="2026-12-10")
    assert errors == ["600001 fund_flow: snapshot date mismatch"]
    assert rows[0]["news"] == "新闻" and rows[0]["source_status"]["fund_flow"] == "error"
    assert len(fallback_dates) == 1


def test_same_day_fund_flow_backup_once_per_session_with_optional_credentials(monkeypatch, tmp_path):
    from alphasift import tushare_flow

    monkeypatch.setattr(tushare_flow, "_session", None)
    monkeypatch.setattr(candidate_context, "_PROVIDER_COOLDOWN_UNTIL", {})
    now = datetime(2026, 12, 10, 18, tzinfo=timezone(timedelta(hours=8)))
    monkeypatch.setattr(candidate_context, "_cn_now", lambda: now)
    for var in ("TUSHARE_API_URL", "TUSHARE_HTTP_URL", "TUSHARE_API_TOKEN", "TUSHARE_TOKEN", "TUSHARE_TRADE_DATE",
                "TUSHARE_FLOW_TOKEN", "LLM_CANDIDATE_CONTEXT_TUSHARE_FALLBACK"):
        monkeypatch.delenv(var, raising=False)
    calls = []

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"code": 0, "data": {
                "fields": ["ts_code", "net_amount", "trade_date", "net_amount_rate"],
                "items": [
                    ["600001.SH", -2.5, "20261210", -1],
                    ["000001.SZ", 0, "20261210", None],
                    ["600002.SH", 123, "20261209", 4.0],
                    ["600003.SH", "inf", "20261210", 4.0],
                    ["600004.SZ", 12, "20261210", 4.0],
                ],
            }}

    def post(url, **kwargs):
        calls.append((url, kwargs))
        if len(calls) > 1:
            raise RuntimeError("test-secret")
        return Response()

    monkeypatch.setattr(tushare_flow.requests, "post", post)
    monkeypatch.setattr(candidate_context, "fetch_stock_fund_flow_summary", lambda code: "日期=2026-12-09，主力净流入=7万")
    monkeypatch.setattr(candidate_context, "fetch_stock_news_summary", lambda code, limit: "新闻")
    backup = tushare_flow.fallback_fund_flow
    assert not backup("600001", "", now)
    monkeypatch.setenv("LLM_CANDIDATE_CONTEXT_TUSHARE_FALLBACK", "true")
    assert not backup("600001", "", now)
    monkeypatch.setenv("TUSHARE_TOKEN", "test-secret")
    monkeypatch.setenv("TUSHARE_TRADE_DATE", "20261209")
    assert not backup("600001", "", now)
    monkeypatch.delenv("TUSHARE_TRADE_DATE")
    assert not backup("600001", "2026-12-09", now)
    assert not backup("600001", "", now.replace(hour=10))
    monkeypatch.setenv("TUSHARE_API_URL", "https://gateway.invalid/")
    assert not backup("600001", "", now)
    monkeypatch.delenv("TUSHARE_API_URL")
    assert not calls
    # Actions can opt in without setting TUSHARE_TOKEN, which would also
    # change config defaults for the market snapshot provider.
    monkeypatch.delenv("TUSHARE_TOKEN")
    monkeypatch.setenv("TUSHARE_FLOW_TOKEN", "test-secret")
    df = pd.DataFrame({"code": ["600001", "000001", "600002", "600003", "600004"]})
    df.attrs["quote_date"] = "2026-12-10"
    options = dict(providers=["news", "fund_flow"], cache_dir=tmp_path)
    rows, errors = collect_candidate_context(df, **options)
    assert len(errors) == 5 and all("date mismatch" in e for e in errors)
    assert len(calls) == 1
    url, kwargs = calls[0]
    assert url == "https://api.tushare.pro" and kwargs["allow_redirects"] is False
    assert kwargs["json"]["params"] == {"trade_date": "20261210"} and kwargs["timeout"] == 5.0
    assert "-2.5万元" in rows[0]["fund_flow"] and "-1.0%" in rows[0]["fund_flow"]
    assert rows[0]["source_status"]["fund_flow"] == "fallback"
    assert "0.0万元" in rows[1]["fund_flow"]
    assert all("fund_flow" not in row for row in rows[2:])
    candidate_context._trip_provider_cooldown("fund_flow")
    rows, errors = collect_candidate_context(df, **options)
    assert len(calls) == 1 and rows[0]["source_status"]["fund_flow"] == "fallback"
    now += timedelta(days=1)
    df.attrs["quote_date"] = "2026-12-11"
    rows, errors = collect_candidate_context(df, **options)
    assert len(calls) == 2 and all("fund_flow" not in row for row in rows)
    assert sum("Tushare fallback unavailable" in e for e in errors) == 1
    assert "test-secret" not in str(errors) and "test-secret" not in str(rows)
    assert all("test-secret" not in p.read_text() for p in tmp_path.rglob("*.json"))


def test_candidate_context_scrubs_nonfinite_and_bool_cooldown_and_weights():
    import math

    reset_provider_cooldowns()
    try:
        candidate_context._trip_provider_cooldown("fund_flow", cooldown_sec=float("nan"), now=100.0)
        until_nan_cd = candidate_context._PROVIDER_COOLDOWN_UNTIL["fund_flow"]
        assert math.isfinite(until_nan_cd)
        assert until_nan_cd == 100.0 + candidate_context._PROVIDER_COOLDOWN_SEC

        reset_provider_cooldowns()
        candidate_context._trip_provider_cooldown("fund_flow", cooldown_sec=True, now=float("inf"))  # type: ignore[arg-type]
        until_bool_inf = candidate_context._PROVIDER_COOLDOWN_UNTIL["fund_flow"]
        assert math.isfinite(until_bool_inf)
        assert until_bool_inf > 0.0

        weights = candidate_context._normalized_source_weights({
            "news": float("nan"),
            "announcement": float("inf"),
            "fund_flow": True,  # type: ignore[dict-item]
            "quote": -2.0,
        })
        assert weights["news"] == candidate_context._SOURCE_WEIGHTS["news"]
        assert weights["announcement"] == candidate_context._SOURCE_WEIGHTS["announcement"]
        assert weights["fund_flow"] == candidate_context._SOURCE_WEIGHTS["fund_flow"]
        assert weights["quote"] == 0.0
    finally:
        reset_provider_cooldowns()


def test_candidate_context_handles_na_names_duplicate_columns_tz_cache_and_bad_limits(
    monkeypatch,
    tmp_path,
):
    from datetime import datetime, timezone

    # 1) Timezone-aware ISO cached_at + bool/NaN enrichment fields should work cleanly
    cache_file = tmp_path / "000001_news.json"
    cache_file.write_text(
        f"""
        {{
          "cached_at": "{datetime.now(timezone.utc).isoformat()}",
          "row": {{
            "code": "000001",
            "name": "平安银行",
            "news": "回购进展",
            "source_weight_score": true,
            "source_confidence": null
          }}
        }}
        """,
        encoding="utf-8",
    )

    # 2) Duplicate columns in akshare fund_flow should extract first scalar safely
    class FakeAkshare:
        @staticmethod
        def stock_news_em(symbol, **_kwargs):
            return pd.DataFrame(
                [["标题A", "标题B", "2026-11-28"]],
                columns=["新闻标题", "新闻标题", "发布时间"],
            )

        @staticmethod
        def stock_individual_fund_flow(stock, market):
            return pd.DataFrame(
                [["2026-11-28", "100万", "200万"]],
                columns=["日期", "主力净流入", "主力净流入"],
            )

    monkeypatch.setitem(__import__("sys").modules, "akshare", FakeAkshare)

    candidates = pd.DataFrame([
        {"code": "000001", "name": float("nan")},
        {"code": "000002", "name": pd.NA},
    ])
    rows, errors = collect_candidate_context(
        candidates,
        max_rows=True,  # type: ignore[arg-type]
        providers=["news", None, pd.NA],  # type: ignore[list-item]
        news_limit=False,  # type: ignore[arg-type]
        announcement_limit=-3,
        cache_dir=tmp_path,
        cache_ttl_hours=True,  # type: ignore[arg-type]
    )
    assert errors == []
    assert [row["code"] for row in rows] == ["000001", "000002"]
    assert rows[0]["source_weight_score"] == 1.0
    assert rows[0]["source_confidence"] == 1.0
    assert rows[1]["name"] == ""
    assert "标题A" in str(rows[1]["news"])

    flow_summary = candidate_context.fetch_stock_fund_flow_summary("000001")
    assert flow_summary == "日期=2026-11-28，主力净流入=100万"
    assert candidate_context._compress_text("abc", max_len=-5) == ""
    assert candidate_context._compress_text("abc", max_len=False) == "abc"  # type: ignore[arg-type]
    assert candidate_context._compress_text("abcdef", max_len=True) == "abcdef"  # type: ignore[arg-type]


def test_market_news_guards_string_keys_markets_timeouts_and_bad_scalars(monkeypatch, tmp_path):
    import json
    from datetime import datetime, timezone
    from alphasift.market_news import (
        _clean_line,
        _format_pub_time,
        _resolve_search_keys,
        _select_and_dedupe_news,
        fetch_cn_market_news,
        fetch_region_market_news,
    )

    assert _format_pub_time(float("nan")) == ""
    assert _format_pub_time(True) == ""
    assert _format_pub_time(1764201600.0) == _format_pub_time("1764201600")

    assert _clean_line(float("nan")) == ""
    assert _clean_line("hello", max_len=-3) == ""
    assert _clean_line("hello", max_len=1) == "h"

    assert _resolve_search_keys("tvly-a, tvly-b") == ["tvly-a", "tvly-b"]
    assert _resolve_search_keys([None, "none", "tvly-a"]) == ["tvly-a"]  # type: ignore[list-item]

    captured_calls: list[tuple[str, dict, float]] = []

    class _SerpResp:
        status_code = 200

        def raise_for_status(self) -> None:
            return None

        def json(self):
            return {
                "news_results": [
                    {
                        "title": "US stocks gain cleanly",
                        "snippet": "S&P 500 rises.",
                        "date": "2026-11-28",
                        "source": {"name": "Reuters"},
                    }
                ]
            }

    def fake_get(url: str, **kwargs):
        captured_calls.append((url, kwargs.get("params") or {}, kwargs.get("timeout")))
        return _SerpResp()

    monkeypatch.setattr("alphasift.market_news.requests.get", fake_get)
    rows1, srcs1 = fetch_region_market_news(
        "us",
        serpapi_keys=["serp-key"],
        timeout_sec=float("nan"),
    )
    rows2, srcs2 = fetch_region_market_news(
        [None, "us"],  # type: ignore[list-item]
        serpapi_keys=["serp-key"],
        timeout_sec=6.0,
    )
    assert srcs1 == ["Reuters"] and srcs2 == ["Reuters"]
    assert rows1[0]["source"] == "Reuters"
    assert captured_calls[0][1]["q"] == "US stock market S&P 500 Nasdaq closing highlights today"
    assert captured_calls[1][1]["q"] == "US stock market S&P 500 Nasdaq closing highlights today"
    assert captured_calls[0][2] == 6.0

    deduped = _select_and_dedupe_news(
        ["bad-item", {"title": float("nan")}, {"title": "央行降准利好股市"}],  # type: ignore[list-item]
        limit=True,  # type: ignore[arg-type]
    )
    assert len(deduped) == 1 and deduped[0]["title"] == "央行降准利好股市"
    assert _select_and_dedupe_news([{"title": "央行降准利好股市"}], limit=-1) == []

    cache_file = tmp_path / "market_news_cn_2026-11-28.json"
    cache_file.write_text(
        json.dumps({
            "cached_at": datetime.now(timezone.utc).isoformat(),
            "items": [{"title": "盘后要闻汇总", "source": "Test"}],
            "sources": "not-a-list",
        }),
        encoding="utf-8",
    )
    c_items, c_sources, c_errs = fetch_cn_market_news(
        limit=3,
        trade_date="2026-11-28",
        cache_dir=tmp_path,
    )
    assert len(c_items) == 1 and c_sources == [] and c_errs == []


def test_candidate_context_guards_scalar_providers_non_dict_weights_na_lists_and_unsafe_cache(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(
        candidate_context,
        "fetch_stock_news_summary",
        lambda code, limit=3, name="": f"{code} 新闻快讯",
    )
    monkeypatch.setattr(
        candidate_context,
        "fetch_stock_announcement_summary",
        lambda code, limit=3: f"{code} 回购公告",
    )
    candidates = pd.DataFrame([{"code": "000001", "name": "平安银行"}])
    rows, errors = collect_candidate_context(
        candidates,
        providers="news, announcements",
        source_weights=["bad"],  # type: ignore[arg-type]
    )
    assert errors == []
    assert len(rows) == 1
    assert rows[0]["news"] == "000001 新闻快讯"
    assert rows[0]["announcement"] == "000001 回购公告"
    assert rows[0]["source_weight_score"] == 1.0

    assert candidate_context._normalize_providers(True) == []
    assert candidate_context._normalize_providers([" news, fundflow ", None, float("nan"), "nan"]) == [
        "news",
        "fund_flow",
    ]

    row: dict[str, object] = {
        "news": float("nan"),
        "announcement": ["回购", None, float("nan")],
        "event_tags": [None, "nan", "回购增持"],
        "negative_event_flags": [float("nan")],
    }
    candidate_context._ensure_context_row_enrichment(row)
    assert row["event_tags"] == ["回购增持"]
    assert row["negative_event_flags"] == []
    assert row["announcement_categories"] == ["回购增持"]
    assert row["source_confidence"] == 1.0
    summary = str(row["context_summary"])
    assert "回购" in summary
    assert "nan" not in summary.lower()
    assert "none" not in summary.lower()

    assert candidate_context._cache_path("", "000001", ["news"]) is None
    assert candidate_context._cache_path(True, "000001", ["news"]) is None
    unsafe = candidate_context._cache_path(tmp_path, "../../evil", ["news/../bad"])
    assert unsafe is not None
    assert unsafe.parent == tmp_path
    assert ".." not in unsafe.name


def test_market_news_redacts_bare_tvly_tokens_survives_eastmoney_partial_fail_and_bad_cache_titles(
    monkeypatch,
    tmp_path,
):
    import json
    from datetime import datetime, timezone
    import pytest
    from alphasift.market_news import (
        _fetch_eastmoney_fast_news,
        _read_news_cache,
        _redact_text,
        _resolve_search_keys,
        fetch_region_market_news,
    )

    redacted = _redact_text(
        'err tvly-secret_token_99 {"api_key": "abc123"} url=k%2F1',
        secrets=("k/1",),
    )
    assert "tvly-secret_token_99" not in redacted
    assert "abc123" not in redacted
    assert "k%2F1" not in redacted
    assert "tvly-***" in redacted

    assert _resolve_search_keys(True) == []  # type: ignore[arg-type]
    assert _resolve_search_keys(123) == []  # type: ignore[arg-type]
    assert _resolve_search_keys(b"tvly-a") == []  # type: ignore[arg-type]
    assert _resolve_search_keys({"k": "v"}) == []  # type: ignore[arg-type]
    for bad_markets in (True, 123, b"us", {"us": 1}):
        assert fetch_region_market_news(bad_markets) == ([], [])  # type: ignore[arg-type]

    bad_cache = tmp_path / "market_news_cn_bad_titles.json"
    bad_cache.write_text(
        json.dumps({
            "cached_at": datetime.now(timezone.utc).isoformat(),
            "items": [{"title": "null"}, {"title": "NA"}, {"title": None}],
        }),
        encoding="utf-8",
    )
    assert _read_news_cache(bad_cache, ttl_hours=2) is None

    class _Resp:
        def __init__(self, body: dict):
            self._body = body

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return self._body

    def partial_get(url: str, **kwargs):
        col = (kwargs.get("params") or {}).get("fastColumn")
        if col == "103":
            raise RuntimeError("col 103 transient timeout")
        return _Resp({
            "data": {
                "fastNewsList": [
                    {"title": "央行流动性投放支持市场稳定", "summary": "", "showTime": "2026-11-30 15:00:00"}
                ]
            }
        })

    monkeypatch.setattr("alphasift.market_news.requests.get", partial_get)
    partial_rows = _fetch_eastmoney_fast_news(limit=4)
    assert len(partial_rows) == 1
    assert partial_rows[0]["title"] == "央行流动性投放支持市场稳定"

    monkeypatch.setattr(
        "alphasift.market_news.requests.get",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("all cols down")),
    )
    with pytest.raises(RuntimeError, match="all cols down"):
        _fetch_eastmoney_fast_news(limit=4)

