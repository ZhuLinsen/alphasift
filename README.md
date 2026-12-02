# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2026-12-02T10:45:51+00:00 · 335 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 7 | 10 | +1.19% | 40% | 0 | – | – |
| cn | 均衡多因子 | 16 | 55 | +0.87% | 53% | 5 | -2.61% | 20% |
| cn | 蓝筹收益质量 [AI] | 7 | 10 | -5.95% | 0% | 0 | – | – |
| cn | 蓝筹收益质量 | 16 | 55 | -0.27% | 56% | 5 | +2.19% | 60% |
| cn | 资金热度 [AI] | 8 | 15 | +4.43% | 73% | 0 | – | – |
| cn | 资金热度 | 16 | 55 | -2.63% | 49% | 5 | +3.30% | 40% |
| cn | 双低选股 [AI] | 7 | 10 | -1.23% | 30% | 0 | – | – |
| cn | 双低选股 | 16 | 55 | -0.04% | 51% | 5 | -1.90% | 40% |
| cn | 低波质量 [AI] | 8 | 15 | -3.96% | 7% | 0 | – | – |
| cn | 低波质量 | 16 | 55 | -0.18% | 53% | 5 | -1.77% | 20% |
| cn | 趋势质量 [AI] | 8 | 15 | -2.78% | 27% | 0 | – | – |
| cn | 趋势质量 | 16 | 55 | -0.43% | 58% | 5 | -0.93% | 40% |
| cn | 超跌反转 [AI] | 7 | 10 | +2.93% | 70% | 0 | – | – |
| cn | 超跌反转 | 16 | 55 | -2.25% | 31% | 5 | +1.95% | 60% |
| cn | 稳健价值 [AI] | 8 | 15 | -4.46% | 0% | 0 | – | – |
| cn | 稳健价值 | 16 | 55 | -0.43% | 45% | 5 | -0.27% | 40% |
| cn | 缩量回踩 [AI] | 7 | 10 | -5.57% | 0% | 0 | – | – |
| cn | 缩量回踩 | 16 | 54 | -0.40% | 50% | 5 | +5.05% | 100% |
| cn | 放量突破 [AI] | 2 | 0 | – | – | 0 | – | – |
| cn | 放量突破 | 16 | 26 | -4.62% | 27% | 1 | -8.51% | 0% |
| hk | 全球低估值 | 16 | 53 | +0.34% | 53% | 0 | – | – |
| in | 全球低估值 | 15 | 45 | -1.46% | 27% | 0 | – | – |
| jp | 全球低估值 | 15 | 46 | -0.51% | 46% | 0 | – | – |
| kr | 全球低估值 | 16 | 50 | +2.52% | 74% | 0 | – | – |
| tw | 全球低估值 | 16 | 50 | -0.23% | 40% | 0 | – | – |
| us | 全球低估值 | 14 | 45 | +1.04% | 51% | 0 | – | – |
| us | US Momentum Quality | 14 | 45 | +0.01% | 60% | 0 | – | – |

## Latest session

- **asia** finished 2026-12-02T10:44:34+00:00: 15/15 strategies ok
- **us** finished 2026-12-01T22:37:12+00:00: 2/2 strategies ok

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
