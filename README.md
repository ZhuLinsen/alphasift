# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2026-12-15T10:44:01+00:00 · 577 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 16 | 55 | +2.56% | 64% | 0 | – | – |
| cn | 均衡多因子 | 25 | 100 | +1.81% | 58% | 25 | -0.51% | 44% |
| cn | 蓝筹收益质量 [AI] | 16 | 55 | -0.96% | 45% | 0 | – | – |
| cn | 蓝筹收益质量 | 25 | 100 | -0.15% | 55% | 25 | +0.79% | 56% |
| cn | 资金热度 [AI] | 17 | 60 | +0.92% | 53% | 0 | – | – |
| cn | 资金热度 | 25 | 100 | -0.57% | 50% | 25 | +3.64% | 56% |
| cn | 双低选股 [AI] | 16 | 55 | +1.79% | 73% | 0 | – | – |
| cn | 双低选股 | 25 | 100 | +1.21% | 66% | 25 | +0.90% | 68% |
| cn | 低波质量 [AI] | 17 | 60 | +0.80% | 62% | 0 | – | – |
| cn | 低波质量 | 25 | 100 | +1.31% | 65% | 25 | -0.16% | 48% |
| cn | 趋势质量 [AI] | 17 | 60 | +0.28% | 47% | 0 | – | – |
| cn | 趋势质量 | 25 | 100 | +0.45% | 57% | 25 | +0.27% | 52% |
| cn | 超跌反转 [AI] | 16 | 55 | +2.62% | 73% | 0 | – | – |
| cn | 超跌反转 | 25 | 100 | -0.21% | 49% | 25 | +0.16% | 44% |
| cn | 稳健价值 [AI] | 17 | 60 | +1.17% | 55% | 0 | – | – |
| cn | 稳健价值 | 25 | 100 | +1.45% | 62% | 25 | +0.77% | 60% |
| cn | 缩量回踩 [AI] | 16 | 55 | +0.61% | 64% | 0 | – | – |
| cn | 缩量回踩 | 25 | 99 | +0.48% | 60% | 24 | +0.26% | 62% |
| cn | 放量突破 [AI] | 10 | 16 | +3.15% | 81% | 0 | – | – |
| cn | 放量突破 | 25 | 42 | -1.64% | 48% | 18 | +4.13% | 56% |
| hk | 全球低估值 | 25 | 100 | +0.51% | 54% | 25 | +1.65% | 60% |
| in | 全球低估值 | 24 | 95 | -0.75% | 37% | 20 | -3.46% | 15% |
| jp | 全球低估值 | 24 | 95 | -0.05% | 49% | 20 | -1.13% | 55% |
| kr | 全球低估值 | 25 | 100 | +2.42% | 67% | 25 | +6.75% | 84% |
| tw | 全球低估值 | 25 | 100 | +0.86% | 56% | 25 | +2.37% | 68% |
| us | 全球低估值 | 23 | 90 | +0.31% | 48% | 15 | +1.90% | 60% |
| us | US Momentum Quality | 23 | 90 | +0.04% | 57% | 15 | -0.20% | 47% |

## Same-day risk control (CN, T+5)

Rules plus pre-model red flags use the original candidate pool. Only settled three-way next-open dates enter the means. Deltas appear after ten dates and do not establish statistical significance.

| Strategy | Paired / recorded | Rules | Rules + flags | AI | Flags − rules (pp) | AI − flags (pp) |
|---|---:|---:|---:|---:|---:|---:|
| balanced_alpha | 0 / 2 | – | – | – | – | – |
| blue_chip_income | 0 / 2 | – | – | – | – | – |
| capital_heat | 0 / 2 | – | – | – | – | – |
| dual_low | 0 / 2 | – | – | – | – | – |
| low_volatility_quality | 0 / 2 | – | – | – | – | – |
| momentum_quality | 0 / 2 | – | – | – | – | – |
| oversold_reversal | 0 / 2 | – | – | – | – | – |
| quality_value | 0 / 2 | – | – | – | – | – |
| shrink_pullback | 0 / 2 | – | – | – | – | – |
| volume_breakout | 0 / 2 | – | – | – | – | – |

## Latest session

- **asia** finished 2026-12-15T10:42:14+00:00: 15/15 strategies ok
- **us** finished 2026-12-14T22:35:38+00:00: 2/2 strategies ok

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
