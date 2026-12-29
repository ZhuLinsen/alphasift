# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2026-12-29T22:34:21+00:00 · 838 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 26 | 105 | +2.24% | 59% | 30 | +5.17% | 87% |
| cn | 均衡多因子 | 35 | 150 | +1.62% | 57% | 75 | +2.04% | 63% |
| cn | 蓝筹收益质量 [AI] | 26 | 105 | +0.06% | 53% | 30 | +3.10% | 73% |
| cn | 蓝筹收益质量 | 35 | 150 | +0.28% | 57% | 75 | +0.97% | 53% |
| cn | 资金热度 [AI] | 27 | 110 | +0.76% | 52% | 35 | -1.20% | 40% |
| cn | 资金热度 | 35 | 150 | -0.88% | 47% | 75 | +1.71% | 53% |
| cn | 双低选股 [AI] | 26 | 105 | +1.99% | 73% | 30 | +9.37% | 87% |
| cn | 双低选股 | 35 | 150 | +1.54% | 68% | 75 | +5.13% | 76% |
| cn | 低波质量 [AI] | 27 | 110 | +0.98% | 64% | 35 | +4.75% | 77% |
| cn | 低波质量 | 35 | 150 | +1.12% | 64% | 75 | +1.14% | 52% |
| cn | 趋势质量 [AI] | 27 | 110 | +0.33% | 47% | 35 | +1.25% | 49% |
| cn | 趋势质量 | 35 | 150 | +0.43% | 53% | 75 | +1.25% | 48% |
| cn | 超跌反转 [AI] | 26 | 105 | +1.80% | 61% | 30 | +10.30% | 83% |
| cn | 超跌反转 | 35 | 150 | -0.01% | 49% | 75 | +3.72% | 61% |
| cn | 稳健价值 [AI] | 27 | 110 | +1.58% | 62% | 35 | +7.22% | 86% |
| cn | 稳健价值 | 35 | 150 | +1.68% | 63% | 75 | +2.88% | 63% |
| cn | 缩量回踩 [AI] | 26 | 105 | +0.50% | 60% | 30 | +2.52% | 67% |
| cn | 缩量回踩 | 35 | 149 | +0.24% | 56% | 74 | +0.63% | 55% |
| cn | 放量突破 [AI] | 20 | 56 | +0.50% | 45% | 6 | -3.80% | 67% |
| cn | 放量突破 | 35 | 82 | -0.93% | 41% | 32 | +1.06% | 50% |
| hk | 全球低估值 | 33 | 140 | +0.86% | 61% | 65 | +2.13% | 63% |
| in | 全球低估值 | 32 | 135 | -0.62% | 39% | 60 | -2.46% | 22% |
| jp | 全球低估值 | 33 | 140 | +0.36% | 50% | 65 | -0.13% | 46% |
| kr | 全球低估值 | 33 | 140 | +1.34% | 59% | 65 | +6.67% | 72% |
| tw | 全球低估值 | 33 | 140 | +0.79% | 56% | 65 | +1.88% | 62% |
| us | 全球低估值 | 33 | 135 | +0.32% | 49% | 60 | -0.33% | 48% |
| us | US Momentum Quality | 33 | 135 | -0.33% | 50% | 60 | -0.73% | 42% |

## Same-day risk control (CN, T+5)

Rules plus pre-model red flags use the original candidate pool. Only settled three-way next-open dates enter the means. Deltas appear after ten dates and do not establish statistical significance.

| Strategy | Paired / recorded | Rules | Rules + flags | AI | Flags − rules (pp) | AI − flags (pp) |
|---|---:|---:|---:|---:|---:|---:|
| balanced_alpha | 3 / 12 | +3.11% | +4.43% | +2.06% | – | – |
| blue_chip_income | 1 / 12 | +3.81% | +3.81% | +3.81% | – | – |
| capital_heat | 3 / 12 | -3.46% | -3.86% | -1.53% | – | – |
| dual_low | 2 / 12 | +1.20% | +1.20% | +1.22% | – | – |
| low_volatility_quality | 4 / 12 | +0.60% | +0.67% | +1.35% | – | – |
| momentum_quality | 5 / 12 | +0.12% | -0.69% | -0.25% | – | – |
| oversold_reversal | 5 / 12 | +0.02% | +0.02% | -0.30% | – | – |
| quality_value | 1 / 12 | +0.37% | +0.37% | -1.15% | – | – |
| shrink_pullback | 2 / 12 | -1.63% | -1.63% | -2.64% | – | – |
| volume_breakout | 5 / 12 | +0.96% | +1.26% | +0.15% | – | – |

## Latest session

- **asia** finished 2026-12-29T10:38:56+00:00: 15/15 strategies ok
- **us** finished 2026-12-29T22:34:12+00:00: 2/2 strategies ok

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
