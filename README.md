# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2026-12-07T10:41:48+00:00 · 415 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 10 | 25 | +3.57% | 60% | 0 | – | – |
| cn | 均衡多因子 | 19 | 70 | +2.08% | 57% | 5 | -2.61% | 20% |
| cn | 蓝筹收益质量 [AI] | 10 | 25 | -2.56% | 36% | 0 | – | – |
| cn | 蓝筹收益质量 | 19 | 70 | -0.34% | 57% | 5 | +2.19% | 60% |
| cn | 资金热度 [AI] | 11 | 30 | +2.62% | 57% | 0 | – | – |
| cn | 资金热度 | 19 | 70 | -0.54% | 50% | 5 | +3.30% | 40% |
| cn | 双低选股 [AI] | 10 | 25 | -0.10% | 56% | 0 | – | – |
| cn | 双低选股 | 19 | 70 | +0.21% | 57% | 5 | -1.90% | 40% |
| cn | 低波质量 [AI] | 11 | 30 | -1.82% | 30% | 0 | – | – |
| cn | 低波质量 | 19 | 70 | +0.11% | 53% | 5 | -1.77% | 20% |
| cn | 趋势质量 [AI] | 11 | 30 | -0.52% | 37% | 0 | – | – |
| cn | 趋势质量 | 19 | 70 | -0.02% | 56% | 5 | -0.93% | 40% |
| cn | 超跌反转 [AI] | 10 | 25 | +3.09% | 80% | 0 | – | – |
| cn | 超跌反转 | 19 | 70 | -1.04% | 43% | 5 | +1.95% | 60% |
| cn | 稳健价值 [AI] | 11 | 30 | -1.60% | 23% | 0 | – | – |
| cn | 稳健价值 | 19 | 70 | +0.05% | 49% | 5 | -0.27% | 40% |
| cn | 缩量回踩 [AI] | 10 | 25 | -2.31% | 36% | 0 | – | – |
| cn | 缩量回踩 | 19 | 69 | -0.20% | 52% | 5 | +5.05% | 100% |
| cn | 放量突破 [AI] | 4 | 2 | -3.20% | 0% | 0 | – | – |
| cn | 放量突破 | 19 | 28 | -4.52% | 25% | 1 | -8.51% | 0% |
| hk | 全球低估值 | 19 | 70 | +0.81% | 60% | 5 | +2.39% | 80% |
| in | 全球低估值 | 18 | 65 | -0.65% | 40% | 5 | -3.06% | 20% |
| jp | 全球低估值 | 18 | 65 | -0.55% | 45% | 5 | +2.35% | 60% |
| kr | 全球低估值 | 19 | 70 | +1.90% | 66% | 5 | +2.78% | 80% |
| tw | 全球低估值 | 19 | 70 | -0.91% | 37% | 5 | -3.45% | 20% |
| us | 全球低估值 | 17 | 60 | +0.68% | 50% | 0 | – | – |
| us | US Momentum Quality | 17 | 60 | -0.52% | 53% | 0 | – | – |

## Latest session

- **asia** finished 2026-12-07T10:40:21+00:00: 15/15 strategies ok
- **us** finished 2026-12-04T22:34:26+00:00: 2/2 strategies ok

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
