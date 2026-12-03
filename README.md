# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2026-12-03T10:47:13+00:00 · 361 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 8 | 15 | +3.97% | 53% | 0 | – | – |
| cn | 均衡多因子 | 17 | 60 | +2.01% | 57% | 5 | -2.61% | 20% |
| cn | 蓝筹收益质量 [AI] | 8 | 15 | -5.95% | 0% | 0 | – | – |
| cn | 蓝筹收益质量 | 17 | 60 | -0.82% | 52% | 5 | +2.19% | 60% |
| cn | 资金热度 [AI] | 9 | 20 | +5.65% | 75% | 0 | – | – |
| cn | 资金热度 | 17 | 60 | -0.68% | 53% | 5 | +3.30% | 40% |
| cn | 双低选股 [AI] | 8 | 15 | -1.21% | 33% | 0 | – | – |
| cn | 双低选股 | 17 | 60 | -0.02% | 52% | 5 | -1.90% | 40% |
| cn | 低波质量 [AI] | 9 | 20 | -4.19% | 5% | 0 | – | – |
| cn | 低波质量 | 17 | 60 | -0.57% | 48% | 5 | -1.77% | 20% |
| cn | 趋势质量 [AI] | 9 | 20 | -2.12% | 30% | 0 | – | – |
| cn | 趋势质量 | 17 | 60 | -0.40% | 57% | 5 | -0.93% | 40% |
| cn | 超跌反转 [AI] | 8 | 15 | +3.55% | 67% | 0 | – | – |
| cn | 超跌反转 | 17 | 60 | -1.77% | 33% | 5 | +1.95% | 60% |
| cn | 稳健价值 [AI] | 9 | 20 | -4.36% | 0% | 0 | – | – |
| cn | 稳健价值 | 17 | 60 | -0.68% | 42% | 5 | -0.27% | 40% |
| cn | 缩量回踩 [AI] | 8 | 15 | -5.60% | 0% | 0 | – | – |
| cn | 缩量回踩 | 17 | 59 | -0.88% | 46% | 5 | +5.05% | 100% |
| cn | 放量突破 [AI] | 2 | 0 | – | – | 0 | – | – |
| cn | 放量突破 | 17 | 26 | -4.62% | 27% | 1 | -8.51% | 0% |
| hk | 全球低估值 | 17 | 60 | +0.64% | 57% | 5 | +2.39% | 80% |
| in | 全球低估值 | 16 | 55 | -1.22% | 33% | 0 | – | – |
| jp | 全球低估值 | 16 | 55 | -0.56% | 45% | 5 | +2.35% | 60% |
| kr | 全球低估值 | 17 | 60 | +1.85% | 68% | 5 | +2.78% | 80% |
| tw | 全球低估值 | 17 | 60 | -1.31% | 33% | 5 | -3.45% | 20% |
| us | 全球低估值 | 15 | 50 | +1.04% | 52% | 0 | – | – |
| us | US Momentum Quality | 15 | 50 | -0.25% | 58% | 0 | – | – |

## Latest session

- **asia** finished 2026-12-03T10:45:22+00:00: 15/15 strategies ok
- **us** finished 2026-12-02T22:38:01+00:00: 2/2 strategies ok

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
