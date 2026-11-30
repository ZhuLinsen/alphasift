from pathlib import Path

from alphasift.audit import audit_project


def test_audit_reports_profile_coverage_for_builtin_strategies():
    result = audit_project(Path("strategies"))

    assert result["strategy_count"] == 12
    assert result["profile_coverage"]["scoring_profile"]["configured"] == 12
    assert result["profile_coverage"]["risk_profile"]["configured"] == 12
    assert result["profile_coverage"]["portfolio_profile"]["configured"] == 12
    assert result["profile_coverage"]["scorecard_profile"]["configured"] == 10
    assert result["project_gaps"]


def test_audit_flags_trend_strategy_without_daily_validation(tmp_path):
    path = tmp_path / "snapshot_breakout.yaml"
    path.write_text(
        "\n".join([
            "name: snapshot_breakout",
            "display_name: 快照突破",
            "description: demo",
            "category: trend",
            "tags: [breakout]",
            "screening:",
            "  enabled: true",
            "  market_scope: [cn]",
            "  ranking_hints: demo",
            "  hard_filters:",
            "    amount_min: 100000000",
        ]),
        encoding="utf-8",
    )

    result = audit_project(tmp_path)

    assert any(
        item["strategy"] == "snapshot_breakout"
        and item["area"] == "l1_shape_validation"
        for item in result["strategy_findings"]
    )


def test_audit_guards_str_bool_blank_paths_and_malformed_strategy_fields(monkeypatch, tmp_path):
    from types import SimpleNamespace
    from alphasift.audit import _audit_strategy

    monkeypatch.setenv("ALPHASIFT_STRATEGIES_DIR", str(Path("strategies")))
    assert audit_project("strategies")["strategy_count"] == 12
    assert audit_project("   ")["strategy_count"] == 12
    assert audit_project(True)["strategy_count"] == 12  # type: ignore[arg-type]

    malformed = SimpleNamespace(
        name=None,
        category=None,
        tags="breakout, daily_k",
        screening=SimpleNamespace(
            hard_filters=None,
            ranking_hints=None,
            scoring_profile=None,
            risk_profile={},
            portfolio_profile=None,
            scorecard_profile=None,
            max_output="15",
        ),
    )
    findings = _audit_strategy(malformed)
    areas = {item["area"] for item in findings}
    assert {"l1_shape_validation", "llm_ranking", "configurability", "output"} <= areas
    assert all(item["strategy"] == "<unnamed>" for item in findings)
    assert audit_project(tmp_path)["strategy_count"] == 0
