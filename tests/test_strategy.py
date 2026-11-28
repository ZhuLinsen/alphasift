import os
import subprocess
from pathlib import Path

import pytest

import alphasift.strategy as strategy_module
from alphasift.strategy import (
    compare_strategies,
    list_strategies,
    load_all_strategies,
    load_strategy,
    match_strategies,
    strategy_facets,
)


def test_disabled_strategies_are_not_listed():
    strategies = load_all_strategies(Path("strategies"))

    assert "balanced_alpha" in strategies
    assert "blue_chip_income" in strategies
    assert "capital_heat" in strategies
    assert "dual_low" in strategies
    assert "low_volatility_quality" in strategies
    assert "momentum_quality" in strategies
    assert "oversold_reversal" in strategies
    assert "quality_value" in strategies
    assert "shrink_pullback" in strategies
    assert "us_momentum_quality" in strategies
    assert "volume_breakout" in strategies


def test_list_strategies_returns_enabled_strategies_only():
    names = [item.name for item in list_strategies(Path("strategies"))]

    assert names == [
        "balanced_alpha",
        "blue_chip_income",
        "capital_heat",
        "dual_low",
        "global_value",
        "low_volatility_quality",
        "momentum_quality",
        "oversold_reversal",
        "quality_value",
        "shrink_pullback",
        "us_momentum_quality",
        "volume_breakout",
    ]


def test_dual_low_strategy_uses_dynamic_snapshot_signals():
    strat = load_strategy(Path("strategies/dual_low.yaml"))
    screening = strat.screening

    assert strat.version == "1.3"
    assert screening.portfolio_profile["mode"] == "hard_cap"
    assert "dynamic_signal" in strat.tags
    assert screening.hard_filters.pe_ttm_min == 0
    assert screening.hard_filters.pb_min == 0
    assert screening.hard_filters.change_pct_min == -4.5
    assert screening.hard_filters.change_pct_max == 4.5
    assert screening.factor_weights["value"] < 0.40
    assert screening.factor_weights["momentum"] > 0
    assert screening.factor_weights["activity"] > 0
    assert screening.factor_weights["reversal"] > 0
    assert sum(screening.factor_weights.values()) == pytest.approx(1.0)


def test_builtin_strategy_factor_weights_are_normalized_and_diversified():
    strategies = load_all_strategies(Path("strategies"))

    for strat in strategies.values():
        weights = strat.screening.factor_weights
        assert sum(weights.values()) == pytest.approx(1.0), strat.name
        assert len([factor for factor, weight in weights.items() if weight > 0]) >= 4, strat.name

    for name in ("dual_low", "quality_value"):
        weights = strategies[name].screening.factor_weights
        assert weights["value"] <= 0.34
        assert weights["momentum"] > 0
        assert weights["activity"] > 0


def test_cn_strategies_enforce_hard_cap_and_mirror_sync():
    repo_dir = Path("strategies")
    bundled_dir = Path("alphasift/strategies")
    strategies = load_all_strategies(repo_dir)
    cn_strats = [s for s in strategies.values() if "cn" in s.screening.market_scope]
    assert len(cn_strats) >= 10
    for strat in cn_strats:
        pp = strat.screening.portfolio_profile
        assert pp.get("mode") == "hard_cap", strat.name
        assert pp.get("max_same_bucket") == 1, strat.name
        assert (bundled_dir / f"{strat.name}.yaml").read_bytes() == (repo_dir / f"{strat.name}.yaml").read_bytes(), strat.name


def test_strategy_info_exposes_catalog_capabilities():
    info_by_name = {
        item.name: item
        for item in list_strategies(Path("strategies"))
    }

    strategy = info_by_name["low_volatility_quality"]

    assert strategy.requires_daily_features is True
    assert strategy.data_requirements == ["snapshot", "daily_k", "industry_context"]
    assert strategy.required_snapshot_fields == [
        "name",
        "amount",
        "price",
        "total_mv",
        "pe_ratio",
        "pb_ratio",
        "change_pct",
    ]
    assert strategy.required_daily_fields == [
        "change_60d",
        "signal_score",
        "range_20d_pct",
        "volatility_20d_pct",
        "max_drawdown_20d_pct",
        "atr_20_pct",
    ]
    assert strategy.factor_weights["stability"] == pytest.approx(0.30)
    assert "volatility_20d_pct_max" in strategy.active_filters
    assert "risk" in strategy.profile_keys
    assert "low_daily_quality_score" in strategy.profile_keys["risk"]
    assert strategy.style["risk_profile"] == "defensive"
    assert strategy.style["holding_period"] == "swing"
    assert strategy.style["execution_style"] == "quality_defensive"
    assert "low_volatility" in strategy.style["market_regime"]


def test_blue_chip_income_is_snapshot_only_defensive_income_strategy():
    info_by_name = {
        item.name: item
        for item in list_strategies(Path("strategies"))
    }

    strategy = info_by_name["blue_chip_income"]

    assert strategy.category == "income"
    assert strategy.requires_daily_features is False
    assert strategy.data_requirements == ["snapshot"]
    assert strategy.required_snapshot_fields == [
        "name",
        "amount",
        "price",
        "total_mv",
        "pe_ratio",
        "pb_ratio",
        "volume_ratio",
        "turnover_rate",
        "change_pct",
    ]
    assert strategy.required_daily_fields == []
    assert strategy.factor_weights["value"] == pytest.approx(0.30)
    assert strategy.factor_weights["stability"] == pytest.approx(0.26)
    assert strategy.factor_weights["size"] == pytest.approx(0.12)
    assert "income" in strategy.tags
    assert strategy.style["risk_profile"] == "defensive"
    assert strategy.style["holding_period"] == "watchlist"
    assert strategy.style["execution_style"] == "income_quality"
    assert strategy.style["capital_profile"] == "high_liquidity"
    assert "low_rate" in strategy.style["market_regime"]


def test_match_strategies_strictly_filters_style_preferences():
    matches = match_strategies(
        Path("strategies"),
        risk_profile="defensive",
        holding_period="swing",
        market_regime=["risk_off"],
        strict=True,
    )

    assert [item["name"] for item in matches] == ["low_volatility_quality"]
    assert matches[0]["score"] == pytest.approx(6.0)
    assert matches[0]["missing"] == []
    assert "risk_profile:defensive" in matches[0]["matched"]
    assert "market_regime:risk_off" in matches[0]["matched"]


def test_match_strategies_ranks_partial_matches():
    matches = match_strategies(
        Path("strategies"),
        risk_profile="aggressive",
        data_requirements=["daily_k"],
        limit=2,
    )

    assert [item["name"] for item in matches] == ["volume_breakout", "capital_heat"]
    assert matches[0]["score"] > matches[1]["score"]
    assert "data_requirement:daily_k" in matches[0]["matched"]
    assert "data_requirement:daily_k" in matches[1]["missing"]


def test_strategy_facets_are_ui_filter_ready():
    payload = strategy_facets(Path("strategies"))

    assert payload["schema_version"] == 1
    assert payload["strategy_count"] >= 9
    facets = {
        item["name"]: item
        for item in payload["facets"]
    }
    risk_values = {
        item["value"]: item
        for item in facets["risk_profile"]["values"]
    }
    data_values = {
        item["value"]: item
        for item in facets["data_requirement"]["values"]
    }
    daily_values = {
        item["value"]: item
        for item in facets["daily_required"]["values"]
    }
    daily_fields = {
        item["value"]: item
        for item in facets["required_daily_field"]["values"]
    }

    assert facets["risk_profile"]["query_param"] == "risk_profile"
    assert facets["data_requirement"]["multi"] is True
    assert "blue_chip_income" in risk_values["defensive"]["strategies"]
    assert "blue_chip_income" in data_values["snapshot"]["strategies"]
    assert "low_volatility_quality" in risk_values["defensive"]["strategies"]
    assert "volume_breakout" in data_values["daily_k"]["strategies"]
    assert "low_volatility_quality" in daily_values["true"]["strategies"]
    assert facets["required_daily_field"]["filterable"] is False
    assert "volume_breakout" in daily_fields["signal_score"]["strategies"]


def test_compare_strategies_reports_style_data_and_weight_diffs():
    payload = compare_strategies("dual_low", "low_volatility_quality", Path("strategies"))

    assert payload["base"]["name"] == "dual_low"
    assert payload["target"]["name"] == "low_volatility_quality"
    differences = payload["differences"]
    assert "daily_k" in differences["data_requirements"]["added"]
    assert "industry_context" in differences["data_requirements"]["added"]
    assert "volatility_20d_pct" in differences["required_daily_fields"]["added"]
    assert differences["style"]["changed"]["holding_period"]["base"] == "watchlist"
    assert differences["style"]["changed"]["holding_period"]["target"] == "swing"
    assert differences["factor_weights"]["changed"]["stability"]["delta"] == pytest.approx(0.10)
    assert "daily_feature_requirement_changed" in payload["summary"]["compatibility_notes"]


def test_load_all_strategies_allows_repo_local_custom_strategy(tmp_path):
    repo_dir = Path("strategies")
    for src in repo_dir.glob("*.yaml"):
        (tmp_path / src.name).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")

    (tmp_path / "custom_alpha.yaml").write_text(
        "\n".join([
            "name: custom_alpha",
            "display_name: 自定义策略",
            "description: demo",
            "screening:",
            "  enabled: true",
            "  market_scope: [cn]",
        ]),
        encoding="utf-8",
    )

    strategies = load_all_strategies(tmp_path)

    assert "custom_alpha" in strategies
    assert strategies["custom_alpha"].style.execution_style == "trend_following"


def test_load_all_strategies_uses_cache_until_yaml_mtime_changes(tmp_path, monkeypatch):
    path = tmp_path / "cached_alpha.yaml"
    path.write_text(
        "\n".join([
            "name: cached_alpha",
            "display_name: 一版",
            "description: demo",
            "screening:",
            "  enabled: true",
            "  market_scope: [cn]",
        ]),
        encoding="utf-8",
    )
    calls = {"count": 0}
    original_load_strategy = strategy_module.load_strategy

    def counting_load_strategy(filepath):
        calls["count"] += 1
        return original_load_strategy(filepath)

    monkeypatch.setattr(strategy_module, "load_strategy", counting_load_strategy)

    first = strategy_module.load_all_strategies(tmp_path)
    second = strategy_module.load_all_strategies(tmp_path)

    assert calls["count"] == 1
    assert first["cached_alpha"].display_name == "一版"
    assert second["cached_alpha"].display_name == "一版"

    path.write_text(
        "\n".join([
            "name: cached_alpha",
            "display_name: 二版",
            "description: demo",
            "screening:",
            "  enabled: true",
            "  market_scope: [cn]",
        ]),
        encoding="utf-8",
    )
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))

    third = strategy_module.load_all_strategies(tmp_path)

    assert calls["count"] == 2
    assert third["cached_alpha"].display_name == "二版"


def test_load_strategy_rejects_unknown_hard_filter_key(tmp_path):
    path = tmp_path / "broken.yaml"
    path.write_text(
        "\n".join([
            "name: broken",
            "display_name: 破损策略",
            "description: demo",
            "screening:",
            "  enabled: true",
            "  market_scope: [cn]",
            "  hard_filters:",
            "    pb_mx: 2.0",
        ]),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Unknown keys"):
        load_strategy(path)


def test_load_strategy_accepts_rule_profiles(tmp_path):
    path = tmp_path / "profiled.yaml"
    path.write_text(
        "\n".join([
            "name: profiled",
            "display_name: 规则配置策略",
            "description: demo",
            "style:",
            "  risk_profile: balanced",
            "  holding_period: swing",
            "  execution_style: multi_factor",
            "  market_regime: [neutral]",
            "  capital_profile: medium_liquidity",
            "  ui_badge: 配置",
            "screening:",
            "  enabled: true",
            "  market_scope: [cn]",
            "  scoring_profile:",
            "    momentum_chase_start_pct: 4.0",
            "  risk_profile:",
            "    chase_change_pct: 7.0",
            "    low_daily_quality_score: 75.0",
            "    fetch_failed_daily_points: 7.0",
            "  portfolio_profile:",
            "    max_same_bucket: 2",
            "    buckets:",
            "      周期: [钢铁, 煤炭]",
            "  scorecard_profile:",
            "    value_quality_bonus: 1.5",
            "  event_profile:",
            "    preferred_event_tags: [回购增持]",
            "    avoided_event_tags: [风险:监管]",
            "    source_weights:",
            "      announcement: 1.2",
        ]),
        encoding="utf-8",
    )

    strategy = load_strategy(path)

    assert strategy.screening.scoring_profile["momentum_chase_start_pct"] == 4.0
    assert strategy.screening.risk_profile["chase_change_pct"] == 7.0
    assert strategy.screening.risk_profile["low_daily_quality_score"] == 75.0
    assert strategy.screening.risk_profile["fetch_failed_daily_points"] == 7.0
    assert strategy.screening.portfolio_profile["max_same_bucket"] == 2
    assert strategy.screening.scorecard_profile["value_quality_bonus"] == 1.5
    assert strategy.screening.event_profile["preferred_event_tags"] == ["回购增持"]
    assert strategy.screening.event_profile["source_weights"]["announcement"] == 1.2
    assert strategy.style.ui_badge == "配置"


def test_load_strategy_rejects_unknown_style_key(tmp_path):
    path = tmp_path / "broken_style.yaml"
    path.write_text(
        "\n".join([
            "name: broken_style",
            "display_name: 破损风格",
            "description: demo",
            "style:",
            "  risk: high",
            "screening:",
            "  enabled: true",
            "  market_scope: [cn]",
        ]),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="style section"):
        load_strategy(path)


def test_load_strategy_rejects_unknown_profile_key(tmp_path):
    path = tmp_path / "broken_profile.yaml"
    path.write_text(
        "\n".join([
            "name: broken_profile",
            "display_name: 破损配置",
            "description: demo",
            "screening:",
            "  enabled: true",
            "  market_scope: [cn]",
            "  scoring_profile:",
            "    momentum_chase_start: 4.0",
        ]),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Unknown keys"):
        load_strategy(path)


def test_git_tracked_strategies_are_bundled_in_package():
    repo_dir = Path("strategies")
    bundled_dir = Path("alphasift/strategies")
    try:
        proc = subprocess.run(
            ["git", "ls-files", "strategies/*.yaml"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        proc = None

    if proc is not None and proc.returncode == 0 and proc.stdout.strip():
        tracked_files = [
            Path(line.strip())
            for line in proc.stdout.splitlines()
            if line.strip() and Path(line.strip()).parent == repo_dir
        ]
    else:
        tracked_files = [repo_dir / "us_momentum_quality.yaml"]

    assert tracked_files
    for repo_file in tracked_files:
        bundled_file = bundled_dir / repo_file.name
        assert bundled_file.is_file(), f"Missing bundled strategy mirror: {bundled_file}"
        assert repo_file.read_bytes() == bundled_file.read_bytes()


def test_builtin_momentum_and_defensive_strategies_enable_dispersion_and_hard_caps():
    strategies = load_all_strategies(Path("strategies"))

    for name in ("balanced_alpha", "momentum_quality", "low_volatility_quality", "us_momentum_quality"):
        strat = strategies[name]
        assert strat.screening.scoring_profile["factor_rank_blend"] == pytest.approx(1.0)
        assert strat.screening.portfolio_profile["mode"] == "hard_cap"

    blue_chip = strategies["blue_chip_income"]
    assert blue_chip.screening.portfolio_profile["mode"] == "hard_cap"
    assert "factor_rank_blend" not in blue_chip.screening.scoring_profile


def test_load_strategy_validates_factor_rank_blend_bounds(tmp_path):
    def _write_cfg(value: str) -> Path:
        path = tmp_path / "blend.yaml"
        path.write_text(
            "\n".join([
                "name: blend_test",
                "display_name: Blend Test",
                "description: demo",
                "screening:",
                "  enabled: true",
                "  market_scope: [cn]",
                "  scoring_profile:",
                f"    factor_rank_blend: {value}",
            ]),
            encoding="utf-8",
        )
        return path

    valid = load_strategy(_write_cfg("0.6"))
    assert valid.screening.scoring_profile["factor_rank_blend"] == pytest.approx(0.6)

    for bad_value in ("1.2", "-0.1", "true", '"bad"', "null"):
        with pytest.raises(ValueError, match="factor_rank_blend"):
            load_strategy(_write_cfg(bad_value))


def test_load_strategy_and_numeric_diff_reject_or_scrub_nonfinite_and_bool(tmp_path):
    from alphasift.strategy import _numeric_mapping_diff

    def _write_weights_cfg(weights_yaml: str, *, tech_weight: str = "0.35") -> Path:
        path = tmp_path / "weights.yaml"
        path.write_text(
            "\n".join([
                "name: weights_test",
                "display_name: Weights Test",
                "description: demo",
                "screening:",
                "  enabled: true",
                "  market_scope: [cn]",
                f"  tech_weight: {tech_weight}",
                weights_yaml,
            ]),
            encoding="utf-8",
        )
        return path

    for bad_weight in (".nan", ".inf", "true", '"bad"'):
        cfg_path = _write_weights_cfg(f"  factor_weights:\n    value: {bad_weight}")
        with pytest.raises(ValueError, match="factor_weights"):
            load_strategy(cfg_path)

    for bad_tech in (".nan", ".inf", "true", "-0.1", "1.5"):
        cfg_path = _write_weights_cfg("  factor_weights:\n    value: 0.5", tech_weight=bad_tech)
        with pytest.raises(ValueError, match="tech_weight"):
            load_strategy(cfg_path)

    diff = _numeric_mapping_diff(
        {"value": 0.4, "nan_key": float("nan"), "bool_key": True},
        {"value": 0.65, "inf_key": float("inf")},
    )
    assert diff["changed"]["value"]["delta"] == pytest.approx(0.25)
    assert diff["removed"] == {}
    assert diff["added"] == {}


def test_load_strategy_normalizes_scalar_tags_scope_nan_style_and_validates_max_output(tmp_path):
    good = tmp_path / "scalar_fields.yaml"
    good.write_text(
        "\n".join([
            "name: scalar_fields",
            "display_name: .nan",
            "category: .nan",
            "tags: value, quality, nan",
            "style:",
            "  risk_profile: .nan",
            "  ui_badge: .nan",
            "screening:",
            "  enabled: true",
            "  market_scope: us",
            "  hard_filters: null",
            "  ranking_hints: .nan",
        ]),
        encoding="utf-8",
    )
    loaded = load_strategy(good)
    assert loaded.display_name == "scalar_fields"
    assert loaded.category == "trend"
    assert loaded.tags == ["value", "quality"]
    assert loaded.screening.market_scope == ["us"]
    assert loaded.screening.ranking_hints == ""
    assert loaded.screening.max_output == 5
    assert loaded.style.ui_badge == "trend"
    assert loaded.style.risk_profile == "aggressive"

    for bad_max in ("true", "0", "-3", '"abc"'):
        bad = tmp_path / "bad_max.yaml"
        bad.write_text(
            "\n".join([
                "name: bad_max",
                "screening:",
                "  enabled: true",
                f"  max_output: {bad_max}",
            ]),
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match="max_output"):
            load_strategy(bad)

    matched = strategy_module.match_strategies(tmp_path, tags=["value"], limit=True)  # type: ignore[arg-type]
    assert len(matched) == 1 and matched[0]["name"] == "scalar_fields"
