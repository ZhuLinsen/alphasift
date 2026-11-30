import json
import sys

from alphasift.cli import main
from alphasift.models import EvaluationResult, Pick, PickEvaluation, ScreenResult
from alphasift.report import (
    build_run_report_payload,
    render_run_report_markdown,
    write_run_report,
)
from alphasift.store import save_screen_result


def _sample_run() -> ScreenResult:
    return ScreenResult(
        strategy="low_volatility_quality",
        market="cn",
        strategy_version="1.0",
        strategy_category="quality",
        snapshot_count=3000,
        after_filter_count=12,
        run_id="run_report",
        llm_ranked=True,
        llm_coverage=0.8,
        degradation=["Daily K-line source health: tushare missing token"],
        snapshot_source="sina",
        source_errors=["akshare: timeout"],
        post_analyzers=["scorecard"],
        daily_enriched=True,
        daily_enrich_count=12,
        created_at="2026-07-01T09:30:00",
        picks=[
            Pick(
                rank=1,
                code="000001",
                name="平安银行",
                final_score=82.34567,
                screen_score=80.0,
                ranking_reason="低波动质量较好",
                price=10.5,
                industry="银行",
                concepts="金融",
                board_heat_score=62.5,
                daily_quality_score=91.2,
                daily_quality_flags="ok",
                daily_source="tencent",
                risk_level="medium",
                risk_flags=["valuation_watch"],
                portfolio_flags=["sector_cap"],
                post_analysis_tags=["value_quality"],
            )
        ],
    )


def test_build_run_report_payload_and_markdown():
    evaluation = EvaluationResult(
        run_id="run_report",
        strategy="low_volatility_quality",
        market="cn",
        created_at="2026-07-01T09:30:00",
        evaluated_at="2026-07-02T09:30:00",
        elapsed_days=1,
        snapshot_source="sina",
        average_return_pct=2.5,
        median_return_pct=2.5,
        win_rate=100.0,
        picks=[
            PickEvaluation(
                rank=1,
                code="000001",
                name="平安银行",
                entry_price=10.0,
                current_price=10.25,
                return_pct=2.5,
                status="ok",
                shape_status="follow_through",
                max_drawdown_pct=-1.0,
                max_runup_pct=3.0,
            )
        ],
    )

    payload = build_run_report_payload(_sample_run(), evaluation=evaluation, max_picks=5)
    markdown = render_run_report_markdown(payload)

    assert payload["schema_version"] == 1
    assert payload["object"] == "RunReport"
    assert payload["run"]["strategy"] == "low_volatility_quality"
    assert payload["source_health"]["snapshot_source"] == "sina"
    assert payload["top_picks"][0]["final_score"] == 82.3457
    assert payload["evaluation"]["average_return_pct"] == 2.5
    assert "# AlphaSift Run Report" in markdown
    assert "low_volatility_quality" in markdown
    assert "valuation_watch" in markdown
    assert "## Evaluation" in markdown


def test_write_run_report_markdown_and_json(tmp_path):
    payload = build_run_report_payload(_sample_run(), max_picks=1)
    markdown_path = tmp_path / "report.md"
    json_path = tmp_path / "report.json"

    write_run_report(markdown_path, payload)
    write_run_report(json_path, payload, json_output=True)

    assert markdown_path.read_text(encoding="utf-8").startswith("# AlphaSift Run Report")
    saved = json.loads(json_path.read_text(encoding="utf-8"))
    assert saved["run"]["run_id"] == "run_report"


def test_cli_report_outputs_json_from_saved_run(monkeypatch, tmp_path, capsys):
    save_screen_result(_sample_run(), data_dir=tmp_path)
    monkeypatch.setenv("ALPHASIFT_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(sys, "argv", ["alphasift", "report", "run_report", "--json"])

    main()

    payload = json.loads(capsys.readouterr().out)
    assert payload["object"] == "RunReport"
    assert payload["run"]["run_id"] == "run_report"
    assert payload["top_picks"][0]["code"] == "000001"


def test_cli_report_writes_markdown(monkeypatch, tmp_path):
    save_screen_result(_sample_run(), data_dir=tmp_path)
    output = tmp_path / "report.md"
    monkeypatch.setenv("ALPHASIFT_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(
        sys,
        "argv",
        ["alphasift", "report", "run_report", "--output", str(output)],
    )

    main()

    text = output.read_text(encoding="utf-8")
    assert "# AlphaSift Run Report" in text
    assert "平安银行" in text


def test_cli_report_unknown_run_errors(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("ALPHASIFT_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(sys, "argv", ["alphasift", "report", "missing_run", "--json"])

    try:
        main()
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("report should exit for missing run")

    assert "Saved run not found: missing_run" in capsys.readouterr().err


def test_report_payload_to_json_and_write_sanitize_nonfinite_and_dates(tmp_path):
    from datetime import date
    from alphasift.report import report_payload_to_json

    payload = {
        "object": "RunReport",
        "nan_score": float("nan"),
        "inf_ret": float("inf"),
        "trade_date": date(2026, 11, 25),
        "path": tmp_path / "run.json",
    }

    def _reject_constant(token):
        raise AssertionError(f"Non-RFC-8259 JSON constant emitted: {token}")

    raw_inline = report_payload_to_json(payload)
    parsed_inline = json.loads(raw_inline, parse_constant=_reject_constant)
    assert parsed_inline == {
        "object": "RunReport",
        "nan_score": None,
        "inf_ret": None,
        "trade_date": "2026-11-25",
        "path": str(tmp_path / "run.json"),
    }

    out_path = tmp_path / "strict_report.json"
    write_run_report(out_path, payload, json_output=True)
    parsed_file = json.loads(out_path.read_text(encoding="utf-8"), parse_constant=_reject_constant)
    assert parsed_file == parsed_inline


def test_build_run_report_payload_and_markdown_scrubs_nonfinite_and_bool():
    run = _sample_run()
    run.llm_coverage = float("nan")
    run.picks[0].final_score = float("inf")
    run.picks[0].price = float("nan")

    evaluation = EvaluationResult(
        run_id="run_report",
        strategy="low_volatility_quality",
        market="cn",
        created_at="2026-07-01T09:30:00",
        evaluated_at="2026-07-02T09:30:00",
        elapsed_days=1,
        snapshot_source="sina",
        average_return_pct=float("nan"),
        median_return_pct=float("-inf"),
        win_rate=True,  # type: ignore[arg-type]
        untradable_share_pct=float("inf"),
        picks=[
            PickEvaluation(
                rank=1,
                code="000001",
                name="平安银行",
                entry_price=10.0,
                current_price=10.25,
                return_pct=float("nan"),
                status="ok",
                max_drawdown_pct=float("-inf"),
                max_runup_pct=3.0,
            )
        ],
    )

    payload = build_run_report_payload(run, evaluation=evaluation, max_picks=5)
    assert payload["run"]["llm_coverage"] is None
    assert payload["top_picks"][0]["final_score"] is None
    assert payload["top_picks"][0]["price"] is None
    cards = {c["label"]: c for c in payload["summary_cards"]}
    assert cards["Average Return %"] == {"label": "Average Return %", "value": None, "status": "unknown"}
    assert cards["Win Rate %"] == {"label": "Win Rate %", "value": None, "status": "unknown"}
    eval_out = payload["evaluation"]
    assert eval_out["average_return_pct"] is None
    assert eval_out["median_return_pct"] is None
    assert eval_out["win_rate"] is None
    assert eval_out["untradable_share_pct"] is None
    assert eval_out["picks"][0]["return_pct"] is None
    assert eval_out["picks"][0]["max_drawdown_pct"] is None
    assert eval_out["picks"][0]["max_runup_pct"] == 3.0

    markdown = render_run_report_markdown(payload)
    assert "- average_return_pct: -" in markdown
    assert "nan" not in markdown.lower()
    assert "inf" not in markdown.lower()

    # Non-finite/bool/string counts and ranks must sort deterministically and emit strict JSON
    run.snapshot_count = float("nan")  # type: ignore[assignment]
    run.after_filter_count = True  # type: ignore[assignment]
    run.daily_enrich_count = float("inf")  # type: ignore[assignment]
    run.picks.append(
        Pick(
            rank=float("nan"),  # type: ignore[arg-type]
            code="600000",
            name="浦发银行",
            final_score=75.0,
            screen_score=75.0,
        )
    )
    run.picks[0].rank = "bad"  # type: ignore[assignment]
    evaluation.elapsed_days = float("nan")  # type: ignore[arg-type]
    evaluation.horizon_days = True  # type: ignore[arg-type]
    evaluation.pending_count = float("inf")  # type: ignore[assignment]
    evaluation.untradable_count = float("nan")  # type: ignore[assignment]
    evaluation.picks.append(
        PickEvaluation(rank="bad", code="600000", name="浦发银行", entry_price=10.0, return_pct=1.0)  # type: ignore[arg-type]
    )
    evaluation.picks[0].rank = float("nan")  # type: ignore[arg-type]

    payload_bad = build_run_report_payload(run, evaluation=evaluation, max_picks=5)
    assert payload_bad["run"]["snapshot_count"] == 0
    assert payload_bad["run"]["after_filter_count"] == 0
    assert payload_bad["source_health"]["daily_enrich_count"] == 0
    assert payload_bad["top_picks"][0]["rank"] is None
    assert payload_bad["evaluation"]["elapsed_days"] is None
    assert payload_bad["evaluation"]["horizon_days"] is None
    assert payload_bad["evaluation"]["pending_count"] == 0
    assert payload_bad["evaluation"]["untradable_count"] == 0
    json.dumps(payload_bad, allow_nan=False)


def test_report_guards_malformed_containers_bare_strings_and_markdown_sanitization():
    run = _sample_run()
    run.source_errors = ["line1\r\nline2|pipe"]
    run.degradation = None  # type: ignore[assignment]
    run.post_analyzers = "scorecard"  # type: ignore[assignment]
    run.portfolio_topic_exposure = None  # type: ignore[assignment]
    run.replacement_candidates = None  # type: ignore[assignment]
    run.picks[0].risk_flags = "high_vol"  # type: ignore[assignment]
    run.picks[0].post_analysis_status = None  # type: ignore[assignment]
    run.picks[0].post_analysis_summaries = None  # type: ignore[assignment]

    evaluation = EvaluationResult(
        run_id="run_report",
        strategy="low_volatility_quality",
        market="cn",
        created_at="2026-07-01T09:30:00",
        evaluated_at="2026-07-02T09:30:00",
        elapsed_days=1,
        snapshot_source="sina",
        average_return_pct=1.5,
        median_return_pct=1.5,
        win_rate=100.0,
        missing_codes="000001",  # type: ignore[arg-type]
        degradation=None,  # type: ignore[arg-type]
        entry_mode="next_open",
        horizon_days=5,
        picks=[
            PickEvaluation(
                rank=1,
                code="000001",
                name="平安银行",
                entry_price=10.0,
                return_pct=1.5,
                tradability_flags="limit_up",  # type: ignore[arg-type]
            )
        ],
    )

    payload = build_run_report_payload(run, evaluation=evaluation, max_picks=5)
    assert payload["run"]["post_analyzers"] == ["scorecard"]
    assert payload["source_health"]["degradation"] == []
    assert payload["source_health"]["portfolio_topic_exposure"] == {}
    assert payload["source_health"]["replacement_candidates"] == []
    assert payload["top_picks"][0]["risk_flags"] == ["high_vol"]
    assert payload["top_picks"][0]["post_analysis_status"] == {}
    assert payload["evaluation"]["missing_count"] == 1
    assert payload["evaluation"]["missing_codes"] == ["000001"]
    assert payload["evaluation"]["picks"][0]["tradability_flags"] == ["limit_up"]

    payload["evaluation"]["average_return_pct"] = float("nan")
    payload["top_picks"][0]["final_score"] = float("inf")
    md = render_run_report_markdown(payload)
    assert "line1 line2\\|pipe" in md
    assert "- average_return_pct: -" in md
    assert "nan" not in md.lower()
    assert "inf" not in md.lower()


def test_report_guards_string_bool_flags_non_dict_entries_and_invalid_horizon_markdown():
    run = _sample_run()
    run.llm_ranked = "false"  # type: ignore[assignment]
    run.daily_enriched = "0"  # type: ignore[assignment]

    payload = build_run_report_payload(run, max_picks=5)
    assert payload["run"]["llm_ranked"] is False
    assert payload["source_health"]["daily_enriched"] is False
    cards = {c["label"]: c for c in payload["summary_cards"]}
    assert cards["LLM Ranked"] == {"label": "LLM Ranked", "value": False, "status": "skipped"}
    assert cards["Daily Enriched"] == {"label": "Daily Enriched", "value": False, "status": "skipped"}

    md = render_run_report_markdown({
        "run": "bad-not-dict",
        "summary_cards": ["bad-card", {"label": "OK", "value": 1, "status": "ok"}],
        "source_health": "bad-not-dict",
        "top_picks": ["bad-pick"],
        "evaluation": {
            "horizon_days": float("nan"),
            "entry_mode": "next_open",
            "picks": ["bad-eval-pick"],
        },
    })
    assert "| OK | 1 | ok |" in md
    assert "T+nan" not in md
    assert "T+True" not in md

