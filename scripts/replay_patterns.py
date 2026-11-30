# -*- coding: utf-8 -*-
"""Run 250-day next_open pattern replay on the CN DailyPack."""

from __future__ import annotations

import argparse
from pathlib import Path

from alphasift.config import Config
from alphasift.jsonutil import atomic_write_strict_json, atomic_write_text
from alphasift.pack import PackError, load_pack, pack_dir
from alphasift.pattern_replay import load_cn_benchmark, render_replay_markdown, replay_patterns


def _clean_path(raw: object) -> Path | None:
    if raw is None or isinstance(raw, bool):
        return None
    text = str(raw).strip()
    return Path(text).expanduser() if text else None


def _split_csv_values(values: list[str] | str | None) -> list[str] | None:
    if values is None or isinstance(values, bool):
        return None
    raw_items = [values] if isinstance(values, str) else list(values)
    cleaned: list[str] = []
    for item in raw_items:
        if item is None or isinstance(item, bool):
            continue
        cleaned.extend(part.strip() for part in str(item).split(",") if part.strip())
    return list(dict.fromkeys(cleaned)) or None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Replay CN patterns across a DailyPack with next_open entry.")
    parser.add_argument("--pack-dir", default=None, help="Path to CN DailyPack directory")
    parser.add_argument("--pattern", action="append", default=None, help="Pattern name (repeatable)")
    parser.add_argument("--benchmark-csv", default=None, help="Optional CSV with date,open,close columns")
    parser.add_argument("--warmup-days", type=int, default=60, help="Warmup sessions before evaluating signals")
    parser.add_argument("--cost-bps", type=float, default=0.0, help="Round-trip cost in bps")
    parser.add_argument(
        "--allowed-regimes",
        default=None,
        help="Comma-separated permitted regime stages (e.g. startup,main_up)",
    )
    parser.add_argument(
        "--exclude-regimes",
        default=None,
        help="Comma-separated excluded regime stages (e.g. freezing,ebb)",
    )
    parser.add_argument(
        "--max-overhead-pct",
        type=float,
        default=None,
        help="Keep only signals whose top-10%% overhead supply is strictly below this percentage (e.g. 15)",
    )
    parser.add_argument("--output-json", default=None, help="Write replay JSON report")
    parser.add_argument("--output-md", default=None, help="Write replay Markdown report")
    args = parser.parse_args(argv)

    config = Config.from_env()
    directory = _clean_path(args.pack_dir) or pack_dir(config)
    bench_csv = _clean_path(args.benchmark_csv)
    try:
        pack = load_pack(directory)
        bench = load_cn_benchmark(
            bench_csv,
            lookback_days=max(len(pack.dates) + 40, 320),
        )
        report = replay_patterns(
            pack,
            patterns=_split_csv_values(args.pattern),
            benchmark_df=bench,
            warmup_days=args.warmup_days,
            cost_bps=args.cost_bps,
            allowed_regimes=_split_csv_values(args.allowed_regimes),
            excluded_regimes=_split_csv_values(args.exclude_regimes),
            max_overhead_pct=args.max_overhead_pct,
        )
    except (PackError, OSError, ValueError) as exc:
        parser.error(str(exc))
    md = render_replay_markdown(report)

    out_json = _clean_path(args.output_json)
    out_md = _clean_path(args.output_md)
    if out_json is not None:
        atomic_write_strict_json(out_json, report, indent=2, trailing_newline=True)
    if out_md is not None:
        atomic_write_text(out_md, md)

    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
