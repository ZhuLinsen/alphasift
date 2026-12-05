# -*- coding: utf-8 -*-
"""CLI entry point."""

import argparse
import json
import logging
import os
import sys
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from alphasift import __version__
from alphasift.audit import audit_project
from alphasift.config import Config
from alphasift.doctor import doctor_data_sources, doctor_radar_readiness, write_doctor_report
from alphasift.dsa import check_dsa_readiness
from alphasift.evaluate import evaluate_saved_run, evaluate_saved_runs, evaluate_saved_runs_by_windows
from alphasift.hotspot import (
    append_hotspot_history,
    discover_hotspots,
    get_hotspot_detail,
    hotspot_detail_to_dict,
    save_hotspots_json,
)
from alphasift.industry import fetch_akshare_board_map, save_industry_map
from alphasift.jsonutil import atomic_write_strict_json, atomic_write_text, dumps_strict_json, safe_int
from alphasift.normalize import safe_float as normalize_safe_float
from alphasift.overview import build_overview
from alphasift.performance_history import build_strategy_performance_summary
from alphasift.pipeline import screen
from alphasift.report import (
    build_run_report_payload,
    render_run_report_markdown,
    report_payload_to_json,
    write_run_report,
)
from alphasift.server import serve_api
from alphasift.store import (
    evaluation_result_to_jsonl,
    list_saved_runs,
    load_screen_result,
    save_evaluation_result,
    save_screen_result,
    screen_result_to_jsonl,
)
from alphasift.strategy import compare_strategies, list_strategies, match_strategies
from alphasift.strategy_templates import (
    get_strategy_template,
    list_strategy_templates,
    render_strategy_template,
)


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(prog="alphasift", description="自动选股 Skill")
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--env-file",
        action="append",
        default=None,
        help="加载额外 .env 文件，可重复；用于复用 daily_stock_analysis/daily_ai_assistant 配置",
    )
    sub = parser.add_subparsers(dest="command")

    # screen
    sp = sub.add_parser("screen", help="执行选股")
    sp.add_argument("strategy", help="策略名称")
    sp.add_argument(
        "--market", default="cn",
        help="市场：cn（A 股）、us、hk、jp、kr、tw、in；非 A 股通过 Yahoo 筛选器获取快照",
    )
    sp.add_argument("--max-output", type=int, default=None)
    sp.add_argument("--no-llm", action="store_true", help="不使用 LLM 排序")
    sp.add_argument(
        "--context",
        default=None,
        help="传给 LLM 的市场/新闻/主题上下文，不参与硬筛，只用于候选相对排序",
    )
    sp.add_argument(
        "--context-file",
        action="append",
        default=None,
        help="追加传给 LLM 的上下文文本文件，可重复",
    )
    sp.add_argument(
        "--candidate-context-file",
        action="append",
        default=None,
        help="追加候选级上下文 CSV/JSON/JSONL，需包含 code，可含 news/announcement/fund_flow/text 等列",
    )
    sp.add_argument(
        "--collect-candidate-context",
        action="store_true",
        help="对送入 LLM 的 Top K 候选抓取新闻/公告/资金流线索，默认关闭",
    )
    sp.add_argument(
        "--candidate-context-max-candidates",
        type=int,
        default=None,
        help="最多对前 N 个 LLM 候选抓取外部线索",
    )
    sp.add_argument(
        "--candidate-context-provider",
        action="append",
        default=None,
        help="候选级抓取来源：news、announcement、fund_flow；可重复或逗号分隔",
    )
    sp.add_argument(
        "--industry-map-file",
        action="append",
        default=None,
        help="追加 code->industry/concepts 映射 CSV/JSON/JSONL，可重复",
    )
    sp.add_argument(
        "--industry-provider",
        default=None,
        help="可选行业/概念映射 provider，例如 akshare；默认读取 INDUSTRY_PROVIDER",
    )
    sp.add_argument(
        "--post-analyzer",
        action="append",
        default=None,
        help="追加 L3 后置分析器：scorecard、dsa、external_http；可重复或逗号分隔",
    )
    sp.add_argument(
        "--no-post-analysis",
        action="store_true",
        help="关闭默认 L3 后置评分器和其他后置分析器",
    )
    sp.add_argument(
        "--post-analysis-max-picks",
        type=int,
        default=None,
        help="最多对前 N 只候选运行 L3 后置分析器",
    )
    sp.add_argument("--deep-analysis", action="store_true", help="兼容参数：等同启用 --post-analyzer dsa")
    sp.add_argument(
        "--deep-analysis-max-picks",
        type=int,
        default=None,
        help="最多对前 N 只候选调用 DSA（默认使用环境变量或 3）",
    )
    sp.add_argument(
        "--daily-enrich",
        dest="daily_enrich",
        action="store_true",
        default=None,
        help="对 L1 后的 Top N 候选补充日 K 特征",
    )
    sp.add_argument(
        "--no-daily-enrich",
        dest="daily_enrich",
        action="store_false",
        help="即使环境变量开启也不做可选日 K 增强；策略必需的日 K 过滤仍会执行",
    )
    sp.add_argument(
        "--daily-enrich-max-candidates",
        type=int,
        default=None,
        help="日 K 增强最多处理的候选数",
    )
    sp.add_argument("--explain-filters", action="store_true", help="输出 hard filter waterfall 诊断")
    sp.add_argument("--save-run", action="store_true", help="保存本次运行到 ALPHASIFT_DATA_DIR/runs")
    sp.add_argument("--output", default=None, help="额外写出结果到指定路径")
    sp.add_argument("--jsonl", action="store_true", help="以 JSONL 输出")
    sp.add_argument("--explain", action="store_true", help="输出紧凑可读摘要")

    # markets
    mkp = sub.add_parser("markets", help="列出支持的多市场元数据与交易时段规范")
    mkp.add_argument("--market", default=None, help="只查看单个市场规范（cn/us/hk/jp/kr/tw/in）")
    mkp.add_argument("--json", action="store_true", help="以 JSON 输出市场规范元数据")

    # strategies
    stp = sub.add_parser("strategies", help="列出可用策略")
    stp.add_argument("--json", action="store_true", help="以 JSON 输出完整策略目录元数据")
    stp.add_argument("--explain", action="store_true", help="输出包含数据依赖和主要因子的可读策略目录")
    stp.add_argument("--compare", nargs=2, metavar=("BASE", "TARGET"), help="对比两套策略的风格、依赖、硬筛和权重")
    stp.add_argument("--templates", action="store_true", help="列出可复用的策略编写模板")
    stp.add_argument("--template", default=None, help="输出指定策略模板 YAML")
    stp.add_argument("--risk-profile", default=None, help="按风险风格匹配：defensive / balanced / aggressive")
    stp.add_argument("--holding-period", default=None, help="按持有周期匹配：short_term / swing / watchlist")
    stp.add_argument("--execution-style", default=None, help="按执行风格匹配，例如 mean_reversion / breakout")
    stp.add_argument("--market-regime", action="append", default=None, help="按行情环境匹配，可重复或逗号分隔")
    stp.add_argument("--capital-profile", default=None, help="按流动性/容量风格匹配")
    stp.add_argument("--data-requirement", action="append", default=None, help="按数据依赖匹配，可重复或逗号分隔")
    stp.add_argument("--tag", action="append", default=None, help="按策略标签匹配，可重复或逗号分隔")
    stp.add_argument("--category", default=None, help="按策略分类匹配")
    stp.add_argument(
        "--daily-required",
        choices=["any", "true", "false"],
        default="any",
        help="按是否依赖日 K 特征匹配",
    )
    stp.add_argument("--strict", action="store_true", help="只返回满足全部匹配条件的策略")
    stp.add_argument("--limit", type=int, default=None, help="最多返回 N 个策略匹配结果")

    # evaluate
    ep = sub.add_parser("evaluate", help="用最新快照评估已保存的选股结果")
    ep.add_argument("run", help="run_id 或保存的 run JSON 文件路径")
    ep.add_argument("--save", action="store_true", help="保存评估结果到 ALPHASIFT_DATA_DIR/evaluations")
    ep.add_argument("--output", default=None, help="额外写出评估结果到指定路径")
    ep.add_argument("--jsonl", action="store_true", help="以 JSONL 输出")
    ep.add_argument("--explain", action="store_true", help="输出紧凑可读摘要")
    ep.add_argument("--cost-bps", type=float, default=None, help="评估收益扣除的往返成本，单位 bps")
    ep.add_argument("--follow-through-pct", type=float, default=None, help="突破延续判定的最低收益百分比")
    ep.add_argument("--failed-breakout-pct", type=float, default=None, help="突破失败判定的最高收益百分比")
    ep.add_argument("--with-price-path", action="store_true", help="额外抓取日 K 路径，计算最大回撤和最大浮盈")
    ep.add_argument("--price-path-lookback-days", type=int, default=None, help="价格路径日 K 回看天数")
    ep.add_argument("--window", type=int, help="单个 T+N 交易日窗口，例如 5")

    # evaluate-batch
    ebp = sub.add_parser("evaluate-batch", help="批量评估最近保存的选股结果并按策略聚合")
    ebp.add_argument("--limit", type=int, default=20, help="最多评估最近 N 个 run")
    ebp.add_argument("--strategy", default=None, help="只评估指定策略")
    ebp.add_argument("--market", default="cn", help="只评估指定市场的 run（cn / us / hk / jp / kr / tw / in），批量共用一个快照，市场必须一致")
    ebp.add_argument("--output", default=None, help="额外写出批量评估 JSON 到指定路径")
    ebp.add_argument("--json", action="store_true", help="以 JSON 输出")
    ebp.add_argument("--explain", action="store_true", help="输出紧凑可读摘要")
    ebp.add_argument("--cost-bps", type=float, default=None, help="评估收益扣除的往返成本，单位 bps")
    ebp.add_argument("--follow-through-pct", type=float, default=None, help="突破延续判定的最低收益百分比")
    ebp.add_argument("--failed-breakout-pct", type=float, default=None, help="突破失败判定的最高收益百分比")
    ebp.add_argument("--with-price-path", action="store_true", help="额外抓取日 K 路径，计算最大回撤和最大浮盈")
    ebp.add_argument("--price-path-lookback-days", type=int, default=None, help="价格路径日 K 回看天数")
    ebp.add_argument("--failure-samples", type=int, default=5, help="失败样本复盘最多展示 N 条，0 表示只输出聚合")

    # performance
    pp = sub.add_parser("performance", help="汇总已保存 evaluation 的策略后验表现")
    pp.add_argument("--limit", type=int, default=100, help="最多读取最近 N 个已保存 evaluation")
    pp.add_argument("--strategy", default=None, help="只汇总指定策略")
    pp.add_argument("--json", action="store_true", help="以 JSON 输出")
    pp.add_argument("--explain", action="store_true", help="输出紧凑可读摘要")

    # evaluate-strategies
    esp = sub.add_parser("evaluate-strategies", help="生成策略级评估 summary")
    esp.add_argument("--limit", type=int, default=20, help="最多评估最近 N 个 run")
    esp.add_argument("--strategy", default=None, help="只评估指定策略")
    esp.add_argument("--market", default="cn", help="只评估指定市场的 run（cn / us / hk / jp / kr / tw / in），批量共用一个快照，市场必须一致")
    esp.add_argument("--output", default=None, help="额外写出策略评估 JSON 到指定路径")
    esp.add_argument("--json", action="store_true", help="以 JSON 输出")
    esp.add_argument("--explain", action="store_true", help="输出紧凑可读摘要")
    esp.add_argument("--cost-bps", type=float, default=None, help="评估收益扣除的往返成本，单位 bps")
    esp.add_argument("--follow-through-pct", type=float, default=None, help="突破延续判定的最低收益百分比")
    esp.add_argument("--failed-breakout-pct", type=float, default=None, help="突破失败判定的最高收益百分比")
    esp.add_argument("--with-price-path", action="store_true", help="额外抓取日 K 路径，计算最大回撤和最大浮盈")
    esp.add_argument("--price-path-lookback-days", type=int, default=None, help="价格路径日 K 回看天数")
    esp.add_argument("--failure-samples", type=int, default=5, help="失败样本复盘最多展示 N 条，0 表示只输出聚合")
    esp.add_argument(
        "--window",
        default=None,
        help=(
            "逗号分隔的 T+N 交易日窗口，例如 5,10,20：按截止日后第 N 根日 K 收盘计算收益，"
            "并与所在市场基准指数同期收益对比；未满 N 日的记为 pending。和 --price-path-lookback-days 互斥"
        ),
    )
    for command in (ep, esp):
        command.add_argument(
            "--entry-mode", choices=("close", "next_open"), default="close",
            help="T+N 入场价：close 为截止日收盘（默认），next_open 为之后首根日 K 的开盘价",
        )

    # runs
    rp = sub.add_parser("runs", help="列出已保存的运行")
    rp.add_argument("--limit", type=int, default=20)
    rp.add_argument("--strategy", default=None, help="只列出指定策略的运行")
    rp.add_argument("--json", action="store_true", help="以 JSON 输出完整运行元数据")

    # overview
    op = sub.add_parser("overview", help="输出 UI/agent 总览：策略、数据源健康和最近运行")
    op.add_argument("--strategy", default=None, help="聚焦指定策略，同时过滤最近运行")
    op.add_argument("--runs-limit", type=int, default=5, help="最近运行最多返回 N 条")
    op.add_argument("--live-data-check", action="store_true", help="执行真实数据源 smoke check；默认只读健康状态")
    op.add_argument("--risk-profile", default=None, help="推荐策略风险风格：defensive / balanced / aggressive")
    op.add_argument("--holding-period", default=None, help="推荐策略持有周期：short_term / swing / watchlist")
    op.add_argument("--execution-style", default=None, help="推荐策略执行风格，例如 mean_reversion / breakout")
    op.add_argument("--market-regime", action="append", default=None, help="推荐策略行情环境，可重复或逗号分隔")
    op.add_argument("--capital-profile", default=None, help="推荐策略流动性/容量风格")
    op.add_argument("--data-requirement", action="append", default=None, help="推荐策略数据依赖，可重复或逗号分隔")
    op.add_argument("--tag", action="append", default=None, help="推荐策略标签，可重复或逗号分隔")
    op.add_argument("--category", default=None, help="推荐策略分类")
    op.add_argument(
        "--daily-required",
        choices=["any", "true", "false"],
        default="any",
        help="按是否依赖日 K 特征推荐策略",
    )
    op.add_argument("--strict", action="store_true", help="只推荐满足全部策略偏好的候选")
    op.add_argument("--match-limit", type=int, default=5, help="最多返回 N 个策略推荐")
    op.add_argument("--output", default=None, help="额外写出 overview JSON")
    op.add_argument("--json", action="store_true", help="以 JSON 输出")
    op.add_argument("--explain", action="store_true", help="输出紧凑可读摘要")

    # serve
    svp = sub.add_parser("serve", help="启动本地交互式工作台与只读 JSON API")
    svp.add_argument("--host", default="127.0.0.1", help="监听地址，默认 127.0.0.1")
    svp.add_argument("--port", type=int, default=8765, help="监听端口，默认 8765")

    # ui
    uip = sub.add_parser("ui", help="一键启动本地交互式量化选股工作台（默认自动打开浏览器）")
    uip.add_argument("--host", default="127.0.0.1", help="监听地址，默认 127.0.0.1")
    uip.add_argument("--port", type=int, default=8765, help="监听端口，默认 8765")
    uip.add_argument("--no-open", action="store_true", help="启动服务但不自动打开浏览器")

    # mcp
    sub.add_parser("mcp", help="启动零依赖 STDIO MCP 服务器（供 Claude Code / Cursor / Codex / OpenClaw 调用）")

    # report
    rep = sub.add_parser("report", help="把已保存运行生成为 Markdown/JSON 报告")
    rep.add_argument("run", help="run_id 或保存的 run JSON 文件路径")
    rep.add_argument("--output", default=None, help="写出报告路径；默认打印到 stdout")
    rep.add_argument("--json", action="store_true", help="输出 UI/agent 可消费的 JSON payload")
    rep.add_argument("--max-picks", type=int, default=10, help="报告中最多展示前 N 只候选")
    rep.add_argument("--evaluate", action="store_true", help="生成报告前附带最新 T+N 评估")
    rep.add_argument("--cost-bps", type=float, default=None, help="评估收益扣除的往返成本，单位 bps")
    rep.add_argument("--follow-through-pct", type=float, default=None, help="突破延续判定的最低收益百分比")
    rep.add_argument("--failed-breakout-pct", type=float, default=None, help="突破失败判定的最高收益百分比")
    rep.add_argument("--with-price-path", action="store_true", help="附带评估时抓取日 K 路径")
    rep.add_argument("--price-path-lookback-days", type=int, default=None, help="价格路径日 K 回看天数")

    # industry-cache
    icp = sub.add_parser("industry-cache", help="刷新行业/概念映射缓存文件")
    icp.add_argument("--provider", default="akshare", choices=["akshare"], help="行业/概念 provider")
    icp.add_argument("--max-boards", type=int, default=80, help="最多抓取行业和概念板块数")
    icp.add_argument("--output", default="data/industry_map.csv", help="输出 CSV/JSON 路径")
    icp.add_argument("--explain", action="store_true", help="输出紧凑摘要")

    # hotspots
    hp = sub.add_parser("hotspots", help="发现并排序热点概念/行业")
    hp.add_argument("--top", type=int, default=20, help="输出前 N 个热点")
    hp.add_argument("--provider", default="akshare", help="热点 provider：akshare 或 none")
    hp.add_argument("--max-boards", type=int, default=80, help="每类最多读取 N 个板块")
    hp.add_argument("--history-path", default=None, help="读取热点 history JSONL 并回填趋势")
    hp.add_argument("--fallback-cache", default=None, help="live provider 失败/无数据时读取 last-good 热点缓存")
    hp.add_argument("--output", default=None, help="额外写出热点 JSON")
    hp.add_argument("--explain", action="store_true", help="输出紧凑摘要")

    hdp = sub.add_parser("hotspot", help="查看单个热点详情")
    hdp.add_argument("topic", help="热点/概念/行业名称")
    hdp.add_argument("--provider", default="akshare", help="热点 provider：akshare 或 none")
    hdp.add_argument("--top-stocks", type=int, default=10, help="输出前 N 只热点成分股")
    hdp.add_argument("--history-path", default=None, help="读取热点 history JSONL 并回填趋势")
    hdp.add_argument("--fallback-cache", default=None, help="live provider 失败/无数据时读取 last-good 热点缓存")
    hdp.add_argument("--timeline", action="store_true", help="加载并展示热点时间线")
    hdp.add_argument("--timeline-path", default=None, help="热点时间线 JSONL")
    hdp.add_argument("--output", default=None, help="额外写出详情 JSON")
    hdp.add_argument("--explain", action="store_true", help="输出紧凑摘要")

    hcp = sub.add_parser("hotspot-cache", help="刷新热点排行缓存并追加 history")
    hcp.add_argument("--top", type=int, default=20, help="缓存前 N 个热点")
    hcp.add_argument("--provider", default="akshare", help="热点 provider：akshare 或 none")
    hcp.add_argument("--max-boards", type=int, default=80, help="每类最多读取 N 个板块")
    hcp.add_argument("--history-path", default="data/hotspot.history.jsonl", help="追加写入 history JSONL")
    hcp.add_argument("--output", default="data/hotspots.json", help="输出热点 JSON")
    hcp.add_argument("--explain", action="store_true", help="输出紧凑摘要")

    # audit
    ap = sub.add_parser("audit", help="评估项目能力、策略配置覆盖和已知短板")
    ap.add_argument("--json", action="store_true", help="以 JSON 输出")

    # doctor
    dp = sub.add_parser("doctor", help="诊断运行环境和数据源")
    doctor_sub = dp.add_subparsers(dest="doctor_command")
    dsp = doctor_sub.add_parser("data-sources", help="诊断 snapshot / daily 数据源状态")
    dsp.add_argument("--snapshot-source", action="append", default=None, help="snapshot 来源，可重复或逗号分隔")
    dsp.add_argument("--daily-source", default=None, help="daily K 来源，默认使用 DAILY_SOURCE/config")
    dsp.add_argument("--daily-code", default="000001", help="daily K smoke test 股票代码，默认 000001；非 A 股默认用该市场的代表性股票")
    dsp.add_argument(
        "--market", default=None,
        help="诊断的市场：cn / us / hk / jp / kr / tw / in；默认 cn，若 --strategy 不支持 cn 则取其第一个市场",
    )
    dsp.add_argument("--strategy", default=None, help="按指定策略的必需 snapshot/daily 字段做数据源预检")
    dsp.add_argument("--all-strategies", action="store_true", help="按所有策略的字段并集做数据源覆盖矩阵")
    dsp.add_argument("--compare-snapshot-sources", action="store_true", help="逐个检查 snapshot 源字段覆盖和代码交集")
    dsp.add_argument("--no-live", action="store_true", help="只输出配置和内存 health，不发起网络取数")
    dsp.add_argument("--no-daily", action="store_true", help="跳过 daily K smoke test")
    dsp.add_argument("--output", default=None, help="额外写出 JSON 诊断报告")
    dsp.add_argument("--json", action="store_true", help="以 JSON 输出")
    dsp.add_argument("--explain", action="store_true", help="输出紧凑可读摘要")
    drp = doctor_sub.add_parser("dsa-readiness", help="诊断可选 DSA 分析服务可用性")
    drp.add_argument("--api-url", default=None, help="DSA base URL 或 analyze endpoint；默认读取 DSA_API_URL")
    drp.add_argument("--timeout-sec", type=float, default=5.0, help="readiness probe 超时秒数")
    drp.add_argument("--output", default=None, help="额外写出 JSON 诊断报告")
    drp.add_argument("--json", action="store_true", help="以 JSON 输出")
    drp.add_argument("--explain", action="store_true", help="输出紧凑可读摘要")
    rdp = doctor_sub.add_parser("radar", help="检查 A 股日线包、形态模板、AI 赛道与 IM 推送就绪状态")
    rdp.add_argument("--pack-dir", default=None, help="A 股日线包目录，默认读取 ALPHASIFT_PACK_DIR")
    rdp.add_argument("--trade-date", default=None, help="预期交易日 YYYY-MM-DD")
    rdp.add_argument("--json", action="store_true", help="以 JSON 输出")
    rdp.add_argument("--explain", action="store_true", help="输出紧凑可读摘要")
    rdp.add_argument("--strict-pack", action="store_true", help="若日线包无效或为空则以非零退出码失败")
    rdp.add_argument("--require-fresh", action="store_true", help="若日线包未达到预期交易日则以非零退出码失败")

    pp = sub.add_parser("pack", help="管理 A 股离线日线包")
    pack_sub = pp.add_subparsers(dest="pack_command", required=True)
    pull_parser = pack_sub.add_parser("pull", help="从 GitHub Release 拉取并校验数据包")
    pull_parser.add_argument("--tag", default=None, help="Release 标签，默认 data-cn")
    pull_parser.add_argument("--trade-date", default=None, help="预期交易日 YYYY-MM-DD（轮询新鲜度用）")
    pull_parser.add_argument("--wait-sec", type=float, default=0.0, help="若远端包未更新至目标日，最多等待秒数，默认 0")
    pull_parser.add_argument("--poll-sec", type=float, default=30.0, help="轮询间隔秒数，默认 30")
    info_parser = pack_sub.add_parser("info", help="查看已校验的数据包及新鲜度")
    info_parser.add_argument("--trade-date", help="预期交易日 YYYY-MM-DD，默认按 A 股收盘时间估算")
    build_parser = pack_sub.add_parser("build", help="用日线历史回填 A 股日线包")
    build_parser.add_argument(
        "--source", choices=["auto", "baostock", "yfinance", "daily"], default="auto",
        help="历史数据源：baostock、yfinance、daily（现有新浪和腾讯日线源）或 auto（Baostock 可连时优先，否则走批量 yfinance）",
    )
    build_parser.add_argument("--days", type=int, help="回填交易日数量，默认 250")
    build_parser.add_argument("--codes-limit", type=int, help="仅处理排序后的前 N 个代码，用于小样本验证")
    build_parser.add_argument("--trade-date", help="回填截止日期 YYYY-MM-DD")

    # quickstart
    qp = sub.add_parser(
        "quickstart",
        help="一键演示：列出策略 → 跑一个无 LLM 的 dual_low → 输出排名摘要",
    )
    qp.add_argument("--strategy", default="dual_low", help="演示用策略，默认 dual_low")
    qp.add_argument("--max-output", type=int, default=5, help="演示输出候选数")

    # market-stats (CN pack only)
    msp = sub.add_parser("market-stats", help="计算 A 股离线日线包的客观盘面宽度、连板梯队与阶段标签")
    msp.add_argument("--pack-dir", default=None, help="A 股日线包目录，默认读取 ALPHASIFT_PACK_DIR")
    msp.add_argument("--trade-date", default=None, help="指定交易日 YYYY-MM-DD（仅计算至该日，无前瞻）")
    msp.add_argument("--days", type=int, default=1, help="输出最近 N 个交易日统计，默认 1")
    msp.add_argument("--json", action="store_true", help="以 JSON 输出")
    msp.add_argument("--explain", action="store_true", help="输出紧凑可读摘要")

    # patterns (CN pack only)
    patp = sub.add_parser("patterns", help="A 股日线矩阵形态管理、扫描与 250 日 next_open 回放")
    pat_sub = patp.add_subparsers(dest="patterns_command", required=True)
    pat_list = pat_sub.add_parser("list", help="列出内置 A 股形态模板")
    pat_list.add_argument("--include-experimental", action="store_true", help="包含尚未达毕业门槛的 experimental 形态")
    pat_list.add_argument("--json", action="store_true", help="以 JSON 输出")

    pat_scan = pat_sub.add_parser("scan", help="使用 A 股日线包进行无状态形态扫描")
    pat_scan.add_argument("--pack-dir", default=None, help="A 股日线包目录，默认读取 ALPHASIFT_PACK_DIR")
    pat_scan.add_argument("--pattern", action="append", default=None, help="只扫描指定形态，可重复")
    pat_scan.add_argument("--trade-date", default=None, help="按截止交易日扫描（无前瞻）")
    pat_scan.add_argument("--include-experimental", action="store_true", help="同时扫描 experimental 形态")
    pat_scan.add_argument("--limit", type=int, default=20, help="--explain 模式下每个形态最多展示前 N 只，默认 20")
    pat_scan.add_argument("--json", action="store_true", help="以 JSON 输出")
    pat_scan.add_argument("--explain", action="store_true", help="输出紧凑可读摘要")

    pat_replay = pat_sub.add_parser("replay", help="对形态做 250 日 next_open 回放、阶段切片与毕业门槛判定")
    pat_replay.add_argument("--pack-dir", default=None, help="A 股日线包目录，默认读取 ALPHASIFT_PACK_DIR")
    pat_replay.add_argument("--pattern", action="append", default=None, help="只回放指定形态，可重复")
    pat_replay.add_argument("--benchmark-csv", default=None, help="可选基准 OHLC CSV（date,open,close）")
    pat_replay.add_argument("--warmup-days", type=int, default=60, help="形态预热交易日数，默认 60")
    pat_replay.add_argument("--cost-bps", type=float, default=0.0, help="扣减双边交易成本（bps）")
    pat_replay.add_argument("--output-json", default=None, help="写出 JSON 回放报告")
    pat_replay.add_argument("--output-md", default=None, help="写出 Markdown 回放报告")
    pat_replay.add_argument(
        "--allowed-regimes",
        default=None,
        help="仅保留指定市场情绪阶段（逗号分隔，支持 freezing/startup/main_up/divergence/ebb/neutral 或中文标签）",
    )
    pat_replay.add_argument(
        "--exclude-regimes",
        default=None,
        help="剔除指定市场情绪阶段（逗号分隔，例如 freezing,ebb）",
    )
    pat_replay.add_argument(
        "--max-overhead-pct",
        type=float,
        default=None,
        help="仅保留上方 10% 套牢筹码占比严格低于该百分数的信号（例如 15 表示 <15%）",
    )
    pat_replay.add_argument("--json", action="store_true", help="以 JSON 输出")

    # daily-report (CN daily report + multi-market digest + IM card + idempotent push)
    drpt = sub.add_parser("daily-report", help="生成盘后结构化日报 report.json、<1200 字卡片并支持多通道幂等推送")
    drpt.add_argument("--markets", default="cn", help="目标市场列表（逗号分隔；默认 cn，支持 us,hk,jp,kr,tw,in 海外简报）")
    drpt.add_argument("--pack-dir", default=None, help="A 股日线包目录，默认读取 ALPHASIFT_PACK_DIR")
    drpt.add_argument("--trade-date", default=None, help="指定交易日 YYYY-MM-DD")
    drpt.add_argument("--run-id", action="append", default=None, help="附加已保存策略运行 ID/路径，可重复")
    drpt.add_argument("--runs-dir", default=None, help="从目录自动附带该日保存的策略运行")
    drpt.add_argument("--patterns-json", default=None, help="可选 patterns.json / replay.json 路径，补充形态历史期望标注")
    drpt.add_argument("--no-announcements", action="store_true", help="跳过候选股近期公告负面关键词排雷")
    drpt.add_argument("--no-news", action="store_true", help="跳过市场热点快讯与焦点个股新闻催化抓取")
    drpt.add_argument("--expected-trade-date", default=None, help="目标 A 股交易日 YYYY-MM-DD；旧包将标记降级且默认不推送")
    drpt.add_argument(
        "--allow-stale-pack",
        action="store_true",
        help="允许使用落后于 expected-trade-date 的日线包生成带旧包标记的降级日报",
    )
    drpt.add_argument("--detail-url", default=None, help="覆盖 IM 卡片里的看板详情链接（传空字符串隐藏）")
    drpt.add_argument(
        "--ai-brief",
        choices=["auto", "on", "off"],
        default="auto",
        help="生成 AI 盘后综述简报模式：auto(有 LLM Key 时启用)、on、off",
    )
    drpt.add_argument("--announcement-max-codes", type=int, default=20, help="公告排雷最多抽检前 N 只候选，默认 20")
    drpt.add_argument("--output-json", default=None, help="写出 DailyReport report.json 路径")
    drpt.add_argument("--output-card", default=None, help="额外写出 <1200 字 IM Markdown 卡片路径")
    drpt.add_argument("--output-html", default=None, help="额外写出可打印独立 HTML 研报路径")
    drpt.add_argument("--push", action="store_true", help="按 NOTIFY_URLS / 已配置渠道幂等推送（支持企微/飞书/钉钉/PushPlus/Server酱/Bark/邮件/Telegram/Discord/Slack/ntfy/Webhook；无配置静默跳过）")
    drpt.add_argument("--channel", action="append", default=None, help="仅推送指定渠道（wecom/feishu/dingtalk/pushplus/serverchan/bark/email/telegram/discord/slack/ntfy/custom/apprise），可重复")
    drpt.add_argument("--force-push", action="store_true", help="忽略同交易日幂等锁强制重发")
    drpt.add_argument("--dry-run-push", action="store_true", help="演练推送流程，不实际发送请求也不写状态")
    drpt.add_argument("--json", action="store_true", help="以 JSON 输出")
    drpt.add_argument("--explain", action="store_true", help="输出紧凑摘要与 IM 卡片预览")

    # notify (channel readiness & connectivity test)
    ntfy = sub.add_parser("notify", help="检查推送渠道配置（支持 1 行 NOTIFY_URLS）或发送连通性测试消息")
    ntfy_sub = ntfy.add_subparsers(dest="notify_action", required=True)
    ntfy_status = ntfy_sub.add_parser("status", help="查看已配置推送渠道与幂等账本路径（不输出任何密钥）")
    ntfy_status.add_argument("--json", action="store_true", help="以 JSON 输出")
    ntfy_test = ntfy_sub.add_parser("test", help="向已配置渠道发送一次非持久化测试消息（不污染日报幂等锁）")
    ntfy_test.add_argument("--channel", action="append", default=None, help="仅测试指定渠道（wecom/feishu/dingtalk/pushplus/serverchan/bark/email/telegram/discord/slack/ntfy/custom/apprise），可重复")
    ntfy_test.add_argument("--dry-run", action="store_true", help="演练流程，不发送实际 HTTP 请求")
    ntfy_test.add_argument("--json", action="store_true", help="以 JSON 输出")

    chkp = sub.add_parser("check", help="单股三维体检：行情/K线、全策略硬过滤命中与失败原因、形态与公告排雷")
    chkp.add_argument("code", help="股票代码（如 600519 / 000001 / NVDA / 0700.HK）")
    chkp.add_argument("--market", default="cn", help="市场代码：cn/us/hk/jp/kr/tw/in（默认 cn）")
    chkp.add_argument("--pack-dir", default=None, help="A 股离线日线包目录（默认自动读取 data/pack/cn）")
    chkp.add_argument("--announcements", action="store_true", help="A 股开启实时公告负面关键词排查")
    chkp.add_argument("--no-live", action="store_true", help="仅使用离线日线包与本地历史运行记录，不发网络请求")
    chkp.add_argument("--runs-limit", type=int, default=30, help="检索最近 N 条本地已保存运行记录（默认 30）")
    chkp.add_argument("--json", action="store_true", help="以严格 JSON 输出完整诊断结果")

    args = parser.parse_args()
    _apply_env_file_args(args.env_file)

    if args.command == "screen":
        config = Config.from_env()
        if args.no_post_analysis and (args.post_analyzer or args.deep_analysis):
            parser.error("--no-post-analysis cannot be combined with --post-analyzer or --deep-analysis")
        post_analyzers = []
        if not args.no_post_analysis:
            post_analyzers = list(config.post_analyzers)
            if args.post_analyzer:
                post_analyzers.extend(args.post_analyzer)
        result = screen(
            args.strategy,
            market=args.market,
            max_output=args.max_output,
            use_llm=not args.no_llm,
            llm_context=args.context,
            llm_context_files=args.context_file,
            candidate_context_files=args.candidate_context_file,
            collect_llm_candidate_context=args.collect_candidate_context or None,
            candidate_context_max_candidates=args.candidate_context_max_candidates,
            candidate_context_providers=_split_csv_args(args.candidate_context_provider),
            industry_map_files=args.industry_map_file,
            industry_provider=args.industry_provider,
            post_analyzers=post_analyzers,
            post_analysis_max_picks=args.post_analysis_max_picks,
            daily_enrich=args.daily_enrich,
            daily_enrich_max_candidates=args.daily_enrich_max_candidates,
            explain_filters=args.explain_filters,
            deep_analysis=args.deep_analysis,
            deep_analysis_max_picks=args.deep_analysis_max_picks,
            config=config,
        )
        if args.save_run:
            save_screen_result(result, data_dir=config.data_dir)
        if args.output:
            save_screen_result(result, data_dir=config.data_dir, path=args.output, jsonl=args.jsonl)
        if args.explain:
            print(_format_screen_explain(result))
        elif args.jsonl:
            print("\n".join(screen_result_to_jsonl(result)))
        else:
            print(dumps_strict_json(asdict(result), indent=2))

    elif args.command == "check":
        from alphasift.diagnose import diagnose_stock, render_diagnosis_markdown

        config = Config.from_env()
        try:
            diag = diagnose_stock(
                args.code,
                market=args.market,
                config=config,
                pack_dir_override=Path(args.pack_dir) if args.pack_dir else None,
                include_announcements=bool(args.announcements),
                allow_live_fetch=not bool(args.no_live),
                runs_limit=args.runs_limit,
            )
        except ValueError as exc:
            parser.error(str(exc))
        if args.json:
            print(dumps_strict_json(diag, indent=2))
        else:
            print(render_diagnosis_markdown(diag))

    elif args.command == "markets":
        from alphasift.markets import MARKETS, get_market

        market_arg = str(getattr(args, "market", "") or "").strip().lower()
        if market_arg:
            try:
                spec = get_market(market_arg)
            except ValueError as exc:
                parser.error(str(exc))
            if args.json:
                print(dumps_strict_json({"schema_version": 1, "market": asdict(spec)}, indent=2))
            else:
                print(_format_markets_explain([spec]))
        else:
            specs = list(MARKETS.values())
            if args.json:
                print(
                    dumps_strict_json(
                        {"schema_version": 1, "markets": [asdict(item) for item in specs]}, indent=2)
                )
            else:
                print(_format_markets_explain(specs))

    elif args.command == "strategies":
        if args.templates and args.template:
            parser.error("--templates cannot be combined with --template")
        if args.templates:
            templates = list_strategy_templates()
            if args.json:
                print(dumps_strict_json(templates, indent=2))
            elif args.explain:
                print(_format_strategy_templates_explain(templates))
            else:
                for item in templates:
                    tags = ",".join(str(value) for value in item.get("tags", []) or [])
                    suffix = f" tags={tags}" if tags else ""
                    print(
                        f"  {str(item.get('name', '')):<28} {str(item.get('display_name', '')):<10} "
                        f"[{str(item.get('category', '-'))}] {str(item.get('description', ''))}{suffix}"
                    )
        elif args.template:
            try:
                template = get_strategy_template(args.template, include_yaml=True)
            except ValueError as exc:
                parser.error(str(exc))
            if args.json:
                print(dumps_strict_json(template, indent=2))
            elif args.explain:
                print(_format_strategy_template_explain(template))
            else:
                print(render_strategy_template(args.template), end="")
        elif args.compare:
            try:
                payload = compare_strategies(args.compare[0], args.compare[1])
            except ValueError as exc:
                parser.error(str(exc))
            if args.json:
                print(dumps_strict_json(payload, indent=2))
            else:
                print(_format_strategy_compare_explain(payload))
        elif _has_strategy_match_args(args):
            criteria = _strategy_match_criteria_from_args(args)
            matches = match_strategies(
                risk_profile=args.risk_profile or "",
                holding_period=args.holding_period or "",
                execution_style=args.execution_style or "",
                market_regime=_split_csv_args(args.market_regime) or [],
                capital_profile=args.capital_profile or "",
                data_requirements=_split_csv_args(args.data_requirement) or [],
                tags=_split_csv_args(args.tag) or [],
                category=args.category or "",
                daily_required=_parse_daily_required(args.daily_required),
                strict=args.strict,
                limit=args.limit,
            )
            if args.json:
                print(dumps_strict_json(matches, indent=2))
            elif args.explain:
                print(_format_strategy_matches_explain(matches, criteria=criteria))
            else:
                for item in matches:
                    print(_format_strategy_match_line(item))
        else:
            strategies = list_strategies()
            if args.json:
                print(dumps_strict_json([asdict(item) for item in strategies], indent=2))
            elif args.explain:
                print(_format_strategies_explain(strategies))
            else:
                for s in strategies:
                    tags = ",".join(s.tags)
                    suffix = f" tags={tags}" if tags else ""
                    print(
                        f"  {s.name:<25} {s.display_name:<10} "
                        f"v{s.version:<5} [{s.category}] {s.description}{suffix}"
                    )

    elif args.command == "evaluate":
        if args.window is not None and args.window <= 0:
            parser.error("--window must be a positive integer")
        if args.entry_mode == "next_open" and args.window is None:
            parser.error("--entry-mode next_open requires --window")
        config = Config.from_env()
        result = evaluate_saved_run(
            args.run,
            config=config,
            cost_bps=args.cost_bps,
            follow_through_pct=args.follow_through_pct,
            failed_breakout_pct=args.failed_breakout_pct,
            with_price_path=args.with_price_path or None,
            price_path_lookback_days=args.price_path_lookback_days,
            horizon_days=args.window,
            entry_mode=args.entry_mode,
        )
        if args.save:
            save_evaluation_result(result, data_dir=config.data_dir)
        if args.output:
            save_evaluation_result(result, data_dir=config.data_dir, path=args.output, jsonl=args.jsonl)
        if args.explain:
            print(_format_evaluation_explain(result))
        elif args.jsonl:
            print("\n".join(evaluation_result_to_jsonl(result)))
        else:
            print(dumps_strict_json(asdict(result), indent=2))

    elif args.command == "evaluate-batch":
        config = Config.from_env()
        result = evaluate_saved_runs(
            config=config,
            limit=args.limit,
            strategy=args.strategy,
            market=args.market,
            cost_bps=args.cost_bps,
            follow_through_pct=args.follow_through_pct,
            failed_breakout_pct=args.failed_breakout_pct,
            with_price_path=args.with_price_path or None,
            price_path_lookback_days=args.price_path_lookback_days,
        )
        if args.output:
            atomic_write_strict_json(args.output, result, indent=2)
        if args.explain:
            print(_format_evaluation_batch_explain(result))
        else:
            print(dumps_strict_json(result, indent=2))

    elif args.command == "performance":
        config = Config.from_env()
        payload = build_strategy_performance_summary(
            data_dir=config.data_dir,
            limit=args.limit,
            strategy=args.strategy,
        )
        if args.explain and not args.json:
            print(_format_performance_summary_explain(payload))
        else:
            print(dumps_strict_json(payload, indent=2))

    elif args.command == "evaluate-strategies":
        config = Config.from_env()
        try:
            windows = _parse_window_list(args.window)
        except ValueError as exc:
            parser.error(str(exc))
        if windows and args.price_path_lookback_days is not None:
            parser.error("--window is incompatible with --price-path-lookback-days for this command")
        if args.entry_mode == "next_open" and not windows:
            parser.error("--entry-mode next_open requires --window")

        if windows:
            result = evaluate_saved_runs_by_windows(
                windows=windows,
                config=config,
                limit=args.limit,
                strategy=args.strategy,
                market=args.market,
                cost_bps=args.cost_bps,
                follow_through_pct=args.follow_through_pct,
                failed_breakout_pct=args.failed_breakout_pct,
                failure_sample_limit=args.failure_samples,
                entry_mode=args.entry_mode,
            )
        else:
            result = evaluate_saved_runs(
                config=config,
                limit=args.limit,
                strategy=args.strategy,
                market=args.market,
                cost_bps=args.cost_bps,
                follow_through_pct=args.follow_through_pct,
                failed_breakout_pct=args.failed_breakout_pct,
                with_price_path=args.with_price_path or None,
                price_path_lookback_days=args.price_path_lookback_days,
                failure_sample_limit=args.failure_samples,
            )
        payload = {
            "evaluated_at": result.get("evaluated_at"),
            "snapshot_source": result.get("snapshot_source"),
            "source_errors": result.get("source_errors", []),
            "limit": result.get("limit"),
            "strategy_filter": result.get("strategy_filter", ""),
            "cost_bps": result.get("cost_bps"),
            "with_price_path": result.get("with_price_path"),
            "price_path_window_days": result.get("price_path_window_days", []),
            "entry_mode": result.get("entry_mode", args.entry_mode),
            "strategy_summaries": result.get("strategy_summaries", []),
            "event_signal_review": result.get("event_signal_review", {}),
            "failure_review": result.get("failure_review", {}),
            "data_quality_review": result.get("data_quality_review", {}),
        }
        if result.get("window_reviews"):
            payload["review_window_days"] = result.get("review_window_days")
            payload["window_reviews"] = result.get("window_reviews", [])
        if args.output:
            atomic_write_strict_json(args.output, payload, indent=2)
        if args.explain or not args.json:
            print(_format_evaluate_strategies_explain(payload))
        else:
            print(dumps_strict_json(payload, indent=2))

    elif args.command == "runs":
        config = Config.from_env()
        runs = list_saved_runs(data_dir=config.data_dir, limit=args.limit, strategy=args.strategy)
        if args.json:
            print(dumps_strict_json(runs, indent=2))
            return
        for item in runs:
            print(
                f"{item['run_id']:<14} {item['strategy']:<20} "
                f"v{item.get('strategy_version') or '-':<5} "
                f"{item['created_at']:<26} picks={item['picks']} "
                f"source={item.get('snapshot_source') or '-'} "
                f"daily={item.get('daily_enriched')} "
                f"degraded={item.get('degradation_count', 0)} "
                f"{item['path']}"
            )

    elif args.command == "overview":
        config = Config.from_env()
        payload = build_overview(
            config,
            strategy_name=args.strategy,
            runs_limit=args.runs_limit,
            live_data_check=args.live_data_check,
            strategy_match=_overview_strategy_match_from_args(args),
            match_limit=args.match_limit,
        )
        if args.output:
            atomic_write_strict_json(args.output, payload, indent=2)
        if args.explain:
            print(_format_overview_explain(payload))
        else:
            print(dumps_strict_json(payload, indent=2))

    elif args.command == "serve":
        config = Config.from_env()
        serve_api(config, host=args.host, port=args.port)

    elif args.command == "ui":
        config = Config.from_env()
        serve_api(config, host=args.host, port=args.port, open_browser=not args.no_open)

    elif args.command == "mcp":
        from alphasift.mcp import serve_mcp

        serve_mcp(Config.from_env())

    elif args.command == "report":
        config = Config.from_env()
        try:
            run = load_screen_result(args.run, data_dir=config.data_dir)
        except FileNotFoundError as exc:
            parser.error(str(exc))
        evaluation = None
        if args.evaluate:
            evaluation = evaluate_saved_run(
                args.run,
                config=config,
                cost_bps=args.cost_bps,
                follow_through_pct=args.follow_through_pct,
                failed_breakout_pct=args.failed_breakout_pct,
                with_price_path=args.with_price_path or None,
                price_path_lookback_days=args.price_path_lookback_days,
            )
        payload = build_run_report_payload(
            run,
            evaluation=evaluation,
            max_picks=args.max_picks,
        )
        if args.output:
            write_run_report(args.output, payload, json_output=args.json)
        elif args.json:
            print(report_payload_to_json(payload))
        else:
            print(render_run_report_markdown(payload), end="")

    elif args.command == "industry-cache":
        mapping, notes = fetch_akshare_board_map(max_boards=args.max_boards)
        output_path = save_industry_map(mapping, args.output)
        generated_at = datetime.now().isoformat()
        history_path = _append_industry_cache_history(
            output_path,
            mapping=mapping,
            generated_at=generated_at,
        )
        metadata_path = _write_industry_cache_metadata(
            output_path,
            provider=args.provider,
            max_boards=args.max_boards,
            rows=len(mapping),
            notes=notes,
            generated_at=generated_at,
            history_path=history_path,
        )
        if args.explain:
            print(
                f"industry_cache={output_path} metadata={metadata_path} "
                f"history={history_path} rows={len(mapping)} "
                f"notes={' | '.join(notes)}"
            )
        else:
            print(dumps_strict_json({
                "path": str(output_path),
                "metadata_path": str(metadata_path),
                "history_path": str(history_path),
                "rows": len(mapping),
                "notes": notes,
            }, indent=2))

    elif args.command == "hotspots":
        hotspots = discover_hotspots(
            provider=args.provider,
            max_boards=args.max_boards,
            history_path=args.history_path,
            fallback_cache_path=args.fallback_cache,
            top=args.top,
        )
        if args.output:
            save_hotspots_json(args.output, hotspots)
        if args.explain:
            print(_format_hotspots_explain(hotspots, provider=args.provider))
        else:
            print(dumps_strict_json([asdict(item) for item in hotspots], indent=2))

    elif args.command == "hotspot":
        timeline_path = args.timeline_path if args.timeline else None
        detail = get_hotspot_detail(
            args.topic,
            provider=args.provider,
            top_stocks=args.top_stocks,
            timeline_path=timeline_path,
            history_path=args.history_path,
            fallback_cache_path=args.fallback_cache,
        )
        if args.output:
            atomic_write_strict_json(args.output, hotspot_detail_to_dict(detail), indent=2)
        if args.explain:
            print(_format_hotspot_detail_explain(detail))
        else:
            print(dumps_strict_json(hotspot_detail_to_dict(detail), indent=2))

    elif args.command == "hotspot-cache":
        hotspots = discover_hotspots(
            provider=args.provider,
            max_boards=args.max_boards,
            history_path=args.history_path,
            fallback_cache_path=args.output,
            top=args.top,
        )
        fallback_used = bool(getattr(hotspots, "fallback_used", False))
        generated_at = datetime.now().isoformat()
        history_path = None
        history_appended = False
        output_path = Path(args.output)
        if fallback_used:
            if not output_path.exists():
                output_path = save_hotspots_json(args.output, hotspots)
        else:
            output_path = save_hotspots_json(args.output, hotspots)
            history_path = append_hotspot_history(args.history_path, hotspots, generated_at=generated_at)
            history_appended = True
        metadata_path = _write_hotspot_cache_metadata(
            output_path,
            provider=args.provider,
            max_boards=args.max_boards,
            rows=len(hotspots),
            generated_at=generated_at,
            history_path=history_path,
            fallback_used=fallback_used,
            source_errors=getattr(hotspots, "source_errors", []),
            history_appended=history_appended,
        )
        if args.explain:
            print(
                f"hotspot_cache={output_path} metadata={metadata_path} "
                f"history={history_path or '-'} rows={len(hotspots)} "
                f"fallback={fallback_used}"
            )
        else:
            print(dumps_strict_json({
                "path": str(output_path),
                "metadata_path": str(metadata_path),
                "history_path": str(history_path) if history_path is not None else "",
                "schema_version": 2,
                "rows": len(hotspots),
                "fallback_used": fallback_used,
                "source_errors": getattr(hotspots, "source_errors", []),
            }, indent=2))

    elif args.command == "audit":
        config = Config.from_env()
        result = audit_project(config.strategies_dir)
        if args.json:
            print(dumps_strict_json(result, indent=2))
        else:
            print(_format_audit_explain(result))

    elif args.command == "doctor":
        config = Config.from_env()
        if args.doctor_command == "data-sources":
            try:
                result = doctor_data_sources(
                    config,
                    snapshot_sources=_split_csv_args(args.snapshot_source) or None,
                    daily_source=args.daily_source,
                    daily_code=args.daily_code,
                    run_live=not args.no_live,
                    check_daily=not args.no_daily,
                    strategy_name=args.strategy,
                    all_strategies=args.all_strategies,
                    compare_snapshot_sources=args.compare_snapshot_sources,
                    market=args.market,
                )
            except ValueError as exc:
                parser.error(str(exc))
            if args.output:
                write_doctor_report(args.output, result)
            if args.json or not args.explain:
                print(dumps_strict_json(result.to_dict(), indent=2))
            else:
                print(_format_data_sources_doctor_explain(result.to_dict()))
        elif args.doctor_command == "dsa-readiness":
            result = check_dsa_readiness(
                args.api_url if args.api_url is not None else config.dsa_api_url,
                timeout_sec=args.timeout_sec,
            )
            if args.output:
                atomic_write_strict_json(args.output, result, indent=2)
            if args.json or not args.explain:
                print(dumps_strict_json(result, indent=2))
            else:
                print(_format_dsa_readiness_explain(result))
        elif args.doctor_command == "radar":
            result = doctor_radar_readiness(
                config,
                pack_dir=Path(args.pack_dir).expanduser() if args.pack_dir else None,
                trade_date=args.trade_date,
            )
            if args.explain and not args.json:
                print(_format_radar_doctor_explain(result))
            else:
                print(dumps_strict_json(result, indent=2))
            pack_info = result.get("pack") or {}
            if args.strict_pack and (
                not pack_info.get("valid")
                or int(pack_info.get("dates") or 0) <= 0
                or int(pack_info.get("codes") or 0) <= 0
            ):
                raise SystemExit(1)
            if args.require_fresh and not pack_info.get("fresh"):
                raise SystemExit(1)
        else:
            parser.error("doctor requires a subcommand, e.g. doctor data-sources")

    elif args.command == "quickstart":
        _run_quickstart(strategy=args.strategy, max_output=args.max_output)

    elif args.command == "pack":
        from alphasift import pack

        config = Config.from_env()
        directory = pack.pack_dir(config)
        try:
            if args.pack_command == "pull":
                tag = args.tag if args.tag is not None else pack.DEFAULT_TAG
                if (args.wait_sec and args.wait_sec > 0) or args.trade_date:
                    result = pack.pull_with_wait(
                        directory,
                        tag=tag,
                        expected_trade_date=args.trade_date,
                        max_wait_sec=args.wait_sec,
                        poll_interval_sec=args.poll_sec,
                    )
                else:
                    result = pack.pull(directory, tag=tag)
            elif args.pack_command == "info":
                data = pack.load_pack(directory)
                expected = args.trade_date or pack.expected_trade_date()
                result = {**data.manifest, "expected_trade_date": expected, "fresh": pack.is_fresh(data, expected)}
            else:
                result = pack.backfill(
                    directory, days=args.days if args.days is not None else pack.DEFAULT_DAYS,
                    codes_limit=args.codes_limit, trade_date=args.trade_date, config=config, source=args.source,
                )
        except (OSError, RuntimeError, ValueError) as exc:
            parser.error(str(exc))
        print(dumps_strict_json(result, indent=2))

    elif args.command == "market-stats":
        from alphasift import pack
        from alphasift.market_regime import compute_market_regime, compute_market_regime_series

        config = Config.from_env()
        directory = Path(args.pack_dir).expanduser() if args.pack_dir else pack.pack_dir(config)
        try:
            daily_pack = pack.load_pack(directory)
            if args.days <= 1:
                items = [compute_market_regime(daily_pack, trade_date=args.trade_date)]
            else:
                if args.trade_date is not None:
                    dates = [str(d) for d in daily_pack.dates]
                    if args.trade_date not in dates:
                        raise ValueError(f"trade_date {args.trade_date!r} not found in DailyPack")
                    end_idx = dates.index(args.trade_date)
                else:
                    end_idx = len(daily_pack.dates) - 1
                series = compute_market_regime_series(daily_pack, end_index=end_idx)
                items = series[-max(1, int(args.days)):]
        except (OSError, RuntimeError, ValueError, IndexError) as exc:
            parser.error(str(exc))

        if args.explain and not args.json:
            print(_format_market_stats_explain(items))
        else:
            payload: object = items[0].to_dict() if args.days <= 1 else [item.to_dict() for item in items]
            print(dumps_strict_json(payload, indent=2))

    elif args.command == "patterns":
        from alphasift import pack
        from alphasift.pattern_replay import load_cn_benchmark, render_replay_markdown, replay_patterns
        from alphasift.patterns import list_patterns, scan_patterns

        config = Config.from_env()
        if args.patterns_command == "list":
            specs = list_patterns(include_experimental=args.include_experimental)
            if args.json:
                print(dumps_strict_json([asdict(s) for s in specs], indent=2))
            else:
                print(f"patterns={len(specs)}")
                for spec in specs:
                    aligned = f" aligned={spec.aligned_strategy}" if spec.aligned_strategy else ""
                    print(
                        f"  {spec.name:<24} {spec.display_name:<10} "
                        f"[{spec.family}/{spec.mode}] status={spec.status}{aligned}"
                    )
        elif args.patterns_command == "scan":
            directory = Path(args.pack_dir).expanduser() if args.pack_dir else pack.pack_dir(config)
            try:
                daily_pack = pack.load_pack(directory)
                result = scan_patterns(
                    daily_pack,
                    patterns=args.pattern,
                    trade_date=args.trade_date,
                    include_experimental=args.include_experimental,
                )
            except (OSError, RuntimeError, ValueError, IndexError) as exc:
                parser.error(str(exc))
            if args.explain and not args.json:
                print(_format_pattern_scan_explain(result, limit=args.limit))
            else:
                print(dumps_strict_json(result.to_dict(), indent=2))
        else:
            directory = Path(args.pack_dir).expanduser() if args.pack_dir else pack.pack_dir(config)
            try:
                daily_pack = pack.load_pack(directory)
                bench = load_cn_benchmark(
                    Path(args.benchmark_csv).expanduser() if args.benchmark_csv else None,
                    lookback_days=max(len(daily_pack.dates) + 40, 320),
                )
                report = replay_patterns(
                    daily_pack,
                    patterns=args.pattern,
                    benchmark_df=bench,
                    warmup_days=args.warmup_days,
                    cost_bps=args.cost_bps,
                    allowed_regimes=[
                        s.strip() for s in (args.allowed_regimes or "").split(",") if s.strip()
                    ]
                    or None,
                    excluded_regimes=[
                        s.strip() for s in (args.exclude_regimes or "").split(",") if s.strip()
                    ]
                    or None,
                    max_overhead_pct=args.max_overhead_pct,
                )
            except (OSError, RuntimeError, ValueError, IndexError) as exc:
                parser.error(str(exc))
            if args.output_json:
                atomic_write_strict_json(args.output_json, report, indent=2, trailing_newline=True)
            if args.output_md:
                atomic_write_text(args.output_md, render_replay_markdown(report))
            if args.json:
                print(dumps_strict_json(report, indent=2))
            else:
                print(render_replay_markdown(report))

    elif args.command == "daily-report":
        from alphasift import pack
        from alphasift.daily_report import (
            build_daily_report,
            load_daily_report_runs,
            write_daily_card,
            write_daily_report,
        )
        from alphasift.daily_report_html import write_daily_report_html
        from alphasift.market_digest import build_markets_digest, load_multi_market_runs
        from alphasift.markets import latest_settled_close
        from alphasift.notify import push_daily_report

        config = Config.from_env()
        req_markets = [m.strip().lower() for m in str(getattr(args, "markets", "cn") or "cn").split(",") if m.strip()] or ["cn"]
        resolved_detail_url = args.detail_url if args.detail_url is not None else config.dashboard_url
        runs_dir_path = Path(args.runs_dir).expanduser() if args.runs_dir else None

        track_summary = None
        summary_candidates = []
        if args.output_html:
            summary_candidates.append(Path(args.output_html).expanduser().parent / "summary.json")
        if args.output_json:
            summary_candidates.append(Path(args.output_json).expanduser().parent / "summary.json")
        if runs_dir_path is not None:
            summary_candidates.append(runs_dir_path.parent.parent / "site" / "summary.json")
        for cand in summary_candidates:
            if cand.is_file():
                try:
                    track_summary = json.loads(cand.read_text(encoding="utf-8"))
                    break
                except (OSError, ValueError):
                    pass

        pattern_replay = None
        replay_candidates = []
        if getattr(args, "patterns_json", None):
            replay_candidates.append(Path(args.patterns_json).expanduser())
        if runs_dir_path is not None:
            replay_candidates.append(runs_dir_path.parent / "patterns" / "replay.json")
            replay_candidates.append(runs_dir_path.parent.parent / "site" / "patterns.json")
        if args.output_json:
            replay_candidates.append(Path(args.output_json).expanduser().parent / "patterns.json")
        for cand in replay_candidates:
            if cand.is_file():
                try:
                    pattern_replay = json.loads(cand.read_text(encoding="utf-8"))
                    break
                except (OSError, ValueError):
                    pass

        try:
            if req_markets != ["cn"]:
                runs_by_mkt = load_multi_market_runs(
                    config,
                    markets=req_markets,
                    runs_dir=runs_dir_path,
                    trade_date=args.trade_date,
                )
                report = build_markets_digest(
                    runs_by_mkt,
                    markets=req_markets,
                    trade_date=args.trade_date,
                    detail_url=resolved_detail_url,
                    include_news=not getattr(args, "no_news", False),
                    config=config,
                    track_summary=track_summary if isinstance(track_summary, dict) else None,
                )
                if args.output_json:
                    write_daily_report(args.output_json, report)
                if args.output_card:
                    write_daily_card(args.output_card, report["im_card_markdown"])
                if args.push or args.dry_run_push:
                    report["push"] = push_daily_report(
                        report,
                        config=config,
                        channels=args.channel,
                        force=args.force_push,
                        dry_run=args.dry_run_push,
                    )
            else:
                directory = Path(args.pack_dir).expanduser() if args.pack_dir else pack.pack_dir(config)
                daily_pack = pack.load_pack(directory)
                runs = load_daily_report_runs(
                    config,
                    run_refs=args.run_id,
                    runs_dir=runs_dir_path,
                    trade_date=args.trade_date or daily_pack.trade_date,
                )
                explicit_expected_date = args.expected_trade_date
                resolved_expected_date = explicit_expected_date
                if not resolved_expected_date and args.push and not args.force_push and not args.trade_date:
                    settled = latest_settled_close("cn")
                    if settled is not None:
                        resolved_expected_date = settled[0].isoformat()
                allow_stale = True if not explicit_expected_date else bool(args.allow_stale_pack)
                cache_root = config.llm_candidate_context_cache_dir or (config.data_dir / "candidate_context_cache")
                report = build_daily_report(
                    daily_pack,
                    trade_date=args.trade_date,
                    expected_trade_date=resolved_expected_date,
                    allow_stale_pack=allow_stale,
                    detail_url=resolved_detail_url,
                    strategy_runs=runs,
                    include_announcements=not args.no_announcements,
                    announcement_max_codes=args.announcement_max_codes,
                    announcement_cache_dir=cache_root,
                    include_news=not getattr(args, "no_news", False),
                    news_cache_dir=cache_root,
                    ai_brief_mode=args.ai_brief,
                    config=config,
                    track_comparison=(track_summary or {}).get("track_comparison") if isinstance(track_summary, dict) else None,
                    track_summary=track_summary if isinstance(track_summary, dict) else None,
                    pattern_replay=pattern_replay if isinstance(pattern_replay, dict) else None,
                    warn_if_no_runs=bool(args.runs_dir or args.run_id),
                )
                if args.output_json:
                    write_daily_report(args.output_json, report)
                if args.output_card:
                    write_daily_card(args.output_card, report["im_card_markdown"])
                if args.output_html:
                    write_daily_report_html(args.output_html, report, track_summary=track_summary)
                if args.push or args.dry_run_push:
                    report["push"] = push_daily_report(
                        report,
                        config=config,
                        channels=args.channel,
                        force=args.force_push,
                        dry_run=args.dry_run_push,
                    )
        except (OSError, RuntimeError, ValueError, IndexError) as exc:
            parser.error(str(exc))
        if args.explain and not args.json:
            print(_format_daily_report_explain(report))
        else:
            print(dumps_strict_json(report, indent=2))

    elif args.command == "notify":
        from alphasift.notify import notify_readiness, send_test_notification

        config = Config.from_env()
        if args.notify_action == "status":
            info = notify_readiness(config)
            if args.json:
                print(dumps_strict_json(info, indent=2))
            else:
                chans = ", ".join(info["configured_channels"]) or "none"
                print(f"Configured channels: {chans}")
                print(f"Supported channels: {', '.join(info['supported_channels'])}")
                print(f"Idempotency ledger: {info['state_path']}")
        elif args.notify_action == "test":
            try:
                res = send_test_notification(
                    config=config,
                    channels=args.channel,
                    dry_run=args.dry_run,
                )
            except ValueError as exc:
                parser.error(str(exc))
            if args.json:
                print(dumps_strict_json(res, indent=2))
            else:
                print(
                    f"notify_test status={res['status']} "
                    f"sent={','.join(res['sent']) or 'none'} "
                    f"skipped={len(res['skipped'])} errors={len(res['errors'])}"
                )
                for err in res["errors"]:
                    print(f"  error [{err['channel']}]: {err['error']}")

    else:
        parser.print_help()
        sys.exit(1)


def _run_quickstart(*, strategy: str = "dual_low", max_output: int = 5) -> None:
    """One-shot showcase: list strategies, screen without LLM, print top picks.

    Mirrors the AlphaEvo `showcase` UX: no API key required, prints a
    deterministic-looking summary that fits a single screen.
    """
    print("=" * 60)
    print("AlphaSift Quickstart  ·  无 API key 演示")
    print("=" * 60)
    print()

    config = Config.from_env()
    strategies = list_strategies(config.strategies_dir)
    print(f"[1/3] 可用策略 ({len(strategies)}):")
    for s in strategies:
        marker = "→" if s.name == strategy else " "
        print(f"   {marker} {s.name:<20s} {s.display_name}")
    print()

    print(f"[2/3] 执行 `{strategy}` 选股 (--no-llm, --no-post-analysis, top {max_output}) …")
    try:
        result = screen(
            strategy,
            market="cn",
            max_output=max_output,
            use_llm=False,
            post_analyzers=[],
        )
    except Exception as exc:  # noqa: BLE001
        print(f"   失败: {exc}")
        print("   提示: 检查网络，或设置 SNAPSHOT_SOURCE_PRIORITY / TUSHARE_TOKEN")
        sys.exit(2)

    print(
        f"   全市场 {result.snapshot_count} 只 → 硬筛后 {result.after_filter_count} 只 "
        f"→ 输出 {len(result.picks)} 只 (源: {result.snapshot_source})"
    )
    print()

    print("[3/3] 候选排名:")
    print(f"   {'rank':<5}{'code':<10}{'name':<14}{'score':<8}{'price':<8}{'pe':<8}{'pb':<6}")
    for pick in result.picks:
        pe = f"{pick.pe_ratio:.1f}" if pick.pe_ratio is not None else "-"
        pb = f"{pick.pb_ratio:.2f}" if pick.pb_ratio is not None else "-"
        print(
            f"   {pick.rank:<5}{pick.code:<10}{pick.name[:12]:<14}"
            f"{pick.final_score:<8.1f}{pick.price:<8.2f}{pe:<8}{pb:<6}"
        )
    print()
    print("下一步:")
    print("   alphasift screen <strategy> --explain     # 查看入选理由和因子分")
    print("   alphasift screen <strategy> --save-run    # 保存运行")
    print("   alphasift evaluate <run_id> --explain     # T+N 评估")
    print("   alphasift strategies                      # 完整策略列表")


def _overview_strategy_match_from_args(args) -> dict[str, object]:
    daily_required = _parse_daily_required(args.daily_required)
    return {
        "risk_profile": args.risk_profile or "",
        "holding_period": args.holding_period or "",
        "execution_style": args.execution_style or "",
        "market_regime": _split_csv_args(args.market_regime) or [],
        "capital_profile": args.capital_profile or "",
        "data_requirements": _split_csv_args(args.data_requirement) or [],
        "tags": _split_csv_args(args.tag) or [],
        "category": args.category or "",
        "daily_required": daily_required,
        "strict": bool(args.strict),
    }


def _format_overview_explain(payload: dict) -> str:
    summary = payload.get("summary", {}) or {}
    data_sources = payload.get("data_sources", {}) or {}
    health = data_sources.get("health_summary", {}) or {}
    freshness = data_sources.get("freshness_summary", {}) or {}
    lines = [
        (
            f"overview generated_at={payload.get('generated_at')} "
            f"strategies={summary.get('strategy_count')} "
            f"daily_strategies={summary.get('daily_strategy_count')} "
            f"runs={summary.get('recent_run_count')} "
            f"matches={summary.get('strategy_match_count')} "
            f"data_status={summary.get('data_source_status')} "
            f"live_check={summary.get('live_data_check')}"
        ),
    ]
    if health.get("snapshot"):
        lines.append(_format_source_health_summary("snapshot_health", health["snapshot"]))
    if health.get("daily"):
        lines.append(_format_source_health_summary("daily_health", health["daily"]))
    if freshness:
        lines.append(_format_freshness_summary(freshness))
    source_history = payload.get("data_source_history") or {}
    if source_history.get("run_count"):
        lines.append(_format_data_source_history_summary(source_history))
    performance = payload.get("performance_summary") or {}
    if performance.get("evaluation_count"):
        lines.append(_format_performance_summary_line(performance))
    groups = payload.get("strategy_groups", {}) or {}
    for title, key in (
        ("categories", "by_category"),
        ("risk_profiles", "by_risk_profile"),
        ("holding_periods", "by_holding_period"),
        ("data_requirements", "by_data_requirement"),
    ):
        group_text = _format_overview_groups(groups.get(key, []) or [])
        if group_text:
            lines.append(f"{title}={group_text}")
    matches = payload.get("strategy_matches", []) or []
    if matches:
        lines.append("strategy_matches:")
        for item in matches:
            lines.append(_format_strategy_match_line(item))
    runs = payload.get("recent_runs", []) or []
    if runs:
        lines.append("recent_runs:")
        for item in runs:
            lines.append(
                f"- {item.get('run_id')} strategy={item.get('strategy')} "
                f"picks={item.get('picks')} source={item.get('snapshot_source') or '-'} "
                f"degraded={item.get('degradation_count', 0)}"
            )
    actions = payload.get("next_actions", []) or []
    if actions:
        lines.append("next_actions=" + " | ".join(str(item) for item in actions))
    return "\n".join(lines)


def _format_overview_groups(groups: list[dict[str, object]], *, limit: int = 6) -> str:
    if not groups:
        return ""
    shown = groups[:limit]
    text = ",".join(f"{item.get('name')}:{item.get('count')}" for item in shown)
    if len(groups) > limit:
        text += f",+{len(groups) - limit}"
    return text


def _format_data_source_history_summary(summary: dict) -> str:
    values = summary.get("summary") or {}
    watchlist = summary.get("watchlist") or []
    return (
        "source_history="
        f"runs={summary.get('run_count', 0)} "
        f"sources={summary.get('source_count', 0)} "
        f"status={values.get('stability_status', 'unknown')} "
        f"score={values.get('stability_score', '-')} "
        f"source_error_rate={values.get('source_error_rate', 0.0)} "
        f"degradation_rate={values.get('degradation_rate', 0.0)} "
        f"fallback_rate={values.get('fallback_rate', 0.0)} "
        f"watchlist={len(watchlist)}"
    )


def _format_performance_summary_line(payload: dict) -> str:
    values = payload.get("summary") or {}
    leaderboard = payload.get("leaderboard") or []
    return (
        "performance="
        f"evaluations={payload.get('evaluation_count', 0)} "
        f"strategies={payload.get('strategy_count', 0)} "
        f"outcome={values.get('outcome', 'insufficient_data')} "
        f"score={_display_value(values.get('performance_score'))} "
        f"avg_return={_display_value(values.get('average_return_pct'))} "
        f"win_rate={_display_value(values.get('win_rate'))} "
        f"leaderboard={len(leaderboard)}"
    )


def _format_performance_summary_explain(payload: dict) -> str:
    lines = [_format_performance_summary_line(payload)]
    rows = payload.get("leaderboard") or []
    if rows:
        lines.append("performance_leaderboard strategy evals score outcome avg_return win_rate latest_run")
        for item in rows[:10]:
            lines.append(
                f"  {item.get('strategy')} "
                f"{item.get('evaluation_count', 0)} "
                f"{_display_value(item.get('performance_score'))} "
                f"{item.get('outcome', '-')} "
                f"{_display_value(item.get('average_return_pct'))} "
                f"{_display_value(item.get('win_rate'))} "
                f"{item.get('latest_run_id', '-')}"
            )
    actions = (payload.get("summary") or {}).get("next_actions") or []
    if actions:
        lines.append("performance_next_actions=" + " | ".join(str(item) for item in actions))
    return "\n".join(lines)


def _display_value(value: object) -> object:
    return "-" if value is None else value


def _format_strategies_explain(strategies) -> str:
    lines = [f"strategies={len(strategies)}"]
    for strategy in strategies:
        factors = _format_top_factor_weights(strategy.factor_weights)
        data = ",".join(strategy.data_requirements) or "-"
        filters = ",".join(strategy.active_filters[:8]) or "-"
        extra_filters = len(strategy.active_filters) - 8
        if extra_filters > 0:
            filters = f"{filters},+{extra_filters}"
        profiles = ",".join(strategy.profile_keys) or "-"
        tags = ",".join(strategy.tags) or "-"
        style = _format_strategy_style(strategy.style)
        required_fields = _format_required_strategy_fields(
            strategy.required_snapshot_fields,
            strategy.required_daily_fields,
        )
        lines.append(
            f"{strategy.name:<24} v{strategy.version:<5} [{strategy.category:<9}] "
            f"data={data:<32} daily_required={strategy.requires_daily_features!s:<5} "
            f"style={style:<40} factors={factors:<42} filters={filters} profiles={profiles} tags={tags}"
        )
        if required_fields:
            lines.append(f"  required_fields={required_fields}")
        lines.append(f"  {strategy.display_name}: {strategy.description}")
    return "\n".join(lines)


def _format_strategy_templates_explain(templates: list[dict[str, object]]) -> str:
    lines = [f"strategy_templates={len(templates)}"]
    for template in templates:
        style = template.get("style", {})
        if not isinstance(style, dict):
            style = {}
        tags = ",".join(str(value) for value in template.get("tags", []) or []) or "-"
        data = ",".join(str(value) for value in template.get("data_requirements", []) or []) or "-"
        lines.append(
            f"{str(template.get('name', '')):<28} [{str(template.get('category', '-')):<9}] "
            f"data={data:<28} style={_format_strategy_style(style):<40} tags={tags}"
        )
        lines.append(f"  {template.get('display_name')}: {template.get('description')}")
        notes = template.get("notes", []) or []
        for note in notes:
            lines.append(f"  note={note}")
    return "\n".join(lines)


def _format_strategy_template_explain(template: dict[str, object]) -> str:
    style = template.get("style", {})
    if not isinstance(style, dict):
        style = {}
    data = ",".join(str(value) for value in template.get("data_requirements", []) or []) or "-"
    lines = [
        f"strategy_template={template.get('name')} display_name={template.get('display_name')}",
        (
            f"category={template.get('category')} data={data} "
            f"style={_format_strategy_style(style)}"
        ),
        f"description={template.get('description')}",
    ]
    notes = template.get("notes", []) or []
    for note in notes:
        lines.append(f"note={note}")
    lines.append("---")
    lines.append(str(template.get("yaml") or ""))
    return "\n".join(lines)


def _format_strategy_compare_explain(payload: dict[str, object]) -> str:
    base = payload.get("base", {}) or {}
    target = payload.get("target", {}) or {}
    summary = payload.get("summary", {}) or {}
    differences = payload.get("differences", {}) or {}
    lines = [
        (
            f"strategy_compare base={base.get('name')} v{base.get('version')} "
            f"target={target.get('name')} v{target.get('version')} "
            f"changed_sections={','.join(summary.get('changed_sections', []) or []) or '-'} "
            f"change_count={summary.get('change_count', 0)}"
        )
    ]
    notes = summary.get("compatibility_notes", []) or []
    if notes:
        lines.append("compatibility_notes=" + " | ".join(str(item) for item in notes))
    for section in (
        "identity",
        "tags",
        "style",
        "data_requirements",
        "required_snapshot_fields",
        "required_daily_fields",
        "active_filters",
        "hard_filter_values",
        "factor_weights",
        "profile_keys",
    ):
        text = _format_diff_section(differences.get(section, {}))
        if text:
            lines.append(f"{section}: {text}")
    return "\n".join(lines)


def _format_diff_section(diff: object) -> str:
    if not isinstance(diff, dict):
        return ""
    parts = []
    for key in ("added", "removed"):
        value = diff.get(key)
        if value:
            parts.append(f"{key}={_compact_diff_value(value)}")
    changed = diff.get("changed")
    if changed:
        parts.append("changed=" + _compact_changed_values(changed))
    nested_parts = []
    for key, value in diff.items():
        if key in {"added", "removed", "changed", "shared"}:
            continue
        if isinstance(value, dict):
            nested = _format_diff_section(value)
            if nested:
                nested_parts.append(f"{key}[{nested}]")
    parts.extend(nested_parts)
    return " ".join(parts)


def _compact_changed_values(changed: object, *, limit: int = 8) -> str:
    if not isinstance(changed, dict):
        return _compact_diff_value(changed)
    items = []
    for idx, (key, value) in enumerate(changed.items()):
        if idx >= limit:
            items.append(f"+{len(changed) - limit}")
            break
        if isinstance(value, dict) and "base" in value and "target" in value:
            base = _compact_diff_value(value.get("base"))
            target = _compact_diff_value(value.get("target"))
            if "delta" in value:
                items.append(f"{key}:{base}->{target}({value.get('delta'):+g})")
            else:
                items.append(f"{key}:{base}->{target}")
        else:
            items.append(f"{key}:{_compact_diff_value(value)}")
    return ",".join(items)


def _compact_diff_value(value: object, *, limit: int = 8) -> str:
    if isinstance(value, list):
        shown = [str(item) for item in value[:limit]]
        if len(value) > limit:
            shown.append(f"+{len(value) - limit}")
        return ",".join(shown)
    if isinstance(value, dict):
        items = []
        for idx, (key, item) in enumerate(value.items()):
            if idx >= limit:
                items.append(f"+{len(value) - limit}")
                break
            items.append(f"{key}:{item}")
        return ",".join(items)
    return str(value)


def _has_strategy_match_args(args) -> bool:
    return any((
        bool(args.risk_profile),
        bool(args.holding_period),
        bool(args.execution_style),
        bool(args.market_regime),
        bool(args.capital_profile),
        bool(args.data_requirement),
        bool(args.tag),
        bool(args.category),
        args.daily_required != "any",
        bool(args.strict),
        args.limit is not None,
    ))


def _strategy_match_criteria_from_args(args) -> dict[str, object]:
    criteria: dict[str, object] = {}
    for attr in ("risk_profile", "holding_period", "execution_style", "capital_profile", "category"):
        value = getattr(args, attr)
        if value:
            criteria[attr] = value
    for attr, key in (
        ("market_regime", "market_regime"),
        ("data_requirement", "data_requirements"),
        ("tag", "tags"),
    ):
        value = _split_csv_args(getattr(args, attr)) or []
        if value:
            criteria[key] = value
    daily_required = _parse_daily_required(args.daily_required)
    if daily_required is not None:
        criteria["daily_required"] = daily_required
    if args.strict:
        criteria["strict"] = True
    if args.limit is not None:
        criteria["limit"] = args.limit
    return criteria


def _parse_daily_required(value: object) -> bool | None:
    if isinstance(value, bool):
        return value
    if value is None:
        return None
    cleaned = str(value).strip().lower()
    if cleaned in {"true", "1", "yes"}:
        return True
    if cleaned in {"false", "0", "no"}:
        return False
    return None


def _format_strategy_matches_explain(matches: list[dict[str, object]], *, criteria: dict[str, object]) -> str:
    lines = [
        f"strategy_matches={len(matches)} criteria={_format_match_criteria(criteria)}",
    ]
    if not matches:
        return "\n".join(lines)
    lines.append("score strategy category style data daily matched missing")
    for item in matches:
        lines.append(_format_strategy_match_line(item))
    return "\n".join(lines)


def _format_strategy_match_line(item: dict[str, object]) -> str:
    style = item.get("style", {})
    if not isinstance(style, dict):
        style = {}
    data = ",".join(str(value) for value in item.get("data_requirements", []) or []) or "-"
    matched = _format_match_tokens(item.get("matched", []) or [])
    missing = _format_match_tokens(item.get("missing", []) or [])
    score_val = _safe_float(item.get("score"))
    return (
        f"{(score_val if score_val is not None else 0.0):>4.1f} "
        f"{str(item.get('name', '')):<24} "
        f"{str(item.get('category', '-')):<9} "
        f"style={_format_strategy_style(style):<40} "
        f"data={data:<32} "
        f"daily={str(item.get('requires_daily_features', False)):<5} "
        f"matched={matched} missing={missing}"
    )


def _format_match_criteria(criteria: dict[str, object]) -> str:
    if not criteria:
        return "-"
    parts = []
    for key, value in criteria.items():
        if isinstance(value, list):
            value_text = ",".join(str(item) for item in value)
        else:
            value_text = str(value).lower() if isinstance(value, bool) else str(value)
        parts.append(f"{key}={value_text}")
    return ";".join(parts)


def _format_match_tokens(values: object, *, limit: int = 6) -> str:
    if not isinstance(values, (list, tuple)):
        return "-"
    eff_limit = max(1, safe_int(limit, default=6))
    shown = [str(item) for item in values[:eff_limit]]
    if not shown:
        return "-"
    suffix = f",+{len(values) - eff_limit}" if len(values) > eff_limit else ""
    return ",".join(shown) + suffix


def _format_top_factor_weights(weights: dict[str, float], *, limit: int = 4) -> str:
    if not weights:
        return "-"
    clean = [(str(name), val) for name, raw in weights.items() if (val := _safe_float(raw)) is not None]
    if not clean:
        return "-"
    ordered = sorted(clean, key=lambda item: (-item[1], item[0]))[:limit]
    return ",".join(f"{name}:{value:.2f}" for name, value in ordered)


def _format_strategy_style(style: dict[str, object]) -> str:
    if not style:
        return "-"
    regime = ",".join(str(item) for item in style.get("market_regime", []) or [])
    parts = [
        str(style.get("risk_profile") or "-"),
        str(style.get("holding_period") or "-"),
        str(style.get("execution_style") or "-"),
    ]
    if regime:
        parts.append(regime)
    return "/".join(parts)


def _format_required_strategy_fields(
    snapshot_fields: list[str],
    daily_fields: list[str],
    *,
    limit: int = 8,
) -> str:
    groups = []
    if snapshot_fields:
        groups.append(f"snapshot[{_format_limited_csv(snapshot_fields, limit=limit)}]")
    if daily_fields:
        groups.append(f"daily_k[{_format_limited_csv(daily_fields, limit=limit)}]")
    return " ".join(groups)


def _format_limited_csv(values: list[str], *, limit: int) -> str:
    if isinstance(values, str):
        items = [values]
    elif isinstance(values, (list, tuple)):
        items = list(values)
    else:
        return "-"
    eff_limit = max(1, safe_int(limit, default=8))
    shown = [str(item) for item in items[:eff_limit]]
    suffix = f",+{len(items) - eff_limit}" if len(items) > eff_limit else ""
    return ",".join(shown) + suffix


def _format_screen_explain(result) -> str:
    lines = [
        f"run_id={result.run_id} strategy={result.strategy} market={result.market}",
        (
            f"snapshot={result.snapshot_count} after_filter={result.after_filter_count} "
            f"source={result.snapshot_source or '-'} llm_ranked={result.llm_ranked}"
        ),
    ]
    if result.post_analyzers:
        lines.append(f"post_analyzers={','.join(result.post_analyzers)}")
    if result.llm_market_view:
        lines.append(f"llm_market_view={result.llm_market_view}")
    if result.llm_selection_logic:
        lines.append(f"llm_selection_logic={result.llm_selection_logic}")
    if result.llm_portfolio_risk:
        lines.append(f"llm_portfolio_risk={result.llm_portfolio_risk}")
    if result.portfolio_concentration_notes:
        lines.append("portfolio_concentration=" + " | ".join(result.portfolio_concentration_notes))
    if result.saved_path:
        lines.append(f"saved_path={result.saved_path}")
    if result.degradation:
        lines.append("degradation=" + " | ".join(result.degradation))
    lines.append("rank code name final screen risk sector penalty reason")
    for pick in result.picks:
        reason = (
            pick.llm_thesis
            or pick.ranking_reason
            or pick.post_analysis_summaries.get("scorecard", "")
        )
        lines.append(
            f"{pick.rank:<4} {pick.code:<8} {pick.name:<10} "
            f"{pick.final_score:>6.1f} {pick.screen_score:>6.1f} "
            f"{pick.risk_level or '-':<6} {pick.llm_sector or '-':<8} "
            f"{pick.portfolio_penalty:>4.1f} {reason[:48]}"
        )
    return "\n".join(lines)


def _format_evaluation_explain(result) -> str:
    lines = [
        f"run_id={result.run_id} strategy={result.strategy} elapsed_days={result.elapsed_days}",
        (
            f"avg_return={result.average_return_pct} "
            f"median_return={result.median_return_pct} win_rate={result.win_rate}"
        ),
    ]
    next_open = result.entry_mode == "next_open"
    if result.horizon_days is not None:
        lines.append(
            f"window=T+{result.horizon_days} entry_mode={result.entry_mode} "
            f"pending={result.pending_count} avg_excess={_fmt_pct(result.average_excess_return_pct)}"
        )
    if next_open:
        lines.append(
            f"untradable={result.untradable_count} "
            f"untradable_share={_fmt_pct(result.untradable_share_pct)}"
        )
    if result.saved_path:
        lines.append(f"saved_path={result.saved_path}")
    if result.run_snapshot_source or result.daily_source_counts or result.daily_quality_flag_counts:
        lines.append(
            "run_data_quality "
            f"snapshot={result.run_snapshot_source or '-'} "
            f"daily_sources={result.daily_source_counts or {}} "
            f"daily_flags={result.daily_quality_flag_counts or {}}"
        )
    if result.degradation:
        lines.append("degradation=" + " | ".join(result.degradation))
    columns = "rank code name entry current return_pct status shape max_dd max_runup"
    lines.append(columns + (" path_status flags" if next_open else ""))
    for pick in result.picks:
        entry = _fmt_optional_float(pick.entry_open if next_open else pick.entry_price)
        current = "-" if pick.current_price is None else f"{pick.current_price:.2f}"
        ret = "-" if pick.return_pct is None else f"{pick.return_pct:.2f}%"
        lines.append(
            f"{pick.rank:<4} {pick.code:<8} {pick.name:<10} "
            f"{entry:<8} {current:<8} {ret:<9} {pick.status:<10} "
            f"{pick.shape_status or '-':<24} "
            f"{_fmt_pct(pick.max_drawdown_pct):<8} {_fmt_pct(pick.max_runup_pct)}"
            + (f" {pick.path_status or '-'} {','.join(pick.tradability_flags) or '-'}" if next_open else "")
        )
    return "\n".join(lines)


def _format_evaluation_batch_explain(result: dict) -> str:
    summary = result.get("summary", {})
    lines = [
        (
            f"evaluated_at={result.get('evaluated_at')} "
            f"source={result.get('snapshot_source') or '-'} "
            f"runs={summary.get('run_count')} picks={summary.get('pick_count')} "
            f"cost_bps={result.get('cost_bps')} "
            f"follow_through={result.get('follow_through_pct')} "
            f"failed_breakout={result.get('failed_breakout_pct')} "
            f"price_path={result.get('with_price_path')}"
        ),
        (
            f"avg_return={summary.get('average_return_pct')} "
            f"median_return={summary.get('median_return_pct')} "
            f"win_rate={summary.get('win_rate')} "
            f"missing={summary.get('missing_count')} "
            f"path_picks={summary.get('path_pick_count')} "
            f"avg_max_dd={summary.get('average_max_drawdown_pct')} "
            f"avg_max_runup={summary.get('average_max_runup_pct')}"
        ),
    ]
    if result.get("source_errors"):
        lines.append("source_errors=" + " | ".join(result["source_errors"]))
    if result.get("by_strategy"):
        lines.append("strategy run_count pick_count avg_return median_return win_rate missing")
        for strategy, item in sorted(result["by_strategy"].items()):
            lines.append(
                f"{strategy:<20} {item.get('run_count'):<9} {item.get('pick_count'):<10} "
                f"{item.get('average_return_pct')!s:<10} {item.get('median_return_pct')!s:<13} "
                f"{item.get('win_rate')!s:<8} {item.get('missing_count')}"
            )
    dimensions = result.get("dimensions", {})
    for title, key in (
        ("top_sectors", "by_sector"),
        ("top_themes", "by_theme"),
        ("top_llm_catalysts", "by_llm_catalyst"),
        ("top_llm_risks", "by_llm_risk"),
        ("top_post_tags", "by_post_analysis_tag"),
        ("top_risk_flags", "by_risk_flag"),
        ("shape_status", "by_shape_status"),
        ("shape_tags", "by_shape_tag"),
        ("path_status", "by_path_status"),
        ("holding_periods", "by_holding_period"),
    ):
        items = _top_dimension_items(dimensions.get(key, {}))
        if items:
            lines.append(f"{title}=" + " | ".join(items))
    lines.extend(_format_data_quality_review_explain(result.get("data_quality_review", {})))
    lines.extend(_format_event_signal_review_explain(result.get("event_signal_review", {})))
    lines.extend(_format_failure_review_explain(result.get("failure_review", {})))
    return "\n".join(lines)


def _format_evaluate_strategies_explain(result: dict) -> str:
    lines = [
        (
            f"evaluated_at={result.get('evaluated_at')} "
            f"source={result.get('snapshot_source') or '-'} "
            f"limit={result.get('limit')} strategy_filter={result.get('strategy_filter') or '-'} "
            f"price_path={result.get('with_price_path')} cost_bps={result.get('cost_bps')}"
        ),
    ]
    if result.get("price_path_window_days"):
        windows = ",".join(f"{item}d" for item in result.get("price_path_window_days", []))
        lines.append(f"windows={windows} entry_mode={result.get('entry_mode', 'close')}")
    if result.get("strategy_summaries", []) and isinstance(result.get("strategy_summaries"), list):
        sample = result["strategy_summaries"][0]
        if isinstance(sample, dict) and sample.get("window_summaries") is not None:
            lines.append(
                "strategy windows T+N: ret=avg return, bench=benchmark, excess=ret-bench, "
                "beat=% picks beating benchmark, win, dd, runup, pending, missing"
            )
        else:
            lines.append(
                "strategy runs picks avg_return median_return win_rate max_dd max_runup outcome shapes"
            )
    if result.get("source_errors"):
        lines.append("source_errors=" + " | ".join(result["source_errors"]))
    for item in result.get("strategy_summaries", []):
        windows = item.get("window_summaries")
        if windows:
            line_parts = [
                f"{item.get('strategy'):<20} "
                f"{item.get('window_count', len(windows))!s:>3}w "
            ]
            for window in windows:
                window_days = window.get("window_days", "-")
                line_parts.append(
                    (
                        f"T+{window_days}:"
                        f"ret={window.get('average_return_pct')!s} "
                        f"bench={window.get('average_benchmark_return_pct')!s} "
                        f"excess={window.get('average_excess_return_pct')!s} "
                        + _format_partial_benchmark(window)
                        + f"beat={window.get('beat_benchmark_rate')!s} "
                        f"win={window.get('win_rate')!s} "
                        f"dd={window.get('average_max_drawdown_pct')!s} "
                        f"runup={window.get('average_max_runup_pct')!s} "
                        f"f={window.get('failed_breakout_count', 0)} "
                        f"t={window.get('breakout_follow_through_count', 0)} "
                        f"pending={window.get('pending_count', 0)} "
                        f"m={window.get('missing_count', 0)}"
                        + (
                            f" untradable={window.get('untradable_count', 0)} "
                            f"untradable_share={_fmt_pct(window.get('untradable_share_pct'))}"
                            if result.get("entry_mode") == "next_open" else ""
                        )
                        + "".join(
                            f" {flag}={count}" for flag, count in window.get("tradability_flag_counts", {}).items()
                        )
                        + (
                            f" bench_error={window['benchmark_errors'][0]}"
                            if window.get("benchmark_errors") else ""
                        )
                        + "; "
                    )
                )
            lines.append("".join(line_parts).strip())
        else:
            shapes = item.get("shape_status_counts", {}) or {}
            shape_text = ",".join(f"{name}:{count}" for name, count in sorted(shapes.items())) or "-"
            lines.append(
                f"{item.get('strategy'):<20} {item.get('run_count'):<4} {item.get('pick_count'):<5} "
                f"{item.get('average_return_pct')!s:<10} {item.get('median_return_pct')!s:<13} "
                f"{item.get('win_rate')!s:<8} {item.get('average_max_drawdown_pct')!s:<8} "
                f"{item.get('average_max_runup_pct')!s:<9} {item.get('outcome'):<17} {shape_text}"
            )
    window_reviews = result.get("window_reviews")
    if isinstance(window_reviews, list) and window_reviews:
        for review in window_reviews:
            if not isinstance(review, dict):
                continue
            lines.append(f"-- T+{review.get('window_days')} reviews --")
            lines.extend(_format_data_quality_review_explain(review.get("data_quality_review", {})))
            lines.extend(_format_event_signal_review_explain(review.get("event_signal_review", {}), limit=5))
            lines.extend(_format_failure_review_explain(review.get("failure_review", {}), include_samples=False))
        return "\n".join(lines)
    lines.extend(_format_data_quality_review_explain(result.get("data_quality_review", {})))
    lines.extend(_format_event_signal_review_explain(result.get("event_signal_review", {}), limit=5))
    lines.extend(_format_failure_review_explain(result.get("failure_review", {}), include_samples=False))
    return "\n".join(lines)


def _format_data_quality_review_explain(review: object) -> list[str]:
    if not isinstance(review, dict) or not review:
        return []
    cd = review.get("clean_vs_degraded", {}) if isinstance(review.get("clean_vs_degraded"), dict) else {}
    clean_avg = (cd.get("clean") or {}).get("average_return_pct") if isinstance(cd.get("clean"), dict) else None
    deg_avg = (cd.get("degraded") or {}).get("average_return_pct") if isinstance(cd.get("degraded"), dict) else None
    gap = cd.get("return_gap_pct")
    lines = [
        (
            "data_quality_review "
            f"runs={review.get('run_count', 0)} "
            f"clean={review.get('clean_run_count', 0)} "
            f"degraded={review.get('degraded_run_count', 0)} "
            f"snapshot_sources={review.get('snapshot_source_counts', {})} "
            f"daily_sources={review.get('daily_source_counts', {})} "
            f"daily_flags={review.get('daily_quality_flag_counts', {})} "
            f"reasons={review.get('degraded_reason_counts', {})} "
            f"clean_avg={clean_avg} degraded_avg={deg_avg} gap={gap}"
        )
    ]
    for hint in review.get("hints", []) or []:
        lines.append(f"  data_quality_hint: {hint}")
    return lines


def _format_partial_benchmark(window: dict) -> str:
    """When only some picks have benchmark data, bench/excess cover just
    those picks; show how many and their own average return."""
    evaluated = max(safe_int(window.get("evaluated_pick_count"), default=0), 0)
    matched = max(safe_int(window.get("benchmark_pick_count"), default=0), 0)
    if not evaluated or matched >= evaluated:
        return ""
    return f"bench_n={matched}/{evaluated} matched_ret={window.get('average_matched_return_pct')!s} "


def _format_event_signal_review_explain(
    review: object,
    *,
    limit: int = 8,
) -> list[str]:
    if not isinstance(review, dict) or not review:
        return []
    summary = review.get("summary", {})
    if not isinstance(summary, dict):
        summary = {}
    lines = [
        (
            "event_signal_review "
            f"signals={summary.get('signal_count', 0)} "
            f"occurrences={summary.get('signal_occurrence_count', 0)} "
            f"positive={summary.get('positive_signal_count', 0)} "
            f"negative={summary.get('negative_signal_count', 0)} "
            f"mixed={summary.get('mixed_signal_count', 0)} "
            f"patches={summary.get('patch_suggestion_count', 0)}"
        )
    ]
    signals = review.get("signals", [])
    if isinstance(signals, list) and signals:
        lines.append("event_signals signal action picks avg_return win_rate failures codes")
        for item in signals[:limit]:
            if not isinstance(item, dict):
                continue
            codes = ",".join(str(value) for value in item.get("sample_codes", [])[:3]) or "-"
            lines.append(
                f"{str(item.get('signal') or ''):<28} {str(item.get('action') or ''):<16} "
                f"{item.get('pick_count')!s:<5} {item.get('average_return_pct')!s:<10} "
                f"{item.get('win_rate')!s:<8} {item.get('failure_count')!s:<8} {codes}"
            )
    patch_suggestions = review.get("strategy_patch_suggestions", [])
    if isinstance(patch_suggestions, list) and patch_suggestions:
        lines.append("event_signal_strategy_patches strategy prefer avoid evidence")
        for item in patch_suggestions[:limit]:
            if not isinstance(item, dict):
                continue
            preferred = ",".join(str(value) for value in item.get("preferred_event_tags", [])[:3])
            avoided = ",".join(str(value) for value in item.get("avoided_event_tags", [])[:3])
            evidence_items = item.get("evidence", [])
            if not isinstance(evidence_items, list):
                evidence_items = []
            evidence = ",".join(
                str(value.get("signal", ""))
                for value in evidence_items[:3]
                if isinstance(value, dict)
            )
            lines.append(
                f"{str(item.get('strategy') or ''):<20} "
                f"{preferred or '-':<28} {avoided or '-':<32} {evidence or '-'}"
            )
    recommendations = review.get("recommendations", [])
    if isinstance(recommendations, list) and recommendations:
        lines.append("event_signal_next_actions=" + " | ".join(str(item) for item in recommendations))
    return lines


def _format_failure_review_explain(
    review: object,
    *,
    include_samples: bool = True,
) -> list[str]:
    if not isinstance(review, dict) or not review:
        return []
    summary = review.get("summary", {})
    if not isinstance(summary, dict):
        summary = {}
    lines = [
        (
            "failure_review "
            f"failures={summary.get('failure_count', 0)} "
            f"shown={summary.get('shown_failure_count', 0)} "
            f"negative={summary.get('negative_pick_count', 0)} "
            f"missing={summary.get('missing_count', 0)} "
            f"failed_breakout={summary.get('failed_breakout_count', 0)} "
            f"severe_drawdown={summary.get('severe_drawdown_count', 0)} "
            f"worst_return={summary.get('worst_return_pct')}"
        )
    ]
    dimensions = review.get("dimensions", {})
    if isinstance(dimensions, dict):
        for title, key in (
            ("failure_strategies", "by_strategy"),
            ("failure_reasons", "by_failure_reason"),
            ("failure_event_signals", "by_event_signal"),
            ("failure_llm_risks", "by_llm_risk"),
            ("failure_risk_flags", "by_risk_flag"),
            ("failure_shapes", "by_shape_status"),
        ):
            items = _top_failure_dimension_items(dimensions.get(key, {}))
            if items:
                lines.append(f"{title}=" + " | ".join(items))
    if include_samples:
        samples = review.get("failure_samples", [])
        if isinstance(samples, list) and samples:
            lines.append("failure_samples run strategy rank code return status reasons")
            for item in samples:
                if not isinstance(item, dict):
                    continue
                reason_values = item.get("failure_reasons", [])
                if not isinstance(reason_values, list):
                    reason_values = []
                reasons = ",".join(str(value) for value in reason_values[:4]) or "-"
                ret = _safe_float(item.get("return_pct"))
                ret_text = "-" if ret is None else f"{ret:.2f}%"
                lines.append(
                    f"{str(item.get('run_id') or ''):<16} {str(item.get('strategy') or ''):<20} "
                    f"{item.get('rank')!s:<4} {str(item.get('code') or ''):<8} "
                    f"{ret_text:<8} {str(item.get('status') or ''):<10} {reasons}"
                )
    recommendations = review.get("recommendations", [])
    if isinstance(recommendations, list) and recommendations:
        lines.append("failure_next_actions=" + " | ".join(str(item) for item in recommendations))
    return lines


def _format_hotspots_explain(hotspots: list, *, provider: str = "") -> str:
    provider_text = getattr(hotspots, "provider_used", "") or provider or "-"
    metadata_bits = [f"hotspots={len(hotspots)}", f"provider={provider_text}", "schema_version=2"]
    if getattr(hotspots, "fallback_used", False):
        metadata_bits.append("fallback=True")
    if getattr(hotspots, "stale", False):
        metadata_bits.append("stale=True")
    source_errors = getattr(hotspots, "source_errors", []) or []
    if source_errors:
        metadata_bits.append("source_errors=" + " | ".join(source_errors))
    if not hotspots:
        return " ".join(metadata_bits)
    lines = [
        " ".join(metadata_bits),
        "rank topic source src_rank change heat trend persistence cooling state stage sample quality leaders",
    ]
    for idx, item in enumerate(hotspots, start=1):
        leaders = ",".join(item.leaders[:3]) if getattr(item, "leaders", None) else "-"
        lines.append(
            f"{idx:<4} {item.topic:<14} {item.source or '-':<8} "
            f"{item.rank if item.rank is not None else '-':<8} "
            f"{_fmt_pct(item.change_pct):<8} "
            f"{item.heat_score:<6.1f} "
            f"{_fmt_optional_float(item.trend_score):<8} "
            f"{_fmt_optional_float(item.persistence_score):<11} "
            f"{_fmt_optional_float(item.cooling_score):<7} "
            f"{item.state or '-':<14} {item.stage:<8} "
            f"{item.sample_stock_count:<6} {getattr(item, 'quality_status', '-') or '-':<8} {leaders}"
        )
    return "\n".join(lines)


def _format_hotspot_detail_explain(detail) -> str:
    summary = detail.summary
    leaders = ",".join(summary.leaders[:3]) if summary.leaders else "-"
    lines = [
        (
            f"topic={summary.topic} source={summary.source or '-'} "
            f"canonical={getattr(summary, 'canonical_topic', '') or '-'} "
            f"src_rank={summary.rank if summary.rank is not None else '-'} "
            f"change={_fmt_pct(summary.change_pct)} heat={summary.heat_score:.1f} "
            f"trend={_fmt_optional_float(summary.trend_score)} "
            f"persistence={_fmt_optional_float(summary.persistence_score)} "
            f"cooling={_fmt_optional_float(summary.cooling_score)} "
            f"state={summary.state or '-'} stage={summary.stage} "
            f"sample={summary.sample_stock_count} leaders={leaders} "
            f"quality={getattr(summary, 'quality_status', '-') or '-'} "
            f"provider={summary.provider_used or '-'} fallback={summary.fallback_used}"
        ),
        "rank code name role score change amount turnover volume_ratio net_inflow active evidence",
    ]
    missing_fields = getattr(summary, "missing_fields", []) or []
    if missing_fields:
        lines.append("missing_fields=" + ",".join(missing_fields))
    if summary.source_errors:
        lines.append("source_errors=" + " | ".join(summary.source_errors))
    for idx, stock in enumerate(detail.stocks, start=1):
        lines.append(
            f"{idx:<4} {stock.code:<8} {stock.name:<10} {stock.role or '-':<8} "
            f"{stock.hot_stock_score:<6.1f} {_fmt_pct(stock.change_pct):<8} "
            f"{_fmt_optional_float(stock.amount):<10} "
            f"{_fmt_optional_float(stock.turnover_rate):<8} "
            f"{_fmt_optional_float(stock.volume_ratio):<12} "
            f"{_fmt_optional_float(stock.net_inflow):<10} "
            f"{stock.active_days:<6} {stock.evidence_count}"
        )
    if detail.timeline:
        lines.append("timeline date source type impact title codes")
        for event in detail.timeline:
            codes = ",".join(event.related_codes) if event.related_codes else "-"
            lines.append(
                f"{event.date:<12} {event.source:<8} {event.event_type:<10} "
                f"{event.impact_score:<6.1f} {event.title[:40]} {codes}"
            )
    if getattr(detail, "route", None):
        lines.append("route date source type impact title description")
        for item in detail.route:
            lines.append(
                f"{item.date:<12} {item.source:<8} {item.event_type:<10} "
                f"{item.impact_score:<6.1f} {item.title[:32]} {item.description[:80]}"
            )
    return "\n".join(lines)


def _top_dimension_items(items: dict, *, limit: int = 5) -> list[str]:
    ranked = sorted(
        items.items(),
        key=lambda item: (
            item[1].get("pick_count") or 0,
            item[1].get("average_return_pct") or -999999,
        ),
        reverse=True,
    )
    return [
        (
            f"{label}:n={stats.get('pick_count')},"
            f"avg={stats.get('average_return_pct')},win={stats.get('win_rate')}"
        )
        for label, stats in ranked[:limit]
    ]


def _top_failure_dimension_items(items: object, *, limit: int = 5) -> list[str]:
    if not isinstance(items, dict):
        return []
    def _failure_sort_key(item: tuple[str, dict]) -> tuple[int, bool, float, str]:
        worst = _safe_float(item[1].get("worst_return_pct"))
        return (
            -max(safe_int(item[1].get("failure_count"), default=0), 0),
            worst is None,
            worst if worst is not None else 0.0,
            item[0],
        )

    ranked = sorted(
        (
            (str(label), stats)
            for label, stats in items.items()
            if isinstance(stats, dict)
        ),
        key=_failure_sort_key,
    )
    return [
        (
            f"{label}:n={stats.get('failure_count')},"
            f"avg={stats.get('average_return_pct')},worst={stats.get('worst_return_pct')}"
        )
        for label, stats in ranked[:limit]
    ]


def _fmt_pct(value: float | None) -> str:
    num = _safe_float(value)
    return "-" if num is None else f"{num:.2f}%"


def _fmt_optional_float(value: float | None) -> str:
    num = _safe_float(value)
    return "-" if num is None else f"{num:.2f}"


def _format_audit_explain(result: dict) -> str:
    if not isinstance(result, dict):
        return ""
    raw_profile = result.get("profile_coverage")
    profile = raw_profile if isinstance(raw_profile, dict) else {}
    strat_count = result.get("strategy_count")
    lines = [
        f"project={result.get('project')} positioning={result.get('positioning')}",
        f"strategies={strat_count} categories={result.get('categories')}",
        "profile_coverage="
        + ", ".join(
            f"{name}:{(item.get('configured') if isinstance(item, dict) else 0)}/{strat_count}"
            for name, item in profile.items()
        ),
    ]
    lines.append("strengths:")
    strengths = result.get("strengths")
    for item in strengths if isinstance(strengths, (list, tuple)) else []:
        if isinstance(item, dict):
            lines.append(f"- [{item.get('area')}] {item.get('message')}")

    findings = result.get("strategy_findings")
    finding_items = [item for item in findings if isinstance(item, dict)] if isinstance(findings, (list, tuple)) else []
    if finding_items:
        lines.append("strategy_findings:")
        for item in finding_items:
            lines.append(
                f"- [{item.get('severity')}] {item.get('strategy')} "
                f"{item.get('area')}: {item.get('message')} "
                f"next={item.get('recommendation')}"
            )

    lines.append("project_gaps:")
    gaps = result.get("project_gaps")
    for item in gaps if isinstance(gaps, (list, tuple)) else []:
        if isinstance(item, dict):
            lines.append(
                f"- [{item.get('severity')}] {item.get('area')}: "
                f"{item.get('message')} next={item.get('recommendation')}"
            )

    lines.append("next_priorities:")
    priorities = result.get("next_priorities")
    for item in priorities if isinstance(priorities, (list, tuple)) else []:
        lines.append(f"- {item}")
    return "\n".join(lines)


def _format_data_sources_doctor_explain(result: dict) -> str:
    snapshot = result.get("snapshot", {}) or {}
    daily = result.get("daily", {}) or {}
    config = result.get("config", {}) or {}
    lines = [
        f"status={result.get('status')} generated_at={result.get('generated_at')}",
        (
            "snapshot "
            f"status={snapshot.get('status')} source={snapshot.get('source') or '-'} "
            f"rows={snapshot.get('rows', 0)} fallback={snapshot.get('fallback_used')} "
            f"stale={snapshot.get('stale')} sources={','.join(snapshot.get('sources') or [])}"
        ),
    ]
    strategy = result.get("strategy_requirements") or {}
    if strategy:
        if strategy.get("mode") == "all":
            lines.append(
                f"strategy_scope=all count={strategy.get('strategy_count')} "
                f"daily_required_count={strategy.get('daily_strategy_count')} "
                f"data={','.join(strategy.get('data_requirements') or [])}"
            )
        else:
            lines.append(
                f"strategy={strategy.get('strategy')} category={strategy.get('category')} "
                f"data={','.join(strategy.get('data_requirements') or [])} "
                f"daily_required={strategy.get('requires_daily_features')}"
            )
    if snapshot.get("required_fields"):
        lines.append("snapshot_required=" + ",".join(str(item) for item in snapshot.get("required_fields") or []))
    if snapshot.get("missing_fields"):
        lines.append("snapshot_missing=" + ",".join(str(item) for item in snapshot.get("missing_fields") or []))
    if snapshot.get("errors"):
        lines.append("snapshot_errors=" + " | ".join(str(item) for item in snapshot.get("errors") or []))
    quality = snapshot.get("quality_summary") or {}
    if quality:
        anomalies = ",".join(str(item) for item in (quality.get("anomalies") or [])[:6]) or "-"
        lines.append(
            f"snapshot_quality status={quality.get('status')} "
            f"anomalies={anomalies}"
        )
    health_summary = result.get("health_summary") or {}
    snapshot_health = health_summary.get("snapshot") or {}
    if snapshot_health:
        lines.append(_format_source_health_summary("snapshot_health", snapshot_health))
    freshness = result.get("freshness_summary") or {}
    if freshness:
        lines.append(_format_freshness_summary(freshness))
    readiness = result.get("strategy_readiness_summary") or {}
    if readiness:
        lines.append(_format_strategy_readiness_summary(readiness))
    reconciliation = result.get("snapshot_reconciliation") or {}
    if reconciliation:
        lines.extend(_format_snapshot_reconciliation_explain(reconciliation))
    if daily:
        lines.append(
            "daily "
            f"status={daily.get('status')} source={daily.get('source') or '-'} "
            f"rows={daily.get('rows', 0)} stale={daily.get('stale')} "
            f"code={config.get('daily_code') or '-'} requested={config.get('daily_source') or '-'}"
        )
        if daily.get("required_fields"):
            lines.append("daily_required=" + ",".join(str(item) for item in daily.get("required_fields") or []))
        if daily.get("missing_fields"):
            lines.append("daily_missing=" + ",".join(str(item) for item in daily.get("missing_fields") or []))
        if daily.get("errors"):
            lines.append("daily_errors=" + " | ".join(str(item) for item in daily.get("errors") or []))
        daily_health = health_summary.get("daily") or {}
        if daily_health:
            lines.append(_format_source_health_summary("daily_health", daily_health))
    lines.append(f"tushare_configured={config.get('tushare_configured')} live_checks={config.get('live_checks')}")
    recommendations = result.get("recommendations") or []
    if recommendations:
        lines.append("recommendations=" + " | ".join(str(item) for item in recommendations))
    coverage = result.get("strategy_coverage") or []
    if coverage:
        lines.append("strategy_coverage:")
        for item in coverage:
            parts = [
                f"- {item.get('strategy')} status={item.get('status')}",
                f"category={item.get('category')}",
                f"data={','.join(item.get('data_requirements') or [])}",
                f"snapshot_fields={len(item.get('required_snapshot_fields') or [])}",
                f"daily_fields={len(item.get('required_daily_fields') or [])}",
            ]
            if item.get("snapshot_missing_fields"):
                parts.append("snapshot_missing=" + ",".join(item.get("snapshot_missing_fields") or []))
            if item.get("daily_missing_fields"):
                parts.append("daily_missing=" + ",".join(item.get("daily_missing_fields") or []))
            lines.append(" ".join(parts))
    return "\n".join(lines)


def _format_strategy_readiness_summary(summary: dict) -> str:
    return (
        "strategy_readiness "
        f"ready={summary.get('ready_strategy_count', 0)} "
        f"attention={summary.get('attention_strategy_count', 0)} "
        f"unchecked={summary.get('unchecked_strategy_count', 0)} "
        f"daily_required={summary.get('daily_strategy_count', 0)}"
    )


def _format_source_health_summary(label: str, summary: dict) -> str:
    return (
        f"{label} "
        f"available={summary.get('available_source_count', 0)} "
        f"healthy={_join_or_dash(summary.get('healthy_sources') or [])} "
        f"failing={_join_or_dash(summary.get('failing_sources') or [])} "
        f"disabled={_join_or_dash(summary.get('disabled_sources') or [])} "
        f"never_seen={_join_or_dash(summary.get('never_seen_sources') or [])} "
        f"errors={summary.get('error_count', 0)}"
    )


def _format_snapshot_reconciliation_explain(reconciliation: dict) -> list[str]:
    summary = reconciliation.get("summary", {}) or {}
    lines = [
        (
            "snapshot_reconciliation "
            f"status={reconciliation.get('status')} "
            f"baseline={reconciliation.get('baseline_source') or '-'} "
            f"sources={summary.get('source_count', 0)} "
            f"ok={summary.get('ok_source_count', 0)} "
            f"degraded={summary.get('degraded_source_count', 0)} "
            f"failed={summary.get('failed_source_count', 0)}"
        )
    ]
    sources = reconciliation.get("sources", []) or []
    if sources:
        lines.append("snapshot_sources source status rows overlap missing quality errors")
        for item in sources:
            missing = _join_or_dash(item.get("missing_fields") or [])
            errors = _join_or_dash(item.get("errors") or [])
            overlap = _safe_float(item.get("overlap_with_baseline_ratio"))
            overlap_text = "-" if overlap is None else f"{overlap:.2f}"
            lines.append(
                f"{str(item.get('source') or ''):<16} {str(item.get('status') or ''):<9} "
                f"{item.get('rows', 0)!s:<6} {overlap_text:<7} "
                f"{missing:<24} {str(item.get('quality_status') or '-'):<8} {errors}"
            )
    warnings = summary.get("warnings", []) or []
    if warnings:
        lines.append("snapshot_reconciliation_warnings=" + " | ".join(str(item) for item in warnings))
    return lines


def _format_freshness_summary(summary: dict) -> str:
    snapshot = summary.get("snapshot", {}) or {}
    daily = summary.get("daily", {}) or {}
    warnings = summary.get("warnings", []) or []
    return (
        "freshness "
        f"fresh_enough={summary.get('fresh_enough')} "
        f"snapshot={snapshot.get('data_state', '-')}:{snapshot.get('cache_state', '-')} "
        f"daily={daily.get('data_state', '-')}:{daily.get('cache_state', '-')} "
        f"fallbacks={summary.get('fallback_family_count', 0)} "
        f"stale={summary.get('stale_family_count', 0)} "
        f"unchecked={summary.get('not_checked_family_count', 0)} "
        f"warnings={_join_or_dash(warnings)}"
    )


def _join_or_dash(values: list[str]) -> str:
    return ",".join(str(item) for item in values) if values else "-"


def _format_dsa_readiness_explain(result: dict) -> str:
    return "\n".join([
        (
            f"dsa status={result.get('status')} available={result.get('available')} "
            f"endpoint={result.get('endpoint') or '-'} http_status={result.get('http_status')}"
        ),
        f"error={result.get('error') or '-'}",
    ])


def _write_industry_cache_metadata(
    output_path: Path,
    *,
    provider: str,
    max_boards: int,
    rows: int,
    notes: list[str],
    generated_at: str | None = None,
    history_path: Path | None = None,
) -> Path:
    metadata_path = output_path.with_suffix(output_path.suffix + ".meta.json")
    metadata = {
        "generated_at": generated_at or datetime.now().isoformat(),
        "provider": provider,
        "max_boards": max_boards,
        "rows": rows,
        "history_path": str(history_path) if history_path is not None else "",
        "notes": notes,
    }
    return atomic_write_strict_json(metadata_path, metadata, indent=2)


def _write_hotspot_cache_metadata(
    output_path: Path,
    *,
    provider: str,
    max_boards: int,
    rows: int,
    generated_at: str | None = None,
    history_path: Path | None = None,
    fallback_used: bool = False,
    source_errors: list[str] | None = None,
    history_appended: bool = True,
) -> Path:
    metadata_path = output_path.with_suffix(output_path.suffix + ".meta.json")
    metadata = {
        "generated_at": generated_at or datetime.now().isoformat(),
        "schema_version": 2,
        "provider": provider,
        "max_boards": max_boards,
        "rows": rows,
        "history_path": str(history_path) if history_path is not None else "",
        "fallback_used": fallback_used,
        "source_errors": source_errors or [],
        "history_appended": history_appended,
    }
    return atomic_write_strict_json(metadata_path, metadata, indent=2)


def _append_industry_cache_history(
    output_path: Path,
    *,
    mapping: dict[str, dict[str, object]],
    generated_at: str,
) -> Path:
    history_path = output_path.with_suffix(output_path.suffix + ".history.jsonl")
    history_path.parent.mkdir(parents=True, exist_ok=True)
    records = _industry_cache_history_records(mapping, generated_at=generated_at)
    if records:
        with history_path.open("a", encoding="utf-8") as handle:
            for record in records:
                handle.write(dumps_strict_json(record, indent=None) + "\n")
    else:
        history_path.touch()
    return history_path


def _industry_cache_history_records(
    mapping: dict[str, dict[str, object]],
    *,
    generated_at: str,
) -> list[dict[str, object]]:
    if not isinstance(mapping, dict):
        return []
    grouped: dict[str, dict[str, object]] = {}
    for code, item in mapping.items():
        if not isinstance(item, dict):
            continue
        summaries = _split_board_heat_summary(item.get("board_heat_summary", ""))
        heat_score = _safe_float(item.get("board_heat_score"))
        for summary in summaries:
            board = summary.split(":", 1)[0].strip()
            if not board:
                continue
            record = grouped.setdefault(summary, {
                "generated_at": generated_at,
                "board": board,
                "summary": summary,
                "code_count": 0,
                "max_board_heat_score": None,
                "sample_codes": [],
            })
            record["code_count"] = int(record["code_count"]) + 1
            current_heat = _safe_float(record.get("max_board_heat_score"))
            if heat_score is not None and (current_heat is None or heat_score > current_heat):
                record["max_board_heat_score"] = heat_score
            sample_codes = record["sample_codes"]
            if isinstance(sample_codes, list) and len(sample_codes) < 20:
                sample_codes.append(code)
    return sorted(grouped.values(), key=lambda item: str(item.get("summary", "")))


def _split_board_heat_summary(value: object) -> list[str]:
    summaries = []
    for item in str(value or "").split("|"):
        summary = item.strip()
        if summary and summary.lower() not in {"nan", "none", "<na>"}:
            summaries.append(summary)
    return summaries


def _safe_float(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    return normalize_safe_float(value)


def _apply_env_file_args(env_files: list[str] | str | None) -> None:
    if not env_files or isinstance(env_files, bool):
        return
    raw_items = [env_files] if isinstance(env_files, str) else list(env_files)
    cleaned_new = [str(item).strip() for item in raw_items if isinstance(item, (str, Path)) and str(item).strip()]
    if not cleaned_new:
        return
    existing = os.environ.get("ALPHASIFT_ENV_FILES", "")
    items = [item for item in existing.split(os.pathsep) if item]
    items.extend(cleaned_new)
    os.environ["ALPHASIFT_ENV_FILES"] = os.pathsep.join(dict.fromkeys(items))


def _parse_window_list(raw: object) -> list[int] | None:
    if raw is None:
        return None
    if isinstance(raw, bool):
        raise ValueError("--window values must be positive integers")
    if isinstance(raw, (list, tuple, set)):
        tokens = [str(item).strip() for item in raw]
    else:
        tokens = [item.strip() for item in str(raw).split(",")]
    values: list[int] = []
    seen: set[int] = set()
    for token in tokens:
        if not token:
            continue
        if "_" in token or not token.isascii() or not token.lstrip("+-").isdigit():
            raise ValueError(f"Invalid --window value: {token}")
        try:
            value = int(token)
        except ValueError as exc:
            raise ValueError(f"Invalid --window value: {token}") from exc
        if value <= 0:
            raise ValueError("--window values must be positive integers")
        if value in seen:
            continue
        seen.add(value)
        values.append(value)
    return sorted(values)


def _split_csv_args(values: list[str] | str | None) -> list[str] | None:
    if values is None or isinstance(values, bool):
        return None
    raw_items = [values] if isinstance(values, str) else list(values)
    result: list[str] = []
    for value in raw_items:
        if value is None or isinstance(value, bool):
            continue
        result.extend(item.strip() for item in str(value).split(",") if item.strip())
    return list(dict.fromkeys(result))


def _format_markets_explain(specs: list) -> str:
    lines = ["id  name              ccy  timezone            session      pack   benchmark"]
    for spec in specs:
        pack_flag = "yes" if spec.supports_daily_pack else "no"
        bench = spec.benchmark_name or spec.benchmark or "-"
        session = f"{spec.session_open}-{spec.session_close}"
        lines.append(
            f"{spec.id:<3} {spec.name:<17} {spec.currency:<4} {spec.timezone:<19} "
            f"{session:<12} {pack_flag:<6} {bench}"
        )
    return "\n".join(lines)


def _format_market_stats_explain(items: list) -> str:
    lines = ["date       stage       up%    lu  brk  seal%   ld  maxLB  prevLU%   amt_yi"]
    for item in items:
        seal_val = _safe_float(item.seal_rate_pct)
        seal = "-" if seal_val is None else f"{seal_val:5.1f}"
        prev_val = _safe_float(item.prev_limit_up_avg_return_pct)
        prev_ret = "-" if prev_val is None else f"{prev_val:+6.2f}"
        amt_val = _safe_float(item.total_amount_yi)
        amt = "-" if amt_val is None else f"{amt_val:8.1f}"
        adv_val = _safe_float(item.advance_ratio_pct)
        adv = "  -  " if adv_val is None else f"{adv_val:5.1f}"
        lu_cnt = max(safe_int(item.non_st_limit_up_count, default=0), 0)
        brk_cnt = max(safe_int(item.non_st_broken_board_count, default=0), 0)
        ld_cnt = max(safe_int(item.non_st_limit_down_count, default=0), 0)
        max_lb = max(safe_int(item.max_consecutive_limit_up, default=0), 0)
        stage_disp = f"{item.regime_stage}({item.regime_stage_label})"
        lines.append(
            f"{item.trade_date} {stage_disp:<11} {adv} "
            f"{lu_cnt:4d} {brk_cnt:4d} {seal:>6} "
            f"{ld_cnt:4d} {max_lb:6d} {prev_ret:>8} {amt:>8}"
        )
    if items:
        last = items[-1]
        raw_ladder = getattr(last, "consecutive_board_ladder", None)
        ladder = (
            ", ".join(f"{k}板:{v}" for k, v in raw_ladder.items())
            if isinstance(raw_ladder, dict) and raw_ladder
            else "无"
        )
        raw_reasons = getattr(last, "regime_reasons", None)
        reasons_txt = (
            "; ".join(str(r) for r in raw_reasons)
            if isinstance(raw_reasons, (list, tuple))
            else str(raw_reasons or "")
        )
        lines.append(f"ladder={ladder} reasons={reasons_txt} policy={last.usage_policy}")
    return "\n".join(lines)


def _format_pattern_scan_explain(scan_result, *, limit: int = 20) -> str:
    reg = scan_result.market_regime
    lu_cnt = max(safe_int(reg.non_st_limit_up_count, default=0), 0)
    ld_cnt = max(safe_int(reg.non_st_limit_down_count, default=0), 0)
    limit_n = max(1, safe_int(limit, default=20))
    lines = [
        f"trade_date={scan_result.trade_date} universe={scan_result.universe_count} "
        f"regime={reg.regime_stage}({reg.regime_stage_label}) lu={lu_cnt} "
        f"ld={ld_cnt} policy={scan_result.usage_policy}"
    ]
    for pattern_name in scan_result.patterns_evaluated:
        items = scan_result.signals_by_pattern.get(pattern_name, [])
        lines.append(f"[{pattern_name}] hits={len(items)}")
        for sig in items[:limit_n]:
            obs = f" obs={sig.observe_date}(-{sig.observe_lag_days}d)" if sig.observe_date else ""
            ov_val = _safe_float(sig.overhead_supply_10pct)
            ov = f"{ov_val:.1f}%" if ov_val is not None else "-"
            amt_val = _safe_float(sig.proxy_amount)
            amt_m = f"{amt_val / 1e8:.2f}亿" if amt_val is not None else "-"
            chg_val = _safe_float(sig.change_pct)
            chg_txt = f"{chg_val:+5.2f}%" if chg_val is not None else "   -  "
            lines.append(
                f"  {sig.code} {sig.name or '-':<8} {sig.industry or '-':<8} "
                f"chg={chg_txt} amt={amt_m:<7} ov10={ov}{obs}"
            )
    return "\n".join(lines)


def _load_daily_report_runs(
    config: Config,
    *,
    run_refs: list[str] | None,
    runs_dir: Path | None,
    trade_date: str,
) -> list:
    from alphasift.daily_report import load_daily_report_runs

    return load_daily_report_runs(
        config,
        run_refs=run_refs,
        runs_dir=runs_dir,
        trade_date=trade_date,
    )


def _format_radar_doctor_explain(payload: dict) -> str:
    if not isinstance(payload, dict):
        return ""
    raw_pk = payload.get("pack")
    pk = raw_pk if isinstance(raw_pk, dict) else {}
    raw_pt = payload.get("patterns")
    pt = raw_pt if isinstance(raw_pt, dict) else {}
    raw_nt = payload.get("notify")
    nt = raw_nt if isinstance(raw_nt, dict) else {}
    raw_llm = payload.get("llm")
    llm = raw_llm if isinstance(raw_llm, dict) else {}
    raw_channels = nt.get("configured_channels")
    channels = [str(ch) for ch in raw_channels] if isinstance(raw_channels, (list, tuple)) else []
    lines = [
        f"radar_doctor status={payload.get('status')} pack_valid={pk.get('valid')} "
        f"pack_date={pk.get('trade_date')} expected={pk.get('expected_trade_date')} fresh={pk.get('fresh')}",
        f"patterns total={pt.get('total')} active={pt.get('active_count')} "
        f"experimental={pt.get('experimental_count')} sync_ok={pt.get('mirror_sync_ok')}",
        f"notify channels={','.join(channels) or 'none'} "
        f"llm={llm.get('ai_track_mode')}",
    ]
    raw_recs = payload.get("recommendations")
    recs = raw_recs if isinstance(raw_recs, (list, tuple)) else ([raw_recs] if isinstance(raw_recs, str) and raw_recs.strip() else [])
    for rec in recs:
        lines.append(f"  recommendation: {rec}")
    return "\n".join(lines)


def _format_daily_report_explain(report: dict) -> str:
    if not isinstance(report, dict):
        return ""
    lines = [
        str(report.get("im_card_markdown") or ""),
        f"--- im_card_chars={report.get('im_card_chars')} schema=DailyReport v{report.get('schema_version')}",
    ]
    push = report.get("push")
    if isinstance(push, dict):
        skipped = push.get("skipped")
        errors = push.get("errors")
        skipped_cnt = len(skipped) if isinstance(skipped, (list, tuple)) else 0
        errors_cnt = len(errors) if isinstance(errors, (list, tuple)) else 0
        lines.append(
            f"push status={push.get('status')} sent={push.get('sent')} "
            f"skipped={skipped_cnt} errors={errors_cnt}"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    main()
