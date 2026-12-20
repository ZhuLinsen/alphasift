#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Zero-token full-market pre-screening bridge from AlphaSift to TradingAgents.

Multi-agent debate frameworks such as TradingAgents / TradingAgents-CN excel at
deep single-ticker fundamental, sentiment, and bull/bear analysis, but running
multi-agent debates across hundreds or thousands of stocks burns excessive LLM
tokens.

This script uses AlphaSift as a deterministic upstream funnel (`use_llm=False`
by default, 0 LLM tokens) to narrow a full market down to a clean, sector-
diversified Top-K shortlist, and optionally hands those tickers to
`TradingAgentsGraph().propagate(ticker, trade_date)`.

Research & screening only — does NOT place live orders or provide financial
advice.

Examples:
    # 1. Dry-run US Top-3 shortlist (0 API keys / 0 LLM tokens)
    python examples/tradingagents_bridge.py --market us --strategy us_momentum_quality --top 3

    # 2. Dry-run CN A-share Top-3 shortlist (for TradingAgents-CN) as JSON
    python examples/tradingagents_bridge.py --market cn --strategy dual_low --top 3 --json

    # 3. Hand off the clean shortlist directly to an installed TradingAgentsGraph
    python examples/tradingagents_bridge.py --market us --strategy us_momentum_quality --top 3 --run-tradingagents
"""

from __future__ import annotations

import argparse
from datetime import date
import importlib
import json
import sys
from typing import Any, Callable

from alphasift import screen
from alphasift.models import Pick, ScreenResult


DEFAULT_STRATEGY_BY_MARKET: dict[str, str] = {
    "cn": "dual_low",
    "us": "us_momentum_quality",
    "hk": "global_value",
    "jp": "global_value",
    "kr": "global_value",
    "tw": "global_value",
    "in": "global_value",
}


def is_clean_pick(pick: Pick) -> bool:
    """Return True when the pick is not risk-excluded or red-flag capped."""
    if pick.excluded_by_risk:
        return False
    return "red_flag_capped" not in (pick.risk_flags or [])


def build_shortlist(
    *,
    market: str = "us",
    strategy: str | None = None,
    top: int = 3,
    use_llm: bool = False,
    screen_fn: Callable[..., ScreenResult] | None = None,
) -> dict[str, Any]:
    """Run AlphaSift screening and return a structured shortlist payload."""
    mkt = market.strip().lower()
    strat = (strategy or DEFAULT_STRATEGY_BY_MARKET.get(mkt, "global_value")).strip()
    if top < 1:
        raise ValueError("top must be >= 1")

    active_screen = screen_fn or screen
    res = active_screen(strat, market=mkt, max_output=top, use_llm=use_llm)
    clean_picks = [p for p in res.picks if is_clean_pick(p)][:top]
    return {
        "market": res.market,
        "strategy": res.strategy,
        "use_llm": bool(res.llm_ranked),
        "snapshot_count": res.snapshot_count,
        "after_filter_count": res.after_filter_count,
        "shortlist_count": len(clean_picks),
        "tickers": [p.code for p in clean_picks],
        "picks": [
            {
                "rank": p.rank,
                "code": p.code,
                "name": p.name,
                "industry": p.industry,
                "final_score": round(float(p.final_score), 2),
                "price": p.price,
                "change_pct": p.change_pct,
                "pe_ratio": p.pe_ratio,
                "pb_ratio": p.pb_ratio,
                "risk_flags": list(p.risk_flags or []),
            }
            for p in clean_picks
        ],
    }


def run_tradingagents_on_tickers(
    tickers: list[str],
    *,
    trade_date: str,
    debug: bool = False,
) -> list[dict[str, Any]]:
    """Invoke TradingAgentsGraph().propagate(ticker, trade_date) on shortlisted tickers."""
    try:
        mod = importlib.import_module("tradingagents.graph.trading_graph")
        graph_cls = getattr(mod, "TradingAgentsGraph")
    except Exception as exc:  # pragma: no cover - optional external dependency
        raise RuntimeError(
            "TradingAgents is not installed in the current Python environment. "
            "Install TauricResearch/TradingAgents (or hsliuping/TradingAgents-CN) first, "
            "or omit --run-tradingagents to inspect the zero-token AlphaSift shortlist."
        ) from exc

    ta = graph_cls(debug=debug)
    results: list[dict[str, Any]] = []
    for ticker in tickers:
        _, decision = ta.propagate(ticker, trade_date)
        results.append({"ticker": ticker, "trade_date": trade_date, "decision": str(decision)})
    return results


def _format_table(payload: dict[str, Any], trade_date: str) -> str:
    lines = [
        f"AlphaSift Upstream Shortlist | market={payload['market']} strategy={payload['strategy']} "
        f"| scanned={payload['snapshot_count']} -> filtered={payload['after_filter_count']} "
        f"-> shortlist={payload['shortlist_count']} (use_llm={payload['use_llm']})",
        "-" * 88,
        f"{'#':<3} {'Code':<12} {'Score':>6} {'Price':>9} {'Chg%':>7} {'PE':>7} {'PB':>6}  {'Industry':<14} Name",
    ]
    for p in payload["picks"]:
        pe = f"{p['pe_ratio']:.1f}" if p["pe_ratio"] is not None else "-"
        pb = f"{p['pb_ratio']:.2f}" if p["pb_ratio"] is not None else "-"
        lines.append(
            f"{p['rank']:<3} {p['code']:<12} {p['final_score']:>6.2f} {p['price']:>9.2f} "
            f"{p['change_pct']:>+6.2f}% {pe:>7} {pb:>6}  {(p['industry'] or '-')[:14]:<14} {p['name']}"
        )
    lines.append("-" * 88)
    lines.append(f"Clean tickers for TradingAgents ({trade_date}): {payload['tickers']}")
    lines.append("Research & screening only — not investment advice or automated trading.")
    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Zero-token AlphaSift full-market pre-filter for TradingAgents / TradingAgents-CN."
    )
    parser.add_argument(
        "--market",
        default="us",
        choices=sorted(DEFAULT_STRATEGY_BY_MARKET.keys()),
        help="Target market (default: us; use cn for TradingAgents-CN).",
    )
    parser.add_argument(
        "--strategy",
        default=None,
        help="AlphaSift YAML strategy name (defaults to us_momentum_quality for us, dual_low for cn).",
    )
    parser.add_argument("--top", type=int, default=3, help="Number of clean candidates to hand off (default: 3).")
    parser.add_argument(
        "--use-llm",
        action="store_true",
        help="Enable optional AlphaSift L2 LLM ranking (default: False = 0 LLM tokens for screening).",
    )
    parser.add_argument(
        "--trade-date",
        default=date.today().isoformat(),
        help="Trade date YYYY-MM-DD passed to TradingAgentsGraph.propagate (default: today).",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON payload to stdout.")
    parser.add_argument(
        "--run-tradingagents",
        action="store_true",
        help="Invoke TradingAgentsGraph().propagate() on each shortlisted ticker (requires tradingagents installed).",
    )
    parser.add_argument("--debug", action="store_true", help="Pass debug=True to TradingAgentsGraph.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    payload = build_shortlist(
        market=args.market,
        strategy=args.strategy,
        top=args.top,
        use_llm=args.use_llm,
    )
    if args.run_tradingagents:
        payload["tradingagents_decisions"] = run_tradingagents_on_tickers(
            payload["tickers"],
            trade_date=args.trade_date,
            debug=args.debug,
        )

    if args.as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(_format_table(payload, args.trade_date))
        if "tradingagents_decisions" in payload:
            print("\nTradingAgents Decisions:")
            for item in payload["tradingagents_decisions"]:
                print(f"  - {item['ticker']} ({item['trade_date']}): {item['decision']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
