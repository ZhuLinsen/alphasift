from pathlib import Path

from alphasift.config import Config
from alphasift.models import EvaluationResult, Pick, PickEvaluation, ScreenResult
from alphasift.overview import build_overview
from alphasift.store import save_evaluation_result, save_screen_result


def test_build_overview_groups_strategies_and_recent_runs(tmp_path):
    save_screen_result(
        ScreenResult(
            strategy="dual_low",
            market="cn",
            strategy_version="1.2",
            strategy_category="value",
            run_id="run_dual",
            snapshot_source="sina",
            source_errors=["sina: timeout"],
            degradation=["Snapshot source fallback: stale provider"],
            picks=[Pick(rank=1, code="000001", name="平安银行", final_score=80, screen_score=80)],
        ),
        data_dir=tmp_path,
    )
    save_evaluation_result(
        EvaluationResult(
            run_id="run_dual",
            strategy="dual_low",
            market="cn",
            created_at="2026-04-01T09:30:00",
            evaluated_at="2026-04-02T09:30:00",
            average_return_pct=4.0,
            win_rate=100.0,
            picks=[
                PickEvaluation(
                    code="000001",
                    name="平安银行",
                    rank=1,
                    entry_price=10,
                    current_price=10.4,
                    return_pct=4.0,
                    status="ok",
                    final_score=80,
                )
            ],
        ),
        data_dir=tmp_path,
    )
    config = Config(
        strategies_dir=Path("strategies"),
        data_dir=tmp_path,
        snapshot_source_priority=["sina"],
        daily_source="auto",
        fallback_snapshot_path=tmp_path / "snapshot.last_good.json",
        daily_history_cache_dir=tmp_path / "daily_history",
    )

    payload = build_overview(config, runs_limit=3)

    assert payload["schema_version"] == 1
    assert payload["summary"]["strategy_count"] >= 9
    assert payload["summary"]["daily_strategy_count"] >= 3
    assert payload["summary"]["recent_run_count"] == 1
    assert payload["recent_runs"][0]["run_id"] == "run_dual"
    assert payload["run_history_summary"]["run_count"] == 1
    assert payload["run_history_summary"]["strategies"][0]["strategy"] == "dual_low"
    assert payload["data_source_history"]["run_count"] == 1
    assert payload["data_source_history"]["snapshot_sources"][0]["snapshot_source"] == "sina"
    assert payload["data_source_history"]["summary"]["stability_status"] == "degraded"
    assert payload["performance_summary"]["evaluation_count"] == 1
    assert payload["performance_summary"]["leaderboard"][0]["strategy"] == "dual_low"
    assert payload["strategy_cards"]["summary"]["strategy_count"] >= 10
    cards = {
        item["name"]: item
        for item in payload["strategy_cards"]["cards"]
    }
    assert cards["dual_low"]["history"]["run_count"] == 1
    assert cards["dual_low"]["performance"]["evaluation_count"] == 1
    assert cards["dual_low"]["readiness"]["status"] == "skipped"
    assert payload["data_sources"]["health_summary"]["snapshot"]["requested_sources"] == ["sina"]
    assert payload["data_sources"]["freshness_summary"]["snapshot"]["data_state"] == "not_checked"
    assert payload["data_sources"]["freshness_summary"]["fresh_enough"] is False
    readiness = payload["data_sources"]["strategy_readiness_summary"]
    assert readiness["strategy_count"] >= 9
    assert readiness["unchecked_strategy_count"] >= 9
    by_risk = {
        item["name"]: item
        for item in payload["strategy_groups"]["by_risk_profile"]
    }
    facets = {
        item["name"]: item
        for item in payload["strategy_facets"]["facets"]
    }
    daily_requirements = {
        item["value"]: item
        for item in facets["data_requirement"]["values"]
    }
    assert "dual_low" in by_risk["defensive"]["strategies"]
    assert "volume_breakout" in daily_requirements["daily_k"]["strategies"]
    assert any("live-data-check" in item for item in payload["next_actions"])
    assert any("Compare `sina` with alternate snapshot providers" in item for item in payload["next_actions"])
    assert any("prioritizing this strategy" in item for item in payload["next_actions"])


def test_build_overview_includes_strategy_matches(tmp_path):
    config = Config(
        strategies_dir=Path("strategies"),
        data_dir=tmp_path,
        snapshot_source_priority=["sina"],
        daily_source="auto",
        fallback_snapshot_path=tmp_path / "snapshot.last_good.json",
        daily_history_cache_dir=tmp_path / "daily_history",
    )

    payload = build_overview(
        config,
        strategy_match={
            "risk_profile": "aggressive",
            "data_requirements": ["daily_k"],
        },
        match_limit=1,
    )

    assert payload["summary"]["strategy_match_count"] == 1
    assert payload["strategy_matches"][0]["name"] == "volume_breakout"
    assert "data_requirement:daily_k" in payload["strategy_matches"][0]["matched"]
    assert any("volume_breakout" in item for item in payload["next_actions"])


def test_build_overview_strategy_cards_follow_strategy_filter(tmp_path):
    config = Config(
        strategies_dir=Path("strategies"),
        data_dir=tmp_path,
        snapshot_source_priority=["sina"],
        daily_source="auto",
        fallback_snapshot_path=tmp_path / "snapshot.last_good.json",
        daily_history_cache_dir=tmp_path / "daily_history",
    )

    payload = build_overview(config, strategy_name="blue_chip_income")

    assert payload["strategy_cards"]["strategy_filter"] == "blue_chip_income"
    assert payload["strategy_cards"]["summary"]["strategy_count"] == 1
    assert [item["name"] for item in payload["strategy_cards"]["cards"]] == ["blue_chip_income"]


def test_build_overview_and_performance_actions_scrub_nonfinite_and_bool_limits(tmp_path):
    from alphasift.overview import _performance_actions

    config = Config(
        strategies_dir=Path("strategies"),
        data_dir=tmp_path,
        snapshot_source_priority=["sina"],
        daily_source="auto",
        fallback_snapshot_path=tmp_path / "snapshot.last_good.json",
        daily_history_cache_dir=tmp_path / "daily_history",
    )

    for bad_limit, expected_matches in (
        (True, 5),
        (float("nan"), 5),
        (float("inf"), 5),
        (-3, 1),
    ):
        payload = build_overview(
            config,
            runs_limit=bad_limit,  # type: ignore[arg-type]
            strategy_match={"risk_profile": "aggressive"},
            match_limit=bad_limit,  # type: ignore[arg-type]
        )
        assert payload["summary"]["recent_run_count"] == 0
        assert payload["summary"]["strategy_match_count"] == expected_matches

    assert _performance_actions({"evaluation_count": True, "summary": {"next_actions": ["keep"]}}, has_recent_runs=False) == []
    assert _performance_actions({"evaluation_count": float("nan"), "summary": {"next_actions": ["keep"]}}, has_recent_runs=False) == []
    assert _performance_actions({"evaluation_count": "bad", "summary": {"next_actions": ["keep"]}}, has_recent_runs=False) == []
    assert _performance_actions({"evaluation_count": 2, "summary": {"next_actions": ["keep"]}}, has_recent_runs=False) == ["keep"]


def test_overview_helpers_guard_malformed_containers_string_lists_and_na_keys():
    from types import SimpleNamespace

    from alphasift.overview import (
        _next_actions,
        _performance_actions,
        _snapshot_quality,
        _source_history_actions,
        _strategy_groups,
    )

    assert _snapshot_quality({"snapshot": "bad-snapshot"}) == {}
    assert _snapshot_quality({"snapshot": {"quality_summary": {"score": 0.9}}}) == {"score": 0.9}

    strategies = [
        SimpleNamespace(
            name="alpha_one",
            category=float("nan"),
            style=None,
            data_requirements="snapshot",
        ),
        SimpleNamespace(
            name="alpha_two",
            category="trend",
            style={"risk_profile": float("nan"), "holding_period": "NA"},
            data_requirements=[None, float("nan"), "daily_k"],
        ),
    ]
    groups = _strategy_groups(strategies)
    assert groups["by_category"] == [
        {"name": "trend", "count": 1, "strategies": ["alpha_two"]},
        {"name": "unknown", "count": 1, "strategies": ["alpha_one"]},
    ]
    assert groups["by_risk_profile"] == [{"name": "unknown", "count": 2, "strategies": ["alpha_one", "alpha_two"]}]
    assert groups["by_holding_period"] == [{"name": "unknown", "count": 2, "strategies": ["alpha_one", "alpha_two"]}]
    assert groups["by_data_requirement"] == [
        {"name": "daily_k", "count": 1, "strategies": ["alpha_two"]},
        {"name": "snapshot", "count": 1, "strategies": ["alpha_one"]},
    ]

    assert _source_history_actions({"watchlist": [{"next_actions": "Verify sina"}, {"next_actions": [float("nan"), "Check cache"]}]}) == [
        "Verify sina",
        "Check cache",
    ]
    assert _performance_actions(
        {"evaluation_count": 1, "summary": {"next_actions": "Review drawdown"}},
        has_recent_runs=True,
    ) == ["Review drawdown"]

    actions = _next_actions(
        doctor={"recommendations": "Inspect snapshot"},
        recent_runs=[],
        source_history={"watchlist": [{"next_actions": [None, "Watch daily_k"]}]},
        performance_summary={"evaluation_count": 1, "summary": {"next_actions": [float("nan"), "Tune stop"]}},
        strategy_matches=[{"name": None}],
        strategy_name="blue_chip_income",
        live_data_check=False,
    )
    assert "Inspect snapshot" in actions
    assert "Watch daily_k" in actions
    assert "Tune stop" in actions
    assert "Try `alphasift screen blue_chip_income --explain` to validate the focused strategy." in actions
    assert not any("None --explain" in item for item in actions)


def test_build_overview_ignores_nondict_strategy_match_and_snapshot(monkeypatch, tmp_path):
    from types import SimpleNamespace

    config = Config(
        strategies_dir=Path("strategies"),
        data_dir=tmp_path,
        snapshot_source_priority=["sina"],
        daily_source="auto",
        fallback_snapshot_path=tmp_path / "snapshot.last_good.json",
        daily_history_cache_dir=tmp_path / "daily_history",
    )
    monkeypatch.setattr(
        "alphasift.overview.doctor_data_sources",
        lambda *_args, **_kwargs: SimpleNamespace(
            to_dict=lambda: {
                "status": "ok",
                "snapshot": "corrupted-snapshot-value",
                "recommendations": "Single recommendation string",
            }
        ),
    )

    payload = build_overview(
        config,
        strategy_match=["not-a-dict"],  # type: ignore[arg-type]
    )

    assert payload["data_sources"]["snapshot_quality"] == {}
    assert payload["data_sources"]["recommendations"] == ["Single recommendation string"]
    assert payload["summary"]["strategy_match_count"] == 0


def test_build_overview_normalizes_strategy_name_live_flag_and_dedups_groups(tmp_path):
    from types import SimpleNamespace

    from alphasift.overview import _strategy_groups

    config = Config(
        strategies_dir=Path("strategies"),
        data_dir=tmp_path,
        snapshot_source_priority=["sina"],
        daily_source="auto",
        fallback_snapshot_path=tmp_path / "snapshot.last_good.json",
        daily_history_cache_dir=tmp_path / "daily_history",
    )

    blank_payload = build_overview(
        config,
        strategy_name="  nan ",
        live_data_check="false",  # type: ignore[arg-type]
    )
    assert blank_payload["summary"]["strategy_filter"] == ""
    assert blank_payload["summary"]["live_data_check"] is False
    assert blank_payload["data_sources"]["freshness_summary"]["snapshot"]["data_state"] == "not_checked"

    trimmed_payload = build_overview(config, strategy_name=" blue_chip_income ")
    assert trimmed_payload["summary"]["strategy_filter"] == "blue_chip_income"
    assert [item["name"] for item in trimmed_payload["strategy_cards"]["cards"]] == ["blue_chip_income"]

    groups = _strategy_groups([
        SimpleNamespace(
            name="dup_strat",
            category="value",
            style={"risk_profile": "balanced", "holding_period": "swing"},
            data_requirements=["daily_k", "daily_k"],
        ),
        SimpleNamespace(
            name="dup_strat",
            category="value",
            style={"risk_profile": "balanced", "holding_period": "swing"},
            data_requirements=["daily_k"],
        ),
    ])
    assert groups["by_data_requirement"] == [{"name": "daily_k", "count": 1, "strategies": ["dup_strat"]}]
    assert groups["by_category"] == [{"name": "value", "count": 1, "strategies": ["dup_strat"]}]


def test_overview_guards_string_strict_flag_and_jsonable_edge_inputs():
    from alphasift.models import StrategyInfo
    from alphasift.overview import _has_match_criteria, overview_to_jsonable

    assert _has_match_criteria({"strict": "false"}) is False
    assert _has_match_criteria({"strict": "true"}) is True
    assert overview_to_jsonable(StrategyInfo) == {}
    assert overview_to_jsonable({"val": float("inf"), "p": Path("/tmp/b")}) == {"val": None, "p": "/tmp/b"}

