# -*- coding: utf-8 -*-
"""Tests for GEO llms.txt output, GHCR workflow hygiene, and TradingAgents bridge."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import re
import sys

import yaml

from alphasift.models import Pick, ScreenResult
import scripts.track_record as track_record


ROOT = Path(__file__).resolve().parents[1]


def _load_bridge_module():
    path = ROOT / "examples" / "tradingagents_bridge.py"
    spec = importlib.util.spec_from_file_location("tradingagents_bridge", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_render_llms_txt_normal_and_malformed() -> None:
    text = track_record.render_llms_txt(
        {
            "run_count": 660,
            "days": [{"date": "2026-12-18", "runs": 20}],
            "markets": [{"id": "cn"}, {"id": "us"}],
            "track_comparison": [
                {"window": 5, "sample_sufficient": True},
                {"window": 5, "sample_sufficient": False},
            ],
        },
        dashboard_url="https://example.org/demo",
    )
    assert "# AlphaSift" in text
    assert "660 logged runs across 1 trading days (latest: 2026-12-18)" in text
    assert "paired AI-vs-Rules T+5 unlocked strategies: 1/2." in text
    assert "https://example.org/demo/site/summary.json" in text
    assert "alphasift.zhulinsen.tech" not in text

    # Malformed input never crashes
    safe = track_record.render_llms_txt(None)  # type: ignore[arg-type]
    assert "# AlphaSift" in safe
    assert "https://alphasift.zhulinsen.tech/" in safe


def test_repo_llms_txt_and_docker_workflow_hygiene() -> None:
    root_llms = (ROOT / "llms.txt").read_text(encoding="utf-8")
    assert root_llms.startswith("# AlphaSift")
    assert "npx skills add ZhuLinsen/alphasift" in root_llms
    assert "ghcr.io/zhulinsen/alphasift:latest" in root_llms

    tr_wf = (ROOT / ".github" / "workflows" / "track-record.yml").read_text(encoding="utf-8")
    assert "track/llms.txt _site/llms.txt" in tr_wf

    docker_wf_path = ROOT / ".github" / "workflows" / "docker.yml"
    raw = docker_wf_path.read_text(encoding="utf-8")
    data = yaml.safe_load(raw)
    job = data["jobs"]["docker"]
    assert "ZhuLinsen/alphasift" in job["if"]
    assert job["permissions"]["packages"] == "write"
    for step in job["steps"]:
        uses = step.get("uses")
        if uses:
            assert re.fullmatch(r"[^@]+@[0-9a-f]{40}", uses), f"Action not SHA-pinned: {uses}"


def test_tradingagents_bridge_filters_risk_and_formats_json(capsys) -> None:
    bridge = _load_bridge_module()
    fake_result = ScreenResult(
        strategy="us_momentum_quality",
        market="us",
        snapshot_count=5100,
        after_filter_count=48,
        llm_ranked=False,
        picks=[
            Pick(rank=1, code="NVDA", name="NVIDIA", final_score=88.5, screen_score=88.5, price=135.2, change_pct=2.1, pe_ratio=42.0, pb_ratio=35.0, industry="Semiconductors"),
            Pick(rank=2, code="BAD1", name="BadCo", final_score=85.0, screen_score=85.0, risk_flags=["red_flag_capped"]),
            Pick(rank=3, code="BAD2", name="ExclCo", final_score=84.0, screen_score=84.0, excluded_by_risk=True),
            Pick(rank=4, code="MSFT", name="Microsoft", final_score=82.1, screen_score=82.1, price=420.0, change_pct=0.8, pe_ratio=32.5, pb_ratio=11.2, industry="Software"),
        ],
    )

    payload = bridge.build_shortlist(
        market="us",
        strategy="us_momentum_quality",
        top=3,
        use_llm=False,
        screen_fn=lambda *a, **kw: fake_result,
    )
    assert payload["tickers"] == ["NVDA", "MSFT"]
    assert payload["shortlist_count"] == 2
    assert payload["use_llm"] is False

    table = bridge._format_table(payload, "2026-12-20")
    assert "NVDA" in table and "MSFT" in table
    assert "BAD1" not in table and "BAD2" not in table
    assert "not investment advice" in table.lower()

    # Validate CLI JSON output with monkeypatched screen
    orig_screen = bridge.screen
    try:
        bridge.screen = lambda *a, **kw: fake_result
        rc = bridge.main(["--market", "us", "--top", "2", "--json"])
        assert rc == 0
        out = json.loads(capsys.readouterr().out)
        assert out["tickers"] == ["NVDA", "MSFT"]
    finally:
        bridge.screen = orig_screen
