import pandas as pd
import pytest

import alphasift.snapshot_yahoo as snapshot_yahoo
from alphasift.valuation_kr import enrich_kr_valuation, parse_naver_number


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("9.68배", 9.68), ("1,234.5배", 1234.5), ("-12.30배", -12.3), ("0.00배", None),
        ("N/A", None), ("-", None), (None, None), (",", None), ("2026.03 기준 9.68배", None),
    ],
)
def test_parse_naver_number(raw, expected):
    assert parse_naver_number(raw) == expected


def test_enrich_fills_only_missing_values_and_reports_failures():
    df = pd.DataFrame(
        {
            "code": ["005930.KS", "247540.KQ", "000660.KS"],
            "pe_ratio": [None, None, 7.0],
            "pb_ratio": [None, None, 1.1],
        }
    )
    seen = []

    def fake_fetch(code):
        seen.append(code)
        if code == "247540":
            raise RuntimeError("HTTP 500")
        return {"per": 9.68, "pbr": 2.51}

    result, errors = enrich_kr_valuation(df, fetch=fake_fetch)

    assert sorted(seen) == ["005930", "247540"]  # 000660 already had both
    assert result.loc[0, ["pe_ratio", "pb_ratio"]].tolist() == [9.68, 2.51]
    assert result.loc[1, ["pe_ratio", "pb_ratio"]].isna().all()
    assert result.loc[2, "pe_ratio"] == 7.0
    assert len(errors) == 1 and "1/2 KR listings" in errors[0] and "HTTP 500" in errors[0]


def _kr_quote(symbol, cap):
    return {
        "symbol": symbol, "longName": symbol, "quoteType": "EQUITY", "regularMarketPrice": 1000.0,
        "regularMarketVolume": 10, "marketCap": cap, "currency": "KRW",
    }


def test_kr_snapshot_gets_naver_valuation(monkeypatch):
    def fake_screen(query, size, offset, sortField, sortAsc):
        sector = [op for op in query.operands if op.operands[0] == "sector"][0].operands[1]
        if sector == "Technology":
            return {"total": 1, "quotes": [_kr_quote("005930.KS", 1e15)]}
        return {"total": 0, "quotes": []}

    monkeypatch.setattr(
        snapshot_yahoo,
        "enrich_kr_valuation",
        lambda df, **kwargs: (df.assign(pe_ratio=9.68, pb_ratio=2.51), ["naver_valuation note"]),
    )

    df = snapshot_yahoo.fetch_yahoo_snapshot("kr", screen=fake_screen)

    assert df.loc[0, ["pe_ratio", "pb_ratio"]].tolist() == [9.68, 2.51]
    assert "naver_valuation note" in df.attrs["source_errors"]
    assert df.attrs["partial"] is False


def test_kr_valuation_can_be_disabled(monkeypatch):
    monkeypatch.setenv("ALPHASIFT_KR_VALUATION", "0")
    monkeypatch.setattr(
        snapshot_yahoo, "enrich_kr_valuation", lambda df, **kwargs: pytest.fail("must not call Naver")
    )

    df = snapshot_yahoo.fetch_yahoo_snapshot(
        "kr",
        screen=lambda *a, **k: {"total": 1, "quotes": [_kr_quote("005930.KS", 1e15)]},
    )

    assert df["pe_ratio"].isna().all()


def test_krx_preferred_shares_are_dropped():
    from alphasift.snapshot_yahoo import _quote_to_row

    assert _quote_to_row(_kr_quote("005930.KS", 1e15), "Technology") is not None
    assert _quote_to_row(_kr_quote("005935.KS", 1e14), "Technology") is None
    assert _quote_to_row(_kr_quote("00088K.KS", 1e12), "Industrials") is None
    assert _quote_to_row(_kr_quote("7203.T", 1e13), "Consumer Cyclical") is not None


def test_budget_bounds_slow_naver_requests():
    import threading
    import time

    release = threading.Event()

    def slow_fetch(code):
        if code == "000660":
            release.wait(5)
        return {"per": 5.0, "pbr": 0.5}

    df = pd.DataFrame({"code": ["005930.KS", "000660.KS"], "pe_ratio": [None, None], "pb_ratio": [None, None]})
    started = time.monotonic()
    try:
        result, errors = enrich_kr_valuation(df, fetch=slow_fetch, budget_seconds=0.3)
    finally:
        release.set()

    assert time.monotonic() - started < 2
    assert result.loc[0, "pe_ratio"] == 5.0
    assert pd.isna(result.loc[1, "pe_ratio"])
    assert any("budget" in item and "1 listings" in item for item in errors)


def test_low_valuation_coverage_marks_snapshot_partial(monkeypatch):
    def unvalued(df, **kwargs):
        out = df.copy()
        out.attrs["valuation_coverage"] = 0.1
        return out, ["naver_valuation failed for 9/10 KR listings"]

    monkeypatch.setattr(snapshot_yahoo, "enrich_kr_valuation", unvalued)

    df = snapshot_yahoo.fetch_yahoo_snapshot(
        "kr",
        screen=lambda *a, **k: {"total": 1, "quotes": [_kr_quote("005930.KS", 1e15)]},
    )

    assert df.attrs["partial"] is True  # keeps the valued last-good cache


def test_fetch_naver_valuation_parses_total_infos():
    from alphasift.valuation_kr import fetch_naver_valuation

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"totalInfos": [
                {"code": "per", "value": "9.68배"},
                {"code": "pbr", "value": "N/A"},
                "junk",
            ]}

    class Session:
        def get(self, url, **kwargs):
            assert url.endswith("/005930/integration")
            return Response()

    assert fetch_naver_valuation("005930", session=Session()) == {"per": 9.68, "pbr": None}

    class BadSession(Session):
        def get(self, url, **kwargs):
            response = Response()
            response.json = lambda: {"code": "StockConflict"}
            return response

    with pytest.raises(ValueError, match="unexpected Naver payload"):
        fetch_naver_valuation("999999", session=BadSession())


def test_enrich_keeps_existing_pe_when_only_pb_is_missing():
    df = pd.DataFrame({"code": ["005930.KS"], "pe_ratio": [7.0], "pb_ratio": [None]})

    result, errors = enrich_kr_valuation(df, fetch=lambda code: {"per": 9.68, "pbr": 2.51})

    assert result.loc[0, ["pe_ratio", "pb_ratio"]].tolist() == [7.0, 2.51]
    assert errors == []


def test_coverage_counts_usable_ratios_not_http_successes():
    df = pd.DataFrame({"code": ["005930.KS", "000660.KS"], "pe_ratio": [None, None], "pb_ratio": [None, None]})

    # A changed payload: every response succeeds but carries no ratio.
    result, errors = enrich_kr_valuation(df, fetch=lambda code: {"per": None, "pbr": None})

    assert result.attrs["valuation_coverage"] == 0.0
    assert any("no PER/PBR" in item for item in errors)

    # A loss-maker has PBR but no PER: that still counts as covered.
    result, errors = enrich_kr_valuation(df, fetch=lambda code: {"per": None, "pbr": 1.2})
    assert result.attrs["valuation_coverage"] == 1.0
    assert errors == []


def test_exhausted_snapshot_budget_skips_naver_instead_of_running_past_it(monkeypatch):
    calls = []

    def enrich(df, **kwargs):
        calls.append(kwargs)
        return df, []

    clock = iter([0.0, 1.0, 1.0] + [50.0] * 200)
    monkeypatch.setattr(snapshot_yahoo, "enrich_kr_valuation", enrich)
    monkeypatch.setattr(snapshot_yahoo.time, "monotonic", lambda: next(clock, 50.0))
    monkeypatch.setenv("ALPHASIFT_YAHOO_SNAPSHOT_BUDGET_SEC", "10")

    df = snapshot_yahoo.fetch_yahoo_snapshot(
        "kr",
        screen=lambda *a, **k: {"total": 1, "quotes": [_kr_quote("005930.KS", 1e15)]},
    )

    assert calls == []
    assert df.attrs["partial"] is True
    assert any("budget exhausted" in item for item in df.attrs["source_errors"])


def test_yahoo_quote_to_row_drops_dual_class_pb_artifact():
    from alphasift.snapshot_yahoo import _quote_to_row

    brk_b = {
        "symbol": "BRK-B",
        "longName": "Berkshire Hathaway Inc.",
        "quoteType": "EQUITY",
        "regularMarketPrice": 592.94,
        "regularMarketVolume": 1_000_000,
        "bookValue": 536413.0,
        "priceToBook": 0.001105,
        "trailingPE": 16.6,
        "marketCap": 1.26e12,
        "currency": "USD",
        "financialCurrency": "USD",
    }
    brk_a = {**brk_b, "symbol": "BRK-A", "regularMarketPrice": 889793.8, "priceToBook": 1.66}
    low_pb_bank = {**brk_b, "symbol": "C", "regularMarketPrice": 60.0, "bookValue": 240.0, "priceToBook": 0.25}

    row_b = _quote_to_row(brk_b, "Financial Services")
    row_a = _quote_to_row(brk_a, "Financial Services")
    row_c = _quote_to_row(low_pb_bank, "Financial Services")

    assert row_b is not None and row_b["pb_ratio"] is None and row_b["pe_ratio"] == 16.6
    assert row_a is not None and row_a["pb_ratio"] == 1.66
    assert row_c is not None and row_c["pb_ratio"] == 0.25


def test_fetch_yahoo_snapshot_records_quote_date_in_exchange_timezone():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    ts = int(datetime(2026, 11, 13, 16, 0, tzinfo=ZoneInfo("America/New_York")).timestamp())
    df = snapshot_yahoo.fetch_yahoo_snapshot(
        "us",
        screen=lambda *a, **k: {
            "total": 1,
            "quotes": [
                {
                    "symbol": "MSFT",
                    "longName": "Microsoft",
                    "quoteType": "EQUITY",
                    "regularMarketPrice": 420.0,
                    "regularMarketVolume": 10_000_000,
                    "regularMarketTime": ts,
                    "marketCap": 3e12,
                    "currency": "USD",
                }
            ],
        },
    )

    assert df.attrs["quote_date"] == "2026-11-13"


def test_us_legacy_enrich_info_fields_sanitizes_dual_class_pb(monkeypatch):
    import sys
    import types

    from alphasift.snapshot_us import _enrich_info_fields

    infos = {
        "BRK-B": {"trailingPE": 16.6, "priceToBook": 0.001105, "currency": "USD", "financialCurrency": "USD"},
        "JPM": {"trailingPE": 14.5, "priceToBook": 2.62, "currency": "USD", "financialCurrency": "USD"},
    }
    fake_yf = types.SimpleNamespace(Ticker=lambda t: types.SimpleNamespace(info=infos[t]))
    monkeypatch.setitem(sys.modules, "yfinance", fake_yf)

    df = pd.DataFrame([
        {"code": "BRK-B", "name": "BRK-B", "pe_ratio": None, "pb_ratio": None, "industry": ""},
        {"code": "JPM", "name": "JPM", "pe_ratio": None, "pb_ratio": None, "industry": ""},
    ])
    _enrich_info_fields(df)

    assert df.loc[0, "pe_ratio"] == 16.6
    assert pd.isna(df.loc[0, "pb_ratio"])
    assert df.loc[1, "pb_ratio"] == 2.62


def test_kr_valuation_scrubs_nonfinite_bool_overflow_and_bad_fetch_payloads():
    assert parse_naver_number("9" * 400) is None

    df = pd.DataFrame(
        {
            "code": ["005930.KS", "000660.KS", "035420.KQ"],
            "pe_ratio": [None, None, None],
            "pb_ratio": [None, None, None],
        }
    )

    def dirty_fetch(code):
        if code == "005930":
            return {"per": float("nan"), "pbr": True}
        if code == "000660":
            return {"per": float("inf"), "pbr": False}
        return "unexpected-non-dict"

    result, errors = enrich_kr_valuation(
        df,
        fetch=dirty_fetch,
        max_workers=True,  # type: ignore[arg-type]
    )

    assert result["pe_ratio"].isna().all()
    assert result["pb_ratio"].isna().all()
    assert result.attrs["valuation_coverage"] == 0.0
    assert any("no PER/PBR" in item for item in errors)


def test_kr_valuation_dedupes_codes_skips_na_and_refetches_inf():
    from alphasift.valuation_kr import fetch_naver_valuation

    df = pd.DataFrame(
        {
            "code": ["005930.KS", "005930.KS", float("nan"), ".KS"],
            "pe_ratio": [float("inf"), None, None, None],
            "pb_ratio": [True, None, None, None],
        }
    )
    called: list[str] = []

    def fake_fetch(code: str) -> dict[str, float | None]:
        called.append(code)
        return {"per": 11.5, "pbr": 1.3}

    result, errors = enrich_kr_valuation(df, fetch=fake_fetch)
    assert called == ["005930"]
    assert errors == []
    assert result.attrs["valuation_coverage"] == 1.0
    assert result.loc[0, "pe_ratio"] == 11.5
    assert result.loc[0, "pb_ratio"] == 1.3
    assert result.loc[1, "pe_ratio"] == 11.5
    assert result.loc[1, "pb_ratio"] == 1.3

    import pytest

    with pytest.raises(ValueError):
        fetch_naver_valuation("")
    with pytest.raises(ValueError):
        fetch_naver_valuation(".KS")


def test_kr_valuation_guards_duplicate_columns_nonunique_index_np_bool_and_unsafe_codes():
    import numpy as np
    from alphasift.valuation_kr import fetch_naver_valuation

    # Duplicate columns ("code", "pe_ratio", "pb_ratio"), non-unique index [0, 0], and np.bool_ cell
    dup_df = pd.concat(
        [
            pd.DataFrame(
                {
                    "code": ["005930.KS", "000660.KS"],
                    "pe_ratio": [None, None],
                    "pb_ratio": [np.bool_(True), None],
                },
                index=[0, 0],
            ),
            pd.DataFrame(
                {"code": ["999999.KS", "888888.KS"], "pe_ratio": [99.0, 99.0], "pb_ratio": [9.9, 9.9]},
                index=[0, 0],
            ),
        ],
        axis=1,
    )
    fetched: list[str] = []
    out, errors = enrich_kr_valuation(
        dup_df,
        fetch=lambda c: fetched.append(c) or {"per": 12.0, "pbr": 1.5},
    )
    assert fetched == ["005930", "000660"]
    assert errors == []
    assert out.attrs["valuation_coverage"] == 1.0
    assert list(out["pe_ratio"]) == [12.0, 12.0]
    assert list(out["pb_ratio"]) == [1.5, 1.5]

    for bad_code in (True, "../evil", "005930?x=1", "005930/bar"):
        with pytest.raises(ValueError, match="invalid Naver stock code"):
            fetch_naver_valuation(bad_code)  # type: ignore[arg-type]

    class _MockSession:
        def get(self, url, **_kwargs):
            assert url.endswith("/005930/integration")

            class _Resp:
                def raise_for_status(self):
                    return None

                def json(self):
                    return {
                        "totalInfos": [
                            {"code": " PER ", "value": "10.5배"},
                            {"code": "PBR", "value": "1.25배"},
                        ]
                    }

            return _Resp()

    parsed = fetch_naver_valuation(" 005930.KS ", session=_MockSession())  # type: ignore[arg-type]
    assert parsed == {"per": 10.5, "pbr": 1.25}
