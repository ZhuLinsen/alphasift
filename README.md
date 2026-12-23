# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2026-12-23T22:34:50+00:00 · 736 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 22 | 85 | +2.33% | 61% | 10 | +4.72% | 90% |
| cn | 均衡多因子 | 31 | 130 | +1.81% | 58% | 55 | +0.79% | 53% |
| cn | 蓝筹收益质量 [AI] | 22 | 85 | -0.55% | 46% | 10 | -1.53% | 40% |
| cn | 蓝筹收益质量 | 31 | 130 | -0.07% | 53% | 55 | -0.50% | 42% |
| cn | 资金热度 [AI] | 23 | 90 | +0.88% | 51% | 15 | +1.44% | 53% |
| cn | 资金热度 | 31 | 130 | -0.46% | 48% | 55 | +3.44% | 58% |
| cn | 双低选股 [AI] | 22 | 85 | +1.85% | 72% | 10 | +12.15% | 90% |
| cn | 双低选股 | 31 | 130 | +1.38% | 66% | 55 | +3.36% | 67% |
| cn | 低波质量 [AI] | 23 | 90 | +0.52% | 60% | 15 | +2.03% | 60% |
| cn | 低波质量 | 31 | 130 | +0.95% | 62% | 55 | -0.52% | 40% |
| cn | 趋势质量 [AI] | 23 | 90 | +0.55% | 49% | 15 | +3.31% | 60% |
| cn | 趋势质量 | 31 | 130 | +0.70% | 56% | 55 | +0.93% | 47% |
| cn | 超跌反转 [AI] | 22 | 85 | +2.29% | 67% | 10 | +15.40% | 90% |
| cn | 超跌反转 | 31 | 130 | +0.00% | 48% | 55 | +3.12% | 56% |
| cn | 稳健价值 [AI] | 23 | 90 | +0.89% | 56% | 15 | +3.53% | 73% |
| cn | 稳健价值 | 31 | 130 | +1.28% | 60% | 55 | +0.82% | 55% |
| cn | 缩量回踩 [AI] | 22 | 85 | +0.04% | 54% | 10 | +1.94% | 60% |
| cn | 缩量回踩 | 31 | 129 | +0.13% | 54% | 54 | +0.04% | 52% |
| cn | 放量突破 [AI] | 16 | 36 | -0.07% | 42% | 0 | – | – |
| cn | 放量突破 | 31 | 62 | -1.97% | 37% | 26 | +2.18% | 46% |
| hk | 全球低估值 | 30 | 120 | +0.79% | 59% | 50 | +1.48% | 58% |
| in | 全球低估值 | 29 | 115 | -0.83% | 37% | 45 | -3.42% | 13% |
| jp | 全球低估值 | 29 | 115 | -0.18% | 44% | 45 | -1.73% | 40% |
| kr | 全球低估值 | 30 | 120 | +1.19% | 59% | 50 | +6.49% | 74% |
| tw | 全球低估值 | 30 | 120 | +0.44% | 52% | 50 | +1.96% | 64% |
| us | 全球低估值 | 30 | 118 | +0.22% | 47% | 45 | -0.41% | 49% |
| us | US Momentum Quality | 30 | 119 | -0.35% | 50% | 45 | +0.07% | 44% |

## Same-day risk control (CN, T+5)

Rules plus pre-model red flags use the original candidate pool. Only settled three-way next-open dates enter the means. Deltas appear after ten dates and do not establish statistical significance.

| Strategy | Paired / recorded | Rules | Rules + flags | AI | Flags − rules (pp) | AI − flags (pp) |
|---|---:|---:|---:|---:|---:|---:|
| balanced_alpha | 2 / 8 | +2.13% | +3.71% | +0.28% | – | – |
| blue_chip_income | 1 / 8 | +3.81% | +3.81% | +3.81% | – | – |
| capital_heat | 1 / 8 | -3.52% | -3.52% | -2.65% | – | – |
| dual_low | 1 / 8 | -0.10% | -0.10% | -0.25% | – | – |
| low_volatility_quality | 1 / 8 | -3.83% | -3.83% | -3.28% | – | – |
| momentum_quality | 2 / 8 | +1.42% | -0.62% | -0.37% | – | – |
| oversold_reversal | 3 / 8 | +0.06% | +0.06% | +1.03% | – | – |
| quality_value | 1 / 8 | +0.37% | +0.37% | -1.15% | – | – |
| shrink_pullback | 1 / 8 | -4.55% | -4.55% | -4.75% | – | – |
| volume_breakout | 2 / 8 | -3.80% | -3.80% | -3.80% | – | – |

## Latest session

- **asia** finished 2026-12-23T10:39:27+00:00: 10/15 strategies ok
  - hk global_value: failed All snapshot sources failed for market hk: yahoo_screener: yahoo_screener returned no data for market hk: Basic Materials: HTTP Error 401: ; Communication Services: HTTP Error 401: ; Consumer Cyclical: HTTP Error 401:
  - jp global_value: failed All snapshot sources failed for market jp: yahoo_screener: yahoo_screener returned no data for market jp: Basic Materials: HTTP Error 401: ; Communication Services: HTTP Error 401: ; Consumer Cyclical: HTTP Error 401:
  - kr global_value: failed All snapshot sources failed for market kr: yahoo_screener: yahoo_screener returned no data for market kr: Basic Materials: HTTP Error 401: ; Communication Services: HTTP Error 401: ; Consumer Cyclical: HTTP Error 401:
  - tw global_value: failed All snapshot sources failed for market tw: yahoo_screener: yahoo_screener returned no data for market tw: Basic Materials: HTTP Error 401: ; Communication Services: HTTP Error 401: ; Consumer Cyclical: HTTP Error 401:
  - in global_value: failed All snapshot sources failed for market in: yahoo_screener: yahoo_screener returned no data for market in: Basic Materials: HTTP Error 401: ; Communication Services: HTTP Error 401: ; Consumer Cyclical: HTTP Error 401:
- **us** finished 2026-12-23T22:34:32+00:00: 2/2 strategies ok

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
