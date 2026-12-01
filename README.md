# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2026-12-01T10:46:23+00:00 · 309 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 6 | 5 | +6.79% | 80% | 0 | – | – |
| cn | 均衡多因子 | 15 | 50 | +0.43% | 56% | 0 | – | – |
| cn | 蓝筹收益质量 [AI] | 6 | 5 | -5.28% | 0% | 0 | – | – |
| cn | 蓝筹收益质量 | 15 | 50 | +0.26% | 62% | 0 | – | – |
| cn | 资金热度 [AI] | 7 | 10 | +6.33% | 90% | 0 | – | – |
| cn | 资金热度 | 15 | 50 | -3.17% | 48% | 0 | – | – |
| cn | 双低选股 [AI] | 6 | 5 | -1.64% | 20% | 0 | – | – |
| cn | 双低选股 | 15 | 50 | +0.06% | 52% | 0 | – | – |
| cn | 低波质量 [AI] | 7 | 10 | -3.85% | 10% | 0 | – | – |
| cn | 低波质量 | 15 | 50 | +0.38% | 58% | 0 | – | – |
| cn | 趋势质量 [AI] | 7 | 10 | -1.47% | 30% | 0 | – | – |
| cn | 趋势质量 | 15 | 50 | +0.14% | 62% | 0 | – | – |
| cn | 超跌反转 [AI] | 6 | 5 | +1.03% | 40% | 0 | – | – |
| cn | 超跌反转 | 15 | 50 | -2.75% | 24% | 0 | – | – |
| cn | 稳健价值 [AI] | 7 | 10 | -4.18% | 0% | 0 | – | – |
| cn | 稳健价值 | 15 | 50 | +0.10% | 50% | 0 | – | – |
| cn | 缩量回踩 [AI] | 6 | 5 | -4.99% | 0% | 0 | – | – |
| cn | 缩量回踩 | 15 | 49 | +0.21% | 55% | 0 | – | – |
| cn | 放量突破 [AI] | 2 | 0 | – | – | 0 | – | – |
| cn | 放量突破 | 15 | 26 | -4.62% | 27% | 0 | – | – |
| hk | 全球低估值 | 15 | 50 | +0.29% | 52% | 0 | – | – |
| in | 全球低估值 | 14 | 45 | -1.46% | 27% | 0 | – | – |
| jp | 全球低估值 | 14 | 45 | -0.51% | 47% | 0 | – | – |
| kr | 全球低估值 | 15 | 50 | +2.52% | 74% | 0 | – | – |
| tw | 全球低估值 | 15 | 50 | -0.23% | 40% | 0 | – | – |
| us | 全球低估值 | 13 | 35 | +0.55% | 51% | 0 | – | – |
| us | US Momentum Quality | 13 | 35 | +0.21% | 63% | 0 | – | – |

## Latest session

- **asia** finished 2026-12-01T10:44:51+00:00: 15/15 strategies ok
- **us** finished 2026-11-30T22:34:43+00:00: 2/2 strategies ok

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
