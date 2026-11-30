from pathlib import Path

import pytest

from alphasift.config import Config
from alphasift.models import EvaluationResult, Pick, PickEvaluation, ScreenResult
from alphasift.store import save_evaluation_result, save_screen_result
from alphasift.strategy_cards import build_strategy_cards


def _config(tmp_path):
    return Config(
        strategies_dir=Path("strategies"),
        data_dir=tmp_path,
        snapshot_source_priority=["sina"],
        daily_source="auto",
        fallback_snapshot_path=tmp_path / "snapshot.last_good.json",
        daily_history_cache_dir=tmp_path / "daily_history",
    )


def test_build_strategy_cards_joins_catalog_readiness_and_history(tmp_path):
    save_screen_result(
        ScreenResult(
            strategy="dual_low",
            market="cn",
            strategy_category="value",
            run_id="run_strategy_card",
            snapshot_source="sina",
            source_errors=["sina: timeout"],
            degradation=["Snapshot source fallback: sina unavailable"],
            picks=[Pick(rank=1, code="000001", name="平安银行", final_score=80, screen_score=80)],
        ),
        data_dir=tmp_path,
    )
    save_screen_result(
        ScreenResult(
            strategy="volume_breakout",
            market="cn",
            strategy_category="trend",
            run_id="run_needs_eval",
            snapshot_source="sina",
            picks=[Pick(rank=1, code="300001", name="特锐德", final_score=88, screen_score=88)],
        ),
        data_dir=tmp_path,
    )
    save_evaluation_result(
        EvaluationResult(
            run_id="run_strategy_card",
            strategy="dual_low",
            market="cn",
            created_at="2026-04-01T09:30:00",
            evaluated_at="2026-04-02T09:30:00",
            average_return_pct=5.0,
            win_rate=100.0,
            picks=[
                PickEvaluation(
                    code="000001",
                    name="平安银行",
                    rank=1,
                    entry_price=10,
                    current_price=10.5,
                    return_pct=5.0,
                    status="ok",
                    final_score=80,
                )
            ],
        ),
        data_dir=tmp_path,
    )

    payload = build_strategy_cards(_config(tmp_path), runs_limit=10)

    assert payload["schema_version"] == 1
    assert payload["summary"]["strategy_count"] >= 10
    assert payload["summary"]["unchecked_strategy_count"] >= 10
    assert payload["summary"]["history_seeded_strategy_count"] == 2
    assert payload["summary"]["evaluated_strategy_count"] == 1
    assert payload["summary"]["needs_history_count"] >= 8
    assert payload["summary"]["needs_evaluation_count"] == 1
    assert payload["summary"]["performance_leader_count"] == 1
    assert payload["summary"]["operational_attention_count"] == 1
    assert payload["lanes"]["performance_leaders"]["cards"][0]["name"] == "dual_low"
    assert payload["lanes"]["attention"]["cards"][0]["name"] == "dual_low"
    assert payload["lanes"]["needs_evaluation"]["cards"][0]["name"] == "volume_breakout"
    assert any(
        item["name"] == "blue_chip_income"
        for item in payload["lanes"]["needs_history"]["cards"]
    )
    by_name = {item["name"]: item for item in payload["cards"]}

    dual_low = by_name["dual_low"]
    assert dual_low["readiness"]["status"] == "skipped"
    assert dual_low["history"]["run_count"] == 1
    assert dual_low["history"]["latest_run_id"] == "run_strategy_card"
    assert dual_low["history"]["source_error_count"] == 1
    assert dual_low["history"]["source_error_samples"] == ["sina: timeout"]
    assert dual_low["history"]["degradation_samples"] == [
        "Snapshot source fallback: sina unavailable"
    ]
    assert dual_low["performance"]["evaluation_count"] == 1
    assert dual_low["performance"]["average_return_pct"] == 5.0
    assert dual_low["performance"]["outcome"] == "strong"
    assert dual_low["data"]["requirements"] == ["snapshot"]
    assert dual_low["scoring"]["top_factors"][0] == {"name": "value", "weight": 0.34}
    assert (
        "Run `alphasift doctor data-sources --strategy dual_low --explain`."
        in dual_low["actions"]
    )

    blue_chip = by_name["blue_chip_income"]
    assert blue_chip["category"] == "income"
    assert blue_chip["use_case"]["execution_style"] == "income_quality"
    assert blue_chip["data"]["requires_daily_features"] is False
    assert blue_chip["scoring"]["top_factors"][0] == {"name": "value", "weight": 0.30}
    assert blue_chip["history"]["run_count"] == 0
    assert blue_chip["performance"]["evaluation_count"] == 0
    assert "Run `alphasift screen blue_chip_income --save-run` to seed history." in blue_chip["actions"]
    assert "Run `alphasift evaluate <run_id> --save` to seed `blue_chip_income` performance." in blue_chip["actions"]


def test_build_strategy_cards_supports_single_strategy_filter(tmp_path):
    payload = build_strategy_cards(_config(tmp_path), strategy_name="blue_chip_income")

    assert payload["strategy_filter"] == "blue_chip_income"
    assert payload["summary"]["strategy_count"] == 1
    assert [item["name"] for item in payload["cards"]] == ["blue_chip_income"]


def test_build_strategy_cards_rejects_unknown_strategy(tmp_path):
    with pytest.raises(ValueError, match="missing"):
        build_strategy_cards(_config(tmp_path), strategy_name="missing")


def test_build_strategy_cards_from_parts_scrubs_nonfinite_and_bool_metrics():
    from alphasift.models import StrategyInfo
    from alphasift.strategy_cards import build_strategy_cards_from_parts

    strategies = [
        StrategyInfo(
            name="s_bad",
            display_name="Bad Metrics",
            description="desc",
            version="1.0",
            category="value",
            tags=["value"],
            market_scope=["cn"],
            style={},
            data_requirements=["snapshot"],
            requires_daily_features=False,
            required_snapshot_fields=[],
            required_daily_fields=[],
            active_filters=[],
            factor_weights={
                "pe": float("nan"),
                "pb": True,
                "roe": float("inf"),
                "yield": 0.4,
            },
            profile_keys={},
        ),
        StrategyInfo(
            name="s_ok",
            display_name="Good Metrics",
            description="desc",
            version="1.0",
            category="value",
            tags=["value"],
            market_scope=["cn"],
            style={},
            data_requirements=["snapshot"],
            requires_daily_features=False,
            required_snapshot_fields=[],
            required_daily_fields=[],
            active_filters=[],
            factor_weights={"value": 0.5},
            profile_keys={},
        ),
    ]
    run_history = {
        "strategies": [
            {
                "strategy": "s_bad",
                "run_count": True,
                "total_picks": "not-an-int",
                "average_picks": float("nan"),
                "source_error_count": float("inf"),
                "degradation_count": "2.0",
            }
        ]
    }
    performance = {
        "strategies": [
            {
                "strategy": "s_bad",
                "evaluation_count": "1",
                "pick_count": 2,
                "evaluated_pick_count": 1,
                "missing_count": 0,
                "average_return_pct": float("nan"),
                "median_return_pct": float("-inf"),
                "win_rate": True,
                "performance_score": float("nan"),
                "outcome": "mixed",
            },
            {
                "strategy": "s_ok",
                "evaluation_count": 1,
                "pick_count": 1,
                "evaluated_pick_count": 1,
                "missing_count": 0,
                "average_return_pct": 3.0,
                "win_rate": 100.0,
                "performance_score": 81.0,
                "outcome": "strong",
            },
        ]
    }

    payload = build_strategy_cards_from_parts(
        strategies,
        run_history_summary=run_history,
        performance_summary=performance,
    )
    by_name = {item["name"]: item for item in payload["cards"]}

    bad = by_name["s_bad"]
    assert bad["scoring"]["top_factors"] == [{"name": "yield", "weight": 0.4}]
    assert bad["history"]["run_count"] == 0
    assert bad["history"]["total_picks"] == 0
    assert bad["history"]["average_picks"] is None
    assert bad["history"]["source_error_count"] == 0
    assert bad["history"]["degradation_count"] == 2
    assert bad["performance"]["evaluation_count"] == 1
    assert bad["performance"]["average_return_pct"] is None
    assert bad["performance"]["median_return_pct"] is None
    assert bad["performance"]["win_rate"] is None
    assert bad["performance"]["performance_score"] is None
    attn = payload["lanes"]["attention"]["cards"]
    assert len(attn) == 1
    assert attn[0]["performance_score"] is None
    assert payload["lanes"]["performance_leaders"]["cards"][0]["name"] == "s_ok"


def test_strategy_cards_guards_malformed_containers_string_regimes_and_elapsed_days():
    import json
    from alphasift.jsonutil import dumps_strict_json
    from alphasift.models import StrategyInfo
    from alphasift.strategy_cards import build_strategy_cards_from_parts

    strategy = StrategyInfo(
        name="custom_strat",
        display_name="Custom",
        description="desc",
        version="1.0",
        category="trend",
        tags=[None, "nan", "trend"],  # type: ignore[list-item]
        market_scope=["cn"],
        style={"market_regime": "bull", "ui_badge": float("nan")},  # type: ignore[dict-item]
        data_requirements=["snapshot"],
        requires_daily_features=False,
        required_snapshot_fields=[],
        required_daily_fields=[],
        active_filters=[],
        factor_weights={"pe": float("nan"), "pb": True, "yield": 0.6},
        profile_keys={},
    )
    payload = build_strategy_cards_from_parts(
        [strategy],
        strategy_coverage=["not-a-dict", {"strategy": "custom_strat", "status": float("nan"), "snapshot_missing_fields": [None, "nan", "pb"]}],  # type: ignore[list-item]
        run_history_summary={"strategies": "bad-not-list"},  # type: ignore[arg-type]
        performance_summary={
            "strategies": [
                "bad-entry",
                {
                    "strategy": "custom_strat",
                    "latest_elapsed_days": True,
                    "latest_run_id": float("nan"),
                    "outcome": float("nan"),
                    "next_actions": [None, "nan", "Keep monitoring"],
                    "recent_evaluations": "bad-str",
                },
            ]
        },
        strategy_filter=float("nan"),  # type: ignore[arg-type]
    )
    card = payload["cards"][0]
    assert payload["strategy_filter"] == ""
    assert card["tags"] == ["trend"]
    assert card["use_case"]["market_regime"] == ["bull"]
    assert card["use_case"]["ui_badge"] == ""
    assert card["scoring"]["factor_weights"] == {"yield": 0.6}
    assert card["readiness"]["status"] == "skipped"
    assert card["readiness"]["snapshot_missing_fields"] == ["pb"]
    assert card["performance"]["latest_elapsed_days"] is None
    assert card["performance"]["latest_run_id"] == ""
    assert card["performance"]["outcome"] == "insufficient_data"
    assert card["performance"]["next_actions"] == ["Keep monitoring"]
    assert card["performance"]["recent_evaluations"] == []
    assert card["history"]["recent_runs"] == []
    json.loads(dumps_strict_json(payload), parse_constant=lambda c: (_ for _ in ()).throw(AssertionError(c)))


def test_strategy_cards_normalizes_whitespace_filter_negative_counts_and_jsonable(tmp_path):
    from alphasift.models import StrategyInfo
    from alphasift.strategy_cards import build_strategy_cards_from_parts, strategy_cards_to_jsonable

    trimmed = build_strategy_cards(_config(tmp_path), strategy_name=" blue_chip_income ", live_data_check="false")  # type: ignore[arg-type]
    assert trimmed["strategy_filter"] == "blue_chip_income"
    assert [c["name"] for c in trimmed["cards"]] == ["blue_chip_income"]
    assert trimmed["cards"][0]["readiness"]["live_data_check"] is False

    blank = build_strategy_cards(_config(tmp_path), strategy_name="  NA  ")
    assert blank["strategy_filter"] == ""
    assert len(blank["cards"]) >= 10

    strat = StrategyInfo(
        name="custom_neg",
        display_name=float("nan"),  # type: ignore[arg-type]
        description="desc",
        version="1.0",
        category="value",
        tags=["value"],
        market_scope=["cn"],
        style={"bad_float": float("nan")},
        profile_keys={"k": [float("inf")]},
        requires_daily_features="false",  # type: ignore[arg-type]
    )
    cards_payload = build_strategy_cards_from_parts(
        [strat],
        run_history_summary={"strategies": [{"strategy": "custom_neg", "run_count": -4}]},
        performance_summary={
            "strategies": [
                {
                    "strategy": "custom_neg",
                    "evaluation_count": -2,
                    "latest_elapsed_days": -3,
                    "pick_count": -1,
                }
            ]
        },
        live_data_check="false",  # type: ignore[arg-type]
    )
    card = cards_payload["cards"][0]
    assert card["display_name"] == ""
    assert card["data"]["requires_daily_features"] is False
    assert card["readiness"]["live_data_check"] is False
    assert card["style"] == {"bad_float": None}
    assert card["scoring"]["profile_keys"] == {"k": [None]}
    assert card["history"]["run_count"] == 0
    assert card["performance"]["evaluation_count"] == 0
    assert card["performance"]["latest_elapsed_days"] is None
    assert card["performance"]["pick_count"] == 0

    assert strategy_cards_to_jsonable(StrategyInfo) == {}
    assert strategy_cards_to_jsonable({"x": float("nan"), "y": Path("/tmp/a")}) == {"x": None, "y": "/tmp/a"}
