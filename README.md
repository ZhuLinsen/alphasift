# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2026-12-10T22:35:52+00:00 · 498 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 13 | 40 | +1.87% | 52% | 0 | – | – |
| cn | 均衡多因子 | 22 | 85 | +1.41% | 52% | 10 | -0.76% | 40% |
| cn | 蓝筹收益质量 [AI] | 13 | 40 | -1.18% | 50% | 0 | – | – |
| cn | 蓝筹收益质量 | 22 | 85 | -0.12% | 59% | 10 | +2.63% | 70% |
| cn | 资金热度 [AI] | 14 | 45 | +0.49% | 47% | 0 | – | – |
| cn | 资金热度 | 22 | 85 | -0.94% | 47% | 10 | +0.70% | 40% |
| cn | 双低选股 [AI] | 13 | 40 | +0.46% | 62% | 0 | – | – |
| cn | 双低选股 | 22 | 85 | +0.50% | 60% | 10 | +0.82% | 70% |
| cn | 低波质量 [AI] | 14 | 45 | +0.29% | 53% | 0 | – | – |
| cn | 低波质量 | 22 | 85 | +1.05% | 61% | 10 | +0.78% | 50% |
| cn | 趋势质量 [AI] | 14 | 45 | -0.51% | 38% | 0 | – | – |
| cn | 趋势质量 | 22 | 85 | -0.10% | 54% | 10 | +0.34% | 50% |
| cn | 超跌反转 [AI] | 13 | 40 | +2.13% | 70% | 0 | – | – |
| cn | 超跌反转 | 22 | 85 | -0.91% | 45% | 10 | +0.01% | 50% |
| cn | 稳健价值 [AI] | 14 | 45 | +0.67% | 47% | 0 | – | – |
| cn | 稳健价值 | 22 | 85 | +1.17% | 58% | 10 | +1.30% | 60% |
| cn | 缩量回踩 [AI] | 13 | 40 | -0.21% | 57% | 0 | – | – |
| cn | 缩量回踩 | 22 | 84 | +0.22% | 57% | 9 | +2.78% | 89% |
| cn | 放量突破 [AI] | 7 | 6 | +0.21% | 50% | 0 | – | – |
| cn | 放量突破 | 22 | 32 | -3.72% | 31% | 5 | +9.92% | 40% |
| hk | 全球低估值 | 22 | 85 | +0.42% | 54% | 10 | +1.55% | 70% |
| in | 全球低估值 | 21 | 80 | -0.45% | 40% | 5 | -3.06% | 20% |
| jp | 全球低估值 | 21 | 80 | -0.55% | 45% | 5 | +2.35% | 60% |
| kr | 全球低估值 | 22 | 85 | +2.64% | 68% | 10 | +6.08% | 90% |
| tw | 全球低估值 | 22 | 85 | +0.28% | 48% | 10 | +0.82% | 50% |
| us | 全球低估值 | 21 | 75 | +0.42% | 48% | 0 | – | – |
| us | US Momentum Quality | 21 | 78 | +0.10% | 59% | 0 | – | – |

## Latest session

- **asia** finished 2026-12-10T10:43:29+00:00: 15/15 strategies ok
- **us** finished 2026-12-10T22:35:38+00:00: 2/2 strategies ok

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
