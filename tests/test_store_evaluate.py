import os
import threading

import pandas as pd

from alphasift.config import Config
from alphasift.evaluate import (
    evaluate_result_against_snapshot,
    evaluate_saved_run,
    evaluate_saved_runs,
    evaluate_saved_runs_by_windows,
)
from alphasift.models import Pick, ScreenResult
from alphasift.store import (
    list_saved_runs,
    load_screen_result,
    save_screen_result,
    screen_result_to_jsonl,
)


def test_save_and_load_screen_result(tmp_path):
    result = ScreenResult(
        strategy="dual_low",
        market="cn",
        run_id="run123",
        picks=[Pick(rank=1, code="000001", name="平安银行", final_score=80, screen_score=80, price=10)],
    )

    path = save_screen_result(result, data_dir=tmp_path)
    loaded = load_screen_result("run123", data_dir=tmp_path)

    assert path.name == "run123.json"
    assert loaded.picks[0].code == "000001"
    assert loaded.saved_path == str(path)


def test_list_saved_runs_reads_only_metadata_until_limit(tmp_path):
    result = ScreenResult(
        strategy="dual_low",
        market="cn",
        run_id="run_metadata",
        strategy_version="1.2",
        strategy_category="value",
        snapshot_count=3000,
        after_filter_count=100,
        snapshot_source="sina",
        source_errors=["akshare: timeout"],
        degradation=["used fallback"],
        llm_ranked=True,
        llm_coverage=0.75,
        daily_enriched=True,
        daily_enrich_count=20,
        post_analyzers=["scorecard"],
        created_at="2026-04-01T09:30:00",
        picks=[Pick(rank=1, code="000001", name="平安银行", final_score=80, screen_score=80, price=10)],
    )
    path = save_screen_result(result, data_dir=tmp_path)
    path.write_text("{not-valid-json", encoding="utf-8")

    runs = list_saved_runs(data_dir=tmp_path, limit=1)

    assert runs == [{
        "schema_version": 3,
        "run_id": "run_metadata",
        "strategy": "dual_low",
        "market": "cn",
        "strategy_version": "1.2",
        "strategy_category": "value",
        "created_at": "2026-04-01T09:30:00",
        "picks": 1,
        "snapshot_count": 3000,
        "after_filter_count": 100,
        "snapshot_source": "sina",
        "source_error_count": 1,
        "source_errors": ["akshare: timeout"],
        "degradation_count": 1,
        "degradation": ["used fallback"],
        "llm_ranked": True,
        "llm_coverage": 0.75,
        "daily_enriched": True,
        "daily_enrich_count": 20,
        "daily_source_counts": {},
        "daily_quality_flag_counts": {},
        "post_analyzers": ["scorecard"],
        "path": str(path),
        "report_path": str(path.with_suffix(".md")),
    }]


def test_list_saved_runs_falls_back_to_payload_when_metadata_missing(tmp_path):
    path = save_screen_result(
        ScreenResult(
            strategy="dual_low",
            market="cn",
            run_id="run_legacy",
            created_at="2026-04-01T08:00:00+08:00",  # before the open: every listed bar is post-entry
            source_errors=["akshare: disconnected"],
            degradation=["used stale fallback"],
            picks=[Pick(rank=1, code="000001", name="平安银行", final_score=80, screen_score=80, price=10)],
        ),
        data_dir=tmp_path,
    )
    path.with_suffix(path.suffix + ".meta").unlink(missing_ok=True)

    runs = list_saved_runs(data_dir=tmp_path, limit=1)

    assert runs[0]["run_id"] == "run_legacy"
    assert runs[0]["picks"] == 1
    assert runs[0]["schema_version"] == 1
    assert runs[0]["strategy_version"] == ""
    assert runs[0]["source_error_count"] == 1
    assert runs[0]["source_errors"] == ["akshare: disconnected"]
    assert runs[0]["degradation_count"] == 1
    assert runs[0]["degradation"] == ["used stale fallback"]
    assert runs[0]["report_path"].endswith("run_legacy.md")


def test_screen_result_jsonl_contains_run_and_pick_lines():
    result = ScreenResult(
        strategy="dual_low",
        market="cn",
        run_id="run123",
        picks=[Pick(rank=1, code="000001", name="平安银行", final_score=80, screen_score=80)],
    )

    lines = screen_result_to_jsonl(result)

    assert '"type": "run"' in lines[0]
    assert '"type": "pick"' in lines[1]


def test_evaluate_result_against_snapshot_computes_returns():
    run = ScreenResult(
        strategy="dual_low",
        market="cn",
        run_id="run123",
        picks=[
            Pick(rank=1, code="000001", name="平安银行", final_score=80, screen_score=80, price=10),
            Pick(rank=2, code="600000", name="浦发银行", final_score=70, screen_score=70, price=20),
        ],
    )
    snapshot = pd.DataFrame([
        {"code": "000001", "price": 11},
        {"code": "600000", "price": 18},
    ])
    snapshot.attrs["snapshot_source"] = "test"

    result = evaluate_result_against_snapshot(run, snapshot)

    assert result.average_return_pct == 0.0
    assert result.win_rate == 50.0
    assert result.picks[0].return_pct == 10.0
    assert result.picks[1].return_pct == -10.0


def test_evaluate_result_normalizes_snapshot_and_pick_codes():
    run = ScreenResult(
        strategy="dual_low",
        market="cn",
        run_id="run123",
        picks=[Pick(rank=1, code="SZ000001", name="平安银行", final_score=80, screen_score=80, price=10)],
    )
    snapshot = pd.DataFrame([{"code": 1.0, "price": 11}])

    result = evaluate_result_against_snapshot(run, snapshot)

    assert result.picks[0].status == "ok"
    assert result.picks[0].return_pct == 10.0


def test_evaluate_result_against_snapshot_subtracts_cost_bps():
    run = ScreenResult(
        strategy="dual_low",
        market="cn",
        run_id="run123",
        picks=[Pick(rank=1, code="000001", name="平安银行", final_score=80, screen_score=80, price=10)],
    )
    snapshot = pd.DataFrame([{"code": "000001", "price": 11}])

    result = evaluate_result_against_snapshot(run, snapshot, cost_bps=10)

    assert result.picks[0].return_pct == 9.9


def test_evaluate_result_marks_breakout_follow_through_and_failure():
    run = ScreenResult(
        strategy="volume_breakout",
        market="cn",
        run_id="run123",
        picks=[
            Pick(
                rank=1,
                code="000001",
                name="平安银行",
                final_score=80,
                screen_score=80,
                price=10,
                breakout_20d_pct=0.5,
                consolidation_days_20d=10,
            ),
            Pick(
                rank=2,
                code="600000",
                name="浦发银行",
                final_score=70,
                screen_score=70,
                price=20,
                breakout_20d_pct=0.2,
            ),
        ],
    )
    snapshot = pd.DataFrame([
        {"code": "000001", "price": 10.4},
        {"code": "600000", "price": 19.0},
    ])

    result = evaluate_result_against_snapshot(
        run,
        snapshot,
        follow_through_pct=3.0,
        failed_breakout_pct=-3.0,
    )

    assert result.picks[0].shape_status == "breakout_follow_through"
    assert "consolidation_setup" in result.picks[0].shape_tags
    assert result.picks[1].shape_status == "failed_breakout"


def test_evaluate_result_computes_price_path_metrics():
    run = ScreenResult(
        strategy="dual_low",
        market="cn",
        run_id="run123",
        # Created at the open: the 2026-04-01 bar is partly pre-entry, so only
        # later bars count toward the path.
        created_at="2026-04-01T09:30:00+08:00",
        picks=[Pick(rank=1, code="000001", name="平安银行", final_score=80, screen_score=80, price=10)],
    )
    snapshot = pd.DataFrame([{"code": "000001", "price": 11}])
    path = pd.DataFrame([
        {"日期": "2026-03-31", "收盘": 9.5, "最高": 9.8, "最低": 9.2},
        {"日期": "2026-04-01", "收盘": 10.2, "最高": 10.5, "最低": 9.7},
        {"日期": "2026-04-02", "收盘": 11.0, "最高": 11.5, "最低": 10.1},
    ])

    result = evaluate_result_against_snapshot(
        run,
        snapshot,
        price_paths={"SZ000001": path},
    )

    pick = result.picks[0]
    assert pick.path_status == "ok"
    assert pick.path_days == 1
    assert pick.path_end_return_pct == 10.0
    assert pick.max_drawdown_pct == 0.0
    assert pick.max_runup_pct == 15.0


def test_evaluate_saved_runs_aggregates_by_strategy(tmp_path, monkeypatch):
    def fake_fetch_daily_history(code, **kwargs):
        if code == "600000":
            return pd.DataFrame([
                {"日期": "2026-04-01", "收盘": 20.0, "最高": 20.5, "最低": 18.0},
                {"日期": "2026-04-02", "收盘": 18.0, "最高": 21.0, "最低": 19.0},
            ])
        return pd.DataFrame([
            {"日期": "2026-04-01", "收盘": 10.0, "最高": 10.5, "最低": 9.5},
            {"日期": "2026-04-02", "收盘": 11.0, "最高": 11.5, "最低": 10.0},
        ])

    monkeypatch.setattr("alphasift.evaluate.fetch_daily_history", fake_fetch_daily_history)
    save_screen_result(
        ScreenResult(
            strategy="dual_low",
            market="cn",
            run_id="run_a",
            created_at="2026-04-01T08:00:00+08:00",  # before the open: every listed bar is post-entry
            picks=[
                Pick(
                    rank=1,
                    code="000001",
                    name="平安银行",
                    final_score=80,
                    screen_score=80,
                    price=10,
                    llm_sector="银行",
                    llm_theme="低估值修复",
                    llm_tags=["价值"],
                    risk_flags=["低波动"],
                    breakout_20d_pct=0.3,
                )
            ],
        ),
        data_dir=tmp_path,
    )
    save_screen_result(
        ScreenResult(
            strategy="volume_breakout",
            market="cn",
            run_id="run_b",
            created_at="2026-04-01T08:00:00+08:00",  # before the open: every listed bar is post-entry
            picks=[
                Pick(
                    rank=1,
                    code="600000",
                    name="浦发银行",
                    final_score=70,
                    screen_score=70,
                    price=20,
                    llm_tags=["订单催化"],
                    llm_catalysts=["订单落地"],
                    llm_risks=["监管问询"],
                    risk_flags=["高换手"],
                    portfolio_flags=["题材集中"],
                    post_analysis_tags=["volume_spike"],
                    breakout_20d_pct=0.2,
                )
            ],
        ),
        data_dir=tmp_path,
    )
    snapshot = pd.DataFrame([
        {"code": "000001", "price": 11},
        {"code": "600000", "price": 18},
    ])
    snapshot.attrs["snapshot_source"] = "test"

    result = evaluate_saved_runs(
        config=Config(llm_api_key="", data_dir=tmp_path),
        current_snapshot=snapshot,
        limit=10,
        cost_bps=0,
        with_price_path=True,
    )

    assert result["summary"]["run_count"] == 2
    assert result["summary"]["win_rate"] == 50.0
    assert result["summary"]["average_return_pct"] == 0.0
    assert result["by_strategy"]["dual_low"]["average_return_pct"] == 10.0
    assert result["by_strategy"]["volume_breakout"]["average_return_pct"] == -10.0
    strategy_summaries = result["strategy_summaries"]
    assert isinstance(strategy_summaries, list)
    assert isinstance(strategy_summaries[0], dict)
    assert isinstance(strategy_summaries[1], dict)
    assert strategy_summaries[0]["strategy"] == "dual_low"
    assert strategy_summaries[0]["outcome"] == "positive"
    assert strategy_summaries[0]["shape_status_counts"] == {"breakout_follow_through": 1}
    assert strategy_summaries[1]["strategy"] == "volume_breakout"
    assert strategy_summaries[1]["outcome"] == "negative"
    assert result["portfolio_summary"]["evaluated_run_count"] == 2
    assert result["portfolio_summary"]["average_portfolio_return_pct"] == 0.0
    assert result["portfolio_summary"]["portfolio_win_rate"] == 50.0
    assert result["portfolio_summary"]["average_portfolio_max_drawdown_pct"] == -7.5
    assert result["portfolio_by_strategy"]["dual_low"]["average_portfolio_return_pct"] == 10.0
    assert result["dimensions"]["by_sector"]["银行"]["average_return_pct"] == 10.0
    assert result["dimensions"]["by_theme"]["低估值修复"]["win_rate"] == 100.0
    assert result["dimensions"]["by_tag"]["价值"]["pick_count"] == 1
    assert result["dimensions"]["by_llm_catalyst"]["订单落地"]["pick_count"] == 1
    assert result["dimensions"]["by_llm_risk"]["监管问询"]["average_return_pct"] == -10.0
    assert result["dimensions"]["by_post_analysis_tag"]["volume_spike"]["pick_count"] == 1
    assert result["dimensions"]["by_risk_flag"]["低波动"]["average_return_pct"] == 10.0
    assert result["dimensions"]["by_holding_period"]["T+20_plus"]["pick_count"] == 2
    assert result["dimensions"]["by_shape_status"]["breakout_follow_through"]["pick_count"] == 1
    assert result["dimensions"]["by_shape_tag"]["breakout_setup"]["pick_count"] == 2
    assert result["dimensions"]["by_path_status"]["ok"]["pick_count"] == 2
    event_review = result["event_signal_review"]
    by_signal = {item["signal"]: item for item in event_review["signals"]}
    assert event_review["summary"]["signal_count"] >= 5
    assert by_signal["tag:价值"]["action"] == "prefer"
    assert by_signal["tag:价值"]["average_return_pct"] == 10.0
    assert by_signal["risk:监管问询"]["action"] == "avoid"
    assert by_signal["risk:监管问询"]["failure_count"] == 1
    assert any("Review avoided-event candidates" in item for item in event_review["recommendations"])
    patch_by_strategy = {
        item["strategy"]: item
        for item in event_review["strategy_patch_suggestions"]
    }
    assert event_review["summary"]["patch_suggestion_count"] == 2
    assert patch_by_strategy["dual_low"]["preferred_event_tags"] == ["价值"]
    assert "preferred_event_tags" in patch_by_strategy["dual_low"]["yaml_patch"]
    assert "风险:监管问询" in patch_by_strategy["volume_breakout"]["avoided_event_tags"]
    assert {
        "path": "screening.event_profile.avoided_event_tags",
        "operation": "append_unique",
        "add": patch_by_strategy["volume_breakout"]["avoided_event_tags"],
    } in patch_by_strategy["volume_breakout"]["field_changes"]
    review = result["failure_review"]
    assert review["summary"]["failure_count"] == 1
    assert review["summary"]["negative_pick_count"] == 1
    assert review["summary"]["failed_breakout_count"] == 1
    assert review["summary"]["severe_drawdown_count"] == 1
    assert review["failure_samples"][0]["code"] == "600000"
    assert "negative_return" in review["failure_samples"][0]["failure_reasons"]
    assert "shape_status:failed_breakout" in review["failure_samples"][0]["failure_reasons"]
    assert "risk:监管问询" in review["failure_samples"][0]["event_signals"]
    assert review["dimensions"]["by_event_signal"]["risk:监管问询"]["failure_count"] == 1
    assert review["dimensions"]["by_llm_risk"]["监管问询"]["failure_count"] == 1
    assert review["dimensions"]["by_post_analysis_tag"]["volume_spike"]["failure_count"] == 1
    assert review["dimensions"]["by_risk_flag"]["高换手"]["failure_count"] == 1
    assert review["dimensions"]["by_portfolio_flag"]["题材集中"]["failure_count"] == 1
    assert any("Failed breakout samples" in item for item in review["recommendations"])
    assert any("LLM risk `监管问询`" in item for item in review["recommendations"])
    assert result["summary"]["path_pick_count"] == 2
    assert result["summary"]["average_max_drawdown_pct"] == -7.5
    assert result["cost_bps"] == 0.0


def test_evaluate_saved_runs_uses_parallel_price_path_fetch_without_order_drift(tmp_path, monkeypatch):
    save_screen_result(
        ScreenResult(
            strategy="dual_low",
            market="cn",
            run_id="run_parallel",
            created_at="2026-04-01T08:00:00+08:00",  # before the open: every listed bar is post-entry
            picks=[
                Pick(rank=1, code="000003", name="招商银行", final_score=90, screen_score=90, price=30),
                Pick(rank=2, code="000001", name="平安银行", final_score=80, screen_score=80, price=10),
                Pick(rank=3, code="600000", name="浦发银行", final_score=70, screen_score=70, price=20),
            ],
        ),
        data_dir=tmp_path,
    )
    snapshot = pd.DataFrame([
        {"code": "000001", "price": 11},
        {"code": "600000", "price": 18},
        {"code": "000003", "price": 33},
    ])
    snapshot.attrs["snapshot_source"] = "test"
    paths = {
        "000003": [
            {"日期": "2026-04-01", "收盘": 30.0, "最高": 31.5, "最低": 28.5},
            {"日期": "2026-04-02", "收盘": 33.0, "最高": 36.0, "最低": 27.0},
        ],
        "000001": [
            {"日期": "2026-04-01", "收盘": 10.0, "最高": 10.5, "最低": 9.5},
            {"日期": "2026-04-02", "收盘": 11.0, "最高": 11.5, "最低": 9.0},
        ],
        "600000": [
            {"日期": "2026-04-01", "收盘": 20.0, "最高": 20.5, "最低": 18.0},
            {"日期": "2026-04-02", "收盘": 18.0, "最高": 21.0, "最低": 17.0},
        ],
    }
    active = 0
    max_active = 0
    lock = threading.Lock()
    overlap_seen = threading.Event()

    def fake_fetch_daily_history(code, **kwargs):
        nonlocal active, max_active
        with lock:
            active += 1
            max_active = max(max_active, active)
            if active >= 2:
                overlap_seen.set()
        try:
            overlap_seen.wait(timeout=0.25)
            return pd.DataFrame(paths[code])
        finally:
            with lock:
                active -= 1

    monkeypatch.setattr("alphasift.evaluate.fetch_daily_history", fake_fetch_daily_history)

    aggregate = evaluate_saved_runs(
        config=Config(llm_api_key="", data_dir=tmp_path, daily_fetch_max_workers=2),
        current_snapshot=snapshot,
        limit=10,
        cost_bps=0,
        with_price_path=True,
    )
    evaluation = evaluate_saved_run(
        "run_parallel",
        config=Config(llm_api_key="", data_dir=tmp_path, daily_fetch_max_workers=2),
        current_snapshot=snapshot,
        cost_bps=0,
        with_price_path=True,
    )

    assert max_active >= 2
    assert aggregate["summary"]["path_pick_count"] == 3
    assert [pick.code for pick in evaluation.picks] == ["000003", "000001", "600000"]
    assert [pick.path_end_return_pct for pick in evaluation.picks] == [10.0, 10.0, -10.0]
    assert [pick.max_drawdown_pct for pick in evaluation.picks] == [-10.0, -10.0, -15.0]


def test_evaluate_saved_runs_uses_cached_price_paths(tmp_path, monkeypatch):
    for run_id in ("run_cache_a", "run_cache_b"):
        save_screen_result(
            ScreenResult(
                strategy="dual_low",
                market="cn",
                run_id=run_id,
                created_at="2026-04-01T08:00:00+08:00",  # before the open: every listed bar is post-entry
                picks=[
                    Pick(
                        rank=1,
                        code="SZ000001",
                        name="平安银行",
                        final_score=80,
                        screen_score=80,
                        price=10,
                    )
                ],
            ),
            data_dir=tmp_path,
        )
    snapshot = pd.DataFrame([{"code": "000001", "price": 11}])
    snapshot.attrs["snapshot_source"] = "test"
    calls = {"count": 0}

    def fake_fetch_daily_akshare(code, *, lookback_days):
        calls["count"] += 1
        return pd.DataFrame([
            {"日期": "2026-04-01", "收盘": 10.0, "最高": 10.5, "最低": 9.5},
            {"日期": "2026-04-02", "收盘": 11.0, "最高": 11.5, "最低": 9.0},
        ])

    monkeypatch.setattr("alphasift.daily._fetch_daily_akshare", fake_fetch_daily_akshare)

    result = evaluate_saved_runs(
        config=Config(
            llm_api_key="",
            data_dir=tmp_path,
            daily_source="akshare",
            daily_fetch_retries=0,
            daily_history_cache_ttl_hours=24,
        ),
        current_snapshot=snapshot,
        limit=10,
        cost_bps=0,
        with_price_path=True,
        price_path_lookback_days=45,
    )

    assert calls["count"] == 1
    assert result["summary"]["run_count"] == 2
    assert result["summary"]["path_pick_count"] == 2
    assert len(list((tmp_path / "daily_history").glob("*.json"))) == 1


def test_evaluate_saved_runs_by_windows_measures_true_t_plus_n_against_benchmark(tmp_path, monkeypatch):
    # Five post-entry bars. T+3 is complete; T+10 has not elapsed yet.
    stock_paths = {
        "000001": [10.0, 11.0, 11.5, 10.2, 11.2],
        "600000": [20.0, 19.0, 18.0, 18.5, 21.0],
    }

    def bars(closes):
        return pd.DataFrame(
            [
                {"日期": f"2026-04-0{day}", "收盘": close, "最高": close * 1.02, "最低": close * 0.98}
                for day, close in enumerate(closes, start=1)
            ]
        )

    entry_close = {"000001": 10.0, "600000": 20.0}

    def fake_fetch_daily_history(code, **kwargs):
        # The entry session (03-31) closes at the pick price.
        entry = pd.DataFrame([{"日期": "2026-03-31", "收盘": entry_close[code], "最高": entry_close[code], "最低": entry_close[code]}])
        return pd.concat([entry, bars(stock_paths[code])], ignore_index=True)

    def fake_benchmark(market, *, lookback_days):
        # Index closes 100 on the entry session (03-31), then +1% by T+3.
        frame = bars([100.5, 100.8, 101.0, 101.5, 102.0])
        entry = pd.DataFrame([{"日期": "2026-03-31", "收盘": 100.0, "最高": 100.0, "最低": 100.0}])
        return pd.concat([entry, frame], ignore_index=True)

    monkeypatch.setattr("alphasift.evaluate.fetch_daily_history", fake_fetch_daily_history)
    monkeypatch.setattr("alphasift.evaluate._fetch_benchmark_path", fake_benchmark)
    for run_id, strategy, code, price in (
        ("run_a", "dual_low", "000001", 10.0),
        ("run_b", "volume_breakout", "600000", 20.0),
    ):
        save_screen_result(
            ScreenResult(
                strategy=strategy,
                market="cn",
                run_id=run_id,
                # After the 03-31 close: entry is that close; 04-01 is T+1.
                created_at="2026-03-31T20:00:00+08:00",
                picks=[Pick(rank=1, code=code, name=code, final_score=80, screen_score=80, price=price)],
            ),
            data_dir=tmp_path,
        )
    snapshot = pd.DataFrame([{"code": "000001", "price": 99.0}, {"code": "600000", "price": 99.0}])

    payload = evaluate_saved_runs_by_windows(
        windows=[3, 10],
        config=Config(llm_api_key="", data_dir=tmp_path),
        current_snapshot=snapshot,
        limit=10,
        cost_bps=0,
    )

    assert payload["price_path_window_days"] == [3, 10]
    dual_low = next(item for item in payload["strategy_summaries"] if item["strategy"] == "dual_low")
    t3, t10 = dual_low["window_summaries"]
    # T+3 close 11.5 vs entry 10 -> +15%, independent of today's snapshot price.
    assert t3["window_days"] == 3
    assert t3["average_return_pct"] == 15.0
    assert t3["benchmark"] == "CSI 300"
    assert t3["average_benchmark_return_pct"] == 1.0
    assert t3["average_excess_return_pct"] == 14.0
    assert t3["beat_benchmark_rate"] == 100.0
    assert t3["pending_count"] == 0
    # Only five bars exist, so T+10 is pending rather than a return.
    assert t10["average_return_pct"] is None
    assert t10["pending_count"] == 1
    assert t10["evaluated_pick_count"] == 0

    breakout = next(item for item in payload["strategy_summaries"] if item["strategy"] == "volume_breakout")
    assert breakout["window_summaries"][0]["average_return_pct"] == -10.0
    assert breakout["window_summaries"][0]["average_excess_return_pct"] == -11.0

    # Reviews are kept per window: the T+3 loser is a failure there, while
    # at T+10 every pick is still pending and nothing has failed yet.
    assert payload["review_window_days"] == 3
    reviews = {item["window_days"]: item for item in payload["window_reviews"]}
    assert sorted(reviews) == [3, 10]
    assert reviews[3]["failure_review"]["summary"]["failure_count"] >= 1
    assert reviews[10]["failure_review"]["summary"]["failure_count"] == 0
    assert payload["failure_review"] == reviews[3]["failure_review"]
    assert payload["data_quality_review"]["run_count"] == 2
    assert payload["data_quality_review"]["clean_run_count"] == 2
    assert reviews[3]["data_quality_review"]["run_count"] == 2
    assert reviews[10]["data_quality_review"]["run_count"] == 2


def test_evaluate_saved_runs_filters_strategy_before_loading_runs(tmp_path):
    matching_path = save_screen_result(
        ScreenResult(
            strategy="dual_low",
            market="cn",
            run_id="run_matching",
            created_at="2026-04-01T08:00:00+08:00",  # before the open: every listed bar is post-entry
            picks=[Pick(rank=1, code="000001", name="平安银行", final_score=80, screen_score=80, price=10)],
        ),
        data_dir=tmp_path,
    )
    newer_nonmatching_path = save_screen_result(
        ScreenResult(
            strategy="volume_breakout",
            market="cn",
            run_id="run_newer_nonmatching",
            created_at="2026-04-02T09:30:00",
            picks=[Pick(rank=1, code="600000", name="浦发银行", final_score=70, screen_score=70, price=20)],
        ),
        data_dir=tmp_path,
    )
    old_time = 1_800_000_000
    os.utime(matching_path, (old_time, old_time))
    os.utime(newer_nonmatching_path, (old_time + 10, old_time + 10))
    snapshot = pd.DataFrame([{"code": "000001", "price": 11}])
    snapshot.attrs["snapshot_source"] = "test"

    result = evaluate_saved_runs(
        config=Config(llm_api_key="", data_dir=tmp_path),
        current_snapshot=snapshot,
        limit=1,
        strategy="dual_low",
        cost_bps=0,
        with_price_path=False,
    )

    assert result["summary"]["run_count"] == 1
    assert result["runs"][0]["run_id"] == "run_matching"


def test_evaluate_saved_runs_aggregates_data_quality_and_hints(tmp_path):
    save_screen_result(
        ScreenResult(
            strategy="dual_low",
            market="cn",
            run_id="run_clean",
            created_at="2026-04-01T08:00:00+08:00",
            snapshot_source="em_datacenter",
            daily_source_counts={"pack": 1},
            daily_quality_flag_counts={},
            picks=[Pick(rank=1, code="000001", name="平安银行", final_score=85, screen_score=85, price=10.0)],
        ),
        data_dir=tmp_path,
    )
    # Legacy run without top-level counts falls back to pick.daily_source / pick.daily_quality_flags
    save_screen_result(
        ScreenResult(
            strategy="dual_low",
            market="cn",
            run_id="run_degraded",
            created_at="2026-04-02T08:00:00+08:00",
            snapshot_source="last_good_cache",
            source_errors=["em failed"],
            degradation=["Daily K-line quality flags: stale_cache=1"],
            picks=[
                Pick(
                    rank=1,
                    code="600000",
                    name="浦发银行",
                    final_score=70,
                    screen_score=70,
                    price=10.0,
                    daily_source="akshare",
                    daily_quality_flags="stale_cache,fetch_failed",
                )
            ],
        ),
        data_dir=tmp_path,
    )
    snapshot = pd.DataFrame([{"code": "000001", "price": 11.0}, {"code": "600000", "price": 9.0}])
    snapshot.attrs["snapshot_source"] = "test"

    result = evaluate_saved_runs(
        config=Config(llm_api_key="", data_dir=tmp_path),
        current_snapshot=snapshot,
        limit=10,
        cost_bps=0,
        with_price_path=False,
    )

    dq = result["data_quality_review"]
    assert dq["run_count"] == 2
    assert dq["clean_run_count"] == 1
    assert dq["degraded_run_count"] == 1
    assert dq["snapshot_source_counts"] == {"em_datacenter": 1, "last_good_cache": 1}
    assert dq["daily_source_counts"] == {"akshare": 1, "pack": 1}
    assert dq["daily_quality_flag_counts"] == {"fetch_failed": 1, "stale_cache": 1}
    assert dq["degraded_reason_counts"]["stale_cache"] == 1
    assert dq["degraded_reason_counts"]["fetch_failed"] == 1
    assert dq["degraded_reason_counts"]["source_errors"] == 1
    assert dq["clean_vs_degraded"]["clean"]["average_return_pct"] == 10.0
    assert dq["clean_vs_degraded"]["degraded"]["average_return_pct"] == -10.0
    assert dq["clean_vs_degraded"]["return_gap_pct"] == -20.0
    assert any("underperformed clean runs" in hint for hint in dq["hints"])

    # Invalid OHLC / missing_in_pack flags and malformed numeric strings never misclassify or raise
    from alphasift.evaluate import _data_quality_review, _extract_run_daily_quality_counts
    from alphasift.models import EvaluationResult

    bad_src, bad_flags = _extract_run_daily_quality_counts(
        ScreenResult(strategy="dual_low", market="cn", daily_source_counts={"pack": "unknown"})  # type: ignore[arg-type]
    )
    assert bad_src == {} and bad_flags == {}
    for flag_key, expected_reason in (("invalid_ohlc", "invalid_ohlc"), ("missing_in_pack", "missing_in_pack"), ("fallback_errors", "fetch_failed")):
        edge_review = _data_quality_review(
            [EvaluationResult(run_id="e1", strategy="dual_low", market="cn", created_at="", daily_quality_flag_counts={flag_key: 1})]
        )
        assert edge_review["clean_run_count"] == 0
        assert edge_review["degraded_run_count"] == 1
        assert edge_review["degraded_reason_counts"][expected_reason] == 1

    # Non-finite / bool / pd.NA / null roundtrip hardening & strict JSON compliance
    import json
    from alphasift.store import evaluation_from_dict

    nan_review = _data_quality_review([
        EvaluationResult(
            run_id="e_bad",
            strategy="dual_low",
            market="cn",
            created_at="",
            run_degradation="not-a-list",  # type: ignore[arg-type]
            daily_source_counts={"pack": True, "bad": float("inf")},  # type: ignore[dict-item]
            daily_quality_flag_counts={"bad_nan": float("nan")},  # type: ignore[dict-item]
            picks=[],
        )
    ])
    assert nan_review["clean_run_count"] == 1
    assert nan_review["daily_source_counts"] == {}
    json.dumps(nan_review, allow_nan=False)

    # pd.NA / inf / nan pick return_pct must never poison averages or break JSON
    from alphasift.models import PickEvaluation

    na_review = _data_quality_review([
        EvaluationResult(
            run_id="e_na",
            strategy="dual_low",
            market="cn",
            created_at="",
            picks=[
                PickEvaluation(code="000001", name="a", rank=1, entry_price=10.0, return_pct=pd.NA),  # type: ignore[arg-type]
                PickEvaluation(code="000002", name="b", rank=2, entry_price=10.0, return_pct=float("inf")),
                PickEvaluation(code="000003", name="c", rank=3, entry_price=10.0, return_pct=5.0),
            ],
        )
    ])
    assert na_review["clean_vs_degraded"]["clean"]["average_return_pct"] == 5.0
    json.dumps(na_review, allow_nan=False)

    roundtrip = evaluation_from_dict({
        "run_id": "r1",
        "strategy": "dual_low",
        "market": "cn",
        "created_at": "2026-04-01",
        "picks": None,
        "run_snapshot_source": None,
        "run_source_errors": None,
        "run_degradation": None,
        "daily_source_counts": {"pack": "bad", "em": True, "tencent": 2},
        "daily_quality_flag_counts": None,
    })
    assert roundtrip.picks == []
    assert roundtrip.run_snapshot_source == ""
    assert roundtrip.run_source_errors == []
    assert roundtrip.run_degradation == []
    assert roundtrip.daily_source_counts == {"tencent": 2}
    assert roundtrip.daily_quality_flag_counts == {}


def test_evaluation_aggregations_scrub_nan_inf_and_bool_pick_metrics():
    import json
    from alphasift.evaluate import (
        _aggregate_by_holding_period,
        _aggregate_by_pick_label,
        _aggregate_by_pick_multi_label,
        _aggregate_evaluations,
        _aggregate_portfolios,
        _evaluation_brief,
        _return_stats,
    )
    from alphasift.models import EvaluationResult, PickEvaluation

    evaluation = EvaluationResult(
        run_id="e_nonfinite",
        strategy="dual_low",
        market="cn",
        created_at="2026-04-01",
        elapsed_days=3,
        picks=[
            PickEvaluation(
                code="000001",
                name="a",
                rank=1,
                entry_price=10.0,
                llm_sector="Tech",
                llm_tags=["tag_bad"],
                return_pct=float("nan"),
                max_drawdown_pct=float("-inf"),
                max_runup_pct=True,  # type: ignore[arg-type]
                excess_return_pct=float("inf"),
                benchmark_return_pct=True,  # type: ignore[arg-type]
            ),
            PickEvaluation(
                code="000002",
                name="b",
                rank=2,
                entry_price=10.0,
                llm_sector="Tech",
                llm_tags=["tag_good"],
                return_pct=True,  # type: ignore[arg-type]
                max_drawdown_pct=float("nan"),
                max_runup_pct=float("inf"),
                excess_return_pct=float("-inf"),
                benchmark_return_pct=float("nan"),
            ),
            PickEvaluation(
                code="000003",
                name="c",
                rank=3,
                entry_price=10.0,
                llm_sector="Tech",
                llm_tags=["tag_good"],
                return_pct=10.0,
                max_drawdown_pct=-3.0,
                max_runup_pct=12.0,
                excess_return_pct=6.0,
                benchmark_return_pct=4.0,
            ),
        ],
    )

    overall = _aggregate_evaluations([evaluation])
    assert overall["evaluated_pick_count"] == 1
    assert overall["average_return_pct"] == 10.0
    assert overall["path_pick_count"] == 1
    assert overall["average_max_drawdown_pct"] == -3.0
    assert overall["average_max_runup_pct"] == 12.0
    assert overall["benchmark_pick_count"] == 1
    assert overall["average_matched_return_pct"] == 10.0
    assert overall["average_benchmark_return_pct"] == 4.0
    assert overall["average_excess_return_pct"] == 6.0

    portfolio = _aggregate_portfolios([evaluation])
    assert portfolio["evaluated_run_count"] == 1
    assert portfolio["average_portfolio_return_pct"] == 10.0
    assert portfolio["path_run_count"] == 1
    assert portfolio["average_portfolio_max_drawdown_pct"] == -3.0
    assert portfolio["average_portfolio_max_runup_pct"] == 12.0

    by_industry = _aggregate_by_pick_label([evaluation], "llm_sector")
    assert by_industry["Tech"] == {
        "pick_count": 1,
        "average_return_pct": 10.0,
        "median_return_pct": 10.0,
        "win_rate": 100.0,
    }

    by_tags = _aggregate_by_pick_multi_label([evaluation], "llm_tags")
    assert by_tags["tag_bad"] == {
        "pick_count": 0,
        "average_return_pct": None,
        "median_return_pct": None,
        "win_rate": None,
    }
    assert by_tags["tag_good"]["pick_count"] == 1
    assert by_tags["tag_good"]["average_return_pct"] == 10.0

    by_holding = _aggregate_by_holding_period([evaluation])
    assert by_holding["T+2_5"]["pick_count"] == 1
    assert by_holding["T+2_5"]["average_return_pct"] == 10.0

    direct_stats = _return_stats([float("nan"), float("inf"), True, False, 4.0, 8.0])  # type: ignore[list-item]
    assert direct_stats == {
        "pick_count": 2,
        "average_return_pct": 6.0,
        "median_return_pct": 6.0,
        "win_rate": 100.0,
    }

    brief = _evaluation_brief(evaluation)
    assert brief["average_max_drawdown_pct"] == -3.0

    for payload in (overall, portfolio, by_industry, by_tags, by_holding, direct_stats, brief):
        json.dumps(payload, allow_nan=False)


def test_list_saved_runs_scrubs_nonfinite_and_bool_limit(tmp_path):
    save_screen_result(
        ScreenResult(
            strategy="dual_low",
            market="cn",
            run_id="run_limit_1",
            picks=[Pick(rank=1, code="000001", name="平安银行", final_score=80, screen_score=80, price=10)],
        ),
        data_dir=tmp_path,
    )
    for bad_limit in (True, float("nan"), float("inf"), -2):
        assert list_saved_runs(data_dir=tmp_path, limit=bad_limit) == []  # type: ignore[arg-type]
    assert len(list_saved_runs(data_dir=tmp_path, limit=5)) == 1


def test_evaluate_rejects_nonpositive_and_nonfinite_entry_and_snapshot_prices(tmp_path):
    from dataclasses import asdict
    import json

    from alphasift.evaluate import _price_path_metrics, _summarize_price_path

    run = ScreenResult(
        strategy="dual_low",
        market="cn",
        run_id="run_bad_prices",
        created_at="2026-10-08T18:30:00+08:00",
        picks=[
            Pick(rank=1, code="000001", name="nan_entry", final_score=90, screen_score=90, price=float("nan")),
            Pick(rank=2, code="000002", name="inf_entry", final_score=85, screen_score=85, price=float("inf")),
            Pick(rank=3, code="000003", name="zero_entry", final_score=80, screen_score=80, price=0.0),
            Pick(rank=4, code="000004", name="neg_entry", final_score=75, screen_score=75, price=-5.0),
            Pick(rank=5, code="000005", name="zero_snap", final_score=70, screen_score=70, price=10.0),
            Pick(rank=6, code="000006", name="neg_snap", final_score=65, screen_score=65, price=10.0),
            Pick(rank=7, code="000007", name="bool_snap", final_score=60, screen_score=60, price=10.0),
            Pick(rank=8, code="600000", name="ok_pick", final_score=55, screen_score=55, price=10.0),
        ],
    )
    snapshot = pd.DataFrame([
        {"code": "000001", "price": 12.0},
        {"code": "000002", "price": 12.0},
        {"code": "000003", "price": 12.0},
        {"code": "000004", "price": 12.0},
        {"code": "000005", "price": 0.0},
        {"code": "000006", "price": -3.0},
        {"code": "000007", "price": True},
        {"code": "600000", "price": 11.0},
    ])

    save_screen_result(run, data_dir=tmp_path)
    cfg = Config(data_dir=tmp_path, evaluation_price_path_enabled=False)

    for res in (
        evaluate_result_against_snapshot(run, snapshot),
        evaluate_saved_run("run_bad_prices", config=cfg, current_snapshot=snapshot),
    ):
        by_code = {p.code: p for p in res.picks}
        for bad_code in ("000001", "000002", "000003", "000004"):
            assert by_code[bad_code].status == "bad_entry_price"
            assert by_code[bad_code].return_pct is None
        for miss_code in ("000005", "000006", "000007"):
            assert by_code[miss_code].status == "missing"
            assert by_code[miss_code].return_pct is None
        assert by_code["600000"].status == "ok"
        assert by_code["600000"].return_pct == 10.0
        assert res.average_return_pct == 10.0
        assert res.median_return_pct == 10.0
        assert res.win_rate == 100.0
        json.dumps(asdict(res), allow_nan=False)

    assert _price_path_metrics(
        pd.DataFrame([{"date": "2026-10-09", "close": 11.0, "high": 11.5, "low": 10.5}]),
        entry_price=float("nan"),
        created_at="2026-10-08T18:30:00+08:00",
        cost_bps=0.0,
    )["path_status"] == "bad_entry_price"
    assert _price_path_metrics(
        pd.DataFrame([{"date": "2026-10-09", "close": 11.0, "high": 11.5, "low": 10.5}]),
        entry_price=None,  # type: ignore[arg-type]
        created_at="2026-10-08T18:30:00+08:00",
        cost_bps=0.0,
    )["path_status"] == "bad_entry_price"
    path_summary = _summarize_price_path(
        pd.DataFrame([
            {"date": "2026-10-09", "close": 11.0, "high": float("inf"), "low": -2.0},
            {"date": "2026-10-10", "close": 12.0, "high": 12.5, "low": 9.5},
        ]),
        entry_price=10.0,
        cost_bps=float("nan"),
    )
    assert path_summary["path_status"] == "ok"
    assert path_summary["path_end_return_pct"] == 20.0
    assert path_summary["max_runup_pct"] == 25.0
    assert path_summary["max_drawdown_pct"] == -5.0


def test_store_scrubs_corrupt_metadata_string_flags_negative_counts_and_na_keys(tmp_path):
    import json
    import pytest
    from alphasift.store import evaluation_from_dict

    runs_dir = tmp_path / "runs"
    runs_dir.mkdir(parents=True)

    # Non-dict run JSON must raise a clear ValueError rather than AttributeError
    (runs_dir / "not_an_object.json").write_text('["unexpected", "list"]', encoding="utf-8")
    with pytest.raises(ValueError, match="expected JSON object"):
        load_screen_result("not_an_object", data_dir=tmp_path)

    # String false flags & NA market/track must load cleanly
    (runs_dir / "run_flags.json").write_text(
        json.dumps({
            "run_id": "run_flags",
            "strategy": "dual_low",
            "market": "NA",
            "track": "nan",
            "llm_ranked": "false",
            "daily_enriched": "0",
            "picks": [],
        }),
        encoding="utf-8",
    )
    loaded = load_screen_result("run_flags", data_dir=tmp_path)
    assert loaded.market == "cn"
    assert loaded.llm_ranked is False
    assert loaded.daily_enriched is False
    assert loaded.track == "rules"

    # Metadata normalization scrubs false-string flags, negative counts, and NA keys/lists
    (runs_dir / "meta_corrupt.json").write_text(
        json.dumps({
            "run_id": None,
            "strategy": float("nan"),
            "market": "NA",
            "created_at": None,
            "picks": -3,
            "snapshot_count": -10,
            "after_filter_count": -2,
            "snapshot_source": "null",
            "source_errors": [None, float("nan"), "NA", "sina: timeout"],
            "degradation": "none, fallback_cache, nan",
            "llm_ranked": "false",
            "daily_enriched": "no",
            "daily_enrich_count": -4,
            "daily_source_counts": {"NA": 3, "nan": 2, "tencent": "2.0", "neg": -1},
            "post_analyzers": [None, "scorecard", "NA"],
            "report_path": float("nan"),
        }),
        encoding="utf-8",
    )
    listed = list_saved_runs(data_dir=tmp_path, limit=10, strategy="  NA  ", market=" null ")
    corrupt_meta = next(item for item in listed if item["run_id"] == "meta_corrupt")
    assert corrupt_meta["strategy"] == ""
    assert corrupt_meta["market"] == "cn"
    assert corrupt_meta["picks"] == 0
    assert corrupt_meta["snapshot_count"] == 0
    assert corrupt_meta["after_filter_count"] == 0
    assert corrupt_meta["snapshot_source"] == ""
    assert corrupt_meta["source_error_count"] == 1
    assert corrupt_meta["source_errors"] == ["sina: timeout"]
    assert corrupt_meta["degradation_count"] == 1
    assert corrupt_meta["degradation"] == ["fallback_cache"]
    assert corrupt_meta["llm_ranked"] is False
    assert corrupt_meta["daily_enriched"] is False
    assert corrupt_meta["daily_enrich_count"] == 0
    assert corrupt_meta["daily_source_counts"] == {"tencent": 2}
    assert corrupt_meta["post_analyzers"] == ["scorecard"]
    assert corrupt_meta["report_path"].endswith("meta_corrupt.md")

    ev = evaluation_from_dict({
        "run_id": "ev1",
        "strategy": "dual_low",
        "market": "cn",
        "created_at": "2026-04-01",
        "run_snapshot_source": "NA",
        "run_source_errors": [None, float("nan"), "err1"],
        "run_degradation": ("NA", "deg1"),
    })
    assert ev.run_snapshot_source == ""
    assert ev.run_source_errors == ["err1"]
    assert ev.run_degradation == ["deg1"]


def test_store_rejects_unsafe_run_ids_lowercases_markets_and_normalizes_lists(tmp_path):
    import pytest

    from alphasift.models import EvaluationResult, Pick, ScreenResult
    from alphasift.store import (
        evaluation_from_dict,
        list_saved_runs,
        load_screen_result,
        resolve_run_path,
        save_evaluation_result,
        save_screen_result,
    )

    for bad_id in ("", "   ", "..", "../escape"):
        with pytest.raises(ValueError, match="Invalid run_id"):
            save_screen_result(
                ScreenResult(strategy="dual_low", market="cn", run_id=bad_id),
                data_dir=tmp_path,
            )
        with pytest.raises(ValueError, match="Invalid run_id"):
            save_evaluation_result(
                EvaluationResult(run_id=bad_id, strategy="dual_low", market="cn", created_at="2026-04-01"),
                data_dir=tmp_path,
            )
    assert not (tmp_path / "escape.json").exists()

    saved_path = save_screen_result(
        ScreenResult(
            strategy="dual_low",
            market="US",
            run_id="us_run_1",
            source_errors="yf timeout",  # type: ignore[arg-type]
            degradation=None,  # type: ignore[arg-type]
            post_analyzers="scorecard, dsa",  # type: ignore[arg-type]
            picks=[Pick(rank=1, code="AAPL", name="Apple", final_score=85.0, screen_score=85.0)],
        ),
        data_dir=tmp_path,
    )
    assert saved_path == tmp_path / "runs" / "us_run_1.json"

    for market_query in ("US", " us "):
        listed = list_saved_runs(data_dir=tmp_path, limit=10, market=market_query)
        assert len(listed) == 1
        assert listed[0]["run_id"] == "us_run_1"
        assert listed[0]["market"] == "us"
        assert listed[0]["source_errors"] == ["yf timeout"]
        assert listed[0]["degradation"] == []
        assert listed[0]["post_analyzers"] == ["scorecard", "dsa"]

    assert resolve_run_path("  us_run_1  ", data_dir=tmp_path) == saved_path
    for missing_ref in ("   ", ".."):
        with pytest.raises(FileNotFoundError):
            resolve_run_path(missing_ref, data_dir=tmp_path)

    loaded = load_screen_result("us_run_1", data_dir=tmp_path)
    assert loaded.market == "us"
    assert loaded.source_errors == ["yf timeout"]
    assert loaded.degradation == []
    assert loaded.post_analyzers == ["scorecard", "dsa"]

    ev = evaluation_from_dict({
        "run_id": "ev_us",
        "strategy": "dual_low",
        "market": "HK",
        "created_at": "2026-04-01",
        "source_errors": "err_a, NA",
        "degradation": None,
        "missing_codes": "00700, nan",
    })
    assert ev.market == "hk"
    assert ev.source_errors == ["err_a"]
    assert ev.degradation == []
    assert ev.missing_codes == ["00700"]


def test_store_guards_bool_control_run_ids_string_meta_flags_and_stat_error(monkeypatch, tmp_path):
    import json
    from pathlib import Path
    import pytest
    from alphasift.models import Pick, ScreenResult
    from alphasift.store import _safe_mtime, list_saved_runs, resolve_run_path, save_screen_result

    for bad_id in (True, "bad\x00id", "bad\nid"):
        with pytest.raises(ValueError, match="Invalid run_id"):
            save_screen_result(
                ScreenResult(strategy="dual_low", market="cn", run_id=bad_id),  # type: ignore[arg-type]
                data_dir=tmp_path,
            )

    for bad_ref in (True, None):
        with pytest.raises(FileNotFoundError):
            resolve_run_path(bad_ref, data_dir=tmp_path)  # type: ignore[arg-type]

    saved = save_screen_result(
        ScreenResult(
            strategy=" dual_low ",
            market="cn",
            run_id="meta_clean_1",
            llm_ranked="false",  # type: ignore[arg-type]
            daily_enriched="false",  # type: ignore[arg-type]
            picks=[Pick(rank=1, code="000001", name="平安银行", final_score=80.0, screen_score=80.0)],
        ),
        data_dir=tmp_path,
    )
    meta = json.loads(saved.with_suffix(".json.meta").read_text(encoding="utf-8"))
    assert meta["strategy"] == "dual_low"
    assert meta["llm_ranked"] is False
    assert meta["daily_enriched"] is False

    assert _safe_mtime(tmp_path / "missing_run.json") == -1.0
    orig_stat = Path.stat

    def broken_stat(self: Path, *args, **kwargs):
        if self.name.endswith(".json"):
            raise OSError("unlinked during scan")
        return orig_stat(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", broken_stat)
    listed = list_saved_runs(data_dir=tmp_path, limit=10, strategy="dual_low")
    assert len(listed) == 1
    assert listed[0]["run_id"] == "meta_clean_1"
