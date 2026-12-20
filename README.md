# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2026-12-20T14:39:33+00:00 · 660 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 19 | 70 | +2.80% | 66% | 0 | – | – |
| cn | 均衡多因子 | 28 | 115 | +1.98% | 59% | 40 | -1.04% | 38% |
| cn | 蓝筹收益质量 [AI] | 19 | 70 | -0.90% | 43% | 0 | – | – |
| cn | 蓝筹收益质量 | 28 | 115 | -0.21% | 52% | 40 | -0.41% | 40% |
| cn | 资金热度 [AI] | 20 | 75 | +1.40% | 55% | 0 | – | – |
| cn | 资金热度 | 28 | 115 | -0.36% | 50% | 40 | +3.32% | 52% |
| cn | 双低选股 [AI] | 19 | 70 | +2.08% | 76% | 0 | – | – |
| cn | 双低选股 | 28 | 115 | +1.47% | 69% | 40 | +0.33% | 57% |
| cn | 低波质量 [AI] | 20 | 75 | +0.69% | 63% | 0 | – | – |
| cn | 低波质量 | 28 | 115 | +1.18% | 64% | 40 | -1.24% | 35% |
| cn | 趋势质量 [AI] | 20 | 75 | +0.62% | 51% | 0 | – | – |
| cn | 趋势质量 | 28 | 115 | +0.72% | 59% | 40 | -0.31% | 42% |
| cn | 超跌反转 [AI] | 19 | 70 | +2.56% | 70% | 0 | – | – |
| cn | 超跌反转 | 28 | 115 | -0.01% | 50% | 40 | +1.43% | 52% |
| cn | 稳健价值 [AI] | 20 | 75 | +1.08% | 57% | 0 | – | – |
| cn | 稳健价值 | 28 | 115 | +1.33% | 61% | 40 | -0.13% | 50% |
| cn | 缩量回踩 [AI] | 19 | 70 | +0.68% | 63% | 0 | – | – |
| cn | 缩量回踩 | 28 | 114 | +0.42% | 58% | 39 | -0.22% | 54% |
| cn | 放量突破 [AI] | 13 | 28 | +0.84% | 50% | 0 | – | – |
| cn | 放量突破 | 28 | 54 | -1.93% | 39% | 26 | +2.18% | 46% |
| hk | 全球低估值 | 28 | 115 | +0.78% | 59% | 40 | +1.51% | 57% |
| in | 全球低估值 | 27 | 110 | -0.87% | 35% | 35 | -3.75% | 11% |
| jp | 全球低估值 | 27 | 110 | -0.11% | 45% | 35 | -2.07% | 40% |
| kr | 全球低估值 | 28 | 115 | +1.60% | 62% | 40 | +7.12% | 80% |
| tw | 全球低估值 | 28 | 115 | +0.55% | 52% | 40 | +1.28% | 62% |
| us | 全球低估值 | 27 | 110 | +0.13% | 45% | 35 | -0.42% | 49% |
| us | US Momentum Quality | 27 | 110 | -0.38% | 52% | 35 | +0.48% | 46% |

## Same-day risk control (CN, T+5)

Rules plus pre-model red flags use the original candidate pool. Only settled three-way next-open dates enter the means. Deltas appear after ten dates and do not establish statistical significance.

| Strategy | Paired / recorded | Rules | Rules + flags | AI | Flags − rules (pp) | AI − flags (pp) |
|---|---:|---:|---:|---:|---:|---:|
| balanced_alpha | 0 / 5 | – | – | – | – | – |
| blue_chip_income | 0 / 5 | – | – | – | – | – |
| capital_heat | 0 / 5 | – | – | – | – | – |
| dual_low | 0 / 5 | – | – | – | – | – |
| low_volatility_quality | 0 / 5 | – | – | – | – | – |
| momentum_quality | 0 / 5 | – | – | – | – | – |
| oversold_reversal | 0 / 5 | – | – | – | – | – |
| quality_value | 0 / 5 | – | – | – | – | – |
| shrink_pullback | 0 / 5 | – | – | – | – | – |
| volume_breakout | 0 / 5 | – | – | – | – | – |

## Latest session

- **asia** finished 2026-12-18T10:39:34+00:00: 15/15 strategies ok
- **us** finished 2026-12-18T22:34:17+00:00: 2/2 strategies ok

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
