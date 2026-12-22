# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2026-12-22T22:34:50+00:00 · 714 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 21 | 80 | +2.45% | 62% | 5 | +4.68% | 100% |
| cn | 均衡多因子 | 30 | 125 | +1.89% | 58% | 50 | +0.05% | 48% |
| cn | 蓝筹收益质量 [AI] | 21 | 80 | -0.82% | 42% | 5 | -1.46% | 40% |
| cn | 蓝筹收益质量 | 30 | 125 | -0.22% | 51% | 50 | -0.60% | 40% |
| cn | 资金热度 [AI] | 22 | 85 | +0.98% | 52% | 10 | +1.85% | 50% |
| cn | 资金热度 | 30 | 125 | -0.54% | 47% | 50 | +3.65% | 56% |
| cn | 双低选股 [AI] | 21 | 80 | +1.78% | 71% | 5 | +10.63% | 80% |
| cn | 双低选股 | 30 | 125 | +1.33% | 66% | 50 | +2.26% | 64% |
| cn | 低波质量 [AI] | 22 | 85 | +0.39% | 58% | 10 | +2.39% | 60% |
| cn | 低波质量 | 30 | 125 | +0.87% | 60% | 50 | -0.79% | 38% |
| cn | 趋势质量 [AI] | 22 | 85 | +0.61% | 48% | 10 | +5.60% | 70% |
| cn | 趋势质量 | 30 | 125 | +0.66% | 56% | 50 | +1.13% | 48% |
| cn | 超跌反转 [AI] | 21 | 80 | +2.35% | 68% | 5 | +11.88% | 80% |
| cn | 超跌反转 | 30 | 125 | +0.02% | 49% | 50 | +2.09% | 52% |
| cn | 稳健价值 [AI] | 22 | 85 | +0.82% | 53% | 10 | +4.40% | 70% |
| cn | 稳健价值 | 30 | 125 | +1.25% | 58% | 50 | +0.76% | 54% |
| cn | 缩量回踩 [AI] | 21 | 80 | +0.09% | 56% | 5 | +1.19% | 60% |
| cn | 缩量回踩 | 30 | 124 | +0.13% | 54% | 49 | +0.02% | 53% |
| cn | 放量突破 [AI] | 15 | 35 | +0.20% | 43% | 0 | – | – |
| cn | 放量突破 | 30 | 61 | -1.85% | 38% | 26 | +2.18% | 46% |
| hk | 全球低估值 | 30 | 125 | +0.87% | 60% | 50 | +1.48% | 58% |
| in | 全球低估值 | 29 | 120 | -0.83% | 38% | 45 | -3.42% | 13% |
| jp | 全球低估值 | 29 | 120 | -0.27% | 43% | 45 | -1.73% | 40% |
| kr | 全球低估值 | 30 | 125 | +1.05% | 58% | 50 | +6.49% | 74% |
| tw | 全球低估值 | 30 | 125 | +0.32% | 51% | 50 | +1.96% | 64% |
| us | 全球低估值 | 29 | 119 | +0.26% | 47% | 45 | -0.41% | 49% |
| us | US Momentum Quality | 29 | 116 | -0.38% | 50% | 45 | +0.07% | 44% |

## Same-day risk control (CN, T+5)

Rules plus pre-model red flags use the original candidate pool. Only settled three-way next-open dates enter the means. Deltas appear after ten dates and do not establish statistical significance.

| Strategy | Paired / recorded | Rules | Rules + flags | AI | Flags − rules (pp) | AI − flags (pp) |
|---|---:|---:|---:|---:|---:|---:|
| balanced_alpha | 1 / 7 | +4.24% | +4.24% | +0.07% | – | – |
| blue_chip_income | 0 / 7 | – | – | – | – | – |
| capital_heat | 1 / 7 | -3.52% | -3.52% | -2.65% | – | – |
| dual_low | 1 / 7 | -0.10% | -0.10% | -0.25% | – | – |
| low_volatility_quality | 1 / 7 | -3.83% | -3.83% | -3.28% | – | – |
| momentum_quality | 1 / 7 | +1.02% | +0.27% | -0.31% | – | – |
| oversold_reversal | 2 / 7 | +0.31% | +0.31% | +0.86% | – | – |
| quality_value | 1 / 7 | +0.37% | +0.37% | -1.15% | – | – |
| shrink_pullback | 1 / 7 | -4.55% | -4.55% | -4.75% | – | – |
| volume_breakout | 1 / 7 | +1.72% | +1.72% | +1.72% | – | – |

## Latest session

- **asia** finished 2026-12-22T10:40:35+00:00: 15/15 strategies ok
- **us** finished 2026-12-22T22:34:36+00:00: 2/2 strategies ok

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
