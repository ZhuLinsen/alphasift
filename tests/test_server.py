from pathlib import Path

from alphasift.config import Config
from alphasift.models import EvaluationResult, Pick, PickEvaluation, ScreenResult
from alphasift.server import build_api_response
from alphasift.store import save_evaluation_result, save_screen_result


def _config(tmp_path):
    return Config(
        strategies_dir=Path("strategies"),
        data_dir=tmp_path,
        snapshot_source_priority=["sina"],
        daily_source="auto",
        fallback_snapshot_path=tmp_path / "snapshot.last_good.json",
        daily_history_cache_dir=tmp_path / "daily_history",
    )


def test_api_health_and_index(tmp_path):
    config = _config(tmp_path)

    status, index = build_api_response(config, "/")
    health_status, health = build_api_response(config, "/health")

    assert status == 200
    assert "/overview" in index["endpoints"]
    assert "/markets" in index["endpoints"]
    assert "/patterns/replay" in index["endpoints"]
    assert "/result-schema" in index["endpoints"]
    assert "/strategy" in index["endpoints"]
    assert "/strategy-compare" in index["endpoints"]
    assert "/strategy-facets" in index["endpoints"]
    assert "/strategy-cards" in index["endpoints"]
    assert "/strategy-readiness" in index["endpoints"]
    assert "/strategy-run-summary" in index["endpoints"]
    assert "/data-source-history" in index["endpoints"]
    assert "/strategy-performance" in index["endpoints"]
    assert "/strategy-templates" in index["endpoints"]
    assert "/markets-digest" in index["endpoints"]
    assert health_status == 200
    assert health == {"status": "ok", "service": "alphasift", "schema_version": 1}


def test_api_markets_endpoint(tmp_path):
    config = _config(tmp_path)

    status_all, payload_all = build_api_response(config, "/markets")
    assert status_all == 200
    assert len(payload_all["markets"]) == 7
    assert {item["id"] for item in payload_all["markets"]} == {"cn", "us", "hk", "jp", "kr", "tw", "in"}

    status_us, payload_us = build_api_response(config, "/markets", query="id=us")
    assert status_us == 200
    assert payload_us["market"]["id"] == "us"
    assert payload_us["market"]["currency"] == "USD"

    status_cn, payload_cn = build_api_response(config, "/markets", query="market=CN")
    assert status_cn == 200
    assert payload_cn["market"]["id"] == "cn"
    assert payload_cn["market"]["supports_daily_pack"] is True

    status_bad, payload_bad = build_api_response(config, "/markets", query="id=unknown_mkt")
    assert status_bad == 404
    assert payload_bad["error"] == "market_not_found"


def test_api_patterns_replay_endpoint(tmp_path, monkeypatch):
    import json

    config = _config(tmp_path)

    # 1. Missing DailyPack returns 503 pack_unavailable
    st_503, pl_503 = build_api_response(config, "/patterns/replay")
    assert st_503 == 503
    assert pl_503["error"] == "pack_unavailable"

    class _DummyPack:
        dates = ["2026-01-05", "2026-01-06"]

    monkeypatch.setattr("alphasift.server.load_pack", lambda _p: _DummyPack())

    # 2. Invalid/traversal pattern rejected before calling replay_patterns
    st_bad_pat, pl_bad_pat = build_api_response(config, "/patterns/replay", query="pattern=../etc/passwd")
    assert st_bad_pat == 400
    assert pl_bad_pat["error"] == "invalid_pattern"

    # 3. Out-of-range float params rejected with 400 invalid_request
    st_bad_cost, pl_bad_cost = build_api_response(config, "/patterns/replay", query="cost_bps=999")
    assert st_bad_cost == 400
    assert pl_bad_cost["error"] == "invalid_request"

    st_bad_ov, pl_bad_ov = build_api_response(config, "/patterns/replay", query="max_overhead_pct=0")
    assert st_bad_ov == 400
    assert pl_bad_ov["error"] == "invalid_request"

    # 4. Happy path calls replay_patterns with empty DataFrame when live_benchmark=0
    seen_calls = []

    def _fake_replay(pack, **kw):
        seen_calls.append(kw)
        return {
            "generated_at": "2026-11-25T09:00:00+00:00",
            "entry_mode": "next_open",
            "cost_bps": kw["cost_bps"],
            "walk_forward_boundary_policy": "purged_by_exit_date",
            "regime_filter": {"allowed_regimes": kw["allowed_regimes"], "excluded_regimes": kw["excluded_regimes"]},
            "overhead_filter": {"max_overhead_pct": kw["max_overhead_pct"]},
            "graduation_rule": {"horizons": [5, 10]},
            "pack_summary": {"trade_days": 250},
            "universe_baseline": {"h5_mean_pct": 0.1},
            "patterns": [
                {
                    "pattern": "ma20_shrink_pullback",
                    "display_name": "MA20缩量回踩",
                    "family": "pullback",
                    "mode": "experimental",
                    "total_signals": 42,
                    "untradable_share_pct": 1.2,
                    "horizons": {"5": {"mean_pct": 0.4}},
                    "graduation": {"graduated": False},
                    "stability": {"positive_share": 0.5},
                    "walk_forward_regime_audit": {"eval_mid_date": "2026-06-30"},
                }
            ],
        }

    monkeypatch.setattr("alphasift.server.replay_patterns", _fake_replay)
    st_ok, pl_ok = build_api_response(
        config,
        "/patterns/replay",
        query="pattern=ma20_shrink_pullback&warmup_days=40&cost_bps=15&exclude_regime=freezing&max_overhead_pct=20",
    )
    assert st_ok == 200
    assert pl_ok["schema_version"] == 1
    assert pl_ok["walk_forward_boundary_policy"] == "purged_by_exit_date"
    assert len(pl_ok["patterns"]) == 1
    assert pl_ok["patterns"][0]["pattern"] == "ma20_shrink_pullback"
    assert len(seen_calls) == 1
    assert seen_calls[0]["patterns"] == ["ma20_shrink_pullback"]
    assert seen_calls[0]["warmup_days"] == 40
    assert seen_calls[0]["cost_bps"] == 15.0
    assert seen_calls[0]["excluded_regimes"] == ["freezing"]
    assert seen_calls[0]["max_overhead_pct"] == 20.0
    assert seen_calls[0]["benchmark_df"].empty
    json.dumps(pl_ok, allow_nan=False)


def test_api_overview_and_runs_are_ui_ready(tmp_path):
    save_screen_result(
        ScreenResult(
            strategy="dual_low",
            market="cn",
            run_id="run_api",
            snapshot_source="sina",
            picks=[Pick(rank=1, code="000001", name="平安银行", final_score=80, screen_score=80)],
        ),
        data_dir=tmp_path,
    )
    config = _config(tmp_path)

    status, overview = build_api_response(
        config,
        "/overview",
        query="risk_profile=defensive&holding_period=swing&match_limit=1&runs_limit=1",
    )
    runs_status, runs = build_api_response(config, "/runs", query="strategy=dual_low&limit=1")

    assert status == 200
    assert overview["summary"]["strategy_match_count"] == 1
    assert overview["strategy_matches"][0]["name"] == "low_volatility_quality"
    assert overview["recent_runs"][0]["run_id"] == "run_api"
    assert overview["strategy_cards"]["cards"][0]["name"]
    assert runs_status == 200
    assert runs["runs"][0]["run_id"] == "run_api"
    assert overview["run_history_summary"]["strategies"][0]["strategy"] == "dual_low"


def test_api_strategy_run_summary_returns_saved_run_rollup(tmp_path):
    save_screen_result(
        ScreenResult(
            strategy="dual_low",
            market="cn",
            run_id="run_a",
            created_at="2026-04-01T09:30:00",
            snapshot_source="sina",
            source_errors=["source: timeout"],
            picks=[Pick(rank=1, code="000001", name="平安银行", final_score=80, screen_score=80)],
        ),
        data_dir=tmp_path,
    )
    save_screen_result(
        ScreenResult(
            strategy="dual_low",
            market="cn",
            run_id="run_b",
            created_at="2026-04-02T09:30:00",
            snapshot_source="efinance",
            picks=[Pick(rank=1, code="000002", name="万科A", final_score=85, screen_score=85)],
        ),
        data_dir=tmp_path,
    )

    status, payload = build_api_response(
        _config(tmp_path),
        "/strategy-run-summary",
        query="strategy=dual_low&limit=5",
    )

    assert status == 200
    assert payload["schema_version"] == 1
    assert payload["strategy_filter"] == "dual_low"
    assert payload["run_count"] == 2
    assert payload["strategies"][0]["strategy"] == "dual_low"
    assert payload["strategies"][0]["latest_run_id"] == "run_b"
    assert payload["strategies"][0]["runs_with_source_errors"] == 1


def test_api_data_source_history_returns_saved_run_source_rollup(tmp_path):
    save_screen_result(
        ScreenResult(
            strategy="dual_low",
            market="cn",
            run_id="run_source_a",
            created_at="2026-04-01T09:30:00",
            snapshot_source="sina",
            source_errors=["source: timeout"],
            picks=[Pick(rank=1, code="000001", name="平安银行", final_score=80, screen_score=80)],
        ),
        data_dir=tmp_path,
    )
    save_screen_result(
        ScreenResult(
            strategy="dual_low",
            market="cn",
            run_id="run_source_b",
            created_at="2026-04-02T09:30:00",
            snapshot_source="efinance",
            picks=[Pick(rank=1, code="000002", name="万科A", final_score=85, screen_score=85)],
        ),
        data_dir=tmp_path,
    )

    status, payload = build_api_response(
        _config(tmp_path),
        "/data-source-history",
        query="strategy=dual_low&limit=5",
    )

    assert status == 200
    assert payload["schema_version"] == 1
    assert payload["strategy_filter"] == "dual_low"
    assert payload["run_count"] == 2
    by_source = {item["snapshot_source"]: item for item in payload["snapshot_sources"]}
    assert by_source["sina"]["source_error_rate"] == 1.0
    assert by_source["sina"]["stability_status"] == "degraded"
    assert by_source["efinance"]["source_error_rate"] == 0.0
    assert by_source["efinance"]["stability_status"] == "ok"


def test_api_strategy_performance_returns_saved_evaluation_rollup(tmp_path):
    save_evaluation_result(
        EvaluationResult(
            run_id="run_perf_api",
            strategy="dual_low",
            market="cn",
            created_at="2026-04-01T09:30:00",
            evaluated_at="2026-04-02T09:30:00",
            average_return_pct=3.0,
            win_rate=100.0,
            picks=[
                PickEvaluation(
                    code="000001",
                    name="平安银行",
                    rank=1,
                    entry_price=10,
                    current_price=10.3,
                    return_pct=3.0,
                    status="ok",
                    final_score=80,
                )
            ],
        ),
        data_dir=tmp_path,
    )

    status, payload = build_api_response(
        _config(tmp_path),
        "/strategy-performance",
        query="strategy=dual_low&limit=5",
    )

    assert status == 200
    assert payload["schema_version"] == 1
    assert payload["strategy_filter"] == "dual_low"
    assert payload["evaluation_count"] == 1
    assert payload["leaderboard"][0]["strategy"] == "dual_low"
    assert payload["leaderboard"][0]["outcome"] == "strong"


def test_api_report_returns_run_report_payload(tmp_path):
    save_screen_result(
        ScreenResult(
            strategy="dual_low",
            market="cn",
            run_id="run_report_api",
            snapshot_source="sina",
            picks=[
                Pick(rank=1, code="000001", name="平安银行", final_score=80, screen_score=80),
                Pick(rank=2, code="600000", name="浦发银行", final_score=70, screen_score=70),
            ],
        ),
        data_dir=tmp_path,
    )

    status, payload = build_api_response(
        _config(tmp_path),
        "/report",
        query="run=run_report_api&max_picks=1",
    )

    assert status == 200
    assert payload["object"] == "RunReport"
    assert payload["run"]["run_id"] == "run_report_api"
    assert len(payload["top_picks"]) == 1
    assert payload["top_picks"][0]["code"] == "000001"


def test_api_report_errors_are_json(tmp_path):
    missing_param_status, missing_param = build_api_response(_config(tmp_path), "/report")
    missing_run_status, missing_run = build_api_response(
        _config(tmp_path),
        "/report",
        query="run=missing",
    )

    assert missing_param_status == 400
    assert missing_param["error"] == "missing_run"
    assert missing_run_status == 404
    assert missing_run["error"] == "run_not_found"


def test_api_strategies_supports_matching_query(tmp_path):
    config = _config(tmp_path)

    status, payload = build_api_response(
        config,
        "/strategies",
        query="risk_profile=aggressive&data_requirement=daily_k&limit=1",
    )

    assert status == 200
    assert payload["schema_version"] == 1
    assert payload["strategies"][0]["name"] == "volume_breakout"
    assert "data_requirement:daily_k" in payload["strategies"][0]["matched"]


def test_api_strategy_facets_returns_filter_values(tmp_path):
    status, payload = build_api_response(_config(tmp_path), "/strategy-facets")

    assert status == 200
    assert payload["schema_version"] == 1
    facets = {
        item["name"]: item
        for item in payload["facets"]
    }
    data_values = {
        item["value"]: item
        for item in facets["data_requirement"]["values"]
    }
    assert facets["risk_profile"]["query_param"] == "risk_profile"
    assert facets["tag"]["multi"] is True
    assert "daily_k" in data_values
    assert "volume_breakout" in data_values["daily_k"]["strategies"]


def test_api_strategy_cards_returns_ui_cards(tmp_path):
    save_screen_result(
        ScreenResult(
            strategy="dual_low",
            market="cn",
            run_id="run_card_api",
            snapshot_source="sina",
            picks=[Pick(rank=1, code="000001", name="平安银行", final_score=80, screen_score=80)],
        ),
        data_dir=tmp_path,
    )

    status, payload = build_api_response(
        _config(tmp_path),
        "/strategy-cards",
        query="strategy=dual_low&limit=5",
    )
    missing_status, missing = build_api_response(
        _config(tmp_path),
        "/strategy-cards",
        query="strategy=missing",
    )

    assert status == 200
    assert payload["schema_version"] == 1
    assert payload["strategy_filter"] == "dual_low"
    assert payload["cards"][0]["name"] == "dual_low"
    assert payload["cards"][0]["history"]["latest_run_id"] == "run_card_api"
    assert payload["cards"][0]["readiness"]["status"] == "skipped"
    assert missing_status == 404
    assert missing["error"] == "strategy_not_found"


def test_api_strategy_readiness_defaults_to_all_strategies_without_live(tmp_path):
    status, payload = build_api_response(_config(tmp_path), "/strategy-readiness")

    assert status == 200
    assert payload["schema_version"] == 1
    assert payload["config"]["live_checks"] is False
    assert payload["strategy_requirements"]["mode"] == "all"
    summary = payload["strategy_readiness_summary"]
    assert summary["strategy_count"] >= 9
    assert summary["unchecked_strategy_count"] >= 9
    assert summary["status_counts"]["skipped"] >= 9
    assert payload["strategy_coverage"][0]["status"] == "skipped"


def test_api_strategy_readiness_supports_single_strategy_and_errors(tmp_path):
    status, payload = build_api_response(
        _config(tmp_path),
        "/strategy-readiness",
        query="strategy=low_volatility_quality",
    )
    missing_status, missing = build_api_response(
        _config(tmp_path),
        "/strategy-readiness",
        query="strategy=missing",
    )

    assert status == 200
    assert payload["strategy_requirements"]["strategy"] == "low_volatility_quality"
    assert payload["strategy_readiness_summary"]["strategy_count"] == 1
    assert (
        payload["strategy_readiness_summary"]["unchecked_strategies"][0]["strategy"]
        == "low_volatility_quality"
    )
    assert missing_status == 404
    assert missing["error"] == "strategy_not_found"


def test_api_strategy_detail_returns_one_strategy(tmp_path):
    status, payload = build_api_response(
        _config(tmp_path),
        "/strategy",
        query="name=low_volatility_quality",
    )

    assert status == 200
    assert payload["schema_version"] == 1
    assert payload["strategy"]["name"] == "low_volatility_quality"
    assert payload["strategy"]["style"]["risk_profile"] == "defensive"
    assert "daily_k" in payload["strategy"]["data_requirements"]
    assert "volatility_20d_pct" in payload["strategy"]["required_daily_fields"]


def test_api_strategy_detail_errors_are_json(tmp_path):
    missing_status, missing = build_api_response(_config(tmp_path), "/strategy")
    unknown_status, unknown = build_api_response(
        _config(tmp_path),
        "/strategy",
        query="name=missing",
    )

    assert missing_status == 400
    assert missing["error"] == "missing_strategy_name"
    assert unknown_status == 404
    assert unknown["error"] == "strategy_not_found"
    assert unknown["name"] == "missing"


def test_api_strategy_compare_returns_diff_payload(tmp_path):
    status, payload = build_api_response(
        _config(tmp_path),
        "/strategy-compare",
        query="base=dual_low&target=low_volatility_quality",
    )

    assert status == 200
    assert payload["schema_version"] == 1
    comparison = payload["comparison"]
    assert comparison["base"]["name"] == "dual_low"
    assert comparison["target"]["name"] == "low_volatility_quality"
    assert "daily_k" in comparison["differences"]["data_requirements"]["added"]
    assert "daily_feature_requirement_changed" in comparison["summary"]["compatibility_notes"]


def test_api_strategy_compare_errors_are_json(tmp_path):
    missing_status, missing = build_api_response(
        _config(tmp_path),
        "/strategy-compare",
        query="base=dual_low",
    )
    unknown_status, unknown = build_api_response(
        _config(tmp_path),
        "/strategy-compare",
        query="base=dual_low&target=missing",
    )

    assert missing_status == 400
    assert missing["error"] == "missing_strategy_compare_params"
    assert unknown_status == 404
    assert unknown["error"] == "strategy_not_found"
    assert unknown["target"] == "missing"


def test_api_result_schema_returns_machine_readable_contract(tmp_path):
    status, payload = build_api_response(_config(tmp_path), "/result-schema")

    assert status == 200
    assert payload["object"] == "ScreenResult"
    assert "picks" in payload["top_level_fields"]
    assert "final_score" in payload["pick_fields"]
    assert payload["ui_card_fields"]["identity"] == [
        "rank",
        "code",
        "name",
        "final_score",
        "screen_score",
    ]


def test_api_strategy_templates_and_template_detail(tmp_path):
    catalog_status, catalog = build_api_response(_config(tmp_path), "/strategy-templates")
    detail_status, detail = build_api_response(
        _config(tmp_path),
        "/strategy-template",
        query="name=momentum_breakout_daily",
    )
    no_yaml_status, no_yaml_detail = build_api_response(
        _config(tmp_path),
        "/strategy-template",
        query="name=momentum_breakout_daily&include_yaml=false",
    )

    assert catalog_status == 200
    assert catalog["schema_version"] == 1
    assert catalog["templates"][0]["name"] == "defensive_value_quality"
    assert "yaml" not in catalog["templates"][0]
    assert detail_status == 200
    assert detail["template"]["name"] == "momentum_breakout_daily"
    assert "yaml" in detail["template"]
    assert "daily_k" in detail["template"]["data_requirements"]
    assert no_yaml_status == 200
    assert "yaml" not in no_yaml_detail["template"]


def test_api_strategy_template_errors_are_json(tmp_path):
    missing_status, missing = build_api_response(_config(tmp_path), "/strategy-template")
    unknown_status, unknown = build_api_response(
        _config(tmp_path),
        "/strategy-template",
        query="name=missing",
    )

    assert missing_status == 400
    assert missing["error"] == "missing_template_name"
    assert unknown_status == 404
    assert unknown["error"] == "strategy_template_not_found"
    assert unknown["name"] == "missing"


def test_api_doctor_defaults_to_no_live(tmp_path):
    config = _config(tmp_path)

    status, payload = build_api_response(
        config,
        "/doctor/data-sources",
        query="strategy=low_volatility_quality&no_daily=true",
    )

    assert status == 200
    assert payload["status"] == "skipped"
    assert payload["config"]["live_checks"] is False
    assert payload["strategy_requirements"]["strategy"] == "low_volatility_quality"
    assert payload["freshness_summary"]["snapshot"]["data_state"] == "not_checked"


def test_api_unknown_route_returns_endpoint_index(tmp_path):
    status, payload = build_api_response(_config(tmp_path), "/missing")

    assert status == 404
    assert payload["error"] == "not_found"
    assert "/doctor/data-sources" in payload["available_endpoints"]


def test_api_report_rejects_path_traversal_and_blocks_llm_on_get(tmp_path):
    outside = tmp_path / "secret.json"
    outside.write_text('{"secret": 1}', encoding="utf-8")
    cfg = _config(tmp_path)

    bad_status, bad_payload = build_api_response(cfg, "/report", query=f"run={outside}")
    assert bad_status == 400
    assert bad_payload["error"] == "invalid_run_id"

    trav_status, trav_payload = build_api_response(cfg, "/report", query="run=../secret")
    assert trav_status == 400
    assert trav_payload["error"] == "invalid_run_id"

    llm_status, llm_payload = build_api_response(cfg, "/daily-report", query="ai_brief=on")
    assert llm_status == 403
    assert llm_payload["error"] == "llm_get_disabled"


def test_api_report_rejects_cwd_shadow_and_symlinks(tmp_path, monkeypatch):
    import json

    cfg = _config(tmp_path)
    runs_dir = cfg.data_dir / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    real_run = runs_dir / "2026-11-21_balanced_alpha.json"
    real_run.write_text(
        json.dumps({"strategy": "balanced_alpha", "run_id": "2026-11-21_balanced_alpha", "picks": []}),
        encoding="utf-8",
    )

    cwd_dir = tmp_path / "cwd"
    cwd_dir.mkdir()
    (cwd_dir / "shadow.json").write_text('{"strategy": "evil"}', encoding="utf-8")
    monkeypatch.chdir(cwd_dir)

    shadow_status, shadow_payload = build_api_response(cfg, "/report", query="run=shadow")
    assert shadow_status == 404
    assert shadow_payload["error"] == "run_not_found"

    outside_target = tmp_path / "outside.json"
    outside_target.write_text('{"strategy": "outside"}', encoding="utf-8")
    sym_run = runs_dir / "symrun.json"
    sym_run.symlink_to(outside_target)
    sym_status, sym_payload = build_api_response(cfg, "/report", query="run=symrun")
    assert sym_status == 400
    assert sym_payload["error"] == "invalid_run_id"

    dr_bad_status, dr_bad_payload = build_api_response(cfg, "/daily-report", query="run_id=../bad")
    assert dr_bad_status == 400
    assert dr_bad_payload["error"] == "invalid_run_id"


def test_http_workbench_ui_content_negotiation_security_headers_and_js_syntax(tmp_path):
    from http.server import ThreadingHTTPServer
    import json
    import subprocess
    import threading
    import urllib.request
    from alphasift.server import _handler_for_config
    from alphasift.workbench_ui import render_workbench_html

    cfg = _config(tmp_path)
    html_text = render_workbench_html()
    assert "http://" not in html_text and "https://" not in html_text
    assert "/strategy-compare?base=" in html_text
    assert "/strategy-compare?names=" not in html_text
    assert "noopener noreferrer" in html_text
    # Workbench aligns with actual backend JSON schema fields
    assert "s.market_scope" in html_text
    assert "radLlm.configured" in html_text
    assert 'p.status || "experimental"' in html_text
    assert "ov.summary" in html_text
    assert "snapshot_source_priority" in html_text
    assert "!ep.startsWith(\"//\")" in html_text
    assert "makeSvgKline" in html_text
    assert "renderCompareBody" in html_text
    assert "runPatternScan" in html_text
    assert "with_kline=1" in html_text
    assert "cols_strat" in html_text
    assert "cols_fresh" in html_text
    assert "btn-daily-report" in html_text
    assert "panel-digest" in html_text
    assert "loadMarketsDigest" in html_text
    assert "/markets-digest?markets=" in html_text
    assert "btn-load-digest" in html_text
    assert "15 read-only tools · 4 resources · 4 prompts" in html_text
    assert 'id="diag-modal"' in html_text
    assert 'id: "strategy-tuner"' in html_text
    assert 'id: "btn-diagnose-stock"' in html_text
    assert "mcp_resources_lbl" in html_text
    assert "alphasift://markets" in html_text
    assert "markets-registry-card" in html_text
    assert 'fetchJson("/markets")' in html_text
    assert "btn-replay-patterns" in html_text
    assert "runPatternReplay" in html_text
    assert '"/patterns/replay?cost_bps=25"' in html_text
    assert "pattern-replay-card" in html_text
    assert "codex mcp add alphasift -- alphasift mcp" in html_text
    assert "Copy CLI" in html_text
    assert "refreshReqId" in html_text
    assert "digestReqId" in html_text
    assert "aria-busy" in html_text

    # Regression checks for Audit #4 security fixes
    from alphasift.daily_report_html import render_daily_report_html

    xss_html = render_daily_report_html({
        "trade_date": "2026-11-21",
        "pack_trade_date": "2026-11-21",
        "detail_url": "</script><script>alert(1)</script>",
    })
    assert "</script><script>alert(1)" not in xss_html
    assert 'href="javascript:' not in render_daily_report_html({"detail_url": "javascript:alert(1)"})

    bad_pat_st, bad_pat = build_api_response(cfg, "/patterns/scan", query="pattern=/etc/passwd")
    assert bad_pat_st in {400, 503}
    if bad_pat_st == 400:
        assert bad_pat["error"] == "invalid_pattern"

    unknown_ov_st, unknown_ov = build_api_response(cfg, "/overview", query="strategy=missing_strat")
    assert unknown_ov_st == 404
    assert unknown_ov["error"] == "strategy_not_found"

    conflict_doc_st, _ = build_api_response(cfg, "/doctor/data-sources", query="strategy=dual_low&all_strategies=1")
    assert conflict_doc_st == 400

    script_body = html_text.split("<script>", 1)[1].rsplit("</script>", 1)[0]
    js_file = tmp_path / "wb.js"
    js_file.write_text(script_body, encoding="utf-8")
    subprocess.run(["node", "--check", str(js_file)], check=True)

    # Pure build_api_response("/") stays pure JSON
    idx_status, idx_payload = build_api_response(cfg, "/")
    assert idx_status == 200
    assert "/ui" in idx_payload["endpoints"]

    server = ThreadingHTTPServer(("127.0.0.1", 0), _handler_for_config(cfg))
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        # 1. GET /ui returns Workbench HTML + strict hashed script CSP (no unsafe-inline script-src)
        req_ui = urllib.request.Request(f"http://127.0.0.1:{port}/ui")
        with urllib.request.urlopen(req_ui, timeout=5) as resp:
            assert resp.status == 200
            assert "text/html" in resp.headers.get("Content-Type", "")
            assert resp.headers.get("X-Content-Type-Options") == "nosniff"
            assert resp.headers.get("X-Frame-Options") == "DENY"
            csp = resp.headers.get("Content-Security-Policy", "")
            assert "frame-ancestors 'none'" in csp
            assert "'sha256-" in csp
            assert "'unsafe-inline'" not in csp.split("style-src")[0]
            assert "AlphaSift" in resp.read().decode("utf-8")

        # 2. GET / with Accept: text/html serves Workbench UI + Vary: Accept, Origin
        req_html = urllib.request.Request(
            f"http://127.0.0.1:{port}/",
            headers={"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"},
        )
        with urllib.request.urlopen(req_html, timeout=5) as resp:
            assert "text/html" in resp.headers.get("Content-Type", "")
            assert resp.headers.get("Vary") == "Accept, Origin"

        # 3. GET / with Accept: text/html;q=0, application/json OR ?format=json serves pure JSON without wildcard CORS
        req_qzero = urllib.request.Request(
            f"http://127.0.0.1:{port}/",
            headers={"Accept": "text/html;q=0, application/json;q=0.9"},
        )
        with urllib.request.urlopen(req_qzero, timeout=5) as resp:
            assert "application/json" in resp.headers.get("Content-Type", "")
            assert resp.headers.get("Vary") == "Accept, Origin"
            assert resp.headers.get("Access-Control-Allow-Origin") is None

        req_json = urllib.request.Request(
            f"http://127.0.0.1:{port}/",
            headers={"Accept": "application/json"},
        )
        with urllib.request.urlopen(req_json, timeout=5) as resp:
            assert "application/json" in resp.headers.get("Content-Type", "")
            assert resp.headers.get("X-Content-Type-Options") == "nosniff"
            assert resp.headers.get("Access-Control-Allow-Origin") is None
            data = json.loads(resp.read().decode("utf-8"))
            assert "/ui" in data["endpoints"]

        req_fmt = urllib.request.Request(
            f"http://127.0.0.1:{port}/?format=json",
            headers={"Accept": "text/html"},
        )
        with urllib.request.urlopen(req_fmt, timeout=5) as resp:
            assert "application/json" in resp.headers.get("Content-Type", "")

        # 4. Live /daily-report.html enforces static script-src 'none' & strips dangerous detail_url schemes
        req_dr = urllib.request.Request(
            f"http://127.0.0.1:{port}/daily-report.html?detail_url=javascript:alert(1)",
        )
        try:
            with urllib.request.urlopen(req_dr, timeout=5) as resp:
                assert "script-src 'none'" in resp.headers.get("Content-Security-Policy", "")
                body_dr = resp.read().decode("utf-8")
                assert "javascript:alert(1)" not in body_dr
        except urllib.error.HTTPError as err_dr:
            assert err_dr.code in {400, 503}
            assert "script-src 'none'" in err_dr.headers.get("Content-Security-Policy", "")

        # 5. /daily-report.html 200 HTML also keeps script-src 'none'
        from dataclasses import replace
        import numpy as np
        import pandas as _pd
        from alphasift.pack import DailyPack, FIELDS, save_pack
        from alphasift.server import build_html_response

        assert build_html_response(cfg, "/daily-report.html")[0] in {200, 400, 503}
        n_d = 25
        mat = {f: np.full((n_d, 1), 10.0, dtype=np.float32) for f in FIELDS}
        mat["open"][:, 0] = 10.0
        mat["high"][:, 0] = 10.2
        mat["low"][:, 0] = 9.9
        mat["close"][:, 0] = 10.1
        mat["volume"][:, 0] = 5_000_000.0
        mat["amount"][:, 0] = 50_000_000.0
        pack_dir_ok = tmp_path / "ok_pack"
        save_pack(
            pack_dir_ok,
            DailyPack(
                dates=np.asarray([d.strftime("%Y-%m-%d") for d in _pd.bdate_range("2026-10-01", periods=n_d)], dtype=str),
                codes=np.asarray(["000001"], dtype=str),
                matrices=mat,
                meta=_pd.DataFrame([{"code": "000001", "name": "平安", "industry": "银行", "pe_ratio": 5.0, "pb_ratio": 0.6, "total_mv": 1e11, "circ_mv": 9e10, "list_date": "1991-04-03", "is_st": False}]),
                sources=("test",),
            ),
        )
        cfg_ok = replace(cfg, daily_pack_dir=pack_dir_ok)
        srv_ok = ThreadingHTTPServer(("127.0.0.1", 0), _handler_for_config(cfg_ok))
        t_ok = threading.Thread(target=srv_ok.serve_forever, daemon=True)
        t_ok.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{srv_ok.server_address[1]}/daily-report.html?include_announcements=false", timeout=5) as resp_ok:
                assert resp_ok.status == 200
                assert "script-src 'none'" in resp_ok.headers.get("Content-Security-Policy", "")
        finally:
            srv_ok.shutdown()
            srv_ok.server_close()
    finally:
        server.shutdown()
        server.server_close()


def test_api_markets_digest_endpoint_and_validation(tmp_path):
    cfg = _config(tmp_path)
    save_screen_result(
        ScreenResult(
            strategy="us_momentum_quality",
            market="us",
            run_id="srv_us_mom",
            track="rules",
            created_at="2026-11-20T22:00:00Z",
            snapshot_count=400,
            after_filter_count=10,
            picks=[
                Pick(rank=1, code="MSFT", name="Microsoft", final_score=92.0, screen_score=92.0),
                Pick(rank=2, code="AAPL", name="Apple", final_score=85.0, screen_score=85.0),
            ],
        ),
        data_dir=cfg.data_dir,
    )
    save_screen_result(
        ScreenResult(
            strategy="global_value",
            market="us",
            run_id="srv_us_val",
            track="rules",
            created_at="2026-11-20T22:05:00Z",
            snapshot_count=400,
            after_filter_count=8,
            picks=[
                Pick(rank=1, code="AAPL", name="Apple", final_score=83.0, screen_score=83.0),
            ],
        ),
        data_dir=cfg.data_dir,
    )
    save_screen_result(
        ScreenResult(
            strategy="global_value",
            market="hk",
            run_id="srv_hk_val",
            track="rules",
            created_at="2026-11-20T09:00:00Z",
            snapshot_count=300,
            after_filter_count=5,
            picks=[
                Pick(rank=1, code="00700", name="Tencent", final_score=87.0, screen_score=87.0),
            ],
        ),
        data_dir=cfg.data_dir,
    )

    status, payload = build_api_response(cfg, "/markets-digest", query="markets=us,hk")
    assert status == 200
    assert payload["object"] == "MarketDigest"
    assert payload["markets"] == ["us", "hk"]
    assert payload["market_sections"][0]["top_picks"][0]["code"] == "AAPL"
    assert payload["market_sections"][0]["top_picks"][0]["strategy_count"] == 2
    assert payload["market_news"]["items"] == []

    bad_mkt_status, bad_mkt_payload = build_api_response(cfg, "/markets-digest", query="markets=mars")
    assert bad_mkt_status == 400
    assert bad_mkt_payload["error"] == "invalid_request"

    bad_date_status, bad_date_payload = build_api_response(
        cfg, "/markets-digest", query="markets=us&trade_date=2026/11/20"
    )
    assert bad_date_status == 400
    assert bad_date_payload["error"] == "invalid_request"


def test_http_send_json_sanitizes_nonfinite_and_dates(tmp_path, monkeypatch):
    from datetime import date
    from http.server import ThreadingHTTPServer
    import json
    import threading
    import urllib.request
    import alphasift.server as server_mod

    cfg = _config(tmp_path)

    def _fake_api(_cfg, _path, query="", *, live=False):
        return 200, {
            "nan_val": float("nan"),
            "inf_val": float("inf"),
            "day": date(2026, 11, 25),
            "path": tmp_path / "sample.json",
        }

    monkeypatch.setattr(server_mod, "build_api_response", _fake_api)
    server = ThreadingHTTPServer(("127.0.0.1", 0), server_mod._handler_for_config(cfg))
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as resp:
            assert resp.status == 200
            raw = resp.read().decode("utf-8")

        def _reject_constant(token):
            raise AssertionError(f"Non-RFC-8259 JSON constant emitted: {token}")

        parsed = json.loads(raw, parse_constant=_reject_constant)
        assert parsed == {
            "nan_val": None,
            "inf_val": None,
            "day": "2026-11-25",
            "path": str(tmp_path / "sample.json"),
        }
    finally:
        server.shutdown()
        server.server_close()


def test_http_handler_supports_head_and_returns_json_500_on_unexpected_error(tmp_path, monkeypatch):
    import http.client
    import json
    import threading
    import alphasift.server as server_mod

    cfg = _config(tmp_path)

    def _boom_or_ok(_cfg, path, query="", *, live=False):
        if path == "/boom":
            raise RuntimeError("secret stack detail")
        return 200, {"status": "ok"}

    monkeypatch.setattr(server_mod, "build_api_response", _boom_or_ok)
    server = server_mod.ThreadingHTTPServer(("127.0.0.1", 0), server_mod._handler_for_config(cfg))
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("HEAD", "/health")
        resp_head = conn.getresponse()
        body_head = resp_head.read()
        assert resp_head.status == 200
        assert int(resp_head.getheader("Content-Length")) > 0
        assert body_head == b""

        conn.request("HEAD", "/ui")
        resp_ui = conn.getresponse()
        body_ui = resp_ui.read()
        assert resp_ui.status == 200
        assert int(resp_ui.getheader("Content-Length")) > 0
        assert body_ui == b""

        conn.request("GET", "/boom")
        resp_err = conn.getresponse()
        err_payload = json.loads(resp_err.read().decode("utf-8"))
        assert resp_err.status == 500
        assert err_payload == {"error": "internal_error", "message": "Internal server error"}
        conn.close()
    finally:
        server.shutdown()
        server.server_close()


def test_parse_accept_q_rejects_nan_and_inf():
    from alphasift.server import _parse_accept_q, _prefers_html

    assert _parse_accept_q(["q=nan"]) == 0.0
    assert _parse_accept_q(["q=inf"]) == 0.0
    assert _parse_accept_q(["q=-inf"]) == 0.0
    assert _prefers_html("text/html;q=nan, application/json;q=0.5", "") is False


def test_workbench_ui_js_helpers_scrub_nonfinite_and_bool():
    import json
    import shutil
    import subprocess

    import pytest
    from alphasift.workbench_ui import render_workbench_html

    node = shutil.which("node")
    if node is None:
        pytest.skip("node not installed")

    html = render_workbench_html()
    start = html.index("  function finiteNum(")
    end = html.index("  function renderHeaderAndTabs()")
    js_slice = html[start:end]

    runner = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const snippet = fs.readFileSync(0, "utf8");
function makeNode(tag, attrs, text) {
  return {
    tag,
    attrs: Object.assign({}, attrs || {}),
    text: text || "",
    children: [],
    setAttribute(k, v) { this.attrs[k] = String(v); },
    appendChild(c) { this.children.push(c); },
  };
}
const ctx = {
  SVG_NS: "http://www.w3.org/2000/svg",
  el: (tag, opts) => makeNode(tag, opts, opts && opts.text),
  document: { createElementNS: (_ns, tag) => makeNode(tag) },
};
const api = vm.runInNewContext(snippet + "\n;({ finiteNum, nonNegInt, makeSvgKline });", ctx);

assert.strictEqual(api.finiteNum(3.5), 3.5);
assert.strictEqual(api.finiteNum(" -1.25 "), -1.25);
assert.strictEqual(api.finiteNum(0), 0);
assert.strictEqual(api.finiteNum(true), null);
assert.strictEqual(api.finiteNum(false), null);
assert.strictEqual(api.finiteNum(null), null);
assert.strictEqual(api.finiteNum(""), null);
assert.strictEqual(api.finiteNum("   "), null);
assert.strictEqual(api.finiteNum([]), null);
assert.strictEqual(api.finiteNum(NaN), null);
assert.strictEqual(api.finiteNum(Infinity), null);

assert.strictEqual(api.nonNegInt(5.9), 5);
assert.strictEqual(api.nonNegInt("4"), 4);
assert.strictEqual(api.nonNegInt(-1), 0);
assert.strictEqual(api.nonNegInt(true, 7), 7);
assert.strictEqual(api.nonNegInt(NaN, 2), 2);

const badKline = api.makeSvgKline([[1, 2, null, 1.5], [1, true, 0, 1], [1, NaN, 0, 1]]);
assert.strictEqual(badKline.tag, "span");
assert.strictEqual(badKline.text, "-");

const mixedKline = api.makeSvgKline([
  [10, 12, 9, 11],
  [1, Infinity, 0, 1],
  [11, 13, 10, 12.5],
]);
assert.strictEqual(mixedKline.tag, "svg");
assert.strictEqual(mixedKline.children.length, 4);
for (const child of mixedKline.children) {
  for (const val of Object.values(child.attrs)) {
    assert.ok(!val.includes("NaN") && !val.includes("Infinity"), "bad attr: " + val);
  }
}
console.log(JSON.stringify({ ok: true, children: mixedKline.children.length }));
"""
    proc = subprocess.run(
        [node, "-e", runner],
        input=js_slice,
        text=True,
        capture_output=True,
        check=True,
    )
    data = json.loads(proc.stdout.strip())
    assert data["ok"] is True
    assert data["children"] == 4


def test_api_limits_clamp_bounds_and_apply_to_unfiltered_strategies(tmp_path):
    cfg = _config(tmp_path)
    save_screen_result(
        ScreenResult(
            strategy="dual_low",
            market="cn",
            run_id="run_limit_clamp",
            snapshot_source="sina",
            picks=[Pick(rank=1, code="000001", name="平安银行", final_score=80, screen_score=80)],
        ),
        data_dir=tmp_path,
    )

    st_zero, p_zero = build_api_response(cfg, "/strategies", query="limit=0")
    assert st_zero == 200
    assert len(p_zero["strategies"]) == 1

    st_two, p_two = build_api_response(cfg, "/strategies", query="limit=2")
    assert st_two == 200
    assert len(p_two["strategies"]) == 2

    st_match_zero, p_match_zero = build_api_response(
        cfg,
        "/strategies",
        query="risk_profile=aggressive&data_requirement=daily_k&limit=-5",
    )
    assert st_match_zero == 200
    assert len(p_match_zero["strategies"]) == 1

    st_cards, p_cards = build_api_response(
        cfg,
        "/strategy-cards",
        query="strategy=dual_low&limit=0",
    )
    assert st_cards == 200
    assert p_cards["cards"][0]["history"]["latest_run_id"] == "run_limit_clamp"


def test_api_post_screen_runs_validates_enforces_loopback_and_origin(tmp_path, monkeypatch):
    import http.client
    import json
    import subprocess
    import threading
    import sys
    import alphasift.cli as cli_mod
    import alphasift.server as server_mod
    from alphasift.workbench_ui import render_workbench_html

    cfg = _config(tmp_path)
    seen_calls: list[dict[str, object]] = []

    def _fake_screen(strategy, **kwargs):
        seen_calls.append({"strategy": strategy, **kwargs})
        return ScreenResult(
            strategy=strategy,
            market=str(kwargs.get("market") or "cn"),
            run_id="live_ui_run_1",
            snapshot_count=5120,
            after_filter_count=42,
            snapshot_source="sina",
            picks=[
                Pick(
                    rank=1,
                    code="000001",
                    name="平安银行",
                    final_score=86.5,
                    screen_score=86.5,
                    industry="银行",
                    price=11.2,
                    change_pct=1.45,
                    ranking_reason="低估值稳定高分",
                )
            ],
        )

    monkeypatch.setattr(server_mod, "screen", _fake_screen)

    st_ok, pl_ok = server_mod.build_screen_post_response(
        cfg,
        json.dumps({
            "market": "cn",
            "strategy": "dual_low",
            "max_output": 99,
            "use_llm": "false",
            "save_run": True,
            "llm_context": "  focus on low PE  ",
        }).encode("utf-8"),
        allow_screen=True,
    )
    assert st_ok == 200
    assert pl_ok["saved"] is True
    assert pl_ok["result"]["run_id"] == "live_ui_run_1"
    assert len(seen_calls) == 1
    assert seen_calls[0]["max_output"] == 20
    assert seen_calls[0]["use_llm"] is False
    assert seen_calls[0]["llm_context"] == "focus on low PE"
    assert (tmp_path / "runs" / "live_ui_run_1.json").is_file()

    st_disabled, pl_disabled = server_mod.build_screen_post_response(
        cfg,
        b'{"market":"cn","strategy":"dual_low"}',
        allow_screen=False,
    )
    assert st_disabled == 403
    assert pl_disabled["error"] == "screen_disabled"

    st_big, pl_big = server_mod.build_screen_post_response(cfg, b"x" * 40_000, allow_screen=True)
    assert st_big == 413
    assert pl_big["error"] == "payload_too_large"

    st_missing_s, pl_missing_s = server_mod.build_screen_post_response(
        cfg,
        b'{"market":"cn","strategy":"no_such_strategy"}',
        allow_screen=True,
    )
    assert st_missing_s == 404
    assert pl_missing_s["error"] == "strategy_not_found"

    st_bad_mkt, pl_bad_mkt = server_mod.build_screen_post_response(
        cfg,
        b'{"market":"us","strategy":"dual_low"}',
        allow_screen=True,
    )
    assert st_bad_mkt == 400
    assert pl_bad_mkt["error"] == "market_not_supported"

    server = server_mod.ThreadingHTTPServer(
        ("127.0.0.1", 0),
        server_mod._handler_for_config(cfg, allow_screen=True),
    )
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        payload = json.dumps({"market": "cn", "strategy": "dual_low", "max_output": 3}).encode("utf-8")
        conn.request(
            "POST",
            "/api/screen",
            body=payload,
            headers={
                "Content-Type": "application/json",
                "Origin": f"http://127.0.0.1:{port}",
            },
        )
        r_ok = conn.getresponse()
        body_ok = json.loads(r_ok.read().decode("utf-8"))
        assert r_ok.status == 200
        assert body_ok["result"]["picks"][0]["code"] == "000001"

        conn.request(
            "POST",
            "/api/screen",
            body=payload,
            headers={"Content-Type": "application/json", "Origin": "https://evil.example"},
        )
        r_origin = conn.getresponse()
        body_origin = json.loads(r_origin.read().decode("utf-8"))
        assert r_origin.status == 403
        assert body_origin["error"] == "forbidden_origin"

        conn.request("POST", "/unknown", body=b"{}")
        r_404 = conn.getresponse()
        r_404.read()
        assert r_404.status == 404
        conn.close()
    finally:
        server.shutdown()
        server.server_close()

    serve_calls: list[dict[str, object]] = []
    monkeypatch.setattr(
        cli_mod,
        "serve_api",
        lambda _cfg, **kw: serve_calls.append(kw),
    )
    monkeypatch.setattr(sys, "argv", ["alphasift", "ui", "--port", "9001", "--no-open"])
    cli_mod.main()
    assert serve_calls == [{"host": "127.0.0.1", "port": 9001, "open_browser": False}]

    html_text = render_workbench_html()
    assert "http://" not in html_text and "https://" not in html_text
    assert "panel-screen" in html_text
    assert "btn-run-screen" in html_text
    assert "runLiveScreen" in html_text
    assert "/api/screen" in html_text
    script_body = html_text.split("<script>", 1)[1].rsplit("</script>", 1)[0]
    node = __import__("shutil").which("node")
    if node:
        subprocess.run([node, "--check"], input=script_body, text=True, check=True)


def test_server_guards_query_prefix_origin_malformed_content_length_bool_screen_and_port(tmp_path):
    import http.client
    from http.server import ThreadingHTTPServer
    import json
    from pathlib import Path
    import threading
    import pytest
    from alphasift.config import Config
    import alphasift.server as server_mod

    cfg = Config(strategies_dir=Path("strategies"), data_dir=tmp_path)

    st_mkt, pl_mkt = server_mod.build_api_response(cfg, "/markets/", query="?id=us")
    assert st_mkt == 200
    assert pl_mkt["market"]["id"] == "us"

    assert server_mod._prefers_html("text/html", "?format=json") is False
    assert server_mod._is_loopback_host("[::1]") is True
    assert server_mod._is_allowed_local_origin("http://[::1]:8765") is True
    assert server_mod._is_allowed_local_origin("") is True
    assert server_mod._is_allowed_local_origin("http://[invalid") is False
    assert server_mod._is_allowed_local_origin("http://evil@localhost:8765") is False
    assert server_mod._is_allowed_local_origin("https://evil.example") is False

    st_none, pl_none = server_mod.build_screen_post_response(cfg, None)  # type: ignore[arg-type]
    assert st_none == 400 and pl_none["error"] == "invalid_json"

    st_bm, pl_bm = server_mod.build_screen_post_response(cfg, b'{"market":true,"strategy":"dual_low"}')
    assert st_bm == 400 and pl_bm["error"] == "invalid_market"

    st_bs, pl_bs = server_mod.build_screen_post_response(cfg, b'{"market":"cn","strategy":true}')
    assert st_bs == 400 and pl_bs["error"] == "missing_strategy"

    with pytest.raises(ValueError, match="port"):
        server_mod.serve_api(cfg, port=True)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="Invalid port"):
        server_mod.serve_api(cfg, port=70000)

    server = ThreadingHTTPServer(
        ("127.0.0.1", 0),
        server_mod._handler_for_config(cfg, allow_screen=True),
    )
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("POST", "/api/screen", body=b"{}", headers={"Origin": "http://[bad"})
        r_bad_origin = conn.getresponse()
        body_bad_origin = json.loads(r_bad_origin.read().decode("utf-8"))
        assert r_bad_origin.status == 403
        assert body_bad_origin["error"] == "forbidden_origin"

        conn.request("POST", "/api/screen", body=b"{}", headers={"Content-Length": "1_0"})
        r_bad_len = conn.getresponse()
        body_bad_len = json.loads(r_bad_len.read().decode("utf-8"))
        assert r_bad_len.status == 400
        assert body_bad_len["error"] == "invalid_request"
        conn.close()
    finally:
        server.shutdown()
        server.server_close()


def test_workbench_ui_js_helpers_guard_string_bools_and_scalar_str_lists() -> None:
    import json
    import re
    import shutil
    import subprocess

    import pytest
    from alphasift.workbench_ui import render_workbench_html

    node = shutil.which("node")
    if node is None:
        pytest.skip("node not installed")

    html = render_workbench_html()
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", html, flags=re.DOTALL)
    assert scripts
    full_js = scripts[-1]
    start = html.index("  function finiteNum(")
    end = html.index("  function renderHeaderAndTabs()")
    js_slice = html[start:end]

    runner = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const [fullJs, sliceJs] = JSON.parse(fs.readFileSync(0, "utf8"));
new vm.Script(fullJs);
const ctx = {
  SVG_NS: "http://www.w3.org/2000/svg",
  el: () => ({ setAttribute() {}, appendChild() {} }),
  document: { createElementNS: () => ({ setAttribute() {}, appendChild() {} }) },
};
const api = vm.runInNewContext(sliceJs + "\n;({ asBoolFlag, asStrList, buildTunerOverridesPayload });", ctx);

for (const v of [false, "false", " FALSE ", "no", "0", "", null, undefined, {}, []]) {
  assert.strictEqual(api.asBoolFlag(v), false);
}
for (const v of [true, "true", " TRUE ", "yes", "on", "1", 1]) {
  assert.strictEqual(api.asBoolFlag(v), true);
}
assert.deepStrictEqual(Array.from(api.asStrList("wecom")), ["wecom"]);
assert.deepStrictEqual(Array.from(api.asStrList([" a ", null, undefined, true, false, "", "  ", "b"])), ["a", "b"]);
for (const bad of [true, false, null, undefined, 123, {}]) {
  assert.deepStrictEqual(Array.from(api.asStrList(bad)), []);
}
const ov = api.buildTunerOverridesPayload({
  pe_ttm_max: "25",
  pb_max: "2.5",
  market_cap_min_yi: "50",
  change_pct_max: "",
  max_same_bucket: "2",
  exclude_st: true,
  factor_weights: { value: "0.4", bad: "NaN" },
});
assert.strictEqual(ov.hard_filters.pe_ttm_max, 25);
assert.strictEqual(ov.hard_filters.market_cap_min, 5000000000);
assert.strictEqual(ov.max_same_bucket, 2);
assert.strictEqual(ov.factor_weights.value, 0.4);
assert.strictEqual(api.buildTunerOverridesPayload(null), null);
"""
    proc = subprocess.run([node, "-e", runner], input=json.dumps([full_js, js_slice]), capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr + proc.stdout


def test_http_host_origin_dns_rebinding_path_redaction_and_token_auth(tmp_path):
    import http.client
    from http.server import ThreadingHTTPServer
    import json
    import threading
    import alphasift.server as server_mod

    save_screen_result(
        ScreenResult(
            strategy="dual_low",
            market="cn",
            run_id="demo-20261207-run001",
            snapshot_source="sina",
            picks=[Pick(rank=1, code="000001", name="平安银行", final_score=80, screen_score=80)],
        ),
        data_dir=tmp_path,
    )
    cfg = _config(tmp_path)

    # Unit checks for Host & Origin validators
    assert server_mod._is_allowed_host_header("127.0.0.1:8765") is True
    assert server_mod._is_allowed_host_header("localhost:8765") is True
    assert server_mod._is_allowed_host_header("[::1]:8765") is True
    assert server_mod._is_allowed_host_header("[::1]") is True
    for bad_host in (
        "",
        "attacker-rebind.example.net",
        "attacker-rebind.example.net:8765",
        "localhost.evil.com:8765",
        "127.0.0.1.evil.com",
        "192.168.1.50:8765",
        "0.0.0.0:8765",
        "127.0.0.1@evil.example",
        "127.0.0.1:99999",
        "127.0.0.1:",
        "127.0.0.1:8765/runs",
    ):
        assert server_mod._is_allowed_host_header(bad_host) is False, f"Should reject host: {bad_host!r}"

    assert server_mod._is_allowed_local_origin("null") is False
    assert server_mod._is_allowed_local_origin("http://127.0.0.1:8765/path") is False
    assert server_mod._is_allowed_local_origin("http://127.0.0.1:8765") is True
    parsed_hosts = server_mod._parse_allowed_hosts("quant.internal, *, bad/host, 10.0.0.5")
    assert "quant.internal" in parsed_hosts and "10.0.0.5" in parsed_hosts and "*" not in parsed_hosts

    # 1. Default loopback-protected server (no API token)
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0),
        server_mod._handler_for_config(cfg, allow_screen=True, api_token="", allowed_hosts=""),
    )
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)

        # Evil DNS-rebind Host blocked across GET, HEAD, and POST
        for method, route in (
            ("GET", "/runs"),
            ("GET", "/report?run=demo-20261207-run001"),
            ("GET", "/strategies"),
            ("GET", "/ui"),
            ("HEAD", "/runs"),
            ("POST", "/api/screen"),
        ):
            conn.request(
                method,
                route,
                body=b"{}" if method == "POST" else None,
                headers={"Host": "attacker-rebind.example.net"},
            )
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8")
            assert resp.status == 403, f"{method} {route} expected 403, got {resp.status}"
            assert resp.getheader("Vary") == "Origin"
            if method != "HEAD":
                assert json.loads(raw)["error"] == "forbidden_host"

        # Cross-origin Origin header blocked on GET and HEAD (including Origin: null)
        for bad_origin in ("https://evil.example", "null"):
            for method, route in (("GET", "/runs"), ("GET", "/report?run=demo-20261207-run001"), ("HEAD", "/strategies")):
                conn.request(method, route, headers={"Origin": bad_origin})
                resp = conn.getresponse()
                raw = resp.read().decode("utf-8")
                assert resp.status == 403
                assert resp.getheader("Access-Control-Allow-Origin") is None
                if method != "HEAD":
                    assert json.loads(raw)["error"] == "forbidden_origin"

        # Legitimate loopback GET succeeds AND redacts host-absolute filesystem paths
        conn.request("GET", "/runs", headers={"Origin": f"http://localhost:{port}"})
        r_runs = conn.getresponse()
        runs_raw = r_runs.read().decode("utf-8")
        assert r_runs.status == 200
        assert r_runs.getheader("Vary") == "Origin"
        assert r_runs.getheader("Access-Control-Allow-Origin") is None
        assert str(tmp_path) not in runs_raw
        runs_data = json.loads(runs_raw)
        assert runs_data["runs"][0]["path"] == "runs/demo-20261207-run001.json"

        conn.request("GET", "/report?run=demo-20261207-run001")
        r_rep = conn.getresponse()
        rep_raw = r_rep.read().decode("utf-8")
        assert r_rep.status == 200
        assert str(tmp_path) not in rep_raw
        rep_data = json.loads(rep_raw)
        assert rep_data["run"]["saved_path"] == "runs/demo-20261207-run001.json"

        # 404 run_not_found also leaks no host filesystem path
        conn.request("GET", "/report?run=does-not-exist-999")
        r_404 = conn.getresponse()
        raw_404 = r_404.read().decode("utf-8")
        assert r_404.status == 404
        assert str(tmp_path) not in raw_404

        # Doctor endpoints also redact local directories
        conn.request("GET", "/doctor/data-sources")
        r_doc = conn.getresponse()
        doc_raw = r_doc.read().decode("utf-8")
        assert r_doc.status == 200
        assert str(tmp_path) not in doc_raw

        conn.request("GET", "/doctor/radar")
        r_rad = conn.getresponse()
        rad_raw = r_rad.read().decode("utf-8")
        assert r_rad.status == 200
        assert str(tmp_path) not in rad_raw
        conn.close()
    finally:
        server.shutdown()
        server.server_close()

    # 2. Opt-in API token + custom allowed Host
    secret_tok = "unit-test-token-9f2a"
    server2 = ThreadingHTTPServer(
        ("127.0.0.1", 0),
        server_mod._handler_for_config(
            cfg,
            allow_screen=True,
            allowed_hosts="quant.internal",
            api_token=secret_tok,
        ),
    )
    port2 = server2.server_address[1]
    thread2 = threading.Thread(target=server2.serve_forever, daemon=True)
    thread2.start()
    try:
        conn2 = http.client.HTTPConnection("127.0.0.1", port2, timeout=5)

        # /health stays accessible for container healthchecks without token
        conn2.request("GET", "/health")
        r_h = conn2.getresponse()
        assert r_h.status == 200
        r_h.read()

        # Non-health endpoints require token
        conn2.request("GET", "/runs")
        r_unauth = conn2.getresponse()
        assert r_unauth.status == 401
        assert "Bearer" in (r_unauth.getheader("WWW-Authenticate") or "")
        assert json.loads(r_unauth.read().decode("utf-8"))["error"] == "unauthorized"

        conn2.request("GET", "/runs", headers={"Authorization": "Bearer wrong-token"})
        r_wrong = conn2.getresponse()
        assert r_wrong.status == 401
        r_wrong.read()

        # Valid Bearer token + opt-in Host header succeeds
        conn2.request(
            "GET",
            "/runs",
            headers={
                "Host": "quant.internal:8765",
                "Origin": "https://quant.internal:8765",
                "Authorization": f"Bearer {secret_tok}",
            },
        )
        r_bearer = conn2.getresponse()
        assert r_bearer.status == 200
        r_bearer.read()

        # Valid X-AlphaSift-Token header succeeds
        conn2.request("GET", "/strategies", headers={"X-AlphaSift-Token": secret_tok})
        r_hdr = conn2.getresponse()
        assert r_hdr.status == 200
        r_hdr.read()
        conn2.close()
    finally:
        server2.shutdown()
        server2.server_close()



