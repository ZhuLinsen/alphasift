# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2026-12-17T22:34:36+00:00 · 633 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 18 | 65 | +2.98% | 68% | 0 | – | – |
| cn | 均衡多因子 | 27 | 110 | +2.01% | 60% | 35 | -0.84% | 40% |
| cn | 蓝筹收益质量 [AI] | 18 | 65 | -0.97% | 42% | 0 | – | – |
| cn | 蓝筹收益质量 | 27 | 110 | -0.23% | 52% | 35 | -0.00% | 46% |
| cn | 资金热度 [AI] | 19 | 70 | +1.48% | 54% | 0 | – | – |
| cn | 资金热度 | 27 | 110 | -0.38% | 49% | 35 | +2.97% | 54% |
| cn | 双低选股 [AI] | 18 | 65 | +2.16% | 75% | 0 | – | – |
| cn | 双低选股 | 27 | 110 | +1.47% | 67% | 35 | +0.47% | 60% |
| cn | 低波质量 [AI] | 19 | 70 | +0.73% | 64% | 0 | – | – |
| cn | 低波质量 | 27 | 110 | +1.22% | 65% | 35 | -0.78% | 40% |
| cn | 趋势质量 [AI] | 19 | 70 | +0.58% | 50% | 0 | – | – |
| cn | 趋势质量 | 27 | 110 | +0.70% | 59% | 35 | -0.15% | 46% |
| cn | 超跌反转 [AI] | 18 | 65 | +2.72% | 72% | 0 | – | – |
| cn | 超跌反转 | 27 | 110 | -0.04% | 50% | 35 | +0.86% | 49% |
| cn | 稳健价值 [AI] | 19 | 70 | +1.04% | 57% | 0 | – | – |
| cn | 稳健价值 | 27 | 110 | +1.26% | 61% | 35 | +0.20% | 54% |
| cn | 缩量回踩 [AI] | 18 | 65 | +0.66% | 65% | 0 | – | – |
| cn | 缩量回踩 | 27 | 109 | +0.41% | 59% | 34 | +0.35% | 59% |
| cn | 放量突破 [AI] | 12 | 23 | +1.40% | 57% | 0 | – | – |
| cn | 放量突破 | 27 | 49 | -1.78% | 41% | 25 | +2.37% | 48% |
| hk | 全球低估值 | 27 | 110 | +0.72% | 58% | 35 | +1.54% | 57% |
| in | 全球低估值 | 26 | 105 | -0.90% | 35% | 30 | -3.86% | 10% |
| jp | 全球低估值 | 26 | 105 | -0.00% | 47% | 30 | -2.19% | 40% |
| kr | 全球低估值 | 27 | 110 | +1.90% | 65% | 35 | +6.48% | 80% |
| tw | 全球低估值 | 27 | 110 | +0.72% | 55% | 35 | +1.61% | 66% |
| us | 全球低估值 | 26 | 105 | +0.06% | 43% | 30 | -0.46% | 50% |
| us | US Momentum Quality | 26 | 105 | -0.26% | 52% | 30 | +0.77% | 50% |

## Same-day risk control (CN, T+5)

Rules plus pre-model red flags use the original candidate pool. Only settled three-way next-open dates enter the means. Deltas appear after ten dates and do not establish statistical significance.

| Strategy | Paired / recorded | Rules | Rules + flags | AI | Flags − rules (pp) | AI − flags (pp) |
|---|---:|---:|---:|---:|---:|---:|
| balanced_alpha | 0 / 4 | – | – | – | – | – |
| blue_chip_income | 0 / 4 | – | – | – | – | – |
| capital_heat | 0 / 4 | – | – | – | – | – |
| dual_low | 0 / 4 | – | – | – | – | – |
| low_volatility_quality | 0 / 4 | – | – | – | – | – |
| momentum_quality | 0 / 4 | – | – | – | – | – |
| oversold_reversal | 0 / 4 | – | – | – | – | – |
| quality_value | 0 / 4 | – | – | – | – | – |
| shrink_pullback | 0 / 4 | – | – | – | – | – |
| volume_breakout | 0 / 4 | – | – | – | – | – |

## Latest session

- **asia** finished 2026-12-17T10:39:37+00:00: 15/15 strategies ok
- **us** finished 2026-12-17T22:34:13+00:00: 2/2 strategies ok

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
