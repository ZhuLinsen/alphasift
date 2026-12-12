# -*- coding: utf-8 -*-
"""Tests for P2-2 track-record dual tracks (rules vs AI) and CN pattern board."""

from __future__ import annotations

import dataclasses
import importlib.util
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from alphasift.models import Pick, ScreenResult
from alphasift.pack import DailyPack, FIELDS, save_pack

_SPEC = importlib.util.spec_from_file_location(
    "track_record_p2",
    Path(__file__).resolve().parents[1] / "scripts" / "track_record.py",
)
assert _SPEC is not None and _SPEC.loader is not None
track_record = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = track_record
_SPEC.loader.exec_module(track_record)


def _save_small_pack(pack_dir: Path, trade_date: str) -> None:
    n_days = 65
    dates = [d.strftime("%Y-%m-%d") for d in pd.bdate_range(end=trade_date, periods=n_days)]
    codes = ["000001", "600519"]
    matrices = {field: np.full((n_days, 2), np.nan, dtype=np.float32) for field in FIELDS}
    for j in range(2):
        for t in range(n_days):
            px = 10.0 + 0.05 * t
            matrices["open"][t, j] = px
            matrices["high"][t, j] = px + 0.1
            matrices["low"][t, j] = px - 0.1
            matrices["close"][t, j] = px + 0.04
            matrices["pre_close"][t, j] = px
            matrices["volume"][t, j] = 10_000_000.0
            matrices["amount"][t, j] = 100_000_000.0
    meta = pd.DataFrame([
        {
            "code": c,
            "name": f"样本{c}",
            "industry": "半导体",
            "pe_ratio": 20.0,
            "pb_ratio": 2.0,
            "total_mv": 1e10,
            "circ_mv": 8e9,
            "list_date": "2018-01-01",
            "is_st": False,
        }
        for c in codes
    ])
    save_pack(
        pack_dir,
        DailyPack(
            dates=np.asarray(dates, dtype=str),
            codes=np.asarray(codes, dtype=str),
            matrices=matrices,
            meta=meta,
            sources=("test",),
        ),
    )


def test_fork_without_llm_key_runs_rules_only(tmp_path: Path, monkeypatch) -> None:
    import alphasift.config as config_mod
    import alphasift.pipeline as pipeline_mod

    monkeypatch.setattr(track_record, "_now", lambda: "2026-11-19T10:30:00+00:00")
    monkeypatch.setattr(track_record, "strategies_for", lambda m: ["dual_low"] if m == "cn" else [])
    orig_from_env = config_mod.Config.from_env
    monkeypatch.setattr(
        config_mod.Config,
        "from_env",
        staticmethod(lambda: dataclasses.replace(orig_from_env(), llm_api_key="", llm_channels=[])),
    )

    snap = pd.DataFrame([{"code": "000001", "name": "平安", "price": 10.0}])
    snap.attrs.update(market="cn", quote_date="2026-11-19", snapshot_source="sina")
    monkeypatch.setattr(track_record, "_fetch_market_snapshot", lambda m, s, c: snap)

    calls: list[bool] = []

    def fake_screen(strategy, *, market, use_llm, **kwargs):
        calls.append(bool(use_llm))
        assert not use_llm
        return ScreenResult(
            strategy=strategy,
            market=market,
            run_id="r_rules_only",
            track="rules",
            llm_ranked=False,
            created_at="2026-11-19T10:30:00+00:00",
            picks=[Pick(rank=1, code="000001", name="平安", final_score=80.0, screen_score=80.0, price=10.0)],
        )

    monkeypatch.setattr(pipeline_mod, "screen", fake_screen)
    rc = track_record.main(["screen", "--track", str(tmp_path), "--session", "asia", "--markets", "cn"])
    assert rc == 0
    assert calls == [False]
    saved = list((tmp_path / "data" / "runs").glob("*.json"))
    assert len(saved) == 1
    assert json.loads(saved[0].read_text(encoding="utf-8"))["track"] == "rules"


def test_ai_track_isolation_timeout_resilience_and_pattern_board(tmp_path: Path, monkeypatch) -> None:
    import alphasift.config as config_mod
    import alphasift.pipeline as pipeline_mod

    monkeypatch.setattr(track_record, "_now", lambda: "2026-11-19T10:30:00+00:00")
    monkeypatch.setattr(
        track_record,
        "strategies_for",
        lambda m: ["dual_low", "balanced_alpha"] if m == "cn" else [],
    )
    orig_from_env = config_mod.Config.from_env
    placeholder_cred = "unit-test-placeholder"
    monkeypatch.setattr(
        config_mod.Config,
        "from_env",
        staticmethod(lambda: dataclasses.replace(orig_from_env(), llm_api_key=placeholder_cred)),
    )

    pack_dir = tmp_path / "cn_pack"
    _save_small_pack(pack_dir, "2026-11-19")

    snap = pd.DataFrame([{"code": "000001", "name": "平安", "price": 10.0}])
    snap.attrs.update(market="cn", quote_date="2026-11-19", snapshot_source="sina")
    monkeypatch.setattr(track_record, "_fetch_market_snapshot", lambda m, s, c: snap)

    monkeypatch.setenv("LLM_CANDIDATE_CONTEXT_ENABLED", "true")

    # AI fails on balanced_alpha (llm_ranked=False / timeout), succeeds on dual_low.
    def fake_screen(strategy, *, market, use_llm, **kwargs):
        assert bool(kwargs.get("record_risk_control")) == use_llm
        if use_llm and strategy == "balanced_alpha":
            raise TimeoutError("llm timeout")
        if use_llm:
            assert kwargs["candidate_context_trade_date"] == "2026-11-19"
            return ScreenResult(
                strategy=strategy,
                market=market,
                run_id=f"{strategy}_same_base_id",
                llm_ranked=True,
                created_at="2026-11-19T10:30:00+00:00",
                picks=[Pick(rank=1, code="600519", name="茅台", final_score=91.0, screen_score=85.0, price=1500.0)],
            )
        return ScreenResult(
            strategy=strategy,
            market=market,
            run_id=f"{strategy}_same_base_id",
            llm_ranked=False,
            created_at="2026-11-19T10:30:00+00:00",
            picks=[Pick(rank=1, code="000001", name="平安", final_score=85.0, screen_score=85.0, price=10.0)],
        )

    monkeypatch.setattr(pipeline_mod, "screen", fake_screen)

    rc = track_record.main([
        "screen", "--track", str(tmp_path), "--session", "asia", "--markets", "cn", "--pack-dir", str(pack_dir),
    ])
    assert rc == 0

    runs = track_record.load_runs(tmp_path)
    tracks_by_strat = {(r["strategy"], r["track"]): r["run_id"] for r in runs}
    assert tracks_by_strat == {
        ("dual_low", "rules"): "dual_low_same_base_id",
        ("dual_low", "ai"): "dual_low_same_base_id-ai",
        ("balanced_alpha", "rules"): "balanced_alpha_same_base_id",
    }
    assert (tmp_path / "data" / "patterns" / "2026-11-19.json").is_file()

    # Evaluate and build site -> check scorecard, track_comparison, and site/patterns.json
    site_dir = tmp_path / "site"
    site_dir.mkdir(exist_ok=True)
    eval_data = {
        "runs": {
            "dual_low_same_base_id": {"final": True, "windows": {"5": {"picks": {
                "000001": {"status": "ok", "return_pct": 2.0, "excess_return_pct": 1.0},
            }}}},
            "dual_low_same_base_id-ai": {"final": True, "windows": {"5": {"picks": {
                "600519": {"status": "ok", "return_pct": 5.0, "excess_return_pct": 4.0},
            }}}},
        }
    }
    (site_dir / "evaluation.json").write_text(json.dumps(eval_data), encoding="utf-8")
    summary = track_record.build_site(tmp_path)

    assert len(summary["track_comparison"]) == 1
    cmp_row = summary["track_comparison"][0]
    assert cmp_row["strategy"] == "dual_low"
    assert cmp_row["common_days"] == 1
    assert cmp_row["windows"]["5"]["paired_days"] == 1
    assert cmp_row["windows"]["5"]["sample_sufficient"] is False
    assert cmp_row["windows"]["5"]["ai_minus_rules_pct"] is None
    assert "配对" in (cmp_row["windows"]["5"]["delta_hidden_reason"] or "")
    assert "2026-11-19" not in str(summary["trend"].get("cn", {}).get("5", {}).get("dual_low", [])) or all(
        row["track"] != "ai" for row in summary["scorecard"] if row["strategy"] == "dual_low" and "dual_low_same_base_id-ai" in str(summary["trend"])
    )
    assert "dual_low" in summary["trend"].get("cn", {}).get("5", {})
    assert "dual_low" in summary["trend_ai"].get("cn", {}).get("5", {})
    assert summary["trend"]["cn"]["5"]["dual_low"] == [["2026-11-19", 1.0, 1]]
    assert summary["trend_ai"]["cn"]["5"]["dual_low"] == [["2026-11-19", 4.0, 1]]
    assert (site_dir / "patterns.json").is_file()
    assert summary["pattern_board"]["latest"]["trade_date"] == "2026-11-19"


def test_evaluate_markets_switchover_cn_pack_raw_limit_and_paired_ai_comparison(
    tmp_path: Path, monkeypatch
) -> None:
    import pytest

    import alphasift.evaluate as eval_mod
    from alphasift.store import save_screen_result

    dates = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2026-10-01", periods=30)]
    codes = ["000001", "000002"]
    mats = {field: np.full((30, 2), np.nan, dtype=np.float32) for field in FIELDS}
    for t in range(30):
        # 000001 normal daily climb
        px1 = 10.0 + 0.1 * t
        mats["open"][t, 0] = px1
        mats["high"][t, 0] = px1 + 0.15
        mats["low"][t, 0] = px1 - 0.1
        mats["close"][t, 0] = px1 + 0.05
        mats["pre_close"][t, 0] = px1 if t == 0 else mats["close"][t - 1, 0]
        mats["volume"][t, 0] = 10_000_000.0
        mats["amount"][t, 0] = 100_000_000.0

        # 000002 hits exact 1-price limit-up on index 20 (switchover day+1)
        if t < 20:
            p2 = 10.0
        elif t == 20:
            p2 = 11.0  # 10.0 * 1.10 exact 1-price LU!
        else:
            p2 = 11.0
        mats["open"][t, 1] = p2
        mats["high"][t, 1] = p2
        mats["low"][t, 1] = p2
        mats["close"][t, 1] = p2
        mats["pre_close"][t, 1] = 10.0 if t <= 20 else 11.0
        mats["volume"][t, 1] = 5_000_000.0
        mats["amount"][t, 1] = 55_000_000.0

    pack_dir = tmp_path / "cn_pack"
    save_pack(
        pack_dir,
        DailyPack(
            dates=np.asarray(dates, dtype=str),
            codes=np.asarray(codes, dtype=str),
            matrices=mats,
            meta=pd.DataFrame([
                {"code": c, "name": f"N{c}", "industry": "银行", "is_st": False}
                for c in codes
            ]),
            sources=("test",),
        ),
    )

    pre_day = dates[4]
    switch_day = dates[19]
    save_screen_result(
        ScreenResult(
            strategy="dual_low",
            market="cn",
            run_id="r_pre_close",
            track="rules",
            created_at=f"{pre_day}T18:30:00+08:00",
            picks=[Pick(rank=1, code="000001", name="N1", final_score=80.0, screen_score=80.0, price=10.5)],
        ),
        data_dir=tmp_path / "data",
    )
    save_screen_result(
        ScreenResult(
            strategy="dual_low",
            market="cn",
            run_id="r_post_next_open",
            track="rules",
            created_at=f"{switch_day}T18:30:00+08:00",
            picks=[
                Pick(rank=1, code="000001", name="N1", final_score=82.0, screen_score=82.0, price=11.9),
                Pick(rank=2, code="000002", name="N2", final_score=81.0, screen_score=81.0, price=10.0),
            ],
        ),
        data_dir=tmp_path / "data",
    )

    monkeypatch.setattr(
        eval_mod,
        "fetch_daily_history",
        lambda *a, **kw: pytest.fail("CN pack evaluation should not fetch daily history over network"),
    )
    bench_df = pd.DataFrame({"date": dates, "open": [3000.0] * len(dates), "close": [3000.0] * len(dates)})
    monkeypatch.setattr(eval_mod, "_fetch_benchmark_path", lambda market, lookback_days=250: bench_df)

    payload = track_record.evaluate_markets(
        tmp_path, ["cn"], pack_dir=pack_dir, entry_mode="auto", next_open_from=switch_day
    )
    assert payload["entry_mode_switch_date"] == switch_day
    assert payload["runs"]["r_pre_close"]["windows"]["5"]["entry_mode"] == "close"
    w5_post = payload["runs"]["r_post_next_open"]["windows"]["5"]
    assert w5_post["entry_mode"] == "next_open"
    assert w5_post["picks"]["000001"]["status"] == "ok"
    assert w5_post["picks"]["000002"]["status"] == "untradable_limit_up"
    assert w5_post["untradable"] == 1

    # Paired AI comparison with >=10 common signal days vs 1 missing AI day after first_ai_date
    runs_list = []
    eval_map = {}
    cmp_dates = [f"2026-10-{d:02d}" for d in range(1, 13)]
    for i, d in enumerate(cmp_dates):
        rid_r = f"cmp_r_{i}"
        runs_list.append({
            "market": "cn", "strategy": "balanced_alpha", "track": "rules",
            "run_id": rid_r, "date": d,
            "picks": [
                {"code": "000001", "name": "平安银行"},
                {"code": "000002", "name": "万科A"},
            ],
        })
        dropped_ret = -3.0 if i == 2 else (2.5 if i == 3 else 0.0)
        eval_map[rid_r] = {"windows": {"5": {
            "entry_mode": "next_open",
            "picks": {
                "000001": {"status": "ok", "return_pct": 1.0, "excess_return_pct": 1.0},
                "000002": {"status": "ok", "return_pct": dropped_ret, "excess_return_pct": dropped_ret},
            },
        }}}
        if i == 11:
            continue  # 1 missing AI day out of 12 -> 1/12 = 8.3%
        rid_a = f"cmp_a_{i}"
        runs_list.append({
            "market": "cn", "strategy": "balanced_alpha", "track": "ai",
            "run_id": rid_a, "date": d,
            "picks": [
                {"code": "000001", "name": "平安银行"},
                {"code": "000003", "name": "国农科技"},
            ],
        })
        ai_ret = -1.5 if i == 4 else 4.0
        eval_map[rid_a] = {"windows": {"5": {
            "entry_mode": "next_open",
            "picks": {
                "000001": {"status": "ok", "return_pct": 1.0, "excess_return_pct": 1.0},
                "000003": {"status": "ok", "return_pct": ai_ret, "excess_return_pct": ai_ret},
            },
        }}}

    [cmp] = track_record.track_comparison(runs_list, eval_map)
    assert cmp["common_days"] == 11
    assert cmp["ai_missing_days"] == 1
    assert cmp["ai_missing_rate_pct"] == 8.3
    assert cmp["avg_pick_overlap_pct"] == pytest.approx(33.3, abs=0.1)
    w5_cmp = cmp["windows"]["5"]
    assert w5_cmp["paired_days"] == 11
    assert w5_cmp["sample_sufficient"] is True
    assert w5_cmp["ai_minus_rules_pct"] > 0
    cases = w5_cmp["ai_case_studies"]
    assert cases["best_ai_adds"][0]["code"] == "000003"
    assert cases["best_ai_adds"][0]["name"] == "国农科技"
    assert cases["worst_ai_adds"][0]["excess_return_pct"] == -1.5
    assert cases["best_ai_avoids"][0]["code"] == "000002"
    assert cases["best_ai_avoids"][0]["excess_return_pct"] == -3.0
    assert cases["missed_by_ai"][0]["excess_return_pct"] == 2.5


def test_track_record_page_html_js_syntax_and_drilldown_hooks(tmp_path: Path) -> None:
    import re
    import shutil
    import subprocess

    page_path = Path(__file__).resolve().parents[1] / "scripts" / "track_record_page.html"
    html = page_path.read_text(encoding="utf-8")
    for token in (
        "drillDownStrategy",
        "strat-drill-btn",
        "explorer-clear-btn",
        "sc_drill_title",
        "clear_filter",
        "wf-cli-btn",
        "copyPlainText",
        "wf_cli_copied",
        "renderJointCliCell",
        "purged_by_exit_date",
        "wf_unverified_note",
        "wf_purged_summary",
        "wf_tip_purged",
    ):
        assert token in html, f"missing hook {token}"

    scripts = re.findall(r"<script(?![^>]*src=)[^>]*>(.*?)</script>", html, flags=re.DOTALL)
    assert scripts
    node = shutil.which("node")
    if node is not None:
        js_file = tmp_path / "track_record_page.js"
        js_file.write_text(scripts[-1], encoding="utf-8")
        proc = subprocess.run([node, "--check", str(js_file)], capture_output=True, text=True, check=False)
        assert proc.returncode == 0, proc.stderr


def test_track_record_builders_scrub_nonfinite_and_bool() -> None:
    import json
    from scripts.track_record import _mean, _pct, _rate, _round, render_atom_feed, track_comparison

    assert _round(float("inf")) is None
    assert _round(float("-inf")) is None
    assert _round(float("nan")) is None
    assert _round(True) is None
    assert _round(1.23456, 2) == 1.23

    assert _mean([float("inf"), True, float("nan"), 2.0, 4.0]) == 3.0
    assert _mean([float("nan"), True]) is None

    assert _pct(float("inf")) == "–"
    assert _pct(True) == "–"  # type: ignore[arg-type]
    assert _rate(float("nan")) == "–"
    assert _rate(False) == "–"  # type: ignore[arg-type]

    runs = [
        {
            "run_id": "r1",
            "date": "2026-11-26",
            "market": "cn",
            "strategy": "dual_low",
            "track": "rules",
            "picks": [{"code": "000001", "name": "平安"}, {"code": "000002", "name": "万科"}],
        },
        {
            "run_id": "a1",
            "date": "2026-11-26",
            "market": "cn",
            "strategy": "dual_low",
            "track": "ai",
            "picks": [{"code": "000001", "name": "平安"}, {"code": "600000", "name": "浦发"}],
        },
    ]
    evaluation = {
        "r1": {
            "windows": {
                "5": {
                    "picks": {
                        "000001": {"status": "ok", "return_pct": 1.0, "excess_return_pct": 0.5},
                        "000002": {"status": "ok", "return_pct": float("nan"), "excess_return_pct": float("inf")},
                    },
                },
            },
        },
        "a1": {
            "windows": {
                "5": {
                    "picks": {
                        "000001": {"status": "ok", "return_pct": 2.0, "excess_return_pct": 1.2},
                        "600000": {"status": "ok", "return_pct": True, "excess_return_pct": True},
                    },
                },
            },
        },
    }
    cmp_out = track_comparison(runs, evaluation, min_paired_days=1)
    assert len(cmp_out) == 1
    assert cmp_out[0]["windows"]["5"]["ai_minus_rules_pct"] == 0.7
    json.dumps(cmp_out, allow_nan=False)

    summary = {
        "generated_at": "2026-11-26T22:00:00Z",
        "strategy_names": {"dual_low": "双低", "bad": "无效"},
        "scorecard": [
            {"market": "cn", "strategy": "bad", "windows": {"5": {"average_excess_return_pct": float("nan"), "beat_rate": float("nan"), "evaluated": True}}},
            {"market": "cn", "strategy": "dual_low", "windows": {"5": {"average_excess_return_pct": 1.25, "beat_rate": 0.6, "evaluated": 12}}},
        ],
        "days": [
            {"date": "2026-11-26", "runs": True},
            {"date": "2026-11-25", "runs": float("nan")},
        ],
    }
    feed_xml = render_atom_feed(summary, max_entries=True)  # type: ignore[arg-type]
    assert "+1.25% excess" in feed_xml
    assert "0 runs" in feed_xml
    assert "True" not in feed_xml
    assert "nan" not in feed_xml.lower() and "inf" not in feed_xml.lower()


def test_track_record_page_js_helpers_scrub_nonfinite_and_bool() -> None:
    import pytest
    import re
    import shutil
    import subprocess

    node = shutil.which("node")
    if node is None:
        pytest.skip("node not installed")

    page_path = Path(__file__).resolve().parents[1] / "scripts" / "track_record_page.html"
    html = page_path.read_text(encoding="utf-8")
    scripts = re.findall(r"<script(?![^>]*src=)[^>]*>(.*?)</script>", html, flags=re.DOTALL)
    assert scripts
    js_src = scripts[-1]

    # Extract pure helper definitions from the page script and verify behavior under Node.
    harness = """
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const src = fs.readFileSync(0, "utf8");
const start = src.indexOf("function finiteNum");
const end = src.indexOf("function syncThemeBtn");
assert(start !== -1 && end > start);
const kStart = src.indexOf("function renderMiniKline");
const kEnd = src.indexOf("function renderMetaAndKpis");
assert(kStart !== -1 && kEnd > kStart);
const ctx = {
  DIST_BUCKETS: [
    { key: "le_neg7", label: "<=-7%", tone: "down" },
    { key: "pos0_3", label: "0~3%", tone: "up" },
  ],
  t: (k) => k,
  esc: (s) => String(s),
};
const api = vm.runInNewContext(
  src.slice(start, end) + "\\n" + src.slice(kStart, kEnd) +
  "\\n;({ finiteNum, nonNegInt, pct, rate, sharePct, num, renderMiniKline, renderHitSparkline, renderReturnDistSvg });",
  ctx
);
for (const bad of [null, undefined, "", true, false, NaN, Infinity, -Infinity, "Infinity", "NaN"]) {
  assert.strictEqual(api.finiteNum(bad), null);
  assert.strictEqual(api.pct(bad), '<span class="dim">–</span>');
  assert.strictEqual(api.rate(bad), '<span class="dim">–</span>');
  assert.strictEqual(api.sharePct(bad), '<span class="dim">–</span>');
  assert.strictEqual(api.num(bad), '<span class="dim">–</span>');
}
assert.strictEqual(api.nonNegInt(true), 0);
assert.strictEqual(api.nonNegInt(-5), 0);
assert.strictEqual(api.nonNegInt(3.9), 3);
const kline = api.renderMiniKline([[10, NaN, 9.8, 10.1], [10.1, 10.5, 9.9, 10.4]], true);
assert(!kline.includes("NaN") && !kline.includes("Infinity") && kline.includes("<svg"));
const klineAllBad = api.renderMiniKline([[10, null, 9.8, 10.1]], 0);
assert.strictEqual(klineAllBad, '<span class="dim">–</span>');
const spark = api.renderHitSparkline([{ counts_by_pattern: { p1: Infinity } }, { counts_by_pattern: { p1: true } }], "p1");
assert(!spark.includes("NaN") && !spark.includes("Infinity"));
const distSvg = api.renderReturnDistSvg({ le_neg7: true, pos0_3: Infinity });
assert(!distSvg.includes("NaN") && !distSvg.includes("Infinity") && !distSvg.includes("true"));
"""
    proc = subprocess.run([node, "-e", harness], input=js_src, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr + proc.stdout


def test_track_record_page_guards_bool_flags_invalid_dates_and_safe_rel_paths() -> None:
    import re
    import shutil
    import subprocess
    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")

    html = (Path(__file__).resolve().parents[1] / "scripts" / "track_record_page.html").read_text(encoding="utf-8")
    scripts = re.findall(r"<script(?![^>]*src=)[^>]*>(.*?)</script>", html, flags=re.DOTALL)
    assert scripts
    js_src = scripts[-1]

    harness = """
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const src = fs.readFileSync(0, "utf8");
const start = src.indexOf("function finiteNum");
const end = src.indexOf("function syncThemeBtn");
assert(start !== -1 && end > start);
new vm.Script(src);  // validate full page script syntax
const ctx = {
  state: { lang: "en" },
  DIST_BUCKETS: [],
  t: (k) => k,
  esc: (s) => String(s),
};
const api = vm.runInNewContext(
  src.slice(start, end) + "\\n;({ asBoolFlag, safeRelSitePath, localTime });",
  ctx
);
assert.strictEqual(api.asBoolFlag(false), false);
assert.strictEqual(api.asBoolFlag("false"), false);
assert.strictEqual(api.asBoolFlag("no"), false);
assert.strictEqual(api.asBoolFlag("0"), false);
assert.strictEqual(api.asBoolFlag("true"), true);
assert.strictEqual(api.asBoolFlag(1), true);
assert.strictEqual(api.safeRelSitePath("site/manifest.sha256"), "site/manifest.sha256");
assert.strictEqual(api.safeRelSitePath("javascript:alert(1)"), null);
assert.strictEqual(api.safeRelSitePath("site/../secret"), null);
assert.strictEqual(api.safeRelSitePath("/site/manifest.sha256"), null);
assert.strictEqual(api.localTime(true), "–");
assert.strictEqual(api.localTime("not-a-date"), "–");
assert.notStrictEqual(api.localTime("2026-11-30T15:00:00Z"), "–");
"""
    proc = subprocess.run([node, "-e", harness], input=js_src, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr + proc.stdout


def test_track_record_page_watchlist_ai_zones_and_share_card_helpers() -> None:
    import re
    import shutil
    import subprocess
    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")

    html = (Path(__file__).resolve().parents[1] / "scripts" / "track_record_page.html").read_text(encoding="utf-8")
    for marker in ('id="btn-export-card"', 'id="watchlist-only-btn"', 'id="ai-zone-strip"', 'id="share-modal"', 'id="trust-cta-bar"'):
        assert marker in html

    scripts = re.findall(r"<script(?![^>]*src=)[^>]*>(.*?)</script>", html, flags=re.DOTALL)
    assert scripts
    js_src = scripts[-1]

    harness = """
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const src = fs.readFileSync(0, "utf8");
const start = src.indexOf("function finiteNum");
const end = src.indexOf("function syncThemeBtn");
assert(start !== -1 && end > start);
new vm.Script(src);
const ctx = {
  state: { lang: "zh" },
  DIST_BUCKETS: [],
  t: (k) => k,
  esc: (s) => String(s),
  mname: (m) => m.toUpperCase(),
  rawSname: (s) => s,
  rname: (_st, fb) => fb || "–",
};
const api = vm.runInNewContext(
  src.slice(start, end) +
    "\\n;({ normalizeWatchCode, parseWatchlistStorage, toggleWatchlistCode, filterRunsByWatchlist, buildAiVsRulesZones, buildTrustProofMetrics, buildShareBriefData, buildShareMarkdown });",
  ctx
);

assert.strictEqual(api.normalizeWatchCode(" 000001 "), "000001");
assert.strictEqual(api.normalizeWatchCode("nvda"), "NVDA");
assert.strictEqual(api.normalizeWatchCode(true), "");
assert.strictEqual(api.normalizeWatchCode("<script>"), "");

const parsed = Array.from(api.parseWatchlistStorage('["000001", "000001", true, "bad code", "nvda"]'));
assert.deepStrictEqual(parsed, ["000001", "NVDA"]);
assert.deepStrictEqual(Array.from(api.parseWatchlistStorage("{broken")), []);

const toggled = Array.from(api.toggleWatchlistCode(["000001"], "nvda"));
assert.deepStrictEqual(toggled, ["NVDA", "000001"]);
assert.deepStrictEqual(Array.from(api.toggleWatchlistCode(toggled, "NVDA")), ["000001"]);

const filtered = api.filterRunsByWatchlist(
  [
    { strategy: "s1", picks: [{ code: "000001" }, { code: "000002" }] },
    { strategy: "s2", picks: [{ code: "600519" }] },
  ],
  ["000001"]
);
assert.strictEqual(filtered.length, 1);
assert.strictEqual(filtered[0].picks.length, 1);
assert.strictEqual(filtered[0].picks[0].code, "000001");

const scorecard = [
  // Unpaired scorecard intentionally disagrees in sign with same-day paired track_comparison:
  // buildAiVsRulesZones MUST ignore unpaired scorecard averages and use strictly paired windows.
  { market: "cn", strategy: "capital_heat", track: "ai", windows: { "5": { evaluated: 25, average_excess_return_pct: 4.14, beat_rate: 0.68 } } },
  { market: "cn", strategy: "capital_heat", track: "rules", windows: { "5": { evaluated: 65, average_excess_return_pct: -0.23, beat_rate: 0.54 } } },
  { market: "cn", strategy: "blue_chip", track: "ai", windows: { "5": { evaluated: 20, average_excess_return_pct: -4.11, beat_rate: 0.20 } } },
  { market: "cn", strategy: "blue_chip", track: "rules", windows: { "5": { evaluated: 50, average_excess_return_pct: 0.30, beat_rate: 0.62 } } },
  { market: "us", strategy: "us_mom", track: "rules", windows: { "5": { evaluated: 30, average_excess_return_pct: 1.20, beat_rate: 0.60 } } },
];
const trackComparison = [
  {
    market: "cn",
    strategy: "capital_heat",
    common_days: 10,
    windows: {
      "5": {
        paired_days: 5,
        min_paired_days: 10,
        sample_sufficient: false,
        rules_matched: 25,
        ai_matched: 25,
        rules_excess_pct: 8.582,
        ai_excess_pct: 4.1427,
        ai_minus_rules_pct: null,
      },
    },
  },
  {
    market: "cn",
    strategy: "oversold_reversal",
    common_days: 12,
    windows: {
      "5": {
        paired_days: 11,
        min_paired_days: 10,
        sample_sufficient: true,
        rules_matched: 55,
        ai_matched: 55,
        rules_excess_pct: 1.25,
        ai_excess_pct: 2.75,
        ai_minus_rules_pct: 1.50,
      },
    },
  },
];
const zones = api.buildAiVsRulesZones(scorecard, trackComparison, "5");
assert.strictEqual(zones.length, 2);
// Sufficient paired strategy sorts first with unlocked diffPct
assert.strictEqual(zones[0].strategy, "oversold_reversal");
assert.strictEqual(zones[0].sampleSufficient, true);
assert.strictEqual(zones[0].diffPct, 1.5);
assert.strictEqual(zones[0].pairedDiffPct, 1.5);
// Insufficient paired strategy uses strict paired bars (AI 4.14 vs Rules 8.58 -> pairedDiffPct -4.44, NOT fake +4.37!)
// and keeps diffPct null until >=10 paired days
assert.strictEqual(zones[1].strategy, "capital_heat");
assert.strictEqual(zones[1].sampleSufficient, false);
assert.strictEqual(zones[1].rules.excessPct, 8.58);
assert.strictEqual(zones[1].ai.excessPct, 4.14);
assert.strictEqual(zones[1].pairedDiffPct, -4.44);
assert.strictEqual(zones[1].diffPct, null);

const brief = api.buildShareBriefData(
  { run_count: 390, markets: [{ id: "cn" }, { id: "us" }], scorecard, days: [{ date: "2026-12-04" }] },
  { trade_date: "2026-12-04", market_regime: { regime_stage: "freezing", regime_stage_label: "冰点", advance_ratio_pct: 18.5, non_st_limit_up_count: 28, non_st_limit_down_count: 35 } },
  "5",
  "zh"
);
assert.strictEqual(brief.tradeDate, "2026-12-04");
assert.strictEqual(brief.topRows.length, 3);
assert.strictEqual(brief.bottomRow.strategy, "blue_chip");

const mdZh = api.buildShareMarkdown(brief, "zh");
assert(mdZh.includes("2026-12-04") && mdZh.includes("+4.14%") && mdZh.includes("-4.11%") && mdZh.includes("alphasift.zhulinsen.tech"));
const mdEn = api.buildShareMarkdown(brief, "en");
assert(mdEn.includes("AlphaSift Live Track Record") && mdEn.includes("Honest Lagging Strategy"));

const proof = api.buildTrustProofMetrics(
  {
    run_count: 469,
    days: [{ date: "2026-12-09" }, { date: "2026-12-08" }],
    integrity: { manifest_path: "site/manifest.sha256", runs_sha256: "AbCdEf1234567890" },
    track_comparison: trackComparison,
  },
  {
    replay: {
      patterns: [
        { pattern: "p1", graduation: { passed: false } },
        { pattern: "p2", graduation: { passed: false } },
      ],
    },
  }
);
assert.strictEqual(proof.runCount, 469);
assert.strictEqual(proof.dayCount, 2);
assert.strictEqual(proof.manifestPath, "site/manifest.sha256");
assert.strictEqual(proof.shortSha, "abcdef12");
assert.strictEqual(proof.maxPairedDays, 11);
assert.strictEqual(proof.unlockedCount, 1);
assert.strictEqual(proof.patternPassed, 0);
assert.strictEqual(proof.patternTotal, 2);

const badProof = api.buildTrustProofMetrics(
  { run_count: true, integrity: { manifest_path: "javascript:alert(1)", runs_sha256: "not-hex!" } },
  null
);
assert.strictEqual(badProof.runCount, 0);
assert.strictEqual(badProof.manifestPath, null);
assert.strictEqual(badProof.shortSha, "");
"""
    proc = subprocess.run([node, "-e", harness], input=js_src, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr + proc.stdout



def test_attribution_uses_original_membership_before_outcome_filtering() -> None:
    runs, outcomes = [], {}
    for day, track, codes, values in (
        ("2026-11-25", "rules", ["A", "B", "C"], {"A": 10, "B": "missing", "C": -1}),
        ("2026-11-25", "ai", ["A", "B", "D"], {"A": "untradable_limit_up", "B": -8, "D": 2, "ghost": 99}),
        ("2026-11-26", "rules", ["A"], {"A": 3}),
        ("2026-11-26", "ai", ["B"], {"B": "pending"}),
    ):
        rid = f"{day}-{track}"
        runs.append({
            "run_id": rid, "market": "cn", "date": day, "track": track, "strategy": "dual_low",
            "picks": [{"code": code} for code in codes],
        })
        outcomes[rid] = {"windows": {"5": {"picks": {
            code: {"status": val} if isinstance(val, str) else {"status": "ok", "excess_return_pct": val}
            for code, val in values.items()
        }}}}
    [row] = track_record.track_comparison(runs, outcomes)
    window = row["windows"]["5"]
    assert window["paired_days"] == 1
    assert window["latest_paired_date"] == "2026-11-25"
    assert row["windows"]["10"]["latest_paired_date"] is None
    assert window["ai_minus_rules_pct"] is None
    assert window["rules_excess_pct"] == 4.5
    assert window["ai_excess_pct"] == -3
    assert window["ai_unique_count"] == window["rules_dropped_count"] == 1
    assert window["ai_unique_excess_pct"] == 2
    assert window["rules_dropped_excess_pct"] == -1
    cases = window["ai_case_studies"]
    assert not cases["missed_by_ai"] and not cases["worst_ai_adds"]
    assert cases["best_ai_adds"][0]["code"] == "D"
    assert cases["best_ai_avoids"][0]["code"] == "C"


def test_dashboard_daily_pair_attribution_and_share_link():
    import re
    import shutil
    import subprocess

    import pytest

    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    html = (Path(__file__).resolve().parents[1] / "scripts" / "track_record_page.html").read_text(encoding="utf-8")
    script = re.findall(r"<script(?![^>]*src=)[^>]*>(.*?)</script>", html, flags=re.DOTALL)[-1]
    # Run the dashboard without the DOM bootstrap, using its actual formatters and translations.
    harness = r"""
const assert = require("node:assert/strict");
const row = { market: "cn", strategy: "dual_low" };
const date = "2026-11-25";
const pick = (code, excess, status = "ok") => ({
  code, name: "<img src=x>", evaluation: { 5: { status, excess_return_pct: excess } },
});
const note = "Candidate context row errors: fund_flow: private-detail";
const data = { date, runs: [
  { ...row, date, track: "ai", picks: [pick("old", 90)] },
  { ...row, date, track: "rules", picks: [pick("both", 3), pick("drop", -1), pick("blocked", 4)] },
  { ...row, date, track: "ai", degradation_notes: [note, "LLM context truncated: ..."], picks: [
    { ...pick("add", "5.0"), ranking_reason: "<script>unsafe</script>" },
    pick("both", 3), pick("blocked", 7, "untradable_limit_up"),
    pick("pending", 42, "pending"), pick("bad", true), pick("bad2", Infinity),
  ] },
  { ...row, market: "hk", date, track: "ai", picks: [pick("wrong", 100)] },
]};
const pair = buildDailyPair(data, row, date, "5");
assert.equal(pair.rules.count, 3);
assert.equal(pair.ai.count, 2);
assert.equal(pair.delta, 2);
assert.deepEqual(pair.groups.shared.map(p => p.a.code), ["both", "blocked"]);
assert.deepEqual(pair.groups.dropped.map(p => p.r.code), ["drop"]);
assert.equal(pair.groups.added[0].contribution, 2.5);
const sum = Object.values(pair.groups).flat().reduce((q, item) => q + item.contribution, 0);
assert(Math.abs(sum - pair.delta) < 1e-9);
assert.equal(buildDailyPair(data, row, date, "10").delta, null);
assert.equal(buildDailyPair(data, row, "2026-11-24", "5"), null);
assert.equal(buildDailyPair({date, runs: data.runs.slice(0, 1)}, row, date, "5"), null);
for (const lang of SUPPORTED_LANGS) {
  state.lang = lang;
  const html = dailyPairHtml(pair);
  assert(html.includes("&lt;script&gt;") && !html.includes("<img"));
  assert(html.includes(t("pair_trimmed")) && html.includes(t("pair_flow")));
  assert(html.includes(t("st_untradable_title")) && html.includes(t("st_pending")));
  assert(!/private-detail|Infinity|NaN|pair_/.test(html));
  assert(html.includes("+2.00 " + t("pair_pp")));
}
const url = new URL(dailyPairUrl("https://example.org/fork/?q=private#home", "cn.dual_low", date, "10", "ja"));
assert.equal(url.href, "https://example.org/fork/?pair=cn.dual_low&date=2026-11-25&win=10&lang=ja#daily-pair");
global.window = {location: url};
restoreQueryState();
assert.equal(state.pairKey, "cn.dual_low");
assert.equal(state.pairDate, date);
assert.equal(state.compareWin, "10");
assert.throws(() => loadDay("../bad"), /invalid date/);

// Only share a matching pair, even after a slow response from a previous selection.
const nodes = new Map();
global.document = { getElementById(id) {
  if (!nodes.has(id)) nodes.set(id, {});
  return nodes.get(id);
}};
$("daily-pair").open = true;
state.summary = { track_comparison: [row], days: [{date}] };
state.compareWin = "5";
(async () => {
  state.dayCache[date] = Promise.resolve(data);
  await renderDailyPair();
  assert.equal($("pair-share").disabled, false);
  let finish;
  state.dayCache[date] = new Promise(resolve => { finish = resolve; });
  const slow = renderDailyPair();
  assert.equal($("pair-share").disabled, true);
  state.dayCache[date] = Promise.resolve({date, runs: []});
  await renderDailyPair();
  finish(data);
  await slow;
  assert.equal($("pair-share").disabled, true);
  assert($("pair-result").innerHTML.includes(t("pair_missing")));
  state.dayCache[date] = Promise.reject(new Error("HTTP 404"));
  await renderDailyPair();
  assert.equal($("pair-share").disabled, true);
  assert($("pair-result").textContent.includes("HTTP 404"));
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
    result = subprocess.run(
        [node, "-"], input=script.rsplit("init();", 1)[0] + harness, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr + result.stdout
