# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2027-01-01T22:34:50+00:00 · 891 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 28 | 115 | +1.80% | 57% | 40 | +3.26% | 70% |
| cn | 均衡多因子 | 37 | 160 | +1.66% | 56% | 85 | +1.24% | 58% |
| cn | 蓝筹收益质量 [AI] | 28 | 115 | +0.16% | 54% | 40 | +3.18% | 78% |
| cn | 蓝筹收益质量 | 37 | 160 | +0.33% | 57% | 85 | +1.32% | 59% |
| cn | 资金热度 [AI] | 29 | 120 | +0.33% | 49% | 45 | -2.04% | 40% |
| cn | 资金热度 | 37 | 160 | -1.07% | 44% | 85 | +1.68% | 54% |
| cn | 双低选股 [AI] | 28 | 115 | +1.87% | 71% | 40 | +9.81% | 88% |
| cn | 双低选股 | 37 | 160 | +1.53% | 68% | 85 | +5.99% | 79% |
| cn | 低波质量 [AI] | 29 | 120 | +1.01% | 62% | 45 | +4.94% | 78% |
| cn | 低波质量 | 37 | 160 | +1.06% | 62% | 85 | +1.56% | 55% |
| cn | 趋势质量 [AI] | 29 | 120 | +0.27% | 47% | 45 | +1.34% | 51% |
| cn | 趋势质量 | 37 | 160 | +0.49% | 52% | 85 | +1.62% | 51% |
| cn | 超跌反转 [AI] | 28 | 115 | +1.18% | 57% | 40 | +10.06% | 82% |
| cn | 超跌反转 | 37 | 160 | -0.22% | 48% | 85 | +4.22% | 66% |
| cn | 稳健价值 [AI] | 29 | 120 | +1.56% | 62% | 45 | +7.33% | 89% |
| cn | 稳健价值 | 37 | 160 | +1.58% | 62% | 85 | +3.54% | 67% |
| cn | 缩量回踩 [AI] | 28 | 115 | +0.58% | 60% | 40 | +2.66% | 68% |
| cn | 缩量回踩 | 37 | 159 | +0.27% | 55% | 84 | +0.53% | 56% |
| cn | 放量突破 [AI] | 22 | 64 | +0.43% | 44% | 6 | -3.80% | 67% |
| cn | 放量突破 | 37 | 90 | -0.79% | 42% | 32 | +1.06% | 50% |
| hk | 全球低估值 | 35 | 150 | +1.07% | 63% | 80 | +2.79% | 69% |
| in | 全球低估值 | 35 | 145 | -0.52% | 41% | 75 | -2.19% | 25% |
| jp | 全球低估值 | 34 | 145 | +0.44% | 52% | 75 | +0.17% | 49% |
| kr | 全球低估值 | 34 | 150 | +1.42% | 60% | 75 | +6.61% | 72% |
| tw | 全球低估值 | 35 | 150 | +0.99% | 58% | 80 | +2.99% | 69% |
| us | 全球低估值 | 35 | 150 | +0.28% | 48% | 75 | -0.29% | 51% |
| us | US Momentum Quality | 35 | 150 | -0.38% | 49% | 75 | +0.17% | 49% |

## Same-day risk control (CN, T+5)

Rules plus pre-model red flags use the original candidate pool. Only settled three-way next-open dates enter the means. Deltas appear after ten dates and do not establish statistical significance.

| Strategy | Paired / recorded | Rules | Rules + flags | AI | Flags − rules (pp) | AI − flags (pp) |
|---|---:|---:|---:|---:|---:|---:|
| balanced_alpha | 4 / 14 | +1.64% | +2.49% | +0.86% | – | – |
| blue_chip_income | 1 / 14 | +3.81% | +3.81% | +3.81% | – | – |
| capital_heat | 4 / 14 | -3.50% | -4.25% | -2.82% | – | – |
| dual_low | 4 / 14 | +1.22% | +1.22% | +0.92% | – | – |
| low_volatility_quality | 6 / 14 | +0.50% | +0.67% | +1.35% | – | – |
| momentum_quality | 6 / 14 | -0.04% | -0.72% | -0.28% | – | – |
| oversold_reversal | 6 / 14 | -1.03% | -1.03% | -1.39% | – | – |
| quality_value | 1 / 14 | +0.37% | +0.37% | -1.15% | – | – |
| shrink_pullback | 2 / 14 | -1.63% | -1.63% | -2.64% | – | – |
| volume_breakout | 6 / 14 | +1.93% | +2.18% | +1.25% | – | – |

## Latest session

- **asia** finished 2027-01-01T10:33:58+00:00: 1/1 strategies ok (14 skipped)
- **us** finished 2027-01-01T22:34:31+00:00: 0/0 strategies ok (2 skipped)

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
