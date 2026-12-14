# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2026-12-14T10:43:46+00:00 · 550 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 15 | 50 | +2.40% | 62% | 0 | – | – |
| cn | 均衡多因子 | 24 | 95 | +1.68% | 56% | 20 | -0.67% | 45% |
| cn | 蓝筹收益质量 [AI] | 15 | 50 | -1.04% | 48% | 0 | – | – |
| cn | 蓝筹收益质量 | 24 | 95 | -0.15% | 57% | 20 | +1.44% | 65% |
| cn | 资金热度 [AI] | 16 | 55 | +0.98% | 55% | 0 | – | – |
| cn | 资金热度 | 24 | 95 | -0.54% | 52% | 20 | +3.33% | 50% |
| cn | 双低选股 [AI] | 15 | 50 | +1.39% | 70% | 0 | – | – |
| cn | 双低选股 | 24 | 95 | +0.97% | 64% | 20 | +1.12% | 75% |
| cn | 低波质量 [AI] | 16 | 55 | +0.61% | 58% | 0 | – | – |
| cn | 低波质量 | 24 | 95 | +1.18% | 63% | 20 | +0.50% | 55% |
| cn | 趋势质量 [AI] | 16 | 55 | +0.17% | 45% | 0 | – | – |
| cn | 趋势质量 | 24 | 95 | +0.42% | 57% | 20 | +0.34% | 55% |
| cn | 超跌反转 [AI] | 15 | 50 | +2.74% | 74% | 0 | – | – |
| cn | 超跌反转 | 24 | 95 | -0.26% | 49% | 20 | +0.64% | 45% |
| cn | 稳健价值 [AI] | 16 | 55 | +1.09% | 53% | 0 | – | – |
| cn | 稳健价值 | 24 | 95 | +1.38% | 61% | 20 | +1.10% | 65% |
| cn | 缩量回踩 [AI] | 15 | 50 | +0.51% | 62% | 0 | – | – |
| cn | 缩量回踩 | 24 | 94 | +0.48% | 60% | 19 | +1.53% | 74% |
| cn | 放量突破 [AI] | 9 | 12 | +2.59% | 75% | 0 | – | – |
| cn | 放量突破 | 24 | 38 | -2.32% | 42% | 13 | +3.54% | 46% |
| hk | 全球低估值 | 24 | 95 | +0.45% | 54% | 20 | +2.30% | 70% |
| in | 全球低估值 | 23 | 90 | -0.67% | 38% | 15 | -4.03% | 13% |
| jp | 全球低估值 | 23 | 90 | -0.29% | 48% | 15 | -1.33% | 53% |
| kr | 全球低估值 | 24 | 95 | +2.60% | 68% | 20 | +6.83% | 85% |
| tw | 全球低估值 | 24 | 95 | +0.65% | 54% | 20 | +2.33% | 65% |
| us | 全球低估值 | 22 | 85 | +0.42% | 48% | 10 | +3.75% | 80% |
| us | US Momentum Quality | 22 | 80 | +0.07% | 57% | 10 | -0.60% | 40% |

## Same-day risk control (CN, T+5)

Rules plus pre-model red flags use the original candidate pool. Only settled three-way next-open dates enter the means. Deltas appear after ten dates and do not establish statistical significance.

| Strategy | Paired / recorded | Rules | Rules + flags | AI | Flags − rules (pp) | AI − flags (pp) |
|---|---:|---:|---:|---:|---:|---:|
| balanced_alpha | 0 / 1 | – | – | – | – | – |
| blue_chip_income | 0 / 1 | – | – | – | – | – |
| capital_heat | 0 / 1 | – | – | – | – | – |
| dual_low | 0 / 1 | – | – | – | – | – |
| low_volatility_quality | 0 / 1 | – | – | – | – | – |
| momentum_quality | 0 / 1 | – | – | – | – | – |
| oversold_reversal | 0 / 1 | – | – | – | – | – |
| quality_value | 0 / 1 | – | – | – | – | – |
| shrink_pullback | 0 / 1 | – | – | – | – | – |
| volume_breakout | 0 / 1 | – | – | – | – | – |

## Latest session

- **asia** finished 2026-12-14T10:42:06+00:00: 15/15 strategies ok
- **us** finished 2026-12-11T22:35:05+00:00: 2/2 strategies ok

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
