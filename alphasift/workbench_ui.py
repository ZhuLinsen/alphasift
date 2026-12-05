# -*- coding: utf-8 -*-
"""Self-contained zero-dependency local interactive Workbench UI for ``alphasift serve``."""

from __future__ import annotations


def render_workbench_html() -> str:
    """Return a single-file offline-safe HTML workbench interacting with local JSON endpoints."""
    return """<!doctype html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg%20xmlns%3D%27http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%27%20viewBox%3D%270%200%2032%2032%27%3E%3Crect%20width%3D%2732%27%20height%3D%2732%27%20rx%3D%278%27%20fill%3D%27%23090d16%27%2F%3E%3Cpath%20d%3D%27M6%208h20l-7.5%208.8v6.6l-5%202.4V16.8L6%208z%27%20fill%3D%27%233b82f6%27%20fill-opacity%3D%27.25%27%20stroke%3D%27%2360a5fa%27%20stroke-width%3D%272.2%27%20stroke-linejoin%3D%27round%27%2F%3E%3Ccircle%20cx%3D%2723%27%20cy%3D%2723%27%20r%3D%272.5%27%20fill%3D%27%2334d399%27%2F%3E%3C%2Fsvg%3E">
<title>AlphaSift · Local Quantitative Workbench</title>
<style>
  :root {
    --bg: #09090b;
    --surface: #111115;
    --surface-2: #17171d;
    --ink: #f4f4f5;
    --muted: #8e8e9a;
    --border: rgba(255, 255, 255, 0.085);
    --accent: #3b82f6;
    --accent-hi: #60a5fa;
    --emerald: #10b981;
    --amber: #fbbf24;
    --rose: #f43f5e;
    --status-ok: #38bdf8;
    --up: #f87171;
    --down: #34d399;
    --mono: "JetBrains Mono", "SFMono-Regular", ui-monospace, Menlo, Monaco, Consolas, monospace;
    --sans: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
  }
  html[data-theme="light"] {
    --bg: #fafafa;
    --surface: #ffffff;
    --surface-2: #f4f4f5;
    --ink: #09090b;
    --muted: #52525b;
    --border: rgba(9, 9, 11, 0.1);
    --accent: #1d4ed8;
    --accent-hi: #2563eb;
    --emerald: #059669;
    --amber: #b45309;
    --rose: #e11d48;
    --status-ok: #0284c7;
    --up: #dc2626;
    --down: #059669;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    background: var(--bg);
    color: var(--ink);
    font-family: var(--sans);
    line-height: 1.5;
    -webkit-font-smoothing: antialiased;
  }
  .wrap { max-width: 1260px; margin: 0 auto; padding: 20px 18px 48px; }
  header {
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
    gap: 12px; padding-bottom: 14px; border-bottom: 1px solid var(--border); margin-bottom: 18px;
  }
  .brand { display: flex; align-items: center; gap: 10px; }
  .brand-mark {
    width: 34px; height: 34px; border-radius: 9px;
    background: var(--surface-2); border: 1px solid var(--border); color: var(--accent-hi);
    display: grid; place-items: center; font-weight: 800; font-family: var(--mono);
  }
  .brand h1 { font-size: 18px; margin: 0; letter-spacing: -0.02em; }
  .brand p { font-size: 12px; margin: 2px 0 0; color: var(--muted); }
  .controls { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  button, select, input {
    font-family: inherit; color: var(--ink); background: var(--surface);
    border: 1px solid var(--border); border-radius: 8px; padding: 6px 11px; font-size: 13px;
  }
  a.ctrl-link {
    text-decoration: none; font-family: inherit; color: var(--ink); background: var(--surface);
    border: 1px solid var(--border); border-radius: 8px; padding: 6px 11px; font-size: 13px;
    font-weight: 600; transition: border-color .15s, background .15s;
  }
  a.ctrl-link:hover { border-color: var(--accent-hi); }
  button { cursor: pointer; font-weight: 600; transition: border-color .15s, background .15s; }
  button:hover { border-color: var(--accent-hi); }
  button.active { background: var(--accent); color: #ffffff; border-color: var(--accent); }
  button.mini-btn { padding: 3px 8px; font-size: 11.5px; }
  .card-head-row { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 10px; }
  .card-head-row .section-title { margin: 0; }
  .tabs { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 18px; }
  .kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; margin-bottom: 18px; }
  .card {
    background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px;
  }
  .kpi-label { font-size: 11.5px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }
  .kpi-val { font-size: 24px; font-weight: 700; font-family: var(--mono); margin-top: 4px; font-variant-numeric: tabular-nums; }
  .kpi-sub { font-size: 12px; color: var(--muted); margin-top: 3px; }
  .row { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 14px; margin-bottom: 16px; }
  .toolbar { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; align-items: center; }
  .toolbar input { flex: 1; min-width: 200px; }
  .chk-lbl { display: inline-flex; align-items: center; gap: 6px; font-size: 12.5px; color: var(--ink); cursor: pointer; padding: 5px 10px; border: 1px solid var(--border); border-radius: 8px; background: var(--surface-2); white-space: nowrap; }
  .chk-lbl input { margin: 0; padding: 0; flex: 0 0 auto; min-width: auto; width: 14px; height: 14px; accent-color: var(--accent); }
  .table-wrap { overflow-x: auto; border: 1px solid var(--border); border-radius: 10px; background: var(--surface); }
  table { width: 100%; border-collapse: collapse; font-size: 12.5px; font-variant-numeric: tabular-nums; }
  th, td { padding: 8px 11px; border-bottom: 1px solid var(--border); text-align: left; white-space: nowrap; }
  th { font-size: 11px; color: var(--muted); text-transform: uppercase; background: var(--surface-2); letter-spacing: 0.03em; }
  td.mono, th.mono { font-family: var(--mono); }
  .badge {
    display: inline-block; padding: 2px 7px; border-radius: 999px; font-size: 11px; font-weight: 600;
    background: var(--surface-2); border: 1px solid var(--border); margin-right: 4px;
  }
  .badge.ok { color: var(--status-ok); border-color: rgba(56,189,248,0.4); }
  .badge.warn { color: var(--amber); border-color: rgba(251,191,36,0.45); }
  .badge.bad { color: var(--rose); border-color: rgba(244,63,94,0.45); }
  .badge.accent { color: var(--accent-hi); border-color: rgba(96,165,250,0.45); }
  .card.bad { border-color: rgba(244,63,94,0.5); }
  .hidden { display: none; }
  pre {
    background: var(--surface-2); border: 1px solid var(--border); border-radius: 8px;
    padding: 12px; font-family: var(--mono); font-size: 12px; overflow-x: auto; margin: 8px 0 0;
  }
  .section-title { font-size: 15px; font-weight: 700; margin: 0 0 10px; }
  .empty { color: var(--muted); font-size: 13px; padding: 14px 0; }
  a.ep-link {
    display: inline-block; padding: 5px 10px; border: 1px solid var(--border); border-radius: 6px;
    text-decoration: none; color: var(--accent-hi); font-family: var(--mono); font-size: 12px; margin: 4px 6px 4px 0;
    background: var(--surface);
  }
  a.ep-link:hover { border-color: var(--accent-hi); }
  .cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: 12px; margin-top: 12px; }
  .kline { width: 92px; height: 26px; display: inline-block; vertical-align: middle; }
  details.raw-toggle { margin-top: 10px; font-size: 12px; color: var(--muted); }
  details.raw-toggle summary { cursor: pointer; font-weight: 600; }
  .chg-up { color: var(--up); } .chg-down { color: var(--down); }
  .stock-link-btn {
    background: transparent; border: 0; padding: 0; margin: 0; font: inherit;
    color: var(--ink); text-align: left; cursor: pointer; display: inline-flex; flex-direction: column;
  }
  .stock-link-btn:hover strong { color: var(--accent-hi); text-decoration: underline; }
  details.tuner-box {
    margin-top: 10px; padding: 10px 12px; border: 1px solid var(--border);
    border-radius: 10px; background: var(--surface-2);
  }
  details.tuner-box summary { cursor: pointer; font-size: 13px; font-weight: 650; color: var(--ink); }
  .tuner-grid {
    display: grid; grid-template-columns: repeat(auto-fill, minmax(185px, 1fr));
    gap: 10px; margin-top: 10px;
  }
  .tuner-field { display: flex; flex-direction: column; gap: 4px; font-size: 11.5px; color: var(--muted); }
  .tuner-field input[type="number"] {
    background: var(--surface); border: 1px solid var(--border); color: var(--ink);
    border-radius: 6px; padding: 5px 8px; font-family: var(--mono); font-size: 12px; width: 100%;
  }
  .tuner-field input[type="range"] { width: 100%; accent-color: var(--accent); }
  .funnel-row {
    display: grid; grid-template-columns: 180px 1fr 90px; gap: 8px; align-items: center;
    font-size: 12px; margin: 5px 0;
  }
  .funnel-track { height: 7px; border-radius: 999px; background: var(--surface-2); overflow: hidden; }
  .funnel-fill { height: 100%; border-radius: 999px; background: var(--accent); }
  .diag-backdrop {
    position: fixed; inset: 0; z-index: 80; background: rgba(2, 6, 23, 0.72);
    backdrop-filter: blur(4px); display: flex; align-items: center; justify-content: center; padding: 16px;
  }
  .diag-backdrop.hidden { display: none; }
  .diag-modal {
    background: var(--surface); border: 1px solid var(--border); border-radius: 14px;
    max-width: 820px; width: 100%; max-height: calc(100vh - 32px); overflow-y: auto;
    padding: 18px 20px; box-shadow: 0 22px 54px rgba(0, 0, 0, 0.48);
  }
  .kline-lg { width: 100%; max-width: 440px; height: 90px; display: block; }
  .diag-strat-row {
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
    gap: 8px; padding: 7px 0; border-bottom: 1px solid var(--border); font-size: 12.5px;
  }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="brand">
      <div class="brand-mark">AS</div>
      <div>
        <h1 id="wb-title">AlphaSift Workbench</h1>
        <p id="wb-sub">Read-only local UI backed by JSON API + YAML strategy catalog</p>
      </div>
    </div>
    <div class="controls">
      <a class="ctrl-link" id="btn-daily-report" href="/daily-report.html" target="_blank" rel="noopener noreferrer">Daily Report</a>
      <button type="button" id="btn-refresh">Refresh</button>
      <button type="button" id="btn-lang">EN / 中文</button>
      <button type="button" id="btn-theme">Light / Dark</button>
    </div>
  </header>

  <nav class="tabs" id="tab-bar"></nav>

  <section id="panel-screen"></section>
  <section id="panel-overview" class="hidden"></section>
  <section id="panel-strategies" class="hidden"></section>
  <section id="panel-patterns" class="hidden"></section>
  <section id="panel-runs" class="hidden"></section>
  <section id="panel-digest" class="hidden"></section>
  <section id="panel-mcp" class="hidden"></section>
</div>

<div class="diag-backdrop hidden" id="diag-modal" role="dialog" aria-modal="true"></div>

<script>
(function () {
  "use strict";

  const SVG_NS = ["http", "://www.w3.org/2000/svg"].join("");

  const TEXT = {
    en: {
      title: "AlphaSift · Local Quantitative Workbench",
      sub: "Interactive 7-market screener, red-flag AI audit, pattern scans & MCP studio",
      btn_report: "Daily Report",
      refresh: "Refresh",
      refreshing: "Refreshing...",
      tabs: { screen: "⚡ Live Screen", overview: "Overview", strategies: "Strategies", patterns: "Patterns", runs: "Runs & Picks", digest: "Markets Digest", mcp: "MCP & API" },
      scr_title: "Interactive Full-Market Screening Studio",
      scr_sub: "Scan 5,000+ stocks locally across 7 markets using deterministic YAML rules (0 API keys required) or optional L2 red-flag AI re-ranking.",
      scr_mkt_lbl: "Market",
      scr_strat_lbl: "Strategy",
      scr_top_lbl: "Top N",
      scr_save_lbl: "Save Run",
      scr_llm_lbl: "AI Red-Flag Rank (L2)",
      scr_llm_nokey: "key needed",
      scr_ctx_ph: "Optional context note (e.g. Watch semiconductor earnings or low-PE banks)...",
      scr_run_btn: "⚡ Run Live Screen",
      scr_running: "Screening...",
      scr_idle_title: "Ready for 1-Click Screening",
      scr_idle_hint: "Pick any of the 7 markets and a matching strategy above, then click ⚡ Run Live Screen to discover candidates with 8-bucket sector diversity caps and red-flag protection.",
      scr_kpis: ["Snapshot Universe", "Passed Filters", "Returned Picks", "Track", "Source"],
      scr_saved_badge: "SAVED TO RUNS",
      scr_cols: ["#", "Security", "Industry", "Price", "Chg%", "Score", "Risk & Red Flags", "Reason / Summary"],
      scr_clean: "Clean",
      scr_empty: "0 candidates matched strict filters in this snapshot.",
      scr_deg_title: "Source / Pipeline Notes",
      scr_quick_btn: "⚡ Screen",
      kpi_strats: "Built-in Strategies",
      kpi_pats: "Pattern Catalog",
      kpi_runs: "Saved Runs",
      kpi_health: "Doctor Radar",
      doc_sources: "Data Source Readiness (Offline Check)",
      radar_status: "Radar & Notification Config",
      filter_ph: "Search name, market, category, or tag...",
      all_mkts: "All Markets",
      compare_title: "Compare Two Strategies",
      run_compare: "Compare",
      select_run: "Select Saved Run",
      no_runs: "No saved runs found yet. Run `alphasift screen <strategy> --save-run` first.",
      exposure_title: "Portfolio Topic Exposure & Replacement Candidates",
      picks_title: "Top Picks & Topic Alignment",
      digest_load: "Load Digest",
      digest_loading: "Building multi-market digest...",
      digest_date_ph: "YYYY-MM-DD (optional)",
      digest_empty: "No saved runs found for selected markets yet. Run `alphasift screen <strategy> --market us --save-run` first.",
      digest_no_picks: "No saved runs for this market on selected date.",
      digest_cols: ["Security", "Strategies", "Avg Score", "Chg%"],
      digest_card_title: "IM Push Card Preview (<1200 chars)",
      copy_card: "Copy IM Card",
      mcp_title: "STDIO MCP Client Configuration (Antigravity / Claude Code / Cursor / Codex / OpenClaw)",
      mcp_caps: "15 read-only tools · 4 resources · 4 prompts · Zero-dependency STDIO JSON-RPC 2.0 (never spends LLM credits by default)",
      mcp_tools_lbl: "Highlighted Tools",
      mcp_resources_lbl: "Read-only Resources",
      diag_bar_ph: "3D Stock Check: ticker (e.g. 600519 / 000001 / NVDA)...",
      diag_btn: "Diagnose Stock",
      diag_ann_lbl: "Scan CN announcements",
      diag_live_lbl: "Allow live fetch",
      diag_title: "3D Stock Diagnosis",
      diag_loading: "Running 3D stock diagnostic...",
      diag_close: "Close",
      diag_risk_cap: "RED-FLAG CAP ACTIVE (<=35)",
      diag_risk_ok: "No unresolved red flags",
      diag_strat_title: "Strategy Hard-Filter Eligibility Audit",
      diag_pat_title: "Stateless Pattern Hits",
      diag_hist_title: "Recent Saved Run Appearances",
      diag_none: "None recorded",
      diag_pass: "PASS",
      diag_partial: "PARTIAL",
      diag_fail: "FAIL",
      tuner_toggle: "Visual Strategy Parameter Tuner & YAML Export",
      tuner_hint: "Adjust bounds or factor weights in-memory without modifying disk files, run live funnel diff, and export valid strategy YAML.",
      tuner_reset: "Reset Defaults",
      tuner_export_yaml: "Download YAML",
      tuner_copy_yaml: "Copy YAML",
      tuner_pe_max: "Max PE (TTM)",
      tuner_pb_max: "Max PB",
      tuner_mv_min: "Min Market Cap (Yi)",
      tuner_chg_max: "Max Daily Chg %",
      tuner_bucket_max: "Max Same Sector Bucket",
      tuner_exclude_st: "Exclude ST Stocks",
      tuner_weights_lbl: "Factor Weights",
      funnel_title: "Hard-Filter Waterfall Funnel",
      markets_reg_title: "Supported Markets Registry (/markets)",
      cols_mkt: ["Market", "Currency", "Timezone", "Session", "Benchmark", "Daily Pack"],
      codex_title: "Codex CLI Quick Add",
      copy_cli: "Copy CLI",
      copy_json: "Copy JSON",
      copy_cmd: "Copy",
      copied_lbl: "Copied",
      api_title: "Read-Only JSON Endpoints",
      loading: "Loading local workbench telemetry...",
      err_prefix: "Request failed: ",
      cols_strat: ["Name", "Markets", "Category", "Version", "Horizon", "Daily Required", "Tags", "CLI"],
      cols_pat: ["Pattern", "Markets", "Family", "Min History", "Status"],
      cols_pick: ["#", "Stock", "Industry", "Score", "Topic Alignment", "Risk"],
      cols_fresh: ["Family", "State", "Cache", "Notes"],
      raw_json: "Raw JSON",
      cmp_summary: "Differences Summary",
      cmp_dim: "Dimension",
      cmp_details: "Diff Detail",
      scan_btn: "Scan Local Pack",
      scan_running: "Scanning CN DailyPack...",
      scan_need_pack: "CN DailyPack not found locally. Build it with: alphasift pack build --days 250",
      scan_title: "Latest Local Pattern Scan",
      scan_cols: ["Security", "Chg%", "Overhead", "20D K-Line"],
      replay_btn: "250D Purged Replay",
      replay_running: "Running Walk-Forward...",
      replay_title: "Purged Walk-Forward Audit (/patterns/replay)",
      replay_cols: ["Pattern", "Signals", "Split Mid", "H1 Positive Regimes", "Joint H2 Delta", "Purged H1", "Status"],
      pf_all: "All",
      pf_active: "active",
      pf_exp: "experimental",
      yes_lbl: "YES",
      no_lbl: "NO",
      radar_llm: "LLM Track",
      radar_notify: "IM Notify",
      radar_pack: "CN DailyPack",
      radar_parity: "Pattern Parity",
    },
    zh: {
      title: "AlphaSift · 本地量化工作台",
      sub: "零依赖本地交互式 7 市场选股工作台 — 一键海选、公告排雷、形态扫描与 MCP 接入",
      btn_report: "盘后日报",
      refresh: "刷新数据",
      refreshing: "正在刷新…",
      tabs: { screen: "⚡ 一键选股", overview: "总览与自检", strategies: "内置策略", patterns: "形态扫描", runs: "历史运行与持仓暴露", digest: "多市场摘要", mcp: "MCP 与 API" },
      scr_title: "交互式全市场选股工作台",
      scr_sub: "本地直接扫描 A 股 / 美 / 港 / 日 / 韩 / 台 / 印 7 大市场（默认零 API Key 纯规则运行，可选 L2 红线 AI 复核）。",
      scr_mkt_lbl: "市场",
      scr_strat_lbl: "策略",
      scr_top_lbl: "精选数量",
      scr_save_lbl: "保存到历史",
      scr_llm_lbl: "启用 AI 复核排雷",
      scr_llm_nokey: "需配 Key",
      scr_ctx_ph: "可选补充指令（如：关注低估值金融股回流或高景气半导体）…",
      scr_run_btn: "⚡ 立即全市场选股",
      scr_running: "正在选股计算…",
      scr_idle_title: "点击上方按钮即可本地一键出票",
      scr_idle_hint: "选择任意市场与对应策略，点击「立即全市场选股」，自动执行 L1 多因子海选、8 行业桶正交分散与红线排雷审计。",
      scr_kpis: ["快照股票池", "通过初筛", "最终入选", "赛道", "数据源"],
      scr_saved_badge: "已归档保存",
      scr_cols: ["#", "标的", "行业", "现价", "涨跌%", "综合分", "风险与排雷", "入选理由 / 摘要"],
      scr_clean: "暂无预警",
      scr_empty: "当前快照下暂无同时满足严苛过滤条件的标的。",
      scr_deg_title: "降级 / 提示说明",
      scr_quick_btn: "⚡ 选股",
      kpi_strats: "内置 YAML 策略",
      kpi_pats: "形态模板",
      kpi_runs: "已保存运行",
      kpi_health: "系统就绪度",
      doc_sources: "数据源健康与新鲜度检查",
      radar_status: "模型与推送就绪状态",
      filter_ph: "搜索策略名、市场、分类或标签…",
      all_mkts: "全部市场",
      compare_title: "双策略结构化对比",
      run_compare: "对比",
      select_run: "选择已保存运行",
      no_runs: "暂无保存的选股记录，可先运行 `alphasift screen <strategy> --save-run`。",
      exposure_title: "组合主题暴露、集中度预警与替补候选",
      picks_title: "入选标的与热点对齐明细",
      digest_load: "生成摘要",
      digest_loading: "正在汇总多市场选股摘要…",
      digest_date_ph: "YYYY-MM-DD（可选）",
      digest_empty: "所选市场暂无已保存运行记录，可先执行 `alphasift screen <strategy> --market us --save-run`。",
      digest_no_picks: "该市场在所选日期暂无已保存候选。",
      digest_cols: ["标的", "共振策略", "均分", "涨跌%"],
      digest_card_title: "IM 推送卡片预览（<1200 字）",
      copy_card: "复制卡片",
      mcp_title: "STDIO MCP 客户端配置 (Antigravity / Claude Code / Cursor / Codex / OpenClaw)",
      mcp_caps: "15 个只读工具 · 4 项资源 · 4 预设 Prompt · 零依赖 STDIO JSON-RPC 2.0（默认零 LLM 消耗）",
      mcp_tools_lbl: "核心工具一览",
      mcp_resources_lbl: "只读资源列表",
      diag_bar_ph: "单股三维体检：输入代码（如 600519 / 000001 / NVDA）…",
      diag_btn: "三维体检",
      diag_ann_lbl: "查实时公告雷",
      diag_live_lbl: "允许实时行情兜底",
      diag_title: "单股三维诊断报告",
      diag_loading: "正在执行单股三维诊断…",
      diag_close: "关闭",
      diag_risk_cap: "触发红线封顶 (<=35)",
      diag_risk_ok: "暂未发现未消除重大利空",
      diag_strat_title: "全策略硬过滤命中与剔除原因体检",
      diag_pat_title: "无状态 K 线形态命中",
      diag_hist_title: "历史保存运行入榜轨迹",
      diag_none: "暂无记录",
      diag_pass: "通过",
      diag_partial: "部分字段缺省",
      diag_fail: "未通过",
      tuner_toggle: "🎛️ 可视化策略调参工坊与 YAML 导出",
      tuner_hint: "在内存中实时调整过滤阈值、行业上限与因子权重（不改原文件），即时查看筛选漏斗并一键导出可用策略 YAML。",
      tuner_reset: "恢复策略默认",
      tuner_export_yaml: "下载自定义 YAML",
      tuner_copy_yaml: "复制 YAML",
      tuner_pe_max: "PE 上限 (TTM)",
      tuner_pb_max: "PB 上限",
      tuner_mv_min: "最小市值 (亿元)",
      tuner_chg_max: "当日最大涨幅 %",
      tuner_bucket_max: "同行业桶上限",
      tuner_exclude_st: "剔除 ST 风险股",
      tuner_weights_lbl: "核心因子权重",
      funnel_title: "硬过滤筛选漏斗（Waterfall）",
      markets_reg_title: "支持市场规范注册表 (/markets)",
      cols_mkt: ["市场", "币种", "时区", "交易时段", "基准指数", "离线日线包"],
      codex_title: "Codex CLI 一键接入",
      copy_cli: "复制命令",
      copy_json: "复制 JSON",
      copy_cmd: "复制",
      copied_lbl: "已复制",
      api_title: "本地只读 JSON 接口索引",
      loading: "正在读取本地量化服务数据…",
      err_prefix: "请求失败：",
      cols_strat: ["策略名", "适用市场", "类型", "版本", "周期", "需日 K", "标签", "快捷命令"],
      cols_pat: ["形态名称", "市场", "谱系", "最少历史", "状态"],
      cols_pick: ["#", "标的", "行业", "综合分", "热点对齐", "风险"],
      cols_fresh: ["数据链路", "状态", "缓存状态", "建议"],
      raw_json: "查看原始 JSON",
      cmp_summary: "差异摘要",
      cmp_dim: "对比维度",
      cmp_details: "差异详情",
      scan_btn: "扫描本地日线包",
      scan_running: "正在扫描 CN 日线包…",
      scan_need_pack: "本机尚未构建 A 股日线包，可先执行：alphasift pack build --days 250",
      scan_title: "本地日线包形态扫描结果",
      scan_cols: ["股票", "涨跌%", "上方筹码", "20日K线"],
      replay_btn: "250日防泄露回放",
      replay_running: "正在运行 Walk-Forward…",
      replay_title: "Purged Walk-Forward 实证审计 (/patterns/replay)",
      replay_cols: ["形态", "信号数", "切分中点", "H1 正超额阶段", "联合 H2 超额差", "H1 剔除跨界", "状态"],
      pf_all: "全部",
      pf_active: "active",
      pf_exp: "experimental",
      yes_lbl: "是",
      no_lbl: "否",
      radar_llm: "AI 复核",
      radar_notify: "消息推送",
      radar_pack: "A 股日线包",
      radar_parity: "形态镜像同步",
    },
  };

  function initialLang() {
    const qp = new URLSearchParams(window.location.search).get("lang");
    if (qp === "en" || qp === "zh") return qp;
    try {
      const saved = window.localStorage.getItem("alphasift_wb_lang");
      if (saved === "en" || saved === "zh") return saved;
    } catch (_) {}
    return "en";
  }

  function initialTheme() {
    const qp = new URLSearchParams(window.location.search).get("theme");
    if (qp === "dark" || qp === "light") return qp;
    try {
      const saved = window.localStorage.getItem("alphasift_wb_theme");
      if (saved === "dark" || saved === "light") return saved;
    } catch (_) {}
    return "dark";
  }

  const state = {
    lang: initialLang(),
    theme: initialTheme(),
    tab: "screen",
    screenMarket: "cn",
    screenStrategy: "",
    screenMaxOutput: 5,
    screenUseLlm: false,
    screenSaveRun: false,
    screenContext: "",
    screenRunning: false,
    screenData: null,
    screenErr: "",
    screenReqId: 0,
    tunerOpen: false,
    tunerStrategy: "",
    tunerDirty: false,
    tunerState: {
      pe_ttm_max: "",
      pb_max: "",
      market_cap_min_yi: "",
      change_pct_max: "",
      max_same_bucket: "",
      exclude_st: true,
      factor_weights: {},
    },
    diagCode: "",
    diagIncludeAnn: false,
    diagAllowLive: true,
    diagOpen: false,
    diagLoading: false,
    diagData: null,
    diagErr: "",
    diagReqId: 0,
    overview: null,
    strategies: [],
    markets: [],
    patterns: [],
    patFilter: "all",
    patternScan: null,
    patternScanErr: "",
    patternScanning: false,
    patternReplay: null,
    patternReplayErr: "",
    patternReplaying: false,
    runs: [],
    radar: null,
    sources: null,
    index: null,
    selectedRunId: "",
    activeRun: null,
    compareResult: null,
    runReqId: 0,
    refreshReqId: 0,
    refreshing: false,
    digestReqId: 0,
    digestMarkets: ["us", "hk", "jp", "kr", "tw", "in"],
    digestDate: "",
    digestData: null,
    digestErr: "",
    digestLoading: false,
  };

  function t(key) {
    return (TEXT[state.lang] && TEXT[state.lang][key]) || TEXT.en[key] || key;
  }

  function el(tag, attrs, children) {
    const node = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (k === "class") node.className = v;
        else if (k === "text") node.textContent = String(v);
        else node.setAttribute(k, String(v));
      }
    }
    if (children) {
      for (const child of Array.isArray(children) ? children : [children]) {
        if (child === null || child === undefined) continue;
        node.appendChild(typeof child === "string" ? document.createTextNode(child) : child);
      }
    }
    return node;
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
    return node;
  }

  function syncUrl() {
    try {
      const url = new URL(window.location.href);
      url.searchParams.set("lang", state.lang);
      url.searchParams.set("theme", state.theme);
      window.history.replaceState(null, "", url.toString());
    } catch (_) {}
  }

  function applyTheme() {
    document.documentElement.setAttribute("data-theme", state.theme);
    try { window.localStorage.setItem("alphasift_wb_theme", state.theme); } catch (_) {}
  }

  async function fetchJson(path) {
    const res = await fetch(path, { headers: { Accept: "application/json" }, cache: "no-store" });
    if (!res.ok) {
      let msg = res.status + " " + path;
      try {
        const errObj = await res.json();
        if (errObj && errObj.error) msg = errObj.error + ": " + (errObj.message || msg);
      } catch (_) {}
      throw new Error(msg);
    }
    return await res.json();
  }

  function makeBadge(label, tone) {
    return el("span", { class: "badge" + (tone ? " " + tone : ""), text: label });
  }

  function copyText(text, btn, origLabel) {
    const markDone = () => {
      if (!btn) return;
      if (btn._copyTimer) clearTimeout(btn._copyTimer);
      btn.textContent = t("copied_lbl");
      btn._copyTimer = setTimeout(() => { btn.textContent = origLabel; }, 1500);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(markDone).catch(() => {
        fallbackCopy(text, markDone);
      });
    } else {
      fallbackCopy(text, markDone);
    }
  }

  function fallbackCopy(text, onDone) {
    try {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      document.body.removeChild(ta);
      onDone();
    } catch (_) {}
  }

  function finiteNum(v) {
    if (typeof v === "number") return Number.isFinite(v) ? v : null;
    if (typeof v === "string" && v.trim() !== "") {
      const n = Number(v);
      return Number.isFinite(n) ? n : null;
    }
    return null;
  }

  function nonNegInt(v, fallback) {
    const n = finiteNum(v);
    if (n === null || n < 0) return fallback !== undefined ? fallback : 0;
    return Math.trunc(n);
  }

  function asBoolFlag(v) {
    if (typeof v === "boolean") return v;
    if (typeof v === "number") return Number.isFinite(v) && v === 1;
    if (typeof v === "string") {
      const norm = v.trim().toLowerCase();
      if (["true", "1", "yes", "on"].includes(norm)) return true;
      if (["false", "0", "no", "off", ""].includes(norm)) return false;
    }
    return false;
  }

  function asStrList(v) {
    if (Array.isArray(v)) {
      return v
        .filter((x) => x !== null && x !== undefined && typeof x !== "boolean" && String(x).trim() !== "")
        .map((x) => String(x).trim());
    }
    if (typeof v === "string" && v.trim() !== "") return [v.trim()];
    return [];
  }

  function buildTunerOverridesPayload(ts) {
    if (!ts || typeof ts !== "object") return null;
    const hf = {};
    const numFields = [
      ["pe_ttm_max", "pe_ttm_max", 1],
      ["pb_max", "pb_max", 1],
      ["market_cap_min_yi", "market_cap_min", 1e8],
      ["change_pct_max", "change_pct_max", 1],
    ];
    for (const [srcKey, dstKey, mult] of numFields) {
      const raw = ts[srcKey];
      if (raw === null || raw === undefined || String(raw).trim() === "") continue;
      const n = finiteNum(raw);
      if (n !== null) hf[dstKey] = Number((n * mult).toFixed(4));
    }
    if (typeof ts.exclude_st === "boolean") hf.exclude_st = ts.exclude_st;
    const out = {};
    if (Object.keys(hf).length) out.hard_filters = hf;
    const mb = finiteNum(ts.max_same_bucket);
    if (mb !== null && mb >= 1 && mb <= 10) out.max_same_bucket = Math.trunc(mb);
    if (ts.factor_weights && typeof ts.factor_weights === "object") {
      const fw = {};
      for (const [k, v] of Object.entries(ts.factor_weights)) {
        const wn = finiteNum(v);
        if (wn !== null && wn >= 0 && wn <= 100) fw[String(k)] = Number(wn.toFixed(4));
      }
      if (Object.keys(fw).length) out.factor_weights = fw;
    }
    return Object.keys(out).length ? out : null;
  }

  function makeSvgKline(bars) {
    if (!Array.isArray(bars) || !bars.length) return el("span", { class: "kpi-sub", text: "-" });
    const cleanBars = [];
    let lo = Infinity, hi = -Infinity;
    for (const b of bars) {
      if (!Array.isArray(b) || b.length < 4) continue;
      const o = finiteNum(b[0]), h = finiteNum(b[1]), l = finiteNum(b[2]), c = finiteNum(b[3]);
      if (o === null || h === null || l === null || c === null) continue;
      const barLo = Math.min(o, h, l, c);
      const barHi = Math.max(o, h, l, c);
      if (barLo < lo) lo = barLo;
      if (barHi > hi) hi = barHi;
      cleanBars.push([o, barHi, barLo, c]);
    }
    if (!cleanBars.length || !Number.isFinite(lo) || !Number.isFinite(hi)) return el("span", { class: "kpi-sub", text: "-" });
    const span = Math.max(hi - lo, Math.abs(hi) * 0.005, 1e-6);
    const W = 92, H = 26, pad = 2;
    const step = (W - pad * 2) / cleanBars.length;
    const bw = Math.max(1.6, step * 0.65);
    const yFn = (p) => pad + (1 - (p - lo) / span) * (H - pad * 2);
    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("class", "kline");
    svg.setAttribute("viewBox", "0 0 " + W + " " + H);
    cleanBars.forEach((b, i) => {
      const [o, h, l, c] = b;
      const cx = (pad + (i + 0.5) * step).toFixed(1);
      const col = c >= o ? "var(--up)" : "var(--down)";
      const yTop = yFn(Math.max(o, c));
      const yBot = yFn(Math.min(o, c));
      const line = document.createElementNS(SVG_NS, "line");
      line.setAttribute("x1", cx);
      line.setAttribute("x2", cx);
      line.setAttribute("y1", yFn(h).toFixed(1));
      line.setAttribute("y2", yFn(l).toFixed(1));
      line.setAttribute("stroke", col);
      line.setAttribute("stroke-width", "1");
      const rect = document.createElementNS(SVG_NS, "rect");
      rect.setAttribute("x", (Number(cx) - bw / 2).toFixed(1));
      rect.setAttribute("y", yTop.toFixed(1));
      rect.setAttribute("width", bw.toFixed(1));
      rect.setAttribute("height", Math.max(1.4, yBot - yTop).toFixed(1));
      rect.setAttribute("fill", col);
      svg.appendChild(line);
      svg.appendChild(rect);
    });
    return svg;
  }

  function renderHeaderAndTabs() {
    document.getElementById("wb-title").textContent = t("title");
    document.getElementById("wb-sub").textContent = t("sub");
    const repLink = document.getElementById("btn-daily-report");
    if (repLink) repLink.textContent = t("btn_report");
    const refBtn = document.getElementById("btn-refresh");
    if (refBtn) {
      refBtn.textContent = state.refreshing ? t("refreshing") : t("refresh");
      refBtn.disabled = state.refreshing;
      refBtn.setAttribute("aria-busy", state.refreshing ? "true" : "false");
    }
    const tabLabels = t("tabs");
    const tabIds = ["screen", "overview", "strategies", "patterns", "runs", "digest", "mcp"];
    const bar = clear(document.getElementById("tab-bar"));
    for (const id of tabIds) {
      const btn = el("button", { type: "button", class: state.tab === id ? "active" : "", text: tabLabels[id] });
      btn.addEventListener("click", function () {
        state.tab = id;
        if (id === "digest" && !state.digestData && !state.digestLoading && !state.digestErr) {
          loadMarketsDigest();
        }
        renderAll();
      });
      bar.appendChild(btn);
    }
    for (const id of tabIds) {
      const sec = document.getElementById("panel-" + id);
      if (state.tab === id) sec.classList.remove("hidden");
      else sec.classList.add("hidden");
    }
  }

  function stratMarkets(s) {
    return Array.isArray(s && s.market_scope) && s.market_scope.length ? s.market_scope : ["cn"];
  }

  async function postJson(path, body) {
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(body || {}),
      cache: "no-store",
    });
    const text = await res.text();
    let payload = null;
    try { payload = text ? JSON.parse(text) : {}; } catch (_) {}
    if (!res.ok) {
      let msg = res.status + " " + path;
      if (payload && payload.error) msg = payload.error + ": " + (payload.message || msg);
      throw new Error(msg);
    }
    return payload || {};
  }

  function strategiesForMarket(mkt) {
    const clean = String(mkt || "cn").toLowerCase();
    return state.strategies.filter((s) => stratMarkets(s).map((x) => String(x).toLowerCase()).includes(clean));
  }

  async function loadStrategyDefaultsForTuner(stratName) {
    if (!stratName) return;
    try {
      const payload = await fetchJson("/strategy?name=" + encodeURIComponent(stratName));
      const strat = (payload && payload.strategy) || payload || {};
      const scr = strat.screening || {};
      const hf = scr.hard_filters || {};
      const pp = scr.portfolio_profile || {};
      const mvMin = finiteNum(hf.market_cap_min);
      state.tunerStrategy = stratName;
      state.tunerDirty = false;
      state.tunerState = {
        pe_ttm_max: hf.pe_ttm_max !== null && hf.pe_ttm_max !== undefined ? String(hf.pe_ttm_max) : "",
        pb_max: hf.pb_max !== null && hf.pb_max !== undefined ? String(hf.pb_max) : "",
        market_cap_min_yi: mvMin !== null ? String(Number((mvMin > 1e5 ? mvMin / 1e8 : mvMin).toFixed(2))) : "",
        change_pct_max: hf.change_pct_max !== null && hf.change_pct_max !== undefined ? String(hf.change_pct_max) : "",
        max_same_bucket: pp.max_same_bucket !== null && pp.max_same_bucket !== undefined ? String(pp.max_same_bucket) : "",
        exclude_st: hf.exclude_st !== undefined ? Boolean(hf.exclude_st) : true,
        factor_weights: Object.assign({}, scr.factor_weights || {}),
      };
      renderScreen();
    } catch (_) {}
  }

  async function openDiagnosis(code, market) {
    const cleanCode = String(code || "").trim();
    if (!cleanCode) return;
    const reqId = ++state.diagReqId;
    const mkt = String(market || state.screenMarket || "cn").toLowerCase();
    state.diagCode = cleanCode;
    state.diagOpen = true;
    state.diagLoading = true;
    state.diagData = null;
    state.diagErr = "";
    renderDiagnosisModal();
    try {
      const qs = new URLSearchParams({
        code: cleanCode,
        market: mkt,
        announcements: state.diagIncludeAnn ? "1" : "0",
        live: state.diagAllowLive ? "1" : "0",
      });
      const data = await fetchJson("/diagnose?" + qs.toString());
      if (reqId !== state.diagReqId) return;
      state.diagData = data;
    } catch (err) {
      if (reqId !== state.diagReqId) return;
      state.diagErr = String(err.message || err);
    } finally {
      if (reqId === state.diagReqId) {
        state.diagLoading = false;
        renderDiagnosisModal();
      }
    }
  }

  function closeDiagnosis() {
    state.diagOpen = false;
    renderDiagnosisModal();
  }

  function renderDiagnosisModal() {
    const modal = document.getElementById("diag-modal");
    if (!modal) return;
    if (!state.diagOpen) {
      modal.classList.add("hidden");
      clear(modal);
      return;
    }
    modal.classList.remove("hidden");
    clear(modal);
    const box = el("div", { class: "diag-modal" });
    const closeBtn = el("button", { type: "button", class: "mini-btn", id: "btn-close-diag", text: t("diag_close") });
    closeBtn.addEventListener("click", closeDiagnosis);

    if (state.diagLoading) {
      box.appendChild(el("div", { class: "card-head-row" }, [
        el("h3", { class: "section-title", text: t("diag_title") + " · " + state.diagCode }),
        closeBtn,
      ]));
      box.appendChild(el("div", { class: "empty", text: t("diag_loading") }));
      modal.appendChild(box);
      return;
    }
    if (state.diagErr || !state.diagData) {
      box.appendChild(el("div", { class: "card-head-row" }, [
        el("h3", { class: "section-title", text: t("diag_title") + " · " + state.diagCode }),
        closeBtn,
      ]));
      box.appendChild(el("div", { class: "card bad", text: t("err_prefix") + (state.diagErr || "no data") }));
      modal.appendChild(box);
      return;
    }

    const d = state.diagData;
    const prof = d.profile || {};
    const risk = d.risk_audit || {};
    const ssum = d.strategy_summary || {};
    const px = finiteNum(prof.price);
    const chg = finiteNum(prof.change_pct);
    const pe = finiteNum(prof.pe_ratio);
    const pb = finiteNum(prof.pb_ratio);
    const mv = finiteNum(prof.market_cap_yi);
    const oh = finiteNum(prof.overhead_supply_pct);

    box.appendChild(el("div", { class: "card-head-row", style: "margin-bottom:10px;" }, [
      el("div", null, [
        el("h3", { class: "section-title", style: "margin-bottom:2px;", text: (prof.name ? (prof.name + " · ") : "") + String(d.code || "") + " (" + String(d.market || "").toUpperCase() + ")" }),
        el("div", { class: "kpi-sub", text: (prof.industry || "-") + (prof.trade_date ? (" · " + prof.trade_date) : "") }),
      ]),
      closeBtn,
    ]));

    // KPI strip
    box.appendChild(el("div", { class: "kpi-grid", style: "margin-bottom:12px;" }, [
      el("div", { class: "card" }, [
        el("div", { class: "kpi-label", text: "Price / Chg%" }),
        el("div", { class: "kpi-val mono", text: px !== null ? px.toFixed(2) : "-" }),
        el("div", { class: "kpi-sub mono " + (chg !== null ? (chg >= 0 ? "chg-up" : "chg-down") : ""), text: chg !== null ? ((chg > 0 ? "+" : "") + chg.toFixed(2) + "%") : "-" }),
      ]),
      el("div", { class: "card" }, [
        el("div", { class: "kpi-label", text: "PE / PB / MV" }),
        el("div", { class: "kpi-val mono", style: "font-size:18px;", text: (pe !== null ? pe.toFixed(1) : "-") + " / " + (pb !== null ? pb.toFixed(2) : "-") }),
        el("div", { class: "kpi-sub mono", text: mv !== null ? (mv.toFixed(1) + " Yi") : "-" }),
      ]),
      el("div", { class: "card" }, [
        el("div", { class: "kpi-label", text: "60D Overhead" }),
        el("div", { class: "kpi-val mono", text: oh !== null ? (oh.toFixed(1) + "%") : "-" }),
        el("div", { class: "kpi-sub", text: asBoolFlag(prof.price_above_ma20) ? "Above MA20" : "-" }),
      ]),
      el("div", { class: "card" }, [
        el("div", { class: "kpi-label", text: "Risk / Red-Flag" }),
        el("div", { style: "margin-top:4px;" }, [
          makeBadge(asBoolFlag(risk.red_flag_cap_triggered) ? t("diag_risk_cap") : t("diag_risk_ok"), asBoolFlag(risk.red_flag_cap_triggered) ? "bad" : "ok"),
        ]),
        el("div", { class: "kpi-sub", style: "margin-top:4px;", text: asStrList(risk.announcement_risk_flags).join(", ") || "-" }),
      ]),
    ]));

    // Enlarged 20-day K-line SVG if available
    if (Array.isArray(d.kline_bars) && d.kline_bars.length) {
      const kSvg = makeSvgKline(d.kline_bars);
      if (kSvg && kSvg.tagName && kSvg.tagName.toLowerCase() === "svg") {
        kSvg.setAttribute("class", "kline-lg");
        box.appendChild(el("div", { class: "card", style: "margin-bottom:12px;" }, [
          el("div", { class: "kpi-label", text: "20D OHLCV K-Line (" + d.kline_bars.length + " bars)" }),
          kSvg,
        ]));
      }
    }

    // Strategy eligibility checklist
    const stratCard = el("div", { class: "card", style: "margin-bottom:12px;" }, [
      el("div", { class: "card-head-row" }, [
        el("h4", { class: "section-title", text: t("diag_strat_title") }),
        el("span", { class: "kpi-sub mono", text: nonNegInt(ssum.passed, 0) + " pass / " + nonNegInt(ssum.partial_pass, 0) + " partial / " + nonNegInt(ssum.failed, 0) + " fail" }),
      ]),
    ]);
    const auditRows = Array.isArray(d.strategy_audit) ? d.strategy_audit : [];
    if (!auditRows.length) {
      stratCard.appendChild(el("div", { class: "empty", text: t("diag_none") }));
    } else {
      for (const item of auditRows) {
        const st = String(item.status || "fail");
        const bTone = st === "pass" ? "ok" : (st === "partial_pass" ? "warn" : "bad");
        const bLbl = st === "pass" ? t("diag_pass") : (st === "partial_pass" ? t("diag_partial") : t("diag_fail"));
        const failList = asStrList(item.failed_filters);
        const missList = asStrList(item.missing_fields);
        const detailTxt = failList.length ? failList.join(" · ") : (missList.length ? ("missing: " + missList.join(", ")) : "");
        stratCard.appendChild(el("div", { class: "diag-strat-row" }, [
          el("div", null, [
            makeBadge(bLbl, bTone),
            el("strong", { text: String(item.display_name || item.strategy || "") }),
            el("span", { class: "kpi-sub mono", style: "margin-left:6px;", text: String(item.strategy || "") }),
          ]),
          el("div", { class: "kpi-sub mono", text: detailTxt }),
        ]));
      }
    }
    box.appendChild(stratCard);

    // Pattern hits & historical appearances
    const pats = Array.isArray(d.pattern_hits) ? d.pattern_hits : [];
    const apps = Array.isArray(d.recent_appearances) ? d.recent_appearances : [];
    const botGrid = el("div", { class: "grid-2" }, [
      el("div", { class: "card" }, [
        el("h4", { class: "section-title", text: t("diag_pat_title") }),
        ...(pats.length
          ? pats.map((p) => el("div", { class: "kpi-sub", style: "margin:4px 0;" }, [
              makeBadge(String(p.status || "experimental"), p.status === "active" ? "ok" : "warn"),
              el("span", { text: String(p.display_name || p.pattern || "") + " (" + String(p.trade_date || "") + ")" }),
            ]))
          : [el("div", { class: "kpi-sub", text: t("diag_none") })]),
      ]),
      el("div", { class: "card" }, [
        el("h4", { class: "section-title", text: t("diag_hist_title") }),
        ...(apps.length
          ? apps.slice(0, 6).map((a) => el("div", { class: "kpi-sub mono", style: "margin:4px 0;", text: String(a.date || "") + " · " + String(a.strategy_display_name || a.strategy || "") + " (" + String(a.track || "rules").toUpperCase() + ") #" + nonNegInt(a.rank, 0) }))
          : [el("div", { class: "kpi-sub", text: t("diag_none") })]),
      ]),
    ]);
    box.appendChild(botGrid);
    modal.appendChild(box);
  }

  async function runLiveScreen() {
    const reqId = ++state.screenReqId;
    const avail = strategiesForMarket(state.screenMarket);
    let chosen = state.screenStrategy;
    if (!chosen || (avail.length && !avail.some((s) => s.name === chosen))) {
      chosen = avail.length ? avail[0].name : (state.screenMarket === "cn" ? "dual_low" : "global_value");
      state.screenStrategy = chosen;
    }
    state.screenRunning = true;
    state.screenErr = "";
    renderScreen();
    try {
      const overrides = state.tunerDirty ? buildTunerOverridesPayload(state.tunerState) : null;
      const reqBody = {
        market: state.screenMarket,
        strategy: chosen,
        max_output: state.screenMaxOutput,
        use_llm: state.screenUseLlm,
        save_run: state.screenSaveRun,
        llm_context: state.screenContext,
        explain_filters: true,
        include_yaml: true,
      };
      if (overrides) reqBody.strategy_overrides = overrides;
      const data = await postJson("/api/screen", reqBody);
      if (reqId !== state.screenReqId) return;
      state.screenData = data;
      if (state.screenSaveRun) {
        Promise.all([
          fetchJson("/runs").catch(() => null),
          fetchJson("/overview").catch(() => null),
        ]).then(([runsPayload, ovPayload]) => {
          if (reqId !== state.screenReqId) return;
          if (runsPayload) state.runs = runsPayload.runs || runsPayload.items || state.runs;
          if (ovPayload) state.overview = ovPayload;
          renderOverview();
          renderRuns();
        });
      }
    } catch (err) {
      if (reqId !== state.screenReqId) return;
      state.screenData = null;
      state.screenErr = String(err.message || err);
    } finally {
      if (reqId === state.screenReqId) {
        state.screenRunning = false;
        renderScreen();
      }
    }
  }

  function renderScreen() {
    const root = clear(document.getElementById("panel-screen"));
    const radLlm = (state.radar && state.radar.llm) || {};

    const ctrlCard = el("div", { class: "card", id: "live-screen-card", style: "margin-bottom:14px;" }, [
      el("h3", { class: "section-title", text: t("scr_title") }),
      el("div", { class: "kpi-sub", style: "margin-bottom:10px;", text: t("scr_sub") }),
    ]);

    const formRow = el("div", { class: "toolbar" });
    const mktOpts = (state.markets && state.markets.length)
      ? state.markets.map((m) => [String(m.id || "cn"), String(m.id || "cn").toUpperCase() + (m.name ? " · " + m.name : "")])
      : [["cn", "CN"], ["us", "US"], ["hk", "HK"], ["jp", "JP"], ["kr", "KR"], ["tw", "TW"], ["in", "IN"]];
    const mktSel = el("select", { id: "screen-market", "aria-label": t("scr_mkt_lbl") });
    for (const [val, lbl] of mktOpts) {
      const opt = el("option", { value: val, text: lbl });
      if (val === state.screenMarket) opt.selected = true;
      mktSel.appendChild(opt);
    }

    const availStrats = strategiesForMarket(state.screenMarket);
    if (availStrats.length && !availStrats.some((s) => s.name === state.screenStrategy)) {
      state.screenStrategy = availStrats[0].name;
    } else if (!state.screenStrategy) {
      state.screenStrategy = state.screenMarket === "cn" ? "dual_low" : "global_value";
    }
    const stratSel = el("select", { id: "screen-strategy", "aria-label": t("scr_strat_lbl") });
    const stratList = availStrats.length ? availStrats : [{ name: state.screenStrategy, display_name: state.screenStrategy }];
    for (const s of stratList) {
      const opt = el("option", {
        value: s.name,
        text: s.display_name && s.display_name !== s.name ? (s.display_name + " (" + s.name + ")") : s.name,
      });
      if (s.name === state.screenStrategy) opt.selected = true;
      stratSel.appendChild(opt);
    }

    const maxSel = el("select", { id: "screen-max", "aria-label": t("scr_top_lbl") });
    for (const n of [3, 5, 8, 10, 15]) {
      const opt = el("option", { value: String(n), text: t("scr_top_lbl") + " " + n });
      if (n === state.screenMaxOutput) opt.selected = true;
      maxSel.appendChild(opt);
    }

    const cbSave = el("input", { type: "checkbox", id: "screen-save-run" });
    cbSave.checked = Boolean(state.screenSaveRun);
    const saveLbl = el("label", { class: "chk-lbl" }, [cbSave, el("span", { text: t("scr_save_lbl") })]);

    const cbLlm = el("input", { type: "checkbox", id: "screen-use-llm" });
    cbLlm.checked = Boolean(state.screenUseLlm);
    const llmText = t("scr_llm_lbl") + (radLlm.configured ? "" : " (" + t("scr_llm_nokey") + ")");
    const llmLbl = el("label", { class: "chk-lbl" }, [cbLlm, el("span", { text: llmText })]);

    const runBtn = el("button", {
      type: "button",
      id: "btn-run-screen",
      class: "active",
      text: state.screenRunning ? t("scr_running") : t("scr_run_btn"),
    });
    runBtn.disabled = state.screenRunning;
    runBtn.setAttribute("aria-busy", state.screenRunning ? "true" : "false");

    mktSel.addEventListener("change", function () {
      state.screenMarket = mktSel.value;
      const nextList = strategiesForMarket(state.screenMarket);
      if (nextList.length && !nextList.some((s) => s.name === state.screenStrategy)) {
        state.screenStrategy = nextList[0].name;
      }
      renderScreen();
    });
    stratSel.addEventListener("change", function () {
      state.screenStrategy = stratSel.value;
      if (state.tunerOpen) loadStrategyDefaultsForTuner(state.screenStrategy);
    });
    maxSel.addEventListener("change", function () { state.screenMaxOutput = Number(maxSel.value) || 5; });
    cbSave.addEventListener("change", function () { state.screenSaveRun = cbSave.checked; });
    cbLlm.addEventListener("change", function () { state.screenUseLlm = cbLlm.checked; });
    runBtn.addEventListener("click", runLiveScreen);

    formRow.appendChild(mktSel);
    formRow.appendChild(stratSel);
    formRow.appendChild(maxSel);
    formRow.appendChild(saveLbl);
    formRow.appendChild(llmLbl);
    formRow.appendChild(runBtn);

    const ctxInput = el("input", {
      type: "text",
      id: "screen-context",
      placeholder: t("scr_ctx_ph"),
      value: state.screenContext,
    });
    ctxInput.addEventListener("input", function () { state.screenContext = ctxInput.value; });
    const ctxRow = el("div", { class: "toolbar", style: "margin-bottom:0;" }, [ctxInput]);

    ctrlCard.appendChild(formRow);
    ctrlCard.appendChild(ctxRow);

    // Quick 3D stock diagnosis bar
    const diagInput = el("input", {
      type: "text",
      id: "diag-code-input",
      placeholder: t("diag_bar_ph"),
      value: state.diagCode,
    });
    diagInput.addEventListener("input", function () { state.diagCode = diagInput.value; });
    diagInput.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter" && diagInput.value.trim()) openDiagnosis(diagInput.value, state.screenMarket);
    });
    const cbAnn = el("input", { type: "checkbox", id: "diag-ann-cb" });
    cbAnn.checked = Boolean(state.diagIncludeAnn);
    cbAnn.addEventListener("change", function () { state.diagIncludeAnn = cbAnn.checked; });
    const cbLive = el("input", { type: "checkbox", id: "diag-live-cb" });
    cbLive.checked = Boolean(state.diagAllowLive);
    cbLive.addEventListener("change", function () { state.diagAllowLive = cbLive.checked; });
    const diagBtn = el("button", { type: "button", id: "btn-diagnose-stock", text: t("diag_btn") });
    diagBtn.addEventListener("click", function () {
      if (state.diagCode.trim()) openDiagnosis(state.diagCode, state.screenMarket);
    });
    ctrlCard.appendChild(el("div", { class: "toolbar", style: "margin-top:10px;margin-bottom:0;" }, [
      diagInput,
      el("label", { class: "chk-lbl" }, [cbAnn, el("span", { text: t("diag_ann_lbl") })]),
      el("label", { class: "chk-lbl" }, [cbLive, el("span", { text: t("diag_live_lbl") })]),
      diagBtn,
    ]));

    // Collapsible visual strategy parameter tuner
    const tunerBox = el("details", { class: "tuner-box", id: "strategy-tuner" });
    if (state.tunerOpen) tunerBox.open = true;
    tunerBox.addEventListener("toggle", function () {
      state.tunerOpen = tunerBox.open;
      if (tunerBox.open && state.tunerStrategy !== state.screenStrategy) {
        loadStrategyDefaultsForTuner(state.screenStrategy);
      }
    });
    tunerBox.appendChild(el("summary", { text: t("tuner_toggle") + (state.tunerDirty ? " *" : "") }));
    tunerBox.appendChild(el("div", { class: "kpi-sub", style: "margin-top:6px;", text: t("tuner_hint") }));
    const ts = state.tunerState;
    const makeNumField = (key, label, stepVal) => {
      const inp = el("input", { type: "number", step: stepVal || "any", value: ts[key] === undefined ? "" : String(ts[key]) });
      inp.addEventListener("input", function () {
        state.tunerState[key] = inp.value;
        state.tunerDirty = true;
      });
      return el("label", { class: "tuner-field" }, [el("span", { text: label }), inp]);
    };
    const tunerGrid = el("div", { class: "tuner-grid" }, [
      makeNumField("pe_ttm_max", t("tuner_pe_max"), "1"),
      makeNumField("pb_max", t("tuner_pb_max"), "0.1"),
      makeNumField("market_cap_min_yi", t("tuner_mv_min"), "5"),
      makeNumField("change_pct_max", t("tuner_chg_max"), "0.5"),
      makeNumField("max_same_bucket", t("tuner_bucket_max"), "1"),
    ]);
    const cbSt = el("input", { type: "checkbox" });
    cbSt.checked = Boolean(ts.exclude_st);
    cbSt.addEventListener("change", function () {
      state.tunerState.exclude_st = cbSt.checked;
      state.tunerDirty = true;
    });
    tunerGrid.appendChild(el("label", { class: "chk-lbl", style: "align-self:end;padding-bottom:4px;" }, [cbSt, el("span", { text: t("tuner_exclude_st") })]));
    tunerBox.appendChild(tunerGrid);

    const fwEntries = Object.entries(ts.factor_weights || {});
    if (fwEntries.length) {
      const fwGrid = el("div", { class: "tuner-grid" });
      for (const [fk, fv] of fwEntries.slice(0, 6)) {
        const valLbl = el("span", { class: "mono", text: fk + ": " + Number(fv || 0).toFixed(2) });
        const slider = el("input", { type: "range", min: "0", max: "1", step: "0.02", value: String(finiteNum(fv) ?? 0) });
        slider.addEventListener("input", function () {
          const nv = Number(slider.value);
          state.tunerState.factor_weights[fk] = nv;
          state.tunerDirty = true;
          valLbl.textContent = fk + ": " + nv.toFixed(2);
        });
        fwGrid.appendChild(el("label", { class: "tuner-field" }, [valLbl, slider]));
      }
      tunerBox.appendChild(el("div", { class: "kpi-label", style: "margin-top:10px;", text: t("tuner_weights_lbl") }));
      tunerBox.appendChild(fwGrid);
    }

    const resetTunerBtn = el("button", { type: "button", class: "mini-btn", style: "margin-top:10px;", text: t("tuner_reset") });
    resetTunerBtn.addEventListener("click", function () { loadStrategyDefaultsForTuner(state.screenStrategy); });
    tunerBox.appendChild(resetTunerBtn);
    ctrlCard.appendChild(tunerBox);
    root.appendChild(ctrlCard);

    const outBox = el("div", { id: "screen-result-box" });
    if (state.screenErr) {
      outBox.appendChild(el("div", { class: "card bad", text: t("err_prefix") + state.screenErr }));
      root.appendChild(outBox);
      return;
    }

    const payload = state.screenData;
    const res = payload && payload.result;
    if (!res) {
      outBox.appendChild(el("div", { class: "card" }, [
        el("h4", { class: "section-title", text: t("scr_idle_title") }),
        el("div", { class: "kpi-sub", text: t("scr_idle_hint") }),
      ]));
      root.appendChild(outBox);
      return;
    }

    const picks = Array.isArray(res.picks) ? res.picks : [];
    const kpiLabels = t("scr_kpis");
    const kpiGrid = el("div", { class: "kpi-grid" }, [
      el("div", { class: "card" }, [
        el("div", { class: "kpi-label", text: kpiLabels[0] }),
        el("div", { class: "kpi-val", text: String(nonNegInt(res.snapshot_count, 0)) }),
        el("div", { class: "kpi-sub", text: String(res.market || state.screenMarket).toUpperCase() + " · " + String(res.strategy || "") }),
      ]),
      el("div", { class: "card" }, [
        el("div", { class: "kpi-label", text: kpiLabels[1] }),
        el("div", { class: "kpi-val", text: String(nonNegInt(res.after_filter_count, 0)) }),
        el("div", { class: "kpi-sub", text: String(res.run_id || "-") }),
      ]),
      el("div", { class: "card" }, [
        el("div", { class: "kpi-label", text: kpiLabels[2] }),
        el("div", { class: "kpi-val", text: String(picks.length) }),
        el("div", { class: "kpi-sub", text: payload.saved ? t("scr_saved_badge") : "ephemeral" }),
      ]),
      el("div", { class: "card" }, [
        el("div", { class: "kpi-label", text: kpiLabels[3] }),
        el("div", { class: "kpi-val", text: String(res.track || (res.llm_ranked ? "ai" : "rules")).toUpperCase() }),
        el("div", { class: "kpi-sub", text: String(res.snapshot_source || "-") }),
      ]),
    ]);
    outBox.appendChild(kpiGrid);

    const degList = Array.isArray(res.degradation) ? res.degradation : [];
    if (degList.length) {
      const degCard = el("div", { class: "card", style: "margin-bottom:14px;" }, [
        el("div", { class: "kpi-label", text: t("scr_deg_title") }),
      ]);
      for (const msg of degList.slice(0, 6)) {
        degCard.appendChild(el("div", { class: "kpi-sub", text: "• " + String(msg) }));
      }
      outBox.appendChild(degCard);
    }

    const wfSteps = Array.isArray(payload.filter_waterfall)
      ? payload.filter_waterfall
      : (Array.isArray(res.filter_waterfall) ? res.filter_waterfall : []);
    if (wfSteps.length) {
      const snapTotal = Math.max(1, nonNegInt(res.snapshot_count, 1));
      const wfCard = el("div", { class: "card", style: "margin-bottom:14px;" }, [
        el("h4", { class: "section-title", text: t("funnel_title") }),
      ]);
      for (const step of wfSteps.slice(0, 10)) {
        if (!step || typeof step !== "object") continue;
        const afterN = nonNegInt(step.after, 0);
        const remN = nonNegInt(step.removed, 0);
        const pctW = Math.min(100, Math.max(2, Math.round((afterN / snapTotal) * 100)));
        wfCard.appendChild(el("div", { class: "funnel-row" }, [
          el("span", { class: "mono", text: String(step.label || step.filter || "-") }),
          el("div", { class: "funnel-track" }, [el("div", { class: "funnel-fill", style: "width:" + pctW + "%" })]),
          el("span", { class: "mono kpi-sub", style: "text-align:right;", text: afterN + " (-" + remN + ")" }),
        ]));
      }
      outBox.appendChild(wfCard);
    }

    const resCard = el("div", { class: "card" });
    const actionBtns = [];
    if (payload.effective_yaml) {
      const btnCopyYaml = el("button", { type: "button", class: "mini-btn", text: t("tuner_copy_yaml") });
      btnCopyYaml.addEventListener("click", function () {
        copyText(String(payload.effective_yaml), btnCopyYaml, t("tuner_copy_yaml"));
      });
      const btnDlYaml = el("button", { type: "button", class: "mini-btn", text: t("tuner_export_yaml") });
      btnDlYaml.addEventListener("click", function () {
        try {
          const blob = new Blob([String(payload.effective_yaml)], { type: "text/yaml;charset=utf-8" });
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = String(res.strategy || "custom_strategy") + (state.tunerDirty ? "_custom.yaml" : ".yaml");
          document.body.appendChild(a);
          a.click();
          document.body.removeChild(a);
          URL.revokeObjectURL(url);
        } catch (_) {}
      });
      actionBtns.push(btnCopyYaml, btnDlYaml);
    }
    const btnCopyRes = el("button", { type: "button", class: "mini-btn", text: t("copy_json") });
    btnCopyRes.addEventListener("click", function () {
      copyText(JSON.stringify(res, null, 2), btnCopyRes, t("copy_json"));
    });
    actionBtns.push(btnCopyRes);
    resCard.appendChild(el("div", { class: "card-head-row" }, [
      el("h3", { class: "section-title", text: String(res.strategy || "") + " (" + String(res.market || "").toUpperCase() + ")" }),
      el("div", { style: "display:flex;gap:6px;flex-wrap:wrap;" }, actionBtns),
    ]));

    if (!picks.length) {
      resCard.appendChild(el("div", { class: "empty", text: t("scr_empty") }));
    } else {
      const wrap = el("div", { class: "table-wrap" });
      const tbl = el("table");
      const cols = t("scr_cols");
      tbl.appendChild(el("thead", null, el("tr", null, cols.map((c, idx) => el("th", { class: (idx === 0 || (idx >= 3 && idx <= 5)) ? "mono" : "", text: c })))));
      const tbody = el("tbody");
      for (const p of picks) {
        if (!p || typeof p !== "object") continue;
        const pxNum = finiteNum(p.price);
        const chgNum = finiteNum(p.change_pct);
        const chgCls = chgNum !== null ? ("mono " + (chgNum >= 0 ? "chg-up" : "chg-down")) : "mono";
        const chgTxt = chgNum !== null ? ((chgNum > 0 ? "+" : "") + chgNum.toFixed(2) + "%") : "-";
        const fScore = finiteNum(p.final_score);
        const lScore = finiteNum(p.llm_score);
        const scoreCell = [el("span", { class: "mono", text: fScore !== null ? fScore.toFixed(1) : "-" })];
        if (lScore !== null) scoreCell.push(el("div", { class: "kpi-sub mono", text: "LLM " + lScore.toFixed(1) }));
        const flags = asStrList(p.risk_flags);
        const rLevel = String(p.risk_level || "").toLowerCase();
        const isBadFlag = flags.includes("red_flag_capped") || rLevel === "high";
        const riskCell = flags.length
          ? flags.slice(0, 3).map((fl) => makeBadge(String(fl), isBadFlag ? "bad" : "warn"))
          : [makeBadge(t("scr_clean"), "ok")];
        const reasonTxt = String(p.ranking_reason || p.llm_thesis || p.risk_summary || "-");
        const stockBtn = el("button", { type: "button", class: "stock-link-btn" }, [
          el("strong", { text: String(p.name || p.code || "") }),
          el("div", { class: "kpi-sub mono", text: String(p.code || "") }),
        ]);
        stockBtn.addEventListener("click", function () {
          openDiagnosis(p.code, res.market || state.screenMarket);
        });
        tbody.appendChild(el("tr", null, [
          el("td", { class: "mono", text: String(nonNegInt(p.rank, 0)) }),
          el("td", null, [stockBtn]),
          el("td", { text: String(p.industry || "-") }),
          el("td", { class: "mono", text: pxNum !== null ? pxNum.toFixed(2) : "-" }),
          el("td", { class: chgCls, text: chgTxt }),
          el("td", null, scoreCell),
          el("td", null, riskCell),
          el("td", { class: "kpi-sub", text: reasonTxt.length > 72 ? reasonTxt.slice(0, 69) + "..." : reasonTxt }),
        ]));
      }
      tbl.appendChild(tbody);
      wrap.appendChild(tbl);
      resCard.appendChild(wrap);
    }

    resCard.appendChild(el("details", { class: "raw-toggle" }, [
      el("summary", { text: t("raw_json") }),
      el("pre", { text: JSON.stringify(res, null, 2) }),
    ]));
    outBox.appendChild(resCard);
    root.appendChild(outBox);
  }

  function renderOverview() {
    const root = clear(document.getElementById("panel-overview"));
    const ov = state.overview || {};
    const ovSum = ov.summary || {};
    const radar = state.radar || {};
    const radPat = radar.patterns || {};
    const radLlm = radar.llm || {};
    const radPack = radar.pack || {};
    const radNotify = radar.notify || {};
    const src = state.sources || {};

    const mkts = Array.from(new Set(state.strategies.flatMap((s) => stratMarkets(s))));
    const stratTotal = state.strategies.length || nonNegInt(ovSum.strategy_count, 0);
    const patTotal = state.patterns.length || nonNegInt(radPat.total, 0);
    const patAct = nonNegInt(radPat.active_count, 0);
    const patExp = nonNegInt(radPat.experimental_count, 0);
    const runTotal = state.runs.length || nonNegInt(ovSum.recent_run_count, 0);
    const llmOn = asBoolFlag(radLlm.configured);
    const notifyOn = asBoolFlag(radNotify.any_configured);
    const notifyChannels = asStrList(radNotify.configured_channels);
    const packValid = asBoolFlag(radPack.valid);
    const packFresh = asBoolFlag(radPack.fresh);
    const packExists = asBoolFlag(radPack.exists);
    const parityOk = asBoolFlag(radPat.mirror_sync_ok);
    const kpiGrid = el("div", { class: "kpi-grid" }, [
      el("div", { class: "card" }, [
        el("div", { class: "kpi-label", text: t("kpi_strats") }),
        el("div", { class: "kpi-val", text: String(stratTotal) }),
        el("div", { class: "kpi-sub", text: (mkts.length ? mkts : ["cn","hk","us","jp","kr","tw","in"]).join(", ").toUpperCase() }),
      ]),
      el("div", { class: "card" }, [
        el("div", { class: "kpi-label", text: t("kpi_pats") }),
        el("div", { class: "kpi-val", text: String(patTotal) }),
        el("div", {
          class: "kpi-sub",
          text: radPat.total !== undefined
            ? String(patAct) + " active · " + String(patExp) + " experimental"
            : "250-day next_open verified",
        }),
      ]),
      el("div", { class: "card" }, [
        el("div", { class: "kpi-label", text: t("kpi_runs") }),
        el("div", { class: "kpi-val", text: String(runTotal) }),
        el("div", { class: "kpi-sub", text: state.runs[0] ? String(state.runs[0].run_id || "") : "-" }),
      ]),
      el("div", { class: "card" }, [
        el("div", { class: "kpi-label", text: t("kpi_health") }),
        el("div", { class: "kpi-val", text: String(radar.status || src.status || "ok").toUpperCase() }),
        el("div", { class: "kpi-sub", text: "LLM: " + (llmOn ? String(radLlm.ai_track_mode || "configured") : "rules-only") }),
      ]),
    ]);
    root.appendChild(kpiGrid);

    const row = el("div", { class: "row" });
    const radarCard = el("div", { class: "card" }, [el("h3", { class: "section-title", text: t("radar_status") })]);
    const radarItems = [
      {
        label: t("radar_llm"),
        tone: llmOn ? "ok" : "warn",
        badge: llmOn ? "CONFIGURED" : "RULES",
        detail: String(radLlm.ai_track_mode || "rules_only"),
      },
      {
        label: t("radar_notify"),
        tone: notifyOn ? "ok" : "warn",
        badge: notifyOn ? "READY" : "NONE",
        detail: notifyChannels.length
          ? notifyChannels.join(", ")
          : "0 targets",
      },
      {
        label: t("radar_pack"),
        tone: packValid && packFresh ? "ok" : packExists ? "warn" : "bad",
        badge: packValid ? (packFresh ? "FRESH" : "STALE") : "ABSENT",
        detail: (radPack.trade_date || "-") + " / " + (radPack.expected_trade_date || "-"),
      },
      {
        label: t("radar_parity"),
        tone: parityOk ? "ok" : "bad",
        badge: parityOk ? "SYNCED" : "DRIFT",
        detail: String(patAct) + " active / " + String(patExp) + " exp",
      },
    ];
    const list = el("div");
    for (const item of radarItems) {
      list.appendChild(el("div", { style: "margin:6px 0;" }, [
        makeBadge(item.badge, item.tone),
        el("span", { text: item.label + " — " + item.detail }),
      ]));
    }
    if (Array.isArray(radar.recommendations) && radar.recommendations.length) {
      const recBox = el("div", { style: "margin-top:8px;" });
      for (const r of radar.recommendations) {
        recBox.appendChild(el("div", { class: "kpi-sub", text: "• " + String(r) }));
      }
      list.appendChild(recBox);
    }
    radarCard.appendChild(list);

    const srcCard = el("div", { class: "card" }, [el("h3", { class: "section-title", text: t("doc_sources") })]);
    const srcOrder = (src.config && src.config.snapshot_source_priority) || [];
    if (Array.isArray(srcOrder) && srcOrder.length) {
      const box = el("div", { style: "margin-bottom:10px;" });
      for (const name of srcOrder) box.appendChild(makeBadge(String(name), "accent"));
      srcCard.appendChild(box);
    }
    const fresh = src.freshness_summary || {};
    const freshCols = t("cols_fresh");
    const tblWrap = el("div", { class: "table-wrap" });
    const fTbl = el("table");
    fTbl.appendChild(el("thead", null, el("tr", null, freshCols.map((c) => el("th", { text: c })))));
    const fBody = el("tbody");
    for (const famKey of ["snapshot", "daily"]) {
      const f = fresh[famKey];
      if (!f || typeof f !== "object") continue;
      const st = String(f.data_state || "unknown");
      const tone = st === "fresh" ? "ok" : st === "unavailable" ? "bad" : "warn";
      fBody.appendChild(el("tr", null, [
        el("td", { class: "mono", text: String(f.family || famKey) }),
        el("td", null, makeBadge(st, tone)),
        el("td", { class: "mono", text: String(f.cache_state || "-") }),
        el("td", { class: "kpi-sub", text: String(f.recommendation || "-") }),
      ]));
    }
    fTbl.appendChild(fBody);
    tblWrap.appendChild(fTbl);
    srcCard.appendChild(tblWrap);
    const rawFresh = el("details", { class: "raw-toggle" }, [
      el("summary", { text: t("raw_json") }),
      el("pre", { text: JSON.stringify(fresh, null, 2) }),
    ]);
    srcCard.appendChild(rawFresh);

    row.appendChild(radarCard);
    row.appendChild(srcCard);
    root.appendChild(row);
  }

  function renderCompareBody(container, data) {
    clear(container);
    if (!data) return;
    if (typeof data === "string") {
      container.appendChild(el("div", { class: "empty", text: data }));
      return;
    }
    const notes = Array.isArray(data.summary) ? data.summary : [];
    if (notes.length) {
      const box = el("div", { style: "margin:8px 0;" });
      box.appendChild(el("div", { class: "kpi-label", text: t("cmp_summary") }));
      for (const n of notes) box.appendChild(el("div", { class: "kpi-sub", text: "• " + String(n) }));
      container.appendChild(box);
    }
    const diffs = data.differences || {};
    const wrap = el("div", { class: "table-wrap", style: "margin-top:8px;" });
    const tbl = el("table");
    tbl.appendChild(el("thead", null, el("tr", null, [
      el("th", { text: t("cmp_dim") }),
      el("th", { text: t("cmp_details") }),
    ])));
    const tbody = el("tbody");
    for (const [k, v] of Object.entries(diffs)) {
      let summaryText = "-";
      if (v && typeof v === "object") {
        if ("changed" in v) summaryText = JSON.stringify(v.changed);
        else if (Array.isArray(v.added) || Array.isArray(v.removed)) {
          summaryText = "+" + JSON.stringify(v.added || []) + " / -" + JSON.stringify(v.removed || []);
        } else {
          summaryText = JSON.stringify(v);
        }
      }
      tbody.appendChild(el("tr", null, [
        el("td", { class: "mono", text: k }),
        el("td", { class: "kpi-sub mono", text: summaryText }),
      ]));
    }
    tbl.appendChild(tbody);
    wrap.appendChild(tbl);
    container.appendChild(wrap);
    container.appendChild(el("details", { class: "raw-toggle" }, [
      el("summary", { text: t("raw_json") }),
      el("pre", { text: JSON.stringify(data, null, 2) }),
    ]));
  }

  function renderStrategies() {
    const root = clear(document.getElementById("panel-strategies"));
    const bar = el("div", { class: "toolbar" });
    const search = el("input", { type: "search", placeholder: t("filter_ph") });
    const mktSel = el("select");
    mktSel.appendChild(el("option", { value: "", text: t("all_mkts") }));
    const allMkts = Array.from(new Set(state.strategies.flatMap((s) => stratMarkets(s)))).sort();
    for (const m of allMkts) {
      mktSel.appendChild(el("option", { value: m, text: m.toUpperCase() }));
    }
    bar.appendChild(search);
    bar.appendChild(mktSel);
    root.appendChild(bar);

    const tblWrap = el("div", { class: "table-wrap" });
    root.appendChild(tblWrap);
    const sCols = t("cols_strat");

    function drawTable() {
      const q = search.value.trim().toLowerCase();
      const mk = mktSel.value;
      const filtered = state.strategies.filter((s) => {
        const mkts = stratMarkets(s);
        if (mk && !mkts.includes(mk)) return false;
        if (!q) return true;
        const hay = [s.name, s.display_name, mkts.join(" "), s.category, (s.tags || []).join(" ")].join(" ").toLowerCase();
        return hay.includes(q);
      });
      const table = el("table");
      const thead = el("thead", null, el("tr", null, sCols.map((c) => el("th", { text: c }))));
      const tbody = el("tbody");
      for (const s of filtered) {
        const mkts = stratMarkets(s);
        const holding = (s.style && s.style.holding_period) || "-";
        const cliCmd = "alphasift screen " + String(s.name || "") + " --market " + String(mkts[0] || "cn") + " --no-llm --explain";
        const scrBtn = el("button", { type: "button", class: "mini-btn active", style: "margin-right:4px;", text: t("scr_quick_btn") });
        scrBtn.addEventListener("click", function () {
          state.screenMarket = String(mkts[0] || "cn").toLowerCase();
          state.screenStrategy = String(s.name || "");
          state.tab = "screen";
          renderAll();
        });
        const cliBtn = el("button", { type: "button", class: "mini-btn", text: t("copy_cli"), title: cliCmd });
        cliBtn.addEventListener("click", function () { copyText(cliCmd, cliBtn, t("copy_cli")); });
        tbody.appendChild(el("tr", null, [
          el("td", null, [el("strong", { text: s.display_name || s.name }), el("div", { class: "kpi-sub", text: s.name })]),
          el("td", null, mkts.map((m) => makeBadge(String(m).toUpperCase(), "accent"))),
          el("td", { text: String(s.category || "-") }),
          el("td", { class: "mono", text: String(s.version || "-") }),
          el("td", { class: "mono", text: String(holding) }),
          el("td", null, makeBadge(s.requires_daily_features ? t("yes_lbl") : t("no_lbl"), s.requires_daily_features ? "warn" : "ok")),
          el("td", null, (s.tags || []).slice(0, 4).map((tg) => makeBadge(String(tg)))),
          el("td", null, [scrBtn, cliBtn]),
        ]));
      }
      table.appendChild(thead);
      table.appendChild(tbody);
      clear(tblWrap).appendChild(table);
    }

    search.addEventListener("input", drawTable);
    mktSel.addEventListener("change", drawTable);
    drawTable();

    if (state.strategies.length >= 2) {
      const cmpCard = el("div", { class: "card", style: "margin-top:16px;" });
      cmpCard.appendChild(el("h3", { class: "section-title", text: t("compare_title") }));
      const selA = el("select");
      const selB = el("select");
      state.strategies.forEach((s, idx) => {
        selA.appendChild(el("option", { value: s.name, text: s.name }));
        const optB = el("option", { value: s.name, text: s.name });
        if (idx === 1) optB.selected = true;
        selB.appendChild(optB);
      });
      const btnCmp = el("button", { type: "button", text: t("run_compare") });
      const cmpOut = el("div");
      if (state.compareResult) renderCompareBody(cmpOut, state.compareResult);
      btnCmp.addEventListener("click", async function () {
        try {
          const data = await fetchJson(
            "/strategy-compare?base=" + encodeURIComponent(selA.value) + "&target=" + encodeURIComponent(selB.value)
          );
          state.compareResult = data;
          renderCompareBody(cmpOut, data);
        } catch (err) {
          renderCompareBody(cmpOut, t("err_prefix") + err.message);
        }
      });
      cmpCard.appendChild(el("div", { class: "toolbar" }, [selA, selB, btnCmp]));
      cmpCard.appendChild(cmpOut);
      root.appendChild(cmpCard);
    }
  }

  async function runPatternScan() {
    state.patternScanning = true;
    state.patternScanErr = "";
    renderPatterns();
    try {
      state.patternScan = await fetchJson("/patterns/scan?include_experimental=true&with_kline=1");
    } catch (err) {
      state.patternScan = null;
      state.patternScanErr = String(err.message || err);
    } finally {
      state.patternScanning = false;
      renderPatterns();
    }
  }

  async function runPatternReplay() {
    state.patternReplaying = true;
    state.patternReplayErr = "";
    renderPatterns();
    try {
      state.patternReplay = await fetchJson("/patterns/replay?cost_bps=25");
    } catch (err) {
      state.patternReplay = null;
      state.patternReplayErr = String(err.message || err);
    } finally {
      state.patternReplaying = false;
      renderPatterns();
    }
  }

  function renderPatterns() {
    const root = clear(document.getElementById("panel-patterns"));
    const bar = el("div", { class: "toolbar" });
    for (const pf of [
      ["all", t("pf_all")],
      ["active", t("pf_active")],
      ["experimental", t("pf_exp")],
    ]) {
      const btn = el("button", { type: "button", class: state.patFilter === pf[0] ? "active" : "", text: pf[1] });
      btn.addEventListener("click", function () {
        state.patFilter = pf[0];
        renderPatterns();
      });
      bar.appendChild(btn);
    }
    const scanBtn = el("button", {
      type: "button",
      id: "btn-scan-patterns",
      text: state.patternScanning ? t("scan_running") : t("scan_btn"),
    });
    scanBtn.addEventListener("click", runPatternScan);
    bar.appendChild(scanBtn);
    const replayBtn = el("button", {
      type: "button",
      id: "btn-replay-patterns",
      text: state.patternReplaying ? t("replay_running") : t("replay_btn"),
    });
    replayBtn.addEventListener("click", runPatternReplay);
    bar.appendChild(replayBtn);
    root.appendChild(bar);

    const pCols = t("cols_pat");
    const tblWrap = el("div", { class: "table-wrap" });
    const table = el("table");
    table.appendChild(el("thead", null, el("tr", null, pCols.map((c) => el("th", { text: c })))));
    const tbody = el("tbody");
    const filteredPats = state.patterns.filter((p) => {
      const st = String(p.status || "experimental");
      return state.patFilter === "all" || st === state.patFilter;
    });
    for (const p of filteredPats) {
      const statusText = String(p.status || "experimental");
      const isActive = statusText === "active";
      const mkts = Array.isArray(p.market_scope) && p.market_scope.length ? p.market_scope : ["cn"];
      tbody.appendChild(el("tr", null, [
        el("td", null, [el("strong", { text: p.display_name || p.name }), el("div", { class: "kpi-sub", text: p.name })]),
        el("td", null, mkts.map((m) => makeBadge(String(m).toUpperCase(), "accent"))),
        el("td", { text: String(p.family || "-") }),
        el("td", { class: "mono", text: p.min_history_days ? p.min_history_days + "d" : "-" }),
        el("td", null, makeBadge(statusText, isActive ? "ok" : "warn")),
      ]));
    }
    table.appendChild(tbody);
    tblWrap.appendChild(table);
    root.appendChild(tblWrap);

    if (state.patternScanErr) {
      const msg = state.patternScanErr.includes("pack_unavailable")
        ? t("scan_need_pack")
        : t("err_prefix") + state.patternScanErr;
      root.appendChild(el("div", { class: "card", style: "margin-top:14px;" }, el("div", { class: "empty", text: msg })));
    } else if (state.patternScan) {
      const sc = state.patternScan;
      const sigMap = sc.signals_by_pattern || {};
      const counts = sc.counts_by_pattern || {};
      const scanCardWrap = el("div", { style: "margin-top:16px;" }, [
        el("h3", { class: "section-title", text: t("scan_title") + " · " + String(sc.trade_date || "") }),
      ]);
      const grid = el("div", { class: "cards" });
      const sCols = t("scan_cols");
      for (const pName of Object.keys(counts)) {
        const items = sigMap[pName] || [];
        const cntVal = nonNegInt(counts[pName], 0);
        const card = el("div", { class: "card" }, [
          el("div", { style: "display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;" }, [
            el("strong", { text: (items[0] && items[0].display_name) || pName }),
            makeBadge(String(cntVal), cntVal > 0 ? "accent" : ""),
          ]),
        ]);
        if (!items.length) {
          card.appendChild(el("div", { class: "kpi-sub", text: "-" }));
        } else {
          const innerWrap = el("div", { class: "table-wrap" });
          const stbl = el("table");
          stbl.appendChild(el("thead", null, el("tr", null, sCols.map((c) => el("th", { text: c })))));
          const sbody = el("tbody");
          for (const it of items.slice(0, 6)) {
            const chgNum = finiteNum(it.change_pct);
            const chgCls = "mono" + (chgNum !== null ? (chgNum >= 0 ? " chg-up" : " chg-down") : "");
            const chgTxt = chgNum !== null ? ((chgNum > 0 ? "+" : "") + chgNum.toFixed(2) + "%") : "-";
            const ovNum = finiteNum(it.overhead_supply_10pct);
            const ov = ovNum !== null ? ovNum.toFixed(0) + "%" : "-";
            sbody.appendChild(el("tr", null, [
              el("td", null, [el("strong", { text: it.name || it.code }), el("div", { class: "kpi-sub mono", text: it.code })]),
              el("td", { class: chgCls, text: chgTxt }),
              el("td", { class: "mono", text: ov }),
              el("td", null, makeSvgKline(it.kline)),
            ]));
          }
          stbl.appendChild(sbody);
          innerWrap.appendChild(stbl);
          card.appendChild(innerWrap);
        }
        grid.appendChild(card);
      }
      scanCardWrap.appendChild(grid);
      root.appendChild(scanCardWrap);
    }

    if (state.patternReplayErr) {
      const msg = state.patternReplayErr.includes("pack_unavailable")
        ? t("scan_need_pack")
        : t("err_prefix") + state.patternReplayErr;
      root.appendChild(el("div", { class: "card", id: "pattern-replay-card", style: "margin-top:14px;" }, el("div", { class: "empty", text: msg })));
    } else if (state.patternReplay) {
      const rep = state.patternReplay;
      const rRows = Array.isArray(rep.patterns) ? rep.patterns : [];
      const rCols = t("replay_cols");
      const rWrap = el("div", { class: "table-wrap" });
      const rTbl = el("table");
      rTbl.appendChild(el("thead", null, el("tr", null, rCols.map((c, idx) => el("th", { class: idx === 1 || idx === 2 || idx === 4 || idx === 5 ? "mono" : "", text: c })))));
      const rBody = el("tbody");
      for (const item of rRows) {
        const wf = item.walk_forward_regime_audit || {};
        const grad = item.graduation || {};
        const dNum = finiteNum(wf.delta_non_adverse_low_overhead_vs_h2_baseline_pct);
        const deltaTxt = dNum !== null ? ((dNum > 0 ? "+" : "") + dNum.toFixed(2) + "%") : "-";
        const posRegs = Array.isArray(wf.h1_positive_regimes) && wf.h1_positive_regimes.length ? wf.h1_positive_regimes.join(", ") : "-";
        const isGrad = Boolean(grad.graduated);
        const totSig = nonNegInt(item.total_signals, null);
        const purgedSig = nonNegInt(wf.h1_purged_signals, null);
        rBody.appendChild(el("tr", null, [
          el("td", null, [el("strong", { text: item.display_name || item.pattern }), el("div", { class: "kpi-sub", text: item.pattern })]),
          el("td", { class: "mono", text: totSig !== null ? String(totSig) : "-" }),
          el("td", { class: "mono", text: String(wf.eval_mid_date || "-") }),
          el("td", { class: "kpi-sub", text: posRegs }),
          el("td", { class: "mono" + (dNum !== null ? (dNum >= 0 ? " chg-up" : " chg-down") : ""), text: deltaTxt }),
          el("td", { class: "mono", text: purgedSig !== null ? String(purgedSig) : "-" }),
          el("td", null, makeBadge(isGrad ? "active" : String(item.mode || "experimental"), isGrad ? "ok" : "warn")),
        ]));
      }
      rTbl.appendChild(rBody);
      rWrap.appendChild(rTbl);
      root.appendChild(el("div", { class: "card", id: "pattern-replay-card", style: "margin-top:16px;" }, [
        el("div", { class: "card-head-row" }, [
          el("h3", { class: "section-title", text: t("replay_title") }),
          makeBadge(String(rep.walk_forward_boundary_policy || "purged_by_exit_date"), "ok"),
        ]),
        rWrap,
      ]));
    }
  }

  async function selectRun(runId) {
    if (!runId) return;
    state.selectedRunId = runId;
    const reqId = ++state.runReqId;
    try {
      const data = await fetchJson("/report?run=" + encodeURIComponent(runId));
      if (reqId !== state.runReqId) return;
      state.activeRun = data;
      renderRuns();
    } catch (err) {
      if (reqId !== state.runReqId) return;
      state.activeRun = { error: err.message };
      renderRuns();
    }
  }

  function renderRuns() {
    const root = clear(document.getElementById("panel-runs"));
    if (!state.runs.length) {
      root.appendChild(el("div", { class: "card empty", text: t("no_runs") }));
      return;
    }
    const bar = el("div", { class: "toolbar" });
    bar.appendChild(el("span", { class: "kpi-label", text: t("select_run") }));
    const sel = el("select");
    for (const r of state.runs) {
      const rid = String(r.run_id || "");
      const label = rid + " · " + String(r.strategy || "") + " (" + String(r.market || "").toUpperCase() + ")";
      const opt = el("option", { value: rid, text: label });
      if (state.selectedRunId === rid) opt.selected = true;
      sel.appendChild(opt);
    }
    sel.addEventListener("change", function () { selectRun(sel.value); });
    bar.appendChild(sel);
    root.appendChild(bar);

    if (!state.activeRun) {
      selectRun(state.selectedRunId || String(state.runs[0].run_id || ""));
      return;
    }
    if (state.activeRun.error) {
      root.appendChild(el("div", { class: "card bad", text: t("err_prefix") + state.activeRun.error }));
      return;
    }
    const rep = state.activeRun;
    const sh = (rep.source_health && typeof rep.source_health === "object") ? rep.source_health : {};
    const expMap = (sh.portfolio_topic_exposure && typeof sh.portfolio_topic_exposure === "object" && !Array.isArray(sh.portfolio_topic_exposure)) ? sh.portfolio_topic_exposure : {};
    const overList = asStrList(sh.overconcentrated_topics);
    const repList = Array.isArray(sh.replacement_candidates) ? sh.replacement_candidates.filter((c) => c && typeof c === "object") : [];

    const expCard = el("div", { class: "card", style: "margin-bottom:14px;" }, [
      el("h3", { class: "section-title", text: t("exposure_title") }),
    ]);
    const bucketEntries = Object.entries(expMap);
    if (bucketEntries.length) {
      const badges = el("div", { style: "margin-bottom:8px;" });
      for (const [bName, info] of bucketEntries) {
        const tone = asBoolFlag(info && info.overconcentrated) ? "bad" : "accent";
        const bCount = nonNegInt(info && info.count, 0);
        const shareNum = finiteNum(info && info.share_pct);
        const shareTxt = shareNum !== null ? (Number.isInteger(shareNum) ? String(shareNum) : shareNum.toFixed(1)) : "0";
        badges.appendChild(makeBadge(bName + ": " + String(bCount) + " (" + shareTxt + "%)", tone));
      }
      expCard.appendChild(badges);
    }
    if (overList.length) {
      expCard.appendChild(el("div", { style: "margin:6px 0;" }, [makeBadge("Overconcentrated: " + overList.join(", "), "bad")]));
    }
    if (repList.length) {
      expCard.appendChild(el("div", { class: "kpi-sub", text: "Replacements: " + repList.map((c) => String(c.code || "") + " " + String(c.name || "") + " (" + String(c.bucket || "") + ")").join(" · ") }));
    }
    root.appendChild(expCard);

    const picks = Array.isArray(rep.top_picks) ? rep.top_picks : [];
    const picksCard = el("div", { class: "card" }, [el("h3", { class: "section-title", text: t("picks_title") })]);
    const tblWrap = el("div", { class: "table-wrap" });
    const table = el("table");
    const pkCols = t("cols_pick");
    table.appendChild(el("thead", null, el("tr", null, pkCols.map((c, idx) => el("th", { class: idx === 0 || idx === 3 ? "mono" : "", text: c })))));
    const tbody = el("tbody");
    for (const p of picks) {
      if (!p || typeof p !== "object") continue;
      const alignSt = p.topic_alignment_status || "unassessed";
      const alignTone = alignSt === "aligned" ? "ok" : alignSt === "unmatched" ? "warn" : "";
      const riskLvl = p.risk_level || "unassessed";
      const riskTone = riskLvl === "high" ? "bad" : riskLvl === "medium" ? "warn" : riskLvl === "low" ? "ok" : "";
      const rankVal = nonNegInt(p.rank, null);
      const scoreVal = finiteNum(p.final_score) ?? finiteNum(p.screen_score);
      const scoreTxt = scoreVal !== null ? (Number.isInteger(scoreVal) ? String(scoreVal) : scoreVal.toFixed(1)) : "-";
      tbody.appendChild(el("tr", null, [
        el("td", { class: "mono", text: rankVal !== null ? String(rankVal) : "-" }),
        el("td", null, [el("strong", { text: String(p.name || p.code || "") }), el("div", { class: "kpi-sub mono", text: String(p.code || "") })]),
        el("td", { text: String(p.industry || "-") }),
        el("td", { class: "mono", text: scoreTxt }),
        el("td", null, [
          makeBadge(alignSt, alignTone),
          el("span", { class: "kpi-sub", text: asStrList(p.matched_topics).join(", ") }),
        ]),
        el("td", null, [
          makeBadge(riskLvl, riskTone),
          el("span", { class: "kpi-sub", text: asStrList(p.risk_flags).slice(0, 2).join(", ") }),
        ]),
      ]));
    }
    table.appendChild(tbody);
    tblWrap.appendChild(table);
    picksCard.appendChild(tblWrap);
    root.appendChild(picksCard);
  }

  const ALL_DIGEST_MARKETS = ["us", "hk", "jp", "kr", "tw", "in", "cn"];

  async function loadMarketsDigest() {
    const reqId = ++state.digestReqId;
    const mkts = state.digestMarkets.length ? state.digestMarkets : ["us", "hk", "jp", "kr", "tw", "in"];
    let url = "/markets-digest?markets=" + encodeURIComponent(mkts.join(","));
    const td = String(state.digestDate || "").trim();
    if (td) url += "&trade_date=" + encodeURIComponent(td);
    state.digestLoading = true;
    state.digestErr = "";
    renderDigest();
    try {
      const payload = await fetchJson(url);
      if (reqId !== state.digestReqId) return;
      state.digestData = payload;
    } catch (err) {
      if (reqId !== state.digestReqId) return;
      state.digestData = null;
      state.digestErr = String(err.message || err);
    } finally {
      if (reqId === state.digestReqId) {
        state.digestLoading = false;
        renderDigest();
      }
    }
  }

  function appendMarketsRegistryCard(root) {
    const mkts = Array.isArray(state.markets) ? state.markets : [];
    if (!mkts.length) return;
    const mCols = t("cols_mkt");
    const wrap = el("div", { class: "table-wrap" });
    const tbl = el("table");
    tbl.appendChild(el("thead", null, el("tr", null, mCols.map((c, idx) => el("th", { class: idx === 1 || idx === 3 ? "mono" : "", text: c })))));
    const tbody = el("tbody");
    for (const spec of mkts) {
      if (!spec || typeof spec !== "object") continue;
      const session = String(spec.session_open || "-") + "-" + String(spec.session_close || "-");
      const bench = spec.benchmark_name || spec.benchmark || "-";
      const hasPack = asBoolFlag(spec.supports_daily_pack);
      tbody.appendChild(el("tr", null, [
        el("td", null, [el("strong", { text: String(spec.id || "").toUpperCase() }), el("span", { class: "kpi-sub", style: "margin-left:6px;", text: String(spec.name || "") })]),
        el("td", { class: "mono", text: String(spec.currency || "-") }),
        el("td", { class: "kpi-sub mono", text: String(spec.timezone || "-") }),
        el("td", { class: "mono", text: session }),
        el("td", { text: String(bench) }),
        el("td", null, makeBadge(hasPack ? t("yes_lbl") : t("no_lbl"), hasPack ? "ok" : "")),
      ]));
    }
    tbl.appendChild(tbody);
    wrap.appendChild(tbl);
    root.appendChild(el("div", { class: "card", id: "markets-registry-card", style: "margin-top:14px;" }, [
      el("h3", { class: "section-title", text: t("markets_reg_title") }),
      wrap,
    ]));
  }

  function renderDigest() {
    const root = clear(document.getElementById("panel-digest"));
    const mktMap = Object.fromEntries((state.markets || []).map((x) => [x.id, x]));
    const bar = el("div", { class: "toolbar" });
    for (const m of ALL_DIGEST_MARKETS) {
      const active = state.digestMarkets.includes(m);
      const mSpec = mktMap[m];
      const mAttrs = { type: "button", class: active ? "active" : "", text: m.toUpperCase() };
      if (mSpec) mAttrs.title = String(mSpec.name || "") + " · " + String(mSpec.currency || "") + " · " + String(mSpec.timezone || "") + " " + String(mSpec.session_open || "") + "-" + String(mSpec.session_close || "");
      const mBtn = el("button", mAttrs);
      mBtn.addEventListener("click", function () {
        if (state.digestMarkets.includes(m)) {
          if (state.digestMarkets.length <= 1) return;
          state.digestMarkets = state.digestMarkets.filter((x) => x !== m);
        } else {
          const next = state.digestMarkets.concat([m]);
          state.digestMarkets = ALL_DIGEST_MARKETS.filter((x) => next.includes(x));
        }
        state.digestData = null;
        state.digestErr = "";
        loadMarketsDigest();
      });
      bar.appendChild(mBtn);
    }
    const dateInp = el("input", {
      type: "text",
      id: "digest-date-input",
      placeholder: t("digest_date_ph"),
      value: state.digestDate,
      style: "flex:0 1 170px;min-width:140px;",
    });
    dateInp.addEventListener("input", function () {
      state.digestDate = dateInp.value;
    });
    bar.appendChild(dateInp);
    const loadBtn = el("button", {
      type: "button",
      id: "btn-load-digest",
      text: state.digestLoading ? t("digest_loading") : t("digest_load"),
    });
    if (state.digestLoading) loadBtn.disabled = true;
    loadBtn.addEventListener("click", loadMarketsDigest);
    bar.appendChild(loadBtn);
    root.appendChild(bar);

    if (state.digestErr) {
      root.appendChild(el("div", { class: "card bad", text: t("err_prefix") + state.digestErr }));
      appendMarketsRegistryCard(root);
      return;
    }
    const d = state.digestData;
    if (!d) {
      root.appendChild(el("div", { class: "card empty", text: state.digestLoading ? t("digest_loading") : t("digest_empty") }));
      appendMarketsRegistryCard(root);
      return;
    }

    const imCardChars = nonNegInt(d.im_card_chars, 0);
    const metaRow = el("div", { style: "margin-bottom:12px;" }, [
      makeBadge(String(d.trade_date || "-"), "accent"),
      makeBadge(String(imCardChars) + " chars", "ok"),
    ]);
    root.appendChild(metaRow);

    const sections = Array.isArray(d.market_sections) ? d.market_sections : [];
    const dCols = t("digest_cols");
    const grid = el("div", { class: "cards" });
    let anyPick = false;
    for (const sec of sections) {
      if (!sec || typeof sec !== "object") continue;
      const top = Array.isArray(sec.top_picks) ? sec.top_picks : [];
      if (top.length) anyPick = true;
      const secStratCount = nonNegInt(sec.strategy_count, 0);
      const card = el("div", { class: "card" }, [
        el("div", { class: "card-head-row" }, [
          el("strong", { text: String(sec.market_name || sec.market || "").toUpperCase() + " (" + String(sec.market || "").toUpperCase() + ")" }),
          makeBadge(String(secStratCount) + " · " + String(sec.trade_date || "-"), top.length ? "accent" : ""),
        ]),
      ]);
      if (!top.length) {
        card.appendChild(el("div", { class: "kpi-sub", text: t("digest_no_picks") }));
      } else {
        const innerWrap = el("div", { class: "table-wrap" });
        const tbl = el("table");
        tbl.appendChild(el("thead", null, el("tr", null, dCols.map((c, idx) => el("th", { class: idx >= 2 ? "mono" : "", text: c })))));
        const tbody = el("tbody");
        for (const p of top) {
          if (!p || typeof p !== "object") continue;
          const avgScoreNum = finiteNum(p.avg_final_score);
          const scoreTxt = avgScoreNum !== null ? avgScoreNum.toFixed(1) : "-";
          const chgNum = finiteNum(p.change_pct);
          const chgCls = chgNum !== null ? ("mono " + (chgNum >= 0 ? "chg-up" : "chg-down")) : "mono";
          const chgTxt = chgNum !== null ? ((chgNum > 0 ? "+" : "") + chgNum.toFixed(2) + "%") : "-";
          const dispStrats = asStrList(p.strategy_display_names);
          const stratList = dispStrats.length ? dispStrats : asStrList(p.strategies);
          const stratCount = nonNegInt(p.strategy_count, 1);
          tbody.appendChild(el("tr", null, [
            el("td", null, [el("strong", { text: String(p.name || p.code || "") }), el("div", { class: "kpi-sub mono", text: String(p.code || "") })]),
            el("td", { class: "kpi-sub", text: String(stratCount) + " · " + stratList.slice(0, 2).join(", ") }),
            el("td", { class: "mono", text: scoreTxt }),
            el("td", { class: chgCls, text: chgTxt }),
          ]));
        }
        tbl.appendChild(tbody);
        innerWrap.appendChild(tbl);
        card.appendChild(innerWrap);
      }
      grid.appendChild(card);
    }
    root.appendChild(grid);
    if (!anyPick) {
      root.appendChild(el("div", { class: "card empty", style: "margin-top:12px;", text: t("digest_empty") }));
    }

    const cardMd = String(d.im_card_markdown || "");
    const btnCopyCard = el("button", { type: "button", class: "mini-btn", text: t("copy_card") });
    btnCopyCard.addEventListener("click", function () { copyText(cardMd, btnCopyCard, t("copy_card")); });
    root.appendChild(el("div", { class: "card", style: "margin-top:14px;" }, [
      el("div", { class: "card-head-row" }, [
        el("h3", { class: "section-title", text: t("digest_card_title") }),
        btnCopyCard,
      ]),
      el("pre", { text: cardMd }),
      el("details", { class: "raw-toggle" }, [
        el("summary", { text: t("raw_json") }),
        el("pre", { text: JSON.stringify(d, null, 2) }),
      ]),
    ]));
    appendMarketsRegistryCard(root);
  }

  function renderMcp() {
    const root = clear(document.getElementById("panel-mcp"));
    const mcpJson = JSON.stringify({
      mcpServers: {
        alphasift: {
          command: "alphasift",
          args: ["mcp"],
        },
      },
    }, null, 2);
    const btnCopyJson = el("button", { type: "button", class: "mini-btn", text: t("copy_json") });
    btnCopyJson.addEventListener("click", function () { copyText(mcpJson, btnCopyJson, t("copy_json")); });
    const toolRow = el("div", { style: "margin:8px 0;" }, [el("span", { class: "kpi-sub", style: "margin-right:6px;", text: t("mcp_tools_lbl") + ":" })]);
    for (const tn of ["alphasift_markets", "alphasift_screen", "alphasift_replay_patterns", "alphasift_markets_digest", "alphasift_daily_report", "alphasift_overview", "alphasift_list_strategies"]) {
      toolRow.appendChild(makeBadge(tn, "accent"));
    }
    const resRow = el("div", { style: "margin:6px 0 8px;" }, [el("span", { class: "kpi-sub", style: "margin-right:6px;", text: t("mcp_resources_lbl") + ":" })]);
    for (const rn of ["alphasift://skill", "alphasift://strategies", "alphasift://patterns", "alphasift://markets"]) {
      resRow.appendChild(makeBadge(rn, "ok"));
    }
    const mcpCard = el("div", { class: "card", style: "margin-bottom:14px;" }, [
      el("div", { class: "card-head-row" }, [
        el("h3", { class: "section-title", text: t("mcp_title") }),
        btnCopyJson,
      ]),
      el("div", { class: "kpi-sub", text: t("mcp_caps") }),
      toolRow,
      resRow,
      el("pre", { text: mcpJson }),
    ]);
    root.appendChild(mcpCard);

    const codexCmd = "codex mcp add alphasift -- alphasift mcp";
    const btnCopyCodex = el("button", { type: "button", class: "mini-btn", text: t("copy_cmd") });
    btnCopyCodex.addEventListener("click", function () { copyText(codexCmd, btnCopyCodex, t("copy_cmd")); });
    const codexCard = el("div", { class: "card", style: "margin-bottom:14px;" }, [
      el("div", { class: "card-head-row" }, [
        el("h3", { class: "section-title", text: t("codex_title") }),
        btnCopyCodex,
      ]),
      el("pre", { text: codexCmd }),
    ]);
    root.appendChild(codexCard);

    const epCard = el("div", { class: "card" }, [el("h3", { class: "section-title", text: t("api_title") })]);
    const eps = (state.index && state.index.endpoints) || [
      "/health", "/overview", "/markets", "/strategies", "/patterns", "/patterns/replay", "/runs",
      "/doctor/radar", "/doctor/data-sources", "/result-schema", "/daily-report-schema",
      "/daily-report", "/daily-report.html", "/markets-digest", "/diagnose",
    ];
    const box = el("div");
    for (const ep of eps) {
      if (typeof ep === "string" && ep.startsWith("/") && !ep.startsWith("//")) {
        box.appendChild(el("a", { class: "ep-link", href: ep, target: "_blank", rel: "noopener noreferrer", text: ep }));
      }
    }
    epCard.appendChild(box);
    root.appendChild(epCard);
  }

  function renderAll() {
    renderHeaderAndTabs();
    renderScreen();
    renderOverview();
    renderStrategies();
    renderPatterns();
    renderRuns();
    renderDigest();
    renderMcp();
  }

  async function refreshAll() {
    const reqId = ++state.refreshReqId;
    state.refreshing = true;
    renderHeaderAndTabs();
    let ok = false;
    try {
      const [idx, ov, strats, pats, runs, radar, src, mkts] = await Promise.all([
        fetchJson("/?format=json").catch(() => null),
        fetchJson("/overview").catch(() => null),
        fetchJson("/strategies").catch(() => ({ strategies: [] })),
        fetchJson("/patterns").catch(() => ({ patterns: [] })),
        fetchJson("/runs").catch(() => ({ runs: [] })),
        fetchJson("/doctor/radar").catch(() => null),
        fetchJson("/doctor/data-sources?live=0").catch(() => null),
        fetchJson("/markets").catch(() => ({ markets: [] })),
      ]);
      if (reqId !== state.refreshReqId) return;
      state.index = idx;
      state.overview = ov;
      state.strategies = (strats && (strats.strategies || strats.items)) || [];
      state.markets = (mkts && mkts.markets) || [];
      state.patterns = (pats && (pats.patterns || pats.items)) || [];
      state.runs = (runs && (runs.runs || runs.items)) || [];
      state.radar = radar;
      state.sources = src;
      state.activeRun = null;
      state.digestReqId += 1;
      state.digestLoading = false;
      state.digestData = null;
      state.digestErr = "";
      ok = true;
    } finally {
      if (reqId === state.refreshReqId) {
        state.refreshing = false;
        renderAll();
        if (ok && state.tab === "digest") {
          loadMarketsDigest();
        }
      }
    }
  }

  document.getElementById("btn-refresh").addEventListener("click", refreshAll);
  document.getElementById("btn-lang").addEventListener("click", function () {
    state.lang = state.lang === "en" ? "zh" : "en";
    try { window.localStorage.setItem("alphasift_wb_lang", state.lang); } catch (_) {}
    syncUrl();
    renderAll();
  });
  document.getElementById("btn-theme").addEventListener("click", function () {
    state.theme = state.theme === "dark" ? "light" : "dark";
    const diagBackdrop = document.getElementById("diag-modal");
  if (diagBackdrop) {
    diagBackdrop.addEventListener("click", function (ev) {
      if (ev.target === diagBackdrop) closeDiagnosis();
    });
  }
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape" && state.diagOpen) closeDiagnosis();
  });

  applyTheme();
    syncUrl();
  });

  const diagBackdrop = document.getElementById("diag-modal");
  if (diagBackdrop) {
    diagBackdrop.addEventListener("click", function (ev) {
      if (ev.target === diagBackdrop) closeDiagnosis();
    });
  }
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape" && state.diagOpen) closeDiagnosis();
  });

  applyTheme();
  renderAll();
  refreshAll();
})();
</script>
</body>
</html>
"""
