# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2026-12-16T22:34:25+00:00 · 606 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 17 | 60 | +2.88% | 65% | 0 | – | – |
| cn | 均衡多因子 | 26 | 105 | +1.95% | 59% | 30 | -0.70% | 40% |
| cn | 蓝筹收益质量 [AI] | 17 | 60 | -0.93% | 45% | 0 | – | – |
| cn | 蓝筹收益质量 | 26 | 105 | -0.17% | 54% | 30 | +0.33% | 50% |
| cn | 资金热度 [AI] | 18 | 65 | +1.18% | 54% | 0 | – | – |
| cn | 资金热度 | 26 | 105 | -0.60% | 49% | 30 | +3.17% | 57% |
| cn | 双低选股 [AI] | 17 | 60 | +2.09% | 75% | 0 | – | – |
| cn | 双低选股 | 26 | 105 | +1.40% | 67% | 30 | +0.61% | 63% |
| cn | 低波质量 [AI] | 18 | 65 | +0.86% | 65% | 0 | – | – |
| cn | 低波质量 | 26 | 105 | +1.35% | 67% | 30 | -0.46% | 43% |
| cn | 趋势质量 [AI] | 18 | 65 | +0.62% | 51% | 0 | – | – |
| cn | 趋势质量 | 26 | 105 | +0.66% | 59% | 30 | -0.03% | 47% |
| cn | 超跌反转 [AI] | 17 | 60 | +2.64% | 72% | 0 | – | – |
| cn | 超跌反转 | 26 | 105 | -0.15% | 50% | 30 | +0.47% | 47% |
| cn | 稳健价值 [AI] | 18 | 65 | +1.15% | 57% | 0 | – | – |
| cn | 稳健价值 | 26 | 105 | +1.41% | 62% | 30 | +0.42% | 57% |
| cn | 缩量回踩 [AI] | 17 | 60 | +0.77% | 67% | 0 | – | – |
| cn | 缩量回踩 | 26 | 104 | +0.50% | 61% | 29 | +0.36% | 62% |
| cn | 放量突破 [AI] | 11 | 18 | +2.73% | 72% | 0 | – | – |
| cn | 放量突破 | 26 | 44 | -1.59% | 45% | 21 | +3.65% | 57% |
| hk | 全球低估值 | 26 | 95 | +0.45% | 54% | 25 | +1.65% | 60% |
| in | 全球低估值 | 25 | 90 | -0.67% | 38% | 20 | -3.46% | 15% |
| jp | 全球低估值 | 25 | 90 | -0.29% | 48% | 20 | -1.13% | 55% |
| kr | 全球低估值 | 26 | 95 | +2.60% | 68% | 25 | +6.75% | 84% |
| tw | 全球低估值 | 26 | 95 | +0.65% | 54% | 25 | +2.37% | 68% |
| us | 全球低估值 | 25 | 95 | +0.28% | 46% | 20 | +0.48% | 55% |
| us | US Momentum Quality | 25 | 95 | +0.04% | 55% | 20 | +0.15% | 50% |

## Same-day risk control (CN, T+5)

Rules plus pre-model red flags use the original candidate pool. Only settled three-way next-open dates enter the means. Deltas appear after ten dates and do not establish statistical significance.

| Strategy | Paired / recorded | Rules | Rules + flags | AI | Flags − rules (pp) | AI − flags (pp) |
|---|---:|---:|---:|---:|---:|---:|
| balanced_alpha | 0 / 3 | – | – | – | – | – |
| blue_chip_income | 0 / 3 | – | – | – | – | – |
| capital_heat | 0 / 3 | – | – | – | – | – |
| dual_low | 0 / 3 | – | – | – | – | – |
| low_volatility_quality | 0 / 3 | – | – | – | – | – |
| momentum_quality | 0 / 3 | – | – | – | – | – |
| oversold_reversal | 0 / 3 | – | – | – | – | – |
| quality_value | 0 / 3 | – | – | – | – | – |
| shrink_pullback | 0 / 3 | – | – | – | – | – |
| volume_breakout | 0 / 3 | – | – | – | – | – |

## Latest session

- **asia** finished 2026-12-16T10:39:19+00:00: 15/15 strategies ok
- **us** finished 2026-12-16T22:34:17+00:00: 2/2 strategies ok

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
