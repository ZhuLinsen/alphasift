# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2026-12-09T14:22:40+00:00 · 469 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 12 | 35 | +2.74% | 60% | 0 | – | – |
| cn | 均衡多因子 | 21 | 80 | +1.72% | 55% | 5 | -2.61% | 20% |
| cn | 蓝筹收益质量 [AI] | 12 | 35 | -1.49% | 49% | 0 | – | – |
| cn | 蓝筹收益质量 | 21 | 80 | -0.15% | 60% | 5 | +2.19% | 60% |
| cn | 资金热度 [AI] | 13 | 40 | +1.09% | 50% | 0 | – | – |
| cn | 资金热度 | 21 | 80 | -0.88% | 48% | 5 | +3.30% | 40% |
| cn | 双低选股 [AI] | 12 | 35 | +0.22% | 63% | 0 | – | – |
| cn | 双低选股 | 21 | 80 | +0.41% | 60% | 5 | -1.90% | 40% |
| cn | 低波质量 [AI] | 13 | 40 | -0.18% | 48% | 0 | – | – |
| cn | 低波质量 | 21 | 80 | +0.81% | 59% | 5 | -1.77% | 20% |
| cn | 趋势质量 [AI] | 13 | 40 | -1.16% | 32% | 0 | – | – |
| cn | 趋势质量 | 21 | 80 | -0.20% | 54% | 5 | -0.93% | 40% |
| cn | 超跌反转 [AI] | 12 | 35 | +2.63% | 77% | 0 | – | – |
| cn | 超跌反转 | 21 | 80 | -0.90% | 45% | 5 | +1.95% | 60% |
| cn | 稳健价值 [AI] | 13 | 40 | +0.06% | 42% | 0 | – | – |
| cn | 稳健价值 | 21 | 80 | +0.75% | 55% | 5 | -0.27% | 40% |
| cn | 缩量回踩 [AI] | 12 | 35 | -0.83% | 51% | 0 | – | – |
| cn | 缩量回踩 | 21 | 79 | +0.07% | 56% | 5 | +5.05% | 100% |
| cn | 放量突破 [AI] | 6 | 6 | +0.21% | 50% | 0 | – | – |
| cn | 放量突破 | 21 | 32 | -3.72% | 31% | 1 | -8.51% | 0% |
| hk | 全球低估值 | 21 | 80 | +0.48% | 55% | 5 | +2.39% | 80% |
| in | 全球低估值 | 20 | 75 | -0.60% | 40% | 5 | -3.06% | 20% |
| jp | 全球低估值 | 20 | 75 | -0.66% | 43% | 5 | +2.35% | 60% |
| kr | 全球低估值 | 21 | 80 | +2.24% | 66% | 5 | +2.78% | 80% |
| tw | 全球低估值 | 21 | 80 | -0.05% | 45% | 5 | -3.45% | 20% |
| us | 全球低估值 | 19 | 70 | +0.37% | 49% | 0 | – | – |
| us | US Momentum Quality | 19 | 70 | -0.16% | 56% | 0 | – | – |

## Latest session

- **asia** finished 2026-12-09T10:42:35+00:00: 15/15 strategies ok
- **us** finished 2026-12-08T22:34:43+00:00: 2/2 strategies ok

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
