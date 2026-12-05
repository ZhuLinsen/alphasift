# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2026-12-05T02:27:12+00:00 · 390 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 9 | 20 | +2.73% | 50% | 0 | – | – |
| cn | 均衡多因子 | 18 | 65 | +1.79% | 55% | 5 | -2.61% | 20% |
| cn | 蓝筹收益质量 [AI] | 9 | 20 | -4.11% | 20% | 0 | – | – |
| cn | 蓝筹收益质量 | 18 | 65 | -0.65% | 54% | 5 | +2.19% | 60% |
| cn | 资金热度 [AI] | 10 | 25 | +4.14% | 68% | 0 | – | – |
| cn | 资金热度 | 18 | 65 | -0.23% | 54% | 5 | +3.30% | 40% |
| cn | 双低选股 [AI] | 9 | 20 | -0.62% | 45% | 0 | – | – |
| cn | 双低选股 | 18 | 65 | +0.06% | 54% | 5 | -1.90% | 40% |
| cn | 低波质量 [AI] | 10 | 25 | -2.87% | 24% | 0 | – | – |
| cn | 低波质量 | 18 | 65 | -0.22% | 52% | 5 | -1.77% | 20% |
| cn | 趋势质量 [AI] | 10 | 25 | -0.83% | 32% | 0 | – | – |
| cn | 趋势质量 | 18 | 65 | -0.04% | 55% | 5 | -0.93% | 40% |
| cn | 超跌反转 [AI] | 9 | 20 | +3.35% | 75% | 0 | – | – |
| cn | 超跌反转 | 18 | 65 | -1.41% | 38% | 5 | +1.95% | 60% |
| cn | 稳健价值 [AI] | 10 | 25 | -3.19% | 12% | 0 | – | – |
| cn | 稳健价值 | 18 | 65 | -0.52% | 45% | 5 | -0.27% | 40% |
| cn | 缩量回踩 [AI] | 9 | 20 | -3.83% | 20% | 0 | – | – |
| cn | 缩量回踩 | 18 | 64 | -0.72% | 48% | 5 | +5.05% | 100% |
| cn | 放量突破 [AI] | 3 | 0 | – | – | 0 | – | – |
| cn | 放量突破 | 18 | 26 | -4.62% | 27% | 1 | -8.51% | 0% |
| hk | 全球低估值 | 18 | 65 | +0.87% | 60% | 5 | +2.39% | 80% |
| in | 全球低估值 | 17 | 60 | -0.94% | 35% | 5 | -3.06% | 20% |
| jp | 全球低估值 | 17 | 60 | -0.72% | 43% | 5 | +2.35% | 60% |
| kr | 全球低估值 | 18 | 65 | +1.64% | 65% | 5 | +2.78% | 80% |
| tw | 全球低估值 | 18 | 65 | -1.37% | 32% | 5 | -3.45% | 20% |
| us | 全球低估值 | 17 | 60 | +0.68% | 50% | 0 | – | – |
| us | US Momentum Quality | 17 | 60 | -0.52% | 53% | 0 | – | – |

## Latest session

- **asia** finished 2026-12-04T10:39:53+00:00: 15/15 strategies ok
- **us** finished 2026-12-04T22:34:26+00:00: 2/2 strategies ok

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
