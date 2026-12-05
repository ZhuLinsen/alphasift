# -*- coding: utf-8 -*-
"""Tests for single-stock 3D diagnosis and visual strategy parameter tuner / YAML export."""

from __future__ import annotations

import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

from alphasift.cli import main as cli_main
from alphasift.config import Config
from alphasift.diagnose import diagnose_stock, render_diagnosis_markdown
from alphasift.mcp import MCPServer
from alphasift.models import Pick, ScreenResult
from alphasift.pack import DailyPack, save_pack
from alphasift.server import build_api_response, build_screen_post_response
from alphasift.store import save_screen_result
from alphasift.strategy import apply_strategy_overrides, load_all_strategies, load_strategy, strategy_to_yaml


def _make_cn_pack(tmp_path: Path) -> tuple[DailyPack, Path]:
    n_days = 65
    dates = [f"2026-09-{d:02d}" for d in range(1, 31)] + [f"2026-10-{d:02d}" for d in range(1, 31)] + [f"2026-11-{d:02d}" for d in range(1, 6)]
    dates = dates[:n_days]
    codes = ["000001", "600999"]
    closes = np.zeros((n_days, 2), dtype=np.float32)
    # 000001: healthy upward trend from 10 to 12.5, low overhead
    closes[:, 0] = np.linspace(10.0, 12.5, n_days, dtype=np.float32)
    # 600999: ST stock trending down from 20 to 8, high overhead
    closes[:, 1] = np.linspace(20.0, 8.0, n_days, dtype=np.float32)

    pre_close = np.vstack([closes[0:1], closes[:-1]])
    open_m = pre_close * 1.001
    high_m = np.maximum(open_m, closes) * 1.01
    low_m = np.minimum(open_m, closes) * 0.99
    vol_m = np.full((n_days, 2), 1_000_000.0, dtype=np.float32)
    amt_m = closes * vol_m

    meta = pd.DataFrame([
        {
            "code": "000001",
            "name": "平安银行",
            "industry": "银行",
            "pe_ratio": 8.5,
            "pb_ratio": 0.9,
            "total_mv": 200_000_000_000.0,
            "circ_mv": 180_000_000_000.0,
            "list_date": "1991-04-03",
            "is_st": False,
        },
        {
            "code": "600999",
            "name": "*ST测试",
            "industry": "综合",
            "pe_ratio": 120.0,
            "pb_ratio": 9.5,
            "total_mv": 1_500_000_000.0,
            "circ_mv": 1_200_000_000.0,
            "list_date": "2010-01-01",
            "is_st": True,
        },
    ])
    pack = DailyPack(
        dates=np.asarray(dates, dtype=str),
        codes=np.asarray(codes, dtype=str),
        matrices={
            "open": open_m,
            "high": high_m,
            "low": low_m,
            "close": closes,
            "pre_close": pre_close,
            "volume": vol_m,
            "amount": amt_m,
        },
        meta=meta,
        manifest={"market": "cn", "trade_date": dates[-1]},
    )
    pdir = tmp_path / "pack" / "cn"
    save_pack(pdir, pack)
    return pack, pdir


def test_diagnose_stock_3d_offline_pack_runs_and_red_flag_cap(tmp_path: Path) -> None:
    pack, pdir = _make_cn_pack(tmp_path)
    cfg = Config(data_dir=tmp_path)

    save_screen_result(
        ScreenResult(
            run_id="r001",
            strategy="dual_low",
            market="cn",
            created_at="2026-11-05T15:30:00+08:00",
            snapshot_count=100,
            after_filter_count=20,
            llm_ranked=False,
            picks=[
                Pick(
                    rank=1,
                    code="000001",
                    name="平安银行",
                    final_score=82.5,
                    screen_score=82.5,
                    price=12.5,
                    pe_ratio=8.5,
                    pb_ratio=0.9,
                    industry="银行",
                    ranking_reason="低估值高流动性",
                )
            ],
        ),
        data_dir=tmp_path,
    )

    diag = diagnose_stock("000001", market="cn", config=cfg, daily_pack=pack, allow_live_fetch=False)
    encoded = json.dumps(diag, allow_nan=False)
    assert '"code": "000001"' in encoded
    assert diag["found"] is True
    assert diag["profile"]["name"] == "平安银行"
    assert len(diag["kline_bars"]) == 20
    assert diag["profile"]["overhead_supply_pct"] == 0.0
    assert diag["risk_audit"]["red_flag_cap_triggered"] is False
    assert diag["strategy_summary"]["total"] >= 1
    assert len(diag["recent_appearances"]) == 1
    assert diag["recent_appearances"][0]["strategy"] == "dual_low"

    md = render_diagnosis_markdown(diag)
    assert "平安银行" in md and "000001" in md and "not investment advice" in md

    # ST stock triggers red-flag <=35 cap and fails exclude_st across strategies
    st_diag = diagnose_stock("600999", market="cn", config=cfg, daily_pack=pack, allow_live_fetch=False)
    assert st_diag["risk_audit"]["is_st"] is True
    assert st_diag["risk_audit"]["red_flag_cap_triggered"] is True
    assert st_diag["risk_audit"]["risk_level"] == "high"
    assert st_diag["profile"]["overhead_supply_pct"] > 80.0
    assert st_diag["strategy_summary"]["failed"] >= 1
    assert any("exclude_st" in ";".join(s["failed_filters"]) for s in st_diag["strategy_audit"])

    # Invalid inputs rejected cleanly
    for bad_code in (True, "", "../000001", "000001\x00"):
        with pytest.raises(ValueError):
            diagnose_stock(bad_code, config=cfg, allow_live_fetch=False)  # type: ignore[arg-type]


def test_diagnose_cli_http_and_mcp_tool(tmp_path: Path, monkeypatch, capsys) -> None:
    _pack, pdir = _make_cn_pack(tmp_path)
    cfg = Config(data_dir=tmp_path)

    # HTTP GET /diagnose
    st_bad, body_bad = build_api_response(cfg, "/diagnose", query="")
    assert st_bad == 400 and body_bad["error"] == "missing_code"

    st_ok, body_ok = build_api_response(cfg, "/diagnose", query="code=000001&market=cn&live=0")
    assert st_ok == 200
    assert body_ok["code"] == "000001"
    assert len(body_ok["kline_bars"]) == 20

    # MCP alphasift_diagnose_stock
    server = MCPServer(cfg)
    resp = server.handle_request({
        "jsonrpc": "2.0",
        "id": 701,
        "method": "tools/call",
        "params": {"name": "alphasift_diagnose_stock", "arguments": {"code": "000001", "market": "cn", "allow_live_fetch": False}},
    })
    assert resp is not None and resp["result"]["isError"] is False
    parsed = json.loads(resp["result"]["content"][0]["text"])
    assert parsed["code"] == "000001" and parsed["found"] is True

    # CLI alphasift check
    monkeypatch.setenv("ALPHASIFT_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(
        sys,
        "argv",
        ["alphasift", "check", "000001", "--pack-dir", str(pdir), "--no-live", "--json"],
    )
    cli_main()
    cli_payload = json.loads(capsys.readouterr().out)
    assert cli_payload["code"] == "000001" and cli_payload["found"] is True


def test_strategy_overrides_yaml_roundtrip_and_post_screen(tmp_path: Path, monkeypatch) -> None:
    cfg = Config(data_dir=tmp_path)
    strats = load_all_strategies(cfg.strategies_dir)
    base = strats["dual_low"]
    orig_pe = base.screening.hard_filters.pe_ttm_max

    tuned = apply_strategy_overrides(
        base,
        {
            "hard_filters": {"pe_ttm_max": 22.0, "pb_max": 2.4, "market_cap_min": 8_000_000_000.0, "exclude_st": True},
            "factor_weights": {"value": 0.5, "stability": 0.25},
            "max_same_bucket": 2,
            "tech_weight": 0.3,
        },
    )
    # Original cached strategy must NOT be mutated
    assert base.screening.hard_filters.pe_ttm_max == orig_pe
    assert tuned.screening.hard_filters.pe_ttm_max == 22.0
    assert tuned.screening.hard_filters.pb_max == 2.4
    assert tuned.screening.portfolio_profile["max_same_bucket"] == 2
    assert tuned.screening.factor_weights["value"] == 0.5

    yaml_text = strategy_to_yaml(tuned, custom_name="dual_low_custom")
    out_yaml = tmp_path / "dual_low_custom.yaml"
    out_yaml.write_text(yaml_text, encoding="utf-8")
    reloaded = load_strategy(out_yaml)
    assert reloaded.name == "dual_low_custom"
    assert reloaded.screening.hard_filters.pe_ttm_max == 22.0
    assert reloaded.screening.portfolio_profile["max_same_bucket"] == 2

    # Invalid overrides rejected strictly
    for bad in (
        {"unknown_top": 1},
        {"hard_filters": {"pe_ttm_max": True}},
        {"hard_filters": {"pe_ttm_max": float("nan")}},
        {"hard_filters": {"exclude_st": "yes"}},
        {"max_same_bucket": 0},
        {"max_same_bucket": True},
        {"factor_weights": {"value": -1}},
    ):
        with pytest.raises(ValueError):
            apply_strategy_overrides(base, bad)

    # POST /api/screen returns effective_yaml and rejects bad overrides with 400
    st_err, body_err = build_screen_post_response(
        cfg,
        json.dumps({"market": "cn", "strategy": "dual_low", "strategy_overrides": {"max_same_bucket": 99}}).encode("utf-8"),
    )
    assert st_err == 400 and body_err["error"] == "invalid_overrides"

    def _fake_screen(strategy, **kwargs):
        assert kwargs.get("strategy_overrides") == {"hard_filters": {"pe_ttm_max": 25.0}}
        assert kwargs.get("explain_filters") is True
        return ScreenResult(
            run_id="tuned1",
            strategy=strategy,
            market="cn",
            snapshot_count=50,
            after_filter_count=8,
            llm_ranked=False,
            degradation=["Snapshot hard-filter waterfall: pe_ttm_max 50->8 removed=42"],
            picks=[Pick(rank=1, code="000001", name="平安银行", final_score=81.0, screen_score=81.0)],
        )

    monkeypatch.setattr("alphasift.server.screen", _fake_screen)
    st_ok, body_ok = build_screen_post_response(
        cfg,
        json.dumps({
            "market": "cn",
            "strategy": "dual_low",
            "strategy_overrides": {"hard_filters": {"pe_ttm_max": 25.0}},
            "include_yaml": True,
        }).encode("utf-8"),
    )
    assert st_ok == 200
    assert "pe_ttm_max: 25.0" in body_ok["effective_yaml"]
    assert body_ok["filter_waterfall"][0]["removed"] == 42
