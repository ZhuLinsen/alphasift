# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2026-12-25T22:34:41+00:00 · 784 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 24 | 95 | +2.27% | 61% | 20 | +5.36% | 95% |
| cn | 均衡多因子 | 33 | 140 | +1.68% | 58% | 65 | +1.55% | 60% |
| cn | 蓝筹收益质量 [AI] | 24 | 95 | -0.23% | 49% | 20 | +0.60% | 60% |
| cn | 蓝筹收益质量 | 33 | 140 | +0.10% | 55% | 65 | -0.12% | 46% |
| cn | 资金热度 [AI] | 25 | 100 | +0.93% | 53% | 25 | +0.46% | 52% |
| cn | 资金热度 | 33 | 140 | -0.70% | 48% | 65 | +3.31% | 60% |
| cn | 双低选股 [AI] | 24 | 95 | +1.99% | 74% | 20 | +10.95% | 85% |
| cn | 双低选股 | 33 | 140 | +1.49% | 68% | 65 | +4.43% | 72% |
| cn | 低波质量 [AI] | 25 | 100 | +0.81% | 63% | 25 | +3.27% | 68% |
| cn | 低波质量 | 33 | 140 | +1.05% | 64% | 65 | +0.19% | 45% |
| cn | 趋势质量 [AI] | 25 | 100 | +0.50% | 48% | 25 | +2.98% | 52% |
| cn | 趋势质量 | 33 | 140 | +0.60% | 54% | 65 | +1.17% | 46% |
| cn | 超跌反转 [AI] | 24 | 95 | +2.10% | 64% | 20 | +13.19% | 90% |
| cn | 超跌反转 | 33 | 140 | +0.00% | 49% | 65 | +4.03% | 62% |
| cn | 稳健价值 [AI] | 25 | 100 | +1.32% | 59% | 25 | +4.95% | 80% |
| cn | 稳健价值 | 33 | 140 | +1.60% | 62% | 65 | +1.52% | 57% |
| cn | 缩量回踩 [AI] | 24 | 95 | +0.40% | 59% | 20 | +2.44% | 70% |
| cn | 缩量回踩 | 33 | 139 | +0.25% | 56% | 64 | +0.18% | 55% |
| cn | 放量突破 [AI] | 18 | 46 | +0.40% | 43% | 0 | – | – |
| cn | 放量突破 | 33 | 72 | -1.09% | 40% | 26 | +2.18% | 46% |
| hk | 全球低估值 | 31 | 135 | +0.83% | 60% | 60 | +1.76% | 62% |
| in | 全球低估值 | 30 | 130 | -0.71% | 38% | 55 | -2.84% | 18% |
| jp | 全球低估值 | 31 | 130 | -0.02% | 46% | 55 | -0.93% | 44% |
| kr | 全球低估值 | 31 | 135 | +1.16% | 57% | 60 | +7.01% | 73% |
| tw | 全球低估值 | 31 | 135 | +0.64% | 55% | 60 | +1.82% | 62% |
| us | 全球低估值 | 31 | 130 | +0.30% | 48% | 55 | -0.91% | 47% |
| us | US Momentum Quality | 31 | 130 | -0.35% | 49% | 55 | -0.66% | 40% |

## Same-day risk control (CN, T+5)

Rules plus pre-model red flags use the original candidate pool. Only settled three-way next-open dates enter the means. Deltas appear after ten dates and do not establish statistical significance.

| Strategy | Paired / recorded | Rules | Rules + flags | AI | Flags − rules (pp) | AI − flags (pp) |
|---|---:|---:|---:|---:|---:|---:|
| balanced_alpha | 2 / 10 | +2.13% | +3.71% | +0.28% | – | – |
| blue_chip_income | 1 / 10 | +3.81% | +3.81% | +3.81% | – | – |
| capital_heat | 1 / 10 | -3.52% | -3.52% | -2.65% | – | – |
| dual_low | 2 / 10 | +1.20% | +1.20% | +1.22% | – | – |
| low_volatility_quality | 2 / 10 | -0.91% | -0.91% | +0.03% | – | – |
| momentum_quality | 3 / 10 | +1.51% | +0.15% | +0.49% | – | – |
| oversold_reversal | 4 / 10 | +0.42% | +0.42% | +0.81% | – | – |
| quality_value | 1 / 10 | +0.37% | +0.37% | -1.15% | – | – |
| shrink_pullback | 1 / 10 | -4.55% | -4.55% | -4.75% | – | – |
| volume_breakout | 4 / 10 | +0.30% | +0.67% | -0.87% | – | – |

## Latest session

- **asia** finished 2026-12-25T10:39:47+00:00: 11/11 strategies ok (4 skipped)
- **us** finished 2026-12-25T22:34:32+00:00: 0/0 strategies ok (2 skipped)

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
