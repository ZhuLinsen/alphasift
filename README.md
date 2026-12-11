# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2026-12-11T22:35:16+00:00 · 525 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 14 | 45 | +2.41% | 58% | 0 | – | – |
| cn | 均衡多因子 | 23 | 90 | +1.59% | 53% | 15 | -0.54% | 47% |
| cn | 蓝筹收益质量 [AI] | 14 | 45 | -1.07% | 49% | 0 | – | – |
| cn | 蓝筹收益质量 | 23 | 90 | -0.11% | 58% | 15 | +2.29% | 73% |
| cn | 资金热度 [AI] | 15 | 50 | +0.74% | 50% | 0 | – | – |
| cn | 资金热度 | 23 | 90 | -0.71% | 49% | 15 | +4.36% | 47% |
| cn | 双低选股 [AI] | 14 | 45 | +0.74% | 67% | 0 | – | – |
| cn | 双低选股 | 23 | 90 | +0.62% | 62% | 15 | +1.17% | 73% |
| cn | 低波质量 [AI] | 15 | 50 | +0.50% | 54% | 0 | – | – |
| cn | 低波质量 | 23 | 90 | +1.13% | 61% | 15 | +1.09% | 60% |
| cn | 趋势质量 [AI] | 15 | 50 | +0.11% | 44% | 0 | – | – |
| cn | 趋势质量 | 23 | 90 | +0.18% | 56% | 15 | +0.88% | 60% |
| cn | 超跌反转 [AI] | 14 | 45 | +2.17% | 71% | 0 | – | – |
| cn | 超跌反转 | 23 | 90 | -0.69% | 47% | 15 | -1.46% | 33% |
| cn | 稳健价值 [AI] | 15 | 50 | +1.24% | 52% | 0 | – | – |
| cn | 稳健价值 | 23 | 90 | +1.31% | 59% | 15 | +1.45% | 67% |
| cn | 缩量回踩 [AI] | 14 | 45 | +0.26% | 60% | 0 | – | – |
| cn | 缩量回踩 | 23 | 89 | +0.40% | 58% | 14 | +1.71% | 79% |
| cn | 放量突破 [AI] | 8 | 7 | +0.25% | 57% | 0 | – | – |
| cn | 放量突破 | 23 | 33 | -3.59% | 33% | 8 | +8.32% | 50% |
| hk | 全球低估值 | 23 | 90 | +0.49% | 54% | 15 | +1.55% | 73% |
| in | 全球低估值 | 22 | 85 | -0.55% | 39% | 10 | -3.45% | 20% |
| jp | 全球低估值 | 22 | 85 | -0.33% | 48% | 10 | -0.13% | 60% |
| kr | 全球低估值 | 23 | 90 | +2.69% | 69% | 15 | +7.96% | 93% |
| tw | 全球低估值 | 23 | 90 | +0.53% | 51% | 15 | +2.52% | 60% |
| us | 全球低估值 | 22 | 85 | +0.42% | 48% | 10 | +3.75% | 80% |
| us | US Momentum Quality | 22 | 80 | +0.07% | 57% | 10 | -0.60% | 40% |

## Latest session

- **asia** finished 2026-12-11T10:43:52+00:00: 15/15 strategies ok
- **us** finished 2026-12-11T22:35:05+00:00: 2/2 strategies ok

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
