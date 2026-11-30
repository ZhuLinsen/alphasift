# AlphaSift track record

Every trading day after the close, a GitHub Action runs each built-in strategy with `--no-llm --save-run` and commits the saved run here. Picks are never edited afterwards; the git history is the timestamped record. Each pick is then measured at T+5 / T+10 / T+20 trading days against its market benchmark.

**Dashboard:** https://alphasift.zhulinsen.tech/ · Code: [ZhuLinsen/alphasift](https://github.com/ZhuLinsen/alphasift) · Updated 2026-11-30T10:41:30+00:00 · 282 saved runs

> For research only, not investment advice. From 2026-11-21, entry uses `next_open` (explicitly tracking one-price limit-up untradable blocks); legacy pre-switch runs used signal-day `close`. Returns deduct round-trip costs, ignore dividends, and small samples are noisy.

## Scorecard (T+5 / T+20)

| Market | Strategy | Runs | T+5 n | T+5 excess | T+5 beat | T+20 n | T+20 excess | T+20 beat |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cn | 均衡多因子 [AI] | 5 | 0 | – | – | 0 | – | – |
| cn | 均衡多因子 | 14 | 45 | -0.14% | 56% | 0 | – | – |
| cn | 蓝筹收益质量 [AI] | 5 | 0 | – | – | 0 | – | – |
| cn | 蓝筹收益质量 | 14 | 45 | +0.87% | 69% | 0 | – | – |
| cn | 资金热度 [AI] | 6 | 5 | +5.49% | 100% | 0 | – | – |
| cn | 资金热度 | 14 | 45 | -4.48% | 42% | 0 | – | – |
| cn | 双低选股 [AI] | 5 | 0 | – | – | 0 | – | – |
| cn | 双低选股 | 14 | 45 | +0.26% | 56% | 0 | – | – |
| cn | 低波质量 [AI] | 6 | 5 | -3.40% | 20% | 0 | – | – |
| cn | 低波质量 | 14 | 45 | +0.75% | 64% | 0 | – | – |
| cn | 趋势质量 [AI] | 6 | 5 | -1.18% | 40% | 0 | – | – |
| cn | 趋势质量 | 14 | 45 | +0.32% | 67% | 0 | – | – |
| cn | 超跌反转 [AI] | 5 | 0 | – | – | 0 | – | – |
| cn | 超跌反转 | 14 | 45 | -3.02% | 24% | 0 | – | – |
| cn | 稳健价值 [AI] | 6 | 5 | -4.76% | 0% | 0 | – | – |
| cn | 稳健价值 | 14 | 45 | +0.39% | 56% | 0 | – | – |
| cn | 缩量回踩 [AI] | 5 | 0 | – | – | 0 | – | – |
| cn | 缩量回踩 | 14 | 44 | +0.77% | 61% | 0 | – | – |
| cn | 放量突破 [AI] | 1 | 0 | – | – | 0 | – | – |
| cn | 放量突破 | 14 | 26 | -4.62% | 27% | 0 | – | – |
| hk | 全球低估值 | 14 | 45 | +0.21% | 51% | 0 | – | – |
| in | 全球低估值 | 13 | 40 | -1.68% | 22% | 0 | – | – |
| jp | 全球低估值 | 13 | 40 | -0.79% | 42% | 0 | – | – |
| kr | 全球低估值 | 14 | 45 | +3.17% | 80% | 0 | – | – |
| tw | 全球低估值 | 14 | 45 | -0.48% | 38% | 0 | – | – |
| us | 全球低估值 | 12 | 35 | +0.55% | 51% | 0 | – | – |
| us | US Momentum Quality | 12 | 35 | +0.21% | 63% | 0 | – | – |

## Latest session

- **asia** finished 2026-11-30T10:40:21+00:00: 15/15 strategies ok
- **us** finished 2026-11-27T22:34:41+00:00: 2/2 strategies ok

Raw runs: [`data/runs/`](data/runs) · derived site data: [`site/`](site)
