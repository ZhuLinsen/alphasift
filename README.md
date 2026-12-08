# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2026-12-08T22:34:56+00:00 · 444 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 11 | 30 | +3.35% | 67% | 0 | – | – |
| cn | 均衡多因子 | 20 | 75 | +2.04% | 59% | 5 | -2.61% | 20% |
| cn | 蓝筹收益质量 [AI] | 11 | 30 | -1.82% | 47% | 0 | – | – |
| cn | 蓝筹收益质量 | 20 | 75 | -0.19% | 60% | 5 | +2.19% | 60% |
| cn | 资金热度 [AI] | 12 | 35 | +1.98% | 54% | 0 | – | – |
| cn | 资金热度 | 20 | 75 | -0.71% | 48% | 5 | +3.30% | 40% |
| cn | 双低选股 [AI] | 11 | 30 | +0.05% | 60% | 0 | – | – |
| cn | 双低选股 | 20 | 75 | +0.29% | 59% | 5 | -1.90% | 40% |
| cn | 低波质量 [AI] | 12 | 35 | -0.91% | 40% | 0 | – | – |
| cn | 低波质量 | 20 | 75 | +0.47% | 56% | 5 | -1.77% | 20% |
| cn | 趋势质量 [AI] | 12 | 35 | -0.39% | 37% | 0 | – | – |
| cn | 趋势质量 | 20 | 75 | +0.08% | 56% | 5 | -0.93% | 40% |
| cn | 超跌反转 [AI] | 11 | 30 | +2.83% | 77% | 0 | – | – |
| cn | 超跌反转 | 20 | 75 | -1.21% | 41% | 5 | +1.95% | 60% |
| cn | 稳健价值 [AI] | 12 | 35 | -0.71% | 34% | 0 | – | – |
| cn | 稳健价值 | 20 | 75 | +0.44% | 52% | 5 | -0.27% | 40% |
| cn | 缩量回踩 [AI] | 11 | 30 | -1.52% | 43% | 0 | – | – |
| cn | 缩量回踩 | 20 | 74 | -0.03% | 54% | 5 | +5.05% | 100% |
| cn | 放量突破 [AI] | 5 | 6 | +0.21% | 50% | 0 | – | – |
| cn | 放量突破 | 20 | 32 | -3.72% | 31% | 1 | -8.51% | 0% |
| hk | 全球低估值 | 20 | 75 | +0.59% | 57% | 5 | +2.39% | 80% |
| in | 全球低估值 | 19 | 70 | -0.71% | 40% | 5 | -3.06% | 20% |
| jp | 全球低估值 | 19 | 70 | -0.67% | 41% | 5 | +2.35% | 60% |
| kr | 全球低估值 | 20 | 75 | +1.88% | 65% | 5 | +2.78% | 80% |
| tw | 全球低估值 | 20 | 75 | -0.42% | 41% | 5 | -3.45% | 20% |
| us | 全球低估值 | 19 | 70 | +0.37% | 49% | 0 | – | – |
| us | US Momentum Quality | 19 | 66 | -0.39% | 53% | 0 | – | – |

## Latest session

- **asia** finished 2026-12-08T10:41:28+00:00: 15/15 strategies ok
- **us** finished 2026-12-08T22:34:43+00:00: 2/2 strategies ok

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
