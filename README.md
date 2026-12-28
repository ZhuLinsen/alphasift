# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2026-12-28T10:41:20+00:00 · 809 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 25 | 100 | +2.08% | 59% | 25 | +6.25% | 92% |
| cn | 均衡多因子 | 34 | 145 | +1.50% | 57% | 70 | +2.09% | 63% |
| cn | 蓝筹收益质量 [AI] | 25 | 100 | -0.07% | 51% | 25 | +2.17% | 68% |
| cn | 蓝筹收益质量 | 34 | 145 | +0.20% | 56% | 70 | +0.49% | 50% |
| cn | 资金热度 [AI] | 26 | 105 | +0.74% | 51% | 30 | -1.49% | 43% |
| cn | 资金热度 | 34 | 145 | -0.89% | 47% | 70 | +2.24% | 56% |
| cn | 双低选股 [AI] | 25 | 100 | +2.07% | 74% | 25 | +10.29% | 88% |
| cn | 双低选股 | 34 | 145 | +1.58% | 68% | 70 | +4.69% | 74% |
| cn | 低波质量 [AI] | 26 | 105 | +0.97% | 65% | 30 | +3.78% | 73% |
| cn | 低波质量 | 34 | 145 | +1.16% | 65% | 70 | +0.63% | 49% |
| cn | 趋势质量 [AI] | 26 | 105 | +0.38% | 47% | 30 | +2.31% | 50% |
| cn | 趋势质量 | 34 | 145 | +0.51% | 53% | 70 | +1.25% | 47% |
| cn | 超跌反转 [AI] | 25 | 100 | +2.13% | 64% | 25 | +11.22% | 88% |
| cn | 超跌反转 | 34 | 145 | +0.05% | 50% | 70 | +4.12% | 63% |
| cn | 稳健价值 [AI] | 26 | 105 | +1.51% | 61% | 30 | +6.00% | 83% |
| cn | 稳健价值 | 34 | 145 | +1.71% | 63% | 70 | +2.18% | 60% |
| cn | 缩量回踩 [AI] | 25 | 100 | +0.55% | 60% | 25 | +2.98% | 72% |
| cn | 缩量回踩 | 34 | 144 | +0.21% | 56% | 69 | +0.67% | 57% |
| cn | 放量突破 [AI] | 19 | 51 | +0.14% | 41% | 2 | -14.49% | 50% |
| cn | 放量突破 | 34 | 77 | -1.22% | 39% | 28 | +0.99% | 46% |
| hk | 全球低估值 | 32 | 140 | +0.86% | 61% | 65 | +2.13% | 63% |
| in | 全球低估值 | 31 | 135 | -0.62% | 39% | 60 | -2.46% | 22% |
| jp | 全球低估值 | 32 | 140 | +0.36% | 50% | 65 | -0.13% | 46% |
| kr | 全球低估值 | 32 | 140 | +1.34% | 59% | 65 | +6.67% | 72% |
| tw | 全球低估值 | 32 | 140 | +0.79% | 56% | 65 | +1.88% | 62% |
| us | 全球低估值 | 31 | 130 | +0.30% | 48% | 55 | -0.91% | 47% |
| us | US Momentum Quality | 31 | 130 | -0.35% | 49% | 55 | -0.66% | 40% |

## Same-day risk control (CN, T+5)

Rules plus pre-model red flags use the original candidate pool. Only settled three-way next-open dates enter the means. Deltas appear after ten dates and do not establish statistical significance.

| Strategy | Paired / recorded | Rules | Rules + flags | AI | Flags − rules (pp) | AI − flags (pp) |
|---|---:|---:|---:|---:|---:|---:|
| balanced_alpha | 2 / 11 | +2.13% | +3.71% | +0.28% | – | – |
| blue_chip_income | 1 / 11 | +3.81% | +3.81% | +3.81% | – | – |
| capital_heat | 2 / 11 | -4.96% | -5.57% | -2.84% | – | – |
| dual_low | 2 / 11 | +1.20% | +1.20% | +1.22% | – | – |
| low_volatility_quality | 3 / 11 | +0.87% | +0.95% | +1.43% | – | – |
| momentum_quality | 4 / 11 | +0.64% | -0.38% | -0.13% | – | – |
| oversold_reversal | 4 / 11 | +0.42% | +0.42% | +0.81% | – | – |
| quality_value | 1 / 11 | +0.37% | +0.37% | -1.15% | – | – |
| shrink_pullback | 1 / 11 | -4.55% | -4.55% | -4.75% | – | – |
| volume_breakout | 4 / 11 | +0.30% | +0.67% | -0.87% | – | – |

## Latest session

- **asia** finished 2026-12-28T10:39:31+00:00: 15/15 strategies ok
- **us** finished 2026-12-25T22:34:32+00:00: 0/0 strategies ok (2 skipped)

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
