# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2026-12-30T10:40:56+00:00 · 863 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 27 | 110 | +2.01% | 58% | 35 | +4.52% | 80% |
| cn | 均衡多因子 | 36 | 155 | +1.80% | 57% | 80 | +1.83% | 61% |
| cn | 蓝筹收益质量 [AI] | 27 | 110 | +0.15% | 55% | 35 | +3.25% | 77% |
| cn | 蓝筹收益质量 | 36 | 155 | +0.34% | 58% | 80 | +1.17% | 56% |
| cn | 资金热度 [AI] | 28 | 115 | +0.63% | 51% | 40 | -1.92% | 38% |
| cn | 资金热度 | 36 | 155 | -0.99% | 46% | 80 | +1.51% | 52% |
| cn | 双低选股 [AI] | 27 | 110 | +1.95% | 73% | 35 | +9.37% | 86% |
| cn | 双低选股 | 36 | 155 | +1.54% | 68% | 80 | +5.57% | 78% |
| cn | 低波质量 [AI] | 28 | 115 | +1.06% | 63% | 40 | +5.17% | 78% |
| cn | 低波质量 | 36 | 155 | +1.14% | 64% | 80 | +1.40% | 54% |
| cn | 趋势质量 [AI] | 28 | 115 | +0.30% | 47% | 40 | +0.88% | 48% |
| cn | 趋势质量 | 36 | 155 | +0.53% | 52% | 80 | +1.28% | 49% |
| cn | 超跌反转 [AI] | 27 | 110 | +1.55% | 58% | 35 | +9.63% | 80% |
| cn | 超跌反转 | 36 | 155 | -0.03% | 48% | 80 | +4.10% | 64% |
| cn | 稳健价值 [AI] | 28 | 115 | +1.62% | 63% | 40 | +7.67% | 88% |
| cn | 稳健价值 | 36 | 155 | +1.63% | 63% | 80 | +3.33% | 65% |
| cn | 缩量回踩 [AI] | 27 | 110 | +0.58% | 60% | 35 | +2.24% | 66% |
| cn | 缩量回踩 | 36 | 154 | +0.27% | 55% | 79 | +0.58% | 56% |
| cn | 放量突破 [AI] | 21 | 59 | +0.82% | 46% | 6 | -3.80% | 67% |
| cn | 放量突破 | 36 | 85 | -0.65% | 42% | 32 | +1.06% | 50% |
| hk | 全球低估值 | 34 | 150 | +1.07% | 63% | 75 | +2.69% | 68% |
| in | 全球低估值 | 33 | 145 | -0.52% | 41% | 70 | -2.34% | 24% |
| jp | 全球低估值 | 34 | 145 | +0.44% | 52% | 75 | +0.17% | 49% |
| kr | 全球低估值 | 34 | 150 | +1.42% | 60% | 73 | +6.56% | 71% |
| tw | 全球低估值 | 34 | 150 | +0.99% | 58% | 75 | +2.64% | 67% |
| us | 全球低估值 | 33 | 135 | +0.32% | 49% | 60 | -0.33% | 48% |
| us | US Momentum Quality | 33 | 135 | -0.33% | 50% | 60 | -0.73% | 42% |

## Same-day risk control (CN, T+5)

Rules plus pre-model red flags use the original candidate pool. Only settled three-way next-open dates enter the means. Deltas appear after ten dates and do not establish statistical significance.

| Strategy | Paired / recorded | Rules | Rules + flags | AI | Flags − rules (pp) | AI − flags (pp) |
|---|---:|---:|---:|---:|---:|---:|
| balanced_alpha | 3 / 13 | +3.11% | +4.43% | +2.06% | – | – |
| blue_chip_income | 1 / 13 | +3.81% | +3.81% | +3.81% | – | – |
| capital_heat | 3 / 13 | -3.46% | -3.86% | -1.53% | – | – |
| dual_low | 3 / 13 | +1.29% | +1.29% | +1.23% | – | – |
| low_volatility_quality | 5 / 13 | +0.85% | +0.90% | +1.64% | – | – |
| momentum_quality | 5 / 13 | +0.12% | -0.69% | -0.25% | – | – |
| oversold_reversal | 5 / 13 | +0.02% | +0.02% | -0.30% | – | – |
| quality_value | 1 / 13 | +0.37% | +0.37% | -1.15% | – | – |
| shrink_pullback | 2 / 13 | -1.63% | -1.63% | -2.64% | – | – |
| volume_breakout | 6 / 13 | +1.93% | +2.18% | +1.25% | – | – |

## Latest session

- **asia** finished 2026-12-30T10:39:35+00:00: 15/15 strategies ok
- **us** finished 2026-12-29T22:34:12+00:00: 2/2 strategies ok

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
