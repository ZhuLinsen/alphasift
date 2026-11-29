import json
import sys
from pathlib import Path

import pandas as pd
import pytest

from alphasift.cli import main
from alphasift.config import Config
from alphasift.doctor import doctor_data_sources
from alphasift.snapshot import (
    _SOURCE_HEALTH,
    _record_source_failure,
    snapshot_source_health_snapshot,
)


def test_doctor_reports_unsupported_channel_protocol(monkeypatch, capsys):
    monkeypatch.setenv("LLM_CHANNELS", "primary")
    monkeypatch.setenv("LLM_PRIMARY_PROTOCOL", "anthropic")
    monkeypatch.setattr(sys, "argv", ["alphasift", "doctor", "data-sources", "--no-live", "--json"])

    main()

    payload = json.loads(capsys.readouterr().out)
    assert any(
        "Unsupported LLM channel protocol" in note and "LLM_<NAME>_PROTOCOL=openai" in note
        for note in payload["recommendations"]
    )


def test_snapshot_source_health_snapshot_reports_disabled_failures(monkeypatch):
    _SOURCE_HEALTH.clear()
    monkeypatch.setattr("alphasift.snapshot.time.monotonic", lambda: 100.0)

    _record_source_failure("sina")
    _record_source_failure("sina")
    _record_source_failure("sina")

    health = snapshot_source_health_snapshot(["sina", "efinance"])

    assert health["sina"]["failures"] == 3.0
    assert health["sina"]["total_failures"] == 3.0
    assert health["sina"]["disabled"] is True
    assert health["efinance"]["disabled"] is False
    _SOURCE_HEALTH.clear()


def test_doctor_data_sources_aggregates_snapshot_and_daily(monkeypatch, tmp_path):
    config = Config(
        snapshot_source_priority=["sina", "efinance"],
        daily_source="auto",
        fallback_snapshot_path=tmp_path / "snapshot.last_good.json",
        daily_history_cache_dir=tmp_path / "daily_history",
    )

    def fake_snapshot(sources, **kwargs):
        assert sources == ["sina", "efinance"]
        df = pd.DataFrame([{"code": "000001", "name": "平安银行", "price": 10.0}])
        df.attrs["snapshot_source"] = "sina"
        df.attrs["fallback_used"] = False
        df.attrs["stale"] = False
        df.attrs["source_errors"] = []
        return df

    def fake_daily(code, **kwargs):
        assert code == "000001"
        assert kwargs["source"] == "auto"
        df = pd.DataFrame([{"date": "2026-01-01", "close": 10.0}])
        df.attrs["daily_source"] = "tencent"
        df.attrs["source_errors"] = ["tushare after 1 attempts: no token"]
        return df

    monkeypatch.setattr("alphasift.doctor.fetch_snapshot_with_fallback", fake_snapshot)
    monkeypatch.setattr("alphasift.doctor.fetch_daily_history", fake_daily)

    result = doctor_data_sources(config)
    payload = result.to_dict()

    assert payload["status"] == "ok"
    assert payload["snapshot"]["source"] == "sina"
    assert payload["snapshot"]["rows"] == 1
    assert payload["daily"]["source"] == "tencent"
    assert payload["daily"]["fallback_used"] is True
    assert "source_health" in payload
    assert "health_summary" in payload
    assert payload["snapshot"]["quality_summary"]["status"] == "ok"
    assert payload["health_summary"]["snapshot"]["quality_status"] == "ok"
    assert payload["health_summary"]["snapshot"]["selected_source"] == "sina"
    assert payload["health_summary"]["daily"]["selected_source"] == "tencent"
    freshness = payload["freshness_summary"]
    assert freshness["snapshot"]["data_state"] == "fresh"
    assert freshness["daily"]["data_state"] == "fallback"
    assert freshness["daily"]["cache_state"] == "provider_fallback"
    assert freshness["fresh_enough"] is False
    assert freshness["fallback_family_count"] == 1
    assert "daily:fallback" in freshness["warnings"]
    assert "TUSHARE_TOKEN" not in json.dumps(payload, ensure_ascii=False)


def test_doctor_data_sources_reports_snapshot_quality_anomalies(monkeypatch, tmp_path):
    config = Config(
        snapshot_source_priority=["sina"],
        daily_source="auto",
        fallback_snapshot_path=tmp_path / "snapshot.last_good.json",
        daily_history_cache_dir=tmp_path / "daily_history",
    )

    def fake_snapshot(sources, **kwargs):
        df = pd.DataFrame([
            {"code": "000001", "name": "平安银行", "price": 10.0, "amount": 100000000},
            {"code": "000001", "name": "", "price": 0.0, "amount": 0},
            {"code": "600000", "name": "浦发银行", "price": "bad", "amount": None},
        ])
        df.attrs["snapshot_source"] = "sina"
        return df

    monkeypatch.setattr("alphasift.doctor.fetch_snapshot_with_fallback", fake_snapshot)

    result = doctor_data_sources(config, check_daily=False)
    payload = result.to_dict()
    quality = payload["snapshot"]["quality_summary"]

    assert payload["status"] == "degraded"
    assert quality["status"] == "degraded"
    assert quality["duplicate_code_count"] == 1
    assert quality["field_stats"]["price"]["invalid_numeric_count"] == 1
    assert quality["field_stats"]["price"]["non_positive_count"] == 1
    assert quality["field_stats"]["amount"]["missing_count"] == 1
    assert "duplicate_code_count:1" in quality["anomalies"]
    assert "price:invalid_numeric=1" in quality["anomalies"]
    assert "price:non_positive=1" in quality["anomalies"]
    assert payload["freshness_summary"]["snapshot"]["data_state"] == "degraded"
    assert "snapshot:degraded" in payload["freshness_summary"]["warnings"]
    assert any("Snapshot quality anomalies detected" in item for item in payload["recommendations"])


def test_doctor_data_sources_reconciles_snapshot_sources(monkeypatch, tmp_path):
    config = Config(
        strategies_dir=Path("strategies"),
        snapshot_source_priority=["sina", "efinance", "bad"],
        daily_source="auto",
        fallback_snapshot_path=tmp_path / "snapshot.last_good.json",
        daily_history_cache_dir=tmp_path / "daily_history",
    )

    def fake_snapshot(sources, **kwargs):
        assert sources == ["sina", "efinance", "bad"]
        assert "pb_ratio" in kwargs["required_columns"]
        df = pd.DataFrame([
            {
                "code": "000001",
                "name": "平安银行",
                "price": 10.0,
                "amount": 100000000,
                "total_mv": 10000000000,
                "pe_ratio": 8.0,
                "pb_ratio": 0.8,
                "change_pct": 1.0,
            },
            {
                "code": "600000",
                "name": "浦发银行",
                "price": 20.0,
                "amount": 120000000,
                "total_mv": 12000000000,
                "pe_ratio": 9.0,
                "pb_ratio": 0.9,
                "change_pct": 0.8,
            },
        ])
        df.attrs["snapshot_source"] = "sina"
        return df

    def fake_fetch_cn_snapshot(source):
        if source == "sina":
            return pd.DataFrame([
                {
                    "code": "000001",
                    "name": "平安银行",
                    "price": 10.0,
                    "amount": 100000000,
                    "total_mv": 10000000000,
                    "pe_ratio": 8.0,
                    "pb_ratio": 0.8,
                    "change_pct": 1.0,
                },
                {
                    "code": "600000",
                    "name": "浦发银行",
                    "price": 20.0,
                    "amount": 120000000,
                    "total_mv": 12000000000,
                    "pe_ratio": 9.0,
                    "pb_ratio": 0.9,
                    "change_pct": 0.8,
                },
            ])
        if source == "efinance":
            return pd.DataFrame([
                {
                    "code": "000001",
                    "name": "平安银行",
                    "price": 10.1,
                    "amount": 110000000,
                    "total_mv": 10000000000,
                    "pe_ratio": 8.1,
                    "change_pct": 1.1,
                },
                {
                    "code": "000002",
                    "name": "万科A",
                    "price": 12.0,
                    "amount": 90000000,
                    "total_mv": 9000000000,
                    "pe_ratio": 7.5,
                    "change_pct": 0.5,
                },
            ])
        raise RuntimeError("offline")

    monkeypatch.setattr("alphasift.doctor.fetch_snapshot_with_fallback", fake_snapshot)
    monkeypatch.setattr("alphasift.doctor.fetch_cn_snapshot", fake_fetch_cn_snapshot)

    result = doctor_data_sources(
        config,
        strategy_name="dual_low",
        check_daily=False,
        compare_snapshot_sources=True,
    )
    payload = result.to_dict()
    reconciliation = payload["snapshot_reconciliation"]
    by_source = {item["source"]: item for item in reconciliation["sources"]}

    assert reconciliation["status"] == "degraded"
    assert reconciliation["baseline_source"] == "sina"
    assert reconciliation["summary"]["source_count"] == 3
    assert reconciliation["summary"]["ok_source_count"] == 1
    assert reconciliation["summary"]["degraded_source_count"] == 1
    assert reconciliation["summary"]["failed_source_count"] == 1
    assert by_source["efinance"]["missing_fields"] == ["pb_ratio"]
    assert by_source["efinance"]["overlap_with_baseline_ratio"] == 0.5
    assert by_source["bad"]["errors"] == ["offline"]
    assert reconciliation["summary"]["field_coverage"]["pb_ratio"]["missing_sources"] == ["efinance"]
    assert "failed_sources:bad" in reconciliation["summary"]["warnings"]


def test_doctor_data_sources_health_summary_reports_disabled_sources(monkeypatch, tmp_path):
    _SOURCE_HEALTH.clear()
    monkeypatch.setattr("alphasift.snapshot.time.monotonic", lambda: 100.0)
    _record_source_failure("sina", "timeout")
    _record_source_failure("sina", "timeout")
    _record_source_failure("sina", "timeout")
    config = Config(
        snapshot_source_priority=["sina", "efinance"],
        daily_source="auto",
        fallback_snapshot_path=tmp_path / "snapshot.last_good.json",
        daily_history_cache_dir=tmp_path / "daily_history",
    )

    result = doctor_data_sources(config, run_live=False)
    payload = result.to_dict()

    snapshot_summary = payload["health_summary"]["snapshot"]
    assert snapshot_summary["disabled_sources"] == ["sina"]
    assert snapshot_summary["never_seen_sources"] == ["efinance"]
    assert snapshot_summary["available_source_count"] == 1
    assert snapshot_summary["last_errors"][0]["source"] == "sina"
    assert "Snapshot health guard disabled sources: sina" in " | ".join(payload["recommendations"])
    _SOURCE_HEALTH.clear()


def test_doctor_data_sources_reports_strategy_requirements_without_live(tmp_path):
    config = Config(
        strategies_dir=Path("strategies"),
        snapshot_source_priority=["sina"],
        daily_source="auto",
        fallback_snapshot_path=tmp_path / "snapshot.last_good.json",
        daily_history_cache_dir=tmp_path / "daily_history",
    )

    result = doctor_data_sources(
        config,
        strategy_name="low_volatility_quality",
        run_live=False,
    )
    payload = result.to_dict()

    assert payload["status"] == "skipped"
    assert payload["strategy_requirements"]["strategy"] == "low_volatility_quality"
    assert payload["strategy_requirements"]["style"]["risk_profile"] == "defensive"
    assert "pb_ratio" in payload["snapshot"]["required_fields"]
    assert "volatility_20d_pct" in payload["daily"]["required_fields"]


def test_doctor_data_sources_reports_all_strategy_coverage_without_live(tmp_path):
    config = Config(
        strategies_dir=Path("strategies"),
        snapshot_source_priority=["sina"],
        daily_source="auto",
        fallback_snapshot_path=tmp_path / "snapshot.last_good.json",
        daily_history_cache_dir=tmp_path / "daily_history",
    )

    result = doctor_data_sources(
        config,
        all_strategies=True,
        run_live=False,
    )
    payload = result.to_dict()
    coverage = {item["strategy"]: item for item in payload["strategy_coverage"]}

    assert payload["status"] == "skipped"
    assert payload["strategy_requirements"]["mode"] == "all"
    assert payload["strategy_requirements"]["strategy_count"] >= 9
    assert "volume_ratio" in payload["snapshot"]["required_fields"]
    assert "volatility_20d_pct" in payload["daily"]["required_fields"]
    assert coverage["low_volatility_quality"]["status"] == "skipped"
    assert coverage["low_volatility_quality"]["style"]["holding_period"] == "swing"
    assert "pb_ratio" in coverage["low_volatility_quality"]["required_snapshot_fields"]
    assert "volatility_20d_pct" in coverage["low_volatility_quality"]["required_daily_fields"]
    readiness = payload["strategy_readiness_summary"]
    assert readiness["schema_version"] == 1
    assert readiness["strategy_count"] >= 9
    assert readiness["unchecked_strategy_count"] >= 9
    assert readiness["status_counts"]["skipped"] >= 9
    assert readiness["daily_strategy_count"] >= 3
    assert readiness["missing_snapshot_fields"] == []
    assert readiness["missing_daily_fields"] == []
    assert any("live data-source check" in item for item in readiness["next_actions"])


def test_cli_doctor_data_sources_no_live_json(monkeypatch, tmp_path, capsys):
    output = tmp_path / "doctor.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "alphasift",
            "doctor",
            "data-sources",
            "--no-live",
            "--snapshot-source",
            "sina,efinance",
            "--daily-source",
            "auto",
            "--output",
            str(output),
            "--json",
        ],
    )

    main()

    payload = json.loads(capsys.readouterr().out)
    saved = json.loads(output.read_text(encoding="utf-8"))
    assert payload["status"] == "skipped"
    assert payload["snapshot"]["status"] == "skipped"
    assert payload["daily"]["status"] == "skipped"
    assert "health_summary" in payload
    assert payload["freshness_summary"]["not_checked_family_count"] == 2
    assert payload["freshness_summary"]["fresh_enough"] is False
    assert payload["config"]["snapshot_source_priority"] == ["sina", "efinance"]
    assert saved["source_health"] == payload["source_health"]
    assert saved["health_summary"] == payload["health_summary"]
    assert saved["freshness_summary"] == payload["freshness_summary"]


def test_cli_doctor_data_sources_strategy_explain(monkeypatch, capsys):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "alphasift",
            "doctor",
            "data-sources",
            "--strategy",
            "low_volatility_quality",
            "--no-live",
            "--explain",
        ],
    )

    main()

    out = capsys.readouterr().out
    assert "strategy=low_volatility_quality" in out
    assert "snapshot_required=" in out
    assert "pb_ratio" in out
    assert "daily_required=" in out
    assert "volatility_20d_pct" in out
    assert "snapshot_health" in out
    assert "daily_health" in out
    assert "freshness fresh_enough=False" in out
    assert "snapshot=not_checked:not_checked" in out


def test_cli_doctor_data_sources_explains_snapshot_reconciliation(monkeypatch, capsys):
    def fake_snapshot(sources, **kwargs):
        df = pd.DataFrame([
            {"code": "000001", "name": "平安银行", "price": 10.0, "pb_ratio": 0.8},
        ])
        df.attrs["snapshot_source"] = "sina"
        return df

    def fake_fetch_cn_snapshot(source):
        if source == "sina":
            return pd.DataFrame([
                {"code": "000001", "name": "平安银行", "price": 10.0, "pb_ratio": 0.8},
            ])
        return pd.DataFrame([
            {"code": "000001", "name": "平安银行", "price": 10.0},
        ])

    monkeypatch.setattr("alphasift.doctor.fetch_snapshot_with_fallback", fake_snapshot)
    monkeypatch.setattr("alphasift.doctor.fetch_cn_snapshot", fake_fetch_cn_snapshot)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "alphasift",
            "doctor",
            "data-sources",
            "--strategy",
            "dual_low",
            "--snapshot-source",
            "sina,efinance",
            "--no-daily",
            "--compare-snapshot-sources",
            "--explain",
        ],
    )

    main()

    out = capsys.readouterr().out
    assert "snapshot_reconciliation status=degraded" in out
    assert "snapshot_sources source status rows overlap missing quality errors" in out
    assert "efinance" in out
    assert "pb_ratio" in out


def test_cli_doctor_data_sources_all_strategies_explain(monkeypatch, capsys):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "alphasift",
            "doctor",
            "data-sources",
            "--all-strategies",
            "--no-live",
            "--explain",
        ],
    )

    main()

    out = capsys.readouterr().out
    assert "strategy_scope=all" in out
    assert "strategy_readiness ready=0 attention=0" in out
    assert "strategy_coverage:" in out
    assert "low_volatility_quality status=skipped" in out
    assert "daily_fields=6" in out


def test_cli_doctor_data_sources_unknown_strategy_errors(monkeypatch, capsys):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "alphasift",
            "doctor",
            "data-sources",
            "--strategy",
            "missing_strategy",
            "--no-live",
        ],
    )

    with pytest.raises(SystemExit) as exc:
        main()

    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert "Strategy 'missing_strategy' not found" in err


def test_cli_doctor_data_sources_rejects_strategy_with_all_strategies(monkeypatch, capsys):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "alphasift",
            "doctor",
            "data-sources",
            "--strategy",
            "dual_low",
            "--all-strategies",
            "--no-live",
        ],
    )

    with pytest.raises(SystemExit) as exc:
        main()

    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert "--strategy and --all-strategies cannot be combined" in err


def _doctor_fakes(monkeypatch, seen):
    def fake_snapshot(sources, **kwargs):
        seen["snapshot"] = (list(sources), kwargs["market"])
        df = pd.DataFrame([{"code": "0700.HK", "name": "Tencent", "price": 400.0}])
        df.attrs.update(snapshot_source="yahoo_screener", fallback_used=False, stale=False, source_errors=[])
        return df

    def fake_daily(code, **kwargs):
        seen["daily"] = (code, kwargs["source"])
        df = pd.DataFrame([{"date": "2026-01-01", "close": 10.0}])
        df.attrs["daily_source"] = kwargs["source"]
        return df

    monkeypatch.setattr("alphasift.doctor.fetch_snapshot_with_fallback", fake_snapshot)
    monkeypatch.setattr("alphasift.doctor.fetch_daily_history", fake_daily)


def test_doctor_checks_non_cn_market_through_yahoo(monkeypatch, tmp_path):
    seen = {}
    _doctor_fakes(monkeypatch, seen)
    config = Config(daily_source="auto", fallback_snapshot_path=tmp_path / "s.json")

    payload = doctor_data_sources(config, market="HK").to_dict()

    assert seen["snapshot"] == (["yahoo_screener"], "hk")
    assert seen["daily"] == ("0700.HK", "yfinance")
    assert payload["config"]["market"] == "hk"
    assert payload["status"] == "ok"


def test_doctor_infers_market_from_non_cn_strategy(monkeypatch, tmp_path):
    seen = {}
    _doctor_fakes(monkeypatch, seen)
    config = Config(daily_source="auto", fallback_snapshot_path=tmp_path / "s.json")

    payload = doctor_data_sources(config, strategy_name="global_value").to_dict()

    assert seen["snapshot"] == (["yahoo_screener", "yfinance_tickers"], "us")
    assert seen["daily"] == ("AAPL", "yfinance")
    assert payload["config"]["market"] == "us"

    with pytest.raises(ValueError, match="does not support market 'cn'"):
        doctor_data_sources(config, strategy_name="global_value", market="cn")


def test_doctor_all_strategies_only_counts_strategies_for_the_checked_market(tmp_path):
    config = Config(strategies_dir=Path("strategies"), data_dir=tmp_path)

    cn = doctor_data_sources(config, all_strategies=True, run_live=False).to_dict()
    hk = doctor_data_sources(config, all_strategies=True, run_live=False, market="hk").to_dict()

    cn_names = {item["strategy"] for item in cn["strategy_coverage"]}
    hk_names = {item["strategy"] for item in hk["strategy_coverage"]}
    # CN sources cannot carry global_value's USD liquidity column.
    assert "global_value" not in cn_names and "dual_low" in cn_names
    assert "avg_amount_usd" not in cn["snapshot"]["required_fields"]
    assert hk_names == {"global_value"}
    assert "avg_amount_usd" in hk["snapshot"]["required_fields"]
    assert hk["strategy_requirements"]["market"] == "hk"


def test_doctor_health_summary_and_ratio_scrub_nonfinite_and_bool():
    import json
    from alphasift.doctor import SourceCheckResult, _ratio, _source_family_health_summary

    assert _ratio(True, 10) == 0.0  # type: ignore[arg-type]
    assert _ratio(1, True) == 0.0  # type: ignore[arg-type]
    assert _ratio(float("nan"), 10) == 0.0  # type: ignore[arg-type]
    assert _ratio(2, float("inf")) == 0.0  # type: ignore[arg-type]
    assert _ratio(1, 4) == 0.25

    result = SourceCheckResult(
        status="degraded",
        sources=["src_nan", "src_bool", "src_neg", "src_ok"],
        health={
            "src_nan": {
                "successes": float("nan"),
                "failures": float("inf"),
                "total_failures": "bad",
                "cooldown_remaining_seconds": float("nan"),
                "last_error": "timeout",
            },
            "src_bool": {
                "successes": True,
                "failures": False,
                "total_failures": None,
                "cooldown_remaining_seconds": True,
                "last_error": "err_bool",
            },
            "src_neg": {
                "successes": 3,
                "failures": -2.0,
                "total_failures": -5.0,
                "cooldown_remaining_seconds": -1.0,
            },
            "src_ok": {
                "successes": 5,
                "failures": 0,
                "total_failures": 0,
            },
        },
    )
    summary = _source_family_health_summary(result)
    assert summary["healthy_sources"] == ["src_neg", "src_ok"]
    assert summary["never_seen_sources"] == ["src_nan", "src_bool"]
    assert summary["last_errors"] == [
        {
            "source": "src_nan",
            "error": "timeout",
            "failures": 0.0,
            "total_failures": 0.0,
            "disabled": False,
            "cooldown_remaining_seconds": 0.0,
        },
        {
            "source": "src_bool",
            "error": "err_bool",
            "failures": 0.0,
            "total_failures": 0.0,
            "disabled": False,
            "cooldown_remaining_seconds": 0.0,
        },
    ]
    json.dumps(summary, allow_nan=False)


def test_doctor_validates_radar_trade_date_scalar_sources_and_blank_codes(tmp_path):
    from alphasift.doctor import doctor_radar_readiness

    cfg = Config(strategies_dir=Path("strategies"), data_dir=tmp_path, snapshot_source_priority=["sina"])
    res = doctor_data_sources(
        cfg,
        snapshot_sources="sina, tencent, sina",  # type: ignore[arg-type]
        daily_code="   ",
        run_live="false",  # type: ignore[arg-type]
    )
    assert res.snapshot.sources == ["sina", "tencent"]
    assert res.snapshot.status == "skipped"
    assert res.config["daily_code"] == "000001"
    assert res.config["live_checks"] is False

    # Blank trade_date falls back to expected_trade_date; malformed trade_date raises ValueError
    radar_blank = doctor_radar_readiness(cfg, trade_date="   ")
    assert len(radar_blank["pack"]["expected_trade_date"]) == 10
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        doctor_radar_readiness(cfg, trade_date="2026/11/29")

