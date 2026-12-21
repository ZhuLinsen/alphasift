# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2026-12-21T10:41:56+00:00 · 685 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 20 | 75 | +2.61% | 64% | 0 | – | – |
| cn | 均衡多因子 | 29 | 120 | +2.08% | 60% | 45 | -0.48% | 42% |
| cn | 蓝筹收益质量 [AI] | 20 | 75 | -0.91% | 41% | 0 | – | – |
| cn | 蓝筹收益质量 | 29 | 120 | -0.26% | 51% | 45 | -0.51% | 40% |
| cn | 资金热度 [AI] | 21 | 80 | +1.15% | 52% | 5 | +2.07% | 40% |
| cn | 资金热度 | 29 | 120 | -0.49% | 48% | 45 | +3.71% | 53% |
| cn | 双低选股 [AI] | 20 | 75 | +1.92% | 73% | 0 | – | – |
| cn | 双低选股 | 29 | 120 | +1.39% | 68% | 45 | +1.35% | 62% |
| cn | 低波质量 [AI] | 21 | 80 | +0.45% | 59% | 5 | +1.23% | 40% |
| cn | 低波质量 | 29 | 120 | +0.97% | 62% | 45 | -0.97% | 36% |
| cn | 趋势质量 [AI] | 21 | 80 | +0.56% | 49% | 5 | +10.51% | 100% |
| cn | 趋势质量 | 29 | 120 | +0.73% | 57% | 45 | +0.77% | 49% |
| cn | 超跌反转 [AI] | 20 | 75 | +2.46% | 68% | 0 | – | – |
| cn | 超跌反转 | 29 | 120 | +0.03% | 49% | 45 | +2.08% | 53% |
| cn | 稳健价值 [AI] | 21 | 80 | +0.94% | 55% | 5 | +1.78% | 60% |
| cn | 稳健价值 | 29 | 120 | +1.29% | 60% | 45 | +0.12% | 51% |
| cn | 缩量回踩 [AI] | 20 | 75 | +0.32% | 59% | 0 | – | – |
| cn | 缩量回踩 | 29 | 119 | +0.21% | 55% | 44 | -0.01% | 52% |
| cn | 放量突破 [AI] | 14 | 33 | +0.11% | 42% | 0 | – | – |
| cn | 放量突破 | 29 | 59 | -1.97% | 37% | 26 | +2.18% | 46% |
| hk | 全球低估值 | 29 | 115 | +0.78% | 59% | 40 | +1.51% | 57% |
| in | 全球低估值 | 28 | 110 | -0.87% | 35% | 35 | -3.75% | 11% |
| jp | 全球低估值 | 28 | 110 | -0.11% | 45% | 35 | -2.07% | 40% |
| kr | 全球低估值 | 29 | 115 | +1.60% | 62% | 40 | +7.12% | 80% |
| tw | 全球低估值 | 29 | 115 | +0.55% | 52% | 40 | +1.28% | 62% |
| us | 全球低估值 | 27 | 110 | +0.13% | 45% | 35 | -0.42% | 49% |
| us | US Momentum Quality | 27 | 110 | -0.38% | 52% | 35 | +0.48% | 46% |

## Same-day risk control (CN, T+5)

Rules plus pre-model red flags use the original candidate pool. Only settled three-way next-open dates enter the means. Deltas appear after ten dates and do not establish statistical significance.

| Strategy | Paired / recorded | Rules | Rules + flags | AI | Flags − rules (pp) | AI − flags (pp) |
|---|---:|---:|---:|---:|---:|---:|
| balanced_alpha | 1 / 6 | +4.24% | +4.24% | +0.07% | – | – |
| blue_chip_income | 0 / 6 | – | – | – | – | – |
| capital_heat | 1 / 6 | -3.52% | -3.52% | -2.65% | – | – |
| dual_low | 0 / 6 | – | – | – | – | – |
| low_volatility_quality | 1 / 6 | -3.83% | -3.83% | -3.28% | – | – |
| momentum_quality | 1 / 6 | +1.02% | +0.27% | -0.31% | – | – |
| oversold_reversal | 1 / 6 | +0.92% | +0.92% | +0.92% | – | – |
| quality_value | 1 / 6 | +0.37% | +0.37% | -1.15% | – | – |
| shrink_pullback | 1 / 6 | -4.55% | -4.55% | -4.75% | – | – |
| volume_breakout | 0 / 6 | – | – | – | – | – |

## Latest session

- **asia** finished 2026-12-21T10:40:40+00:00: 15/15 strategies ok
- **us** finished 2026-12-18T22:34:17+00:00: 2/2 strategies ok

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
