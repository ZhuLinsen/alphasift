#!/usr/bin/env python3
"""Build the CN offline daily pack from a checkout for CI or local use."""

import argparse
import logging
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))


def main() -> None:
    from alphasift import pack
    from alphasift.jsonutil import dumps_strict_json

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    backfill = sub.add_parser("backfill", help="Build a fresh window from daily history")
    backfill.add_argument("--codes-limit", type=int, help="Limit the number of codes for a sample build")
    update = sub.add_parser("update", help="Append the next session and fill earlier gaps")
    for command in (backfill, update):
        command.add_argument("--days", type=int, default=pack.DEFAULT_DAYS, help="Window in trading days")
        command.add_argument("--trade-date", help="Target date in YYYY-MM-DD format")
        command.add_argument("--dir", type=Path, help="Override the configured pack directory")
        command.add_argument(
            "--source", choices=["auto", "baostock", "yfinance", "daily"], default="auto",
            help="History source: baostock, yfinance, daily (Sina+Tencent) or auto",
        )
    args = parser.parse_args()
    target_dir = args.dir if (args.dir is not None and str(args.dir).strip()) else None
    if args.days is not None and args.days <= 0:
        parser.error("--days must be a positive integer")
    codes_limit = getattr(args, "codes_limit", None)
    if codes_limit is not None and codes_limit <= 0:
        parser.error("--codes-limit must be a positive integer")
    trade_date = (args.trade_date or "").strip() or None
    try:
        if args.command == "backfill":
            manifest = pack.backfill(
                target_dir, days=args.days, codes_limit=codes_limit, trade_date=trade_date, source=args.source,
            )
        else:
            manifest = pack.update(target_dir, days=args.days, trade_date=trade_date, source=args.source)
    except (OSError, RuntimeError, ValueError) as exc:
        parser.error(str(exc))
    print(dumps_strict_json(manifest, indent=2))


if __name__ == "__main__":
    main()
