# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2026-12-24T10:43:42+00:00 · 761 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 23 | 90 | +2.00% | 59% | 15 | +6.10% | 93% |
| cn | 均衡多因子 | 32 | 135 | +1.61% | 57% | 60 | +1.36% | 57% |
| cn | 蓝筹收益质量 [AI] | 23 | 90 | -0.37% | 48% | 15 | -1.18% | 47% |
| cn | 蓝筹收益质量 | 32 | 135 | +0.02% | 54% | 60 | -0.63% | 42% |
| cn | 资金热度 [AI] | 24 | 95 | +0.52% | 51% | 20 | +0.81% | 55% |
| cn | 资金热度 | 32 | 135 | -0.79% | 47% | 59 | +3.76% | 61% |
| cn | 双低选股 [AI] | 23 | 90 | +1.95% | 73% | 15 | +12.33% | 80% |
| cn | 双低选股 | 32 | 135 | +1.45% | 67% | 60 | +4.21% | 70% |
| cn | 低波质量 [AI] | 24 | 95 | +0.68% | 61% | 20 | +2.14% | 65% |
| cn | 低波质量 | 32 | 135 | +1.01% | 62% | 60 | -0.53% | 42% |
| cn | 趋势质量 [AI] | 24 | 95 | +0.64% | 48% | 20 | +3.08% | 55% |
| cn | 趋势质量 | 32 | 135 | +0.74% | 56% | 60 | +1.05% | 47% |
| cn | 超跌反转 [AI] | 23 | 90 | +2.18% | 66% | 15 | +14.94% | 87% |
| cn | 超跌反转 | 32 | 135 | +0.06% | 49% | 60 | +3.60% | 58% |
| cn | 稳健价值 [AI] | 24 | 95 | +1.08% | 57% | 20 | +3.41% | 75% |
| cn | 稳健价值 | 32 | 135 | +1.40% | 61% | 60 | +0.87% | 55% |
| cn | 缩量回踩 [AI] | 23 | 90 | +0.30% | 57% | 15 | +1.35% | 60% |
| cn | 缩量回踩 | 32 | 134 | +0.19% | 55% | 59 | -0.06% | 53% |
| cn | 放量突破 [AI] | 17 | 41 | +0.13% | 41% | 0 | – | – |
| cn | 放量突破 | 32 | 67 | -1.75% | 37% | 26 | +2.18% | 46% |
| hk | 全球低估值 | 31 | 135 | +0.83% | 60% | 60 | +1.76% | 62% |
| in | 全球低估值 | 30 | 130 | -0.71% | 38% | 55 | -2.84% | 18% |
| jp | 全球低估值 | 30 | 130 | -0.02% | 46% | 55 | -0.93% | 44% |
| kr | 全球低估值 | 31 | 135 | +1.16% | 57% | 60 | +7.01% | 73% |
| tw | 全球低估值 | 31 | 135 | +0.64% | 55% | 60 | +1.82% | 62% |
| us | 全球低估值 | 30 | 118 | +0.22% | 47% | 45 | -0.41% | 49% |
| us | US Momentum Quality | 30 | 119 | -0.35% | 50% | 45 | +0.07% | 44% |

## Same-day risk control (CN, T+5)

Rules plus pre-model red flags use the original candidate pool. Only settled three-way next-open dates enter the means. Deltas appear after ten dates and do not establish statistical significance.

| Strategy | Paired / recorded | Rules | Rules + flags | AI | Flags − rules (pp) | AI − flags (pp) |
|---|---:|---:|---:|---:|---:|---:|
| balanced_alpha | 2 / 9 | +2.13% | +3.71% | +0.28% | – | – |
| blue_chip_income | 1 / 9 | +3.81% | +3.81% | +3.81% | – | – |
| capital_heat | 1 / 9 | -3.52% | -3.52% | -2.65% | – | – |
| dual_low | 1 / 9 | -0.10% | -0.10% | -0.25% | – | – |
| low_volatility_quality | 1 / 9 | -3.83% | -3.83% | -3.28% | – | – |
| momentum_quality | 3 / 9 | +1.51% | +0.15% | +0.49% | – | – |
| oversold_reversal | 4 / 9 | +0.42% | +0.42% | +0.81% | – | – |
| quality_value | 1 / 9 | +0.37% | +0.37% | -1.15% | – | – |
| shrink_pullback | 1 / 9 | -4.55% | -4.55% | -4.75% | – | – |
| volume_breakout | 3 / 9 | -2.17% | -2.01% | -2.01% | – | – |

## Latest session

- **asia** finished 2026-12-24T10:41:26+00:00: 15/15 strategies ok
- **us** finished 2026-12-23T22:34:32+00:00: 2/2 strategies ok

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
