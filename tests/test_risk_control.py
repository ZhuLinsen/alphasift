"""Prospective pre-model control, including the complete offline ledger loop."""

from dataclasses import asdict
import json

import pandas as pd
import pytest

from alphasift import evaluate, pipeline
from alphasift.config import Config
from alphasift.models import Pick, ScreenResult
from alphasift.ranker import LLMRankingResult, rank_risk_only
from alphasift.store import load_screen_result, save_screen_result
from scripts import risk_control, track_record


def _pick(code, score=80):
    return Pick(code=code, rank=1, name="样本", price=10, screen_score=score, final_score=score)


def test_risk_only_cap_is_bounded_and_does_not_mutate_or_promote():
    pool = [_pick("000001", 85), _pick("000002", 75), _pick("000003", 20)]
    ranked, flagged, weight = rank_risk_only(
        pool,
        [
            {"code": "000001", "negative_event_flags": "监管，减持"},
            {"code": "000002", "negative_event_flags": ["其他"]},
            {"code": "000003", "negative_event_flags": ["减持"]},
        ],
        0.4,
    )
    assert weight == 0.4
    assert flagged == ["000001", "000003"]
    assert [p.final_score for p in ranked] == [75, 65, 20]
    assert [p.final_score for p in pool] == [85, 75, 20]
    assert all(p.llm_score is None for p in ranked)


def test_capture_is_pre_model_and_uses_same_sector_limits(tmp_path, monkeypatch):
    calls = []
    snap = pd.DataFrame(
        [
            dict(
                code=f"00000{i}",
                name=f"N{i}",
                price=10,
                amount=2e8,
                total_mv=1e10,
                pe_ratio=10,
                pb_ratio=1,
                change_pct=0,
                industry=sector,
                screen_score=90 - i,
            )
            for i, sector in enumerate(["银行", "银行", "电力", "化工"], 1)
        ]
    )
    config = Config(data_dir=tmp_path, llm_api_key="unit-test", llm_candidate_context_enabled=True)
    monkeypatch.setattr(pipeline, "compute_screen_scores", lambda df, cfg: df)

    def collect(df, **kwargs):
        calls.append("collect")
        return [{"code": "000001", "negative_event_flags": ["监管"], "news": "private news"}], []

    def rank(picks, *args, **kwargs):
        calls.append("rank")
        # A model may introduce further risks. These must never reach the control.
        picks[1].llm_risks = ["减持"]
        picks[-1].final_score = 100
        return LLMRankingResult(picks=picks, ranked=True)

    monkeypatch.setattr(pipeline, "collect_candidate_context", collect)
    monkeypatch.setattr(pipeline, "rank_candidates_with_metadata", rank)
    opts = dict(snapshot_df=snap, config=config, daily_enrich=False, max_output=2, allow_snapshot_refetch=False)
    ai = pipeline.screen("dual_low", record_risk_control=True, **opts)
    assert calls == ["collect", "rank"]
    control = ai.risk_control
    assert control["rules_codes"] == ["000001", "000003"]
    assert control["flagged_codes"] == ["000001"]
    assert control["context_count"] == 1 and control["candidate_count"] == 4
    assert [p["code"] for p in control["picks"]] == ["000002", "000003"]
    assert "private news" not in json.dumps(control)
    normal = pipeline.screen("dual_low", **opts)
    assert not normal.risk_control and normal.picks == ai.picks
    rules = pipeline.screen("dual_low", record_risk_control=True, use_llm=False, **opts)
    assert not rules.risk_control and [p.code for p in rules.picks] == control["rules_codes"]
    path = save_screen_result(ai, data_dir=tmp_path)
    assert load_screen_result(path, data_dir=tmp_path).risk_control == control

    def broken_control(*args):
        raise ValueError("private data")

    with monkeypatch.context() as patch:
        patch.setattr(pipeline, "_build_risk_control", broken_control)
        fallback = pipeline.screen("dual_low", record_risk_control=True, **opts)
        assert fallback.picks == ai.picks and fallback.risk_control == {}
        assert "Risk control unavailable: ValueError" in fallback.degradation
    monkeypatch.setattr(
        pipeline, "rank_candidates_with_metadata", lambda picks, *a, **kw: LLMRankingResult(picks)
    )
    assert not pipeline.screen("dual_low", record_risk_control=True, **opts).risk_control


def _control():
    return {
        "picks": [asdict(_pick("000002"))],
        "flagged_codes": ["000001"],
        "rules_codes": ["000001"],
        "context_count": 2,
        "candidate_count": 3,
        "rank_weight": 0.4,
    }


def test_control_is_independently_evaluated_without_an_extra_run(tmp_path, monkeypatch):
    dates = pd.bdate_range("2025-11-24", periods=23).strftime("%Y-%m-%d").tolist()
    data_dir = tmp_path / "data"
    for track, code in [("rules", "000001"), ("ai", "000003")]:
        run = ScreenResult(
            market="cn",
            strategy="dual_low",
            track=track,
            run_id=track,
            llm_ranked=track == "ai",
            created_at=f"{dates[0]}T18:30:00+08:00",
            picks=[_pick(code)],
            risk_control=_control() if track == "ai" else {},
        )
        save_screen_result(run, data_dir=data_dir)

    def bars(price):
        return pd.DataFrame(
            {
                "date": dates,
                "open": 10.0,
                "close": price,
                "high": 11.0,
                "low": 9.5,
                "volume": 1e6,
                "pre_close": 10.0,
            }
        )

    paths = {"000001": bars(10.1), "000002": bars(10.3), "000003": bars(10.2)}
    seen = []

    def get_paths(directory, config, codes):
        seen.append(set(codes))
        return paths

    monkeypatch.setattr(track_record, "_load_cn_pack_price_paths", get_paths)
    monkeypatch.setattr(evaluate, "_fetch_benchmark_path", lambda *a, **kw: bars(10.0))
    monkeypatch.setattr(evaluate, "fetch_daily_history", lambda *a, **kw: pytest.fail("pack should suffice"))
    payload = track_record.evaluate_markets(tmp_path, ["cn"], entry_mode="next_open")
    assert seen == [set(paths)]
    assert set(payload["runs"]) == {"rules", "ai"}
    assert payload["runs"]["ai"]["final"] and payload["risk_controls"]["ai"]["final"]
    item = payload["risk_controls"]["ai"]["windows"]["5"]["picks"]["000002"]
    assert item["entry_date"] == dates[1] and item["exit_date"] == dates[5]
    summary = track_record.build_site(tmp_path)
    assert summary["run_count"] == summary["integrity"]["runs_count"] == 2
    [row] = summary["risk_control_comparison"]
    assert "Same-day risk control" in (tmp_path / "README.md").read_text()
    day = json.loads((tmp_path / "site" / "days" / f"{dates[0]}.json").read_text())
    saved = next(r for r in day["runs"] if r["track"] == "ai")
    assert saved["risk_control"]["picks"][0]["evaluation"]["5"] == item
    w = row["windows"]["5"]
    assert w["paired_days"] == 1 and w["ai_minus_risk_control_pct"] is None
    assert w["risk_control_excess_pct"] - w["rules_excess_pct"] == pytest.approx(2)
    assert w["ai_excess_pct"] - w["risk_control_excess_pct"] == pytest.approx(-1)
    # A missing control price must retry even if the main run has been marked final.
    item["status"] = "missing"
    (tmp_path / "site" / "evaluation.json").write_text(json.dumps(payload))
    fixed = track_record.evaluate_markets(tmp_path, ["cn"], entry_mode="next_open")
    assert seen[-1] == {"000002"} and fixed["runs"] == payload["runs"]
    assert fixed["risk_controls"]["ai"]["windows"]["5"]["picks"]["000002"]["status"] == "ok"


def test_only_same_day_settled_triples_count():
    def entry(code, value):
        return {
            "windows": {
                "5": {
                    "benchmark": "CSI 300",
                    "entry_mode": "next_open",
                    "picks": {code: {"status": "ok", "excess_return_pct": value}},
                }
            }
        }

    runs, evaluations, controls = [], {}, {}
    for i in range(14):
        date = f"2026-12-{i + 1:02d}"
        run = dict(market="cn", strategy="dual_low", strategy_version="v1", date=date)
        runs += [
            dict(**run, run_id=f"r{i}", track="rules", picks=[{"code": "000001"}]),
            dict(**run, run_id=f"a{i}", track="ai", picks=[{"code": "000003"}], risk_control=_control()),
        ]
        evaluations[f"r{i}"] = entry("000001", i)
        controls[f"a{i}"] = entry("000002", i + 1)
        evaluations[f"a{i}"] = entry("000003", i + 3)
    controls["a10"]["windows"]["5"]["picks"]["000002"]["status"] = "pending"
    controls["a11"]["windows"]["5"]["entry_mode"] = "close"
    runs[-3]["risk_control"]["rules_codes"] = ["000004"]
    runs[-1].pop("risk_control")
    [row] = risk_control.compare_controls(runs, evaluations, controls, [5], 10)
    w = row["windows"]["5"]
    assert row["control_days"] == 13 and w["paired_days"] == 10
    assert w["rules_excess_pct"] == 4.5
    assert w["risk_control_minus_rules_pct"] == 1
    assert w["ai_minus_risk_control_pct"] == 2
    controls["a9"]["windows"]["5"]["picks"]["000002"]["excess_return_pct"] = None
    [row] = risk_control.compare_controls(runs, evaluations, controls, [5], 10)
    assert row["windows"]["5"]["paired_days"] == 9
    assert row["windows"]["5"]["ai_minus_risk_control_pct"] is None


def test_read_control_rejects_invalid_and_omits_unneeded_fields():
    control = _control()
    assert "dsa_context" not in risk_control.read_control(control)["picks"][0]
    assert not risk_control.read_control({**control, "flagged_codes": ["not-a-code"]})
    assert not risk_control.read_control({**control, "context_count": 0})
    assert not risk_control.read_control({**control, "picks": control["picks"] * 2})
    control["picks"][0]["price"] = float("nan")
    assert not risk_control.read_control(control)
