import pandas as pd
import pytest

from alphasift.context import build_llm_context, summarize_candidate_profile, summarize_event_profile


def test_summarize_candidate_profile_includes_factor_leaders():
    df = pd.DataFrame([
        {
            "code": "000001",
            "name": "平安银行",
            "screen_score": 80,
            "factor_value_score": 90,
            "factor_momentum_score": 60,
            "factor_theme_heat_score": 72,
            "industry": "银行",
            "concepts": "低估值,中特估",
            "board_heat_score": 72,
            "board_heat_trend_score": 8,
            "board_heat_persistence_score": 100,
            "board_heat_cooling_score": 0,
            "board_heat_state": "warming",
            "board_heat_summary": "银行:+1.20%:rank=3",
        },
        {
            "code": "600000",
            "name": "浦发银行",
            "screen_score": 75,
            "factor_value_score": 70,
            "factor_momentum_score": 85,
            "factor_theme_heat_score": 55,
            "industry": "银行",
            "concepts": "低估值",
            "board_heat_score": 55,
            "board_heat_summary": "银行:+0.20%:rank=12",
        },
    ])

    summary = summarize_candidate_profile(df)

    assert "候选池结构" in summary
    assert "因子均值" in summary
    assert "价值:000001平安银行" in summary
    assert "动量:600000浦发银行" in summary
    assert "行业分布: 银行2" in summary
    assert "概念线索: 低估值2" in summary
    assert "主题热度" in summary
    assert "板块/主题热度" in summary
    assert "trend=8" in summary
    assert "persist=100" in summary
    assert "state=warming" in summary


def test_build_llm_context_contains_candidate_profile():
    df = pd.DataFrame([
        {
            "code": "000001",
            "name": "平安银行",
            "change_pct": 1.0,
            "amount": 100_000_000,
            "screen_score": 80,
            "factor_value_score": 90,
        }
    ])

    context = build_llm_context(snapshot_df=df, candidate_df=df, max_chars=2000)

    assert "全市场快照" in context
    assert "候选池结构" in context


def test_build_llm_context_includes_strategy_event_profile():
    context = build_llm_context(
        event_profile={
            "preferred_event_tags": ["回购增持", "订单经营"],
            "avoided_event_tags": ["风险:监管"],
            "preferred_announcement_categories": ["业绩"],
            "source_weights": {"announcement": 1.2, "news": 0.5},
        },
        max_chars=2000,
    )

    assert "策略事件偏好" in context
    assert "偏好事件标签: 回购增持，订单经营" in context
    assert "规避事件标签: 风险:监管" in context
    assert "偏好公告类别: 业绩" in context
    assert "来源权重: announcement=1.20" in context


def test_summarize_event_profile_ignores_empty_profile():
    assert summarize_event_profile({}) == ""


def test_build_llm_context_aligns_candidate_context_file_by_code(tmp_path):
    candidate_df = pd.DataFrame([
        {"code": 1.0, "name": "平安银行", "screen_score": 80},
    ])
    context_file = tmp_path / "candidate_context.csv"
    context_file.write_text(
        "code,name,news,fund_flow\n"
        "000001,平安银行,北向资金连续增持,主力净流入\n"
        "600000,浦发银行,不应进入上下文,不应进入上下文\n",
        encoding="utf-8",
    )

    context = build_llm_context(
        candidate_df=candidate_df,
        candidate_context_files=[context_file],
        max_chars=2000,
    )

    assert "候选外部线索" in context
    assert "000001 平安银行" in context
    assert "新闻:北向资金连续增持" in context
    assert "资金流:主力净流入" in context
    assert "600000" not in context


def test_build_llm_context_accepts_collected_candidate_context_rows():
    candidate_df = pd.DataFrame([
        {"code": "000001", "name": "平安银行", "screen_score": 80},
    ])

    context = build_llm_context(
        candidate_df=candidate_df,
        candidate_context_rows=[
            {"code": "000001", "news": "公告落地", "fund_flow": "主力净流入"},
            {"code": "600000", "news": "不相关"},
        ],
        max_chars=2000,
    )

    assert "候选抓取线索" in context
    assert "公告落地" in context
    assert "主力净流入" in context
    assert "600000" not in context


def test_candidate_context_includes_source_confidence_fields():
    candidate_df = pd.DataFrame([
        {"code": "000001", "name": "平安银行", "screen_score": 80},
    ])

    context = build_llm_context(
        candidate_df=candidate_df,
        candidate_context_rows=[
            {
                "code": "000001",
                "context_summary": "新闻:公告落地；资金流:主力净流入",
                "source_count": 2,
                "source_confidence": 0.67,
                "source_weight_score": 0.7,
                "event_tags": ["回购增持"],
                "announcement_categories": ["业绩"],
                "negative_event_flags": ["监管"],
            }
        ],
        max_chars=2000,
    )

    assert "压缩摘要:新闻:公告落地" in context
    assert "来源数:2" in context
    assert "来源置信度:0.67" in context
    assert "来源权重分:0.7" in context
    assert "事件标签:回购增持" in context
    assert "公告类别:业绩" in context
    assert "负面风险:监管" in context


def test_build_llm_context_preserves_candidate_sections_under_budget():
    candidate_df = pd.DataFrame([
        {
            "code": "000001",
            "name": "平安银行",
            "screen_score": 95,
            "industry": "银行",
            "concepts": "低估值",
        },
        {
            "code": "600000",
            "name": "浦发银行",
            "screen_score": 90,
            "industry": "银行",
            "concepts": "中特估",
        },
        {
            "code": "300001",
            "name": "低优先级",
            "screen_score": 50,
            "industry": "其他",
            "concepts": "长文本",
        },
    ])
    degradation: list[str] = []

    context = build_llm_context(
        base_context="宏观背景" * 500,
        candidate_df=candidate_df,
        candidate_context_rows=[
            {
                "code": "000001",
                "context_summary": "强催化 " * 80,
                "news": "高优先级新闻 " * 80,
            },
            {
                "code": "600000",
                "context_summary": "次高优先级线索 " * 80,
            },
            {
                "code": "300001",
                "context_summary": "低优先级线索 " * 120,
            },
        ],
        max_chars=900,
        degradation=degradation,
    )

    assert len(context) <= 900
    assert "候选身份" in context
    assert "000001 平安银行" in context
    assert "screen_score=95" in context
    assert "候选抓取线索" in context
    assert "强催化" in context
    assert "context_trimmed" in context
    assert degradation
    assert degradation[0].startswith("LLM context truncated:")


def test_context_and_event_weights_scrub_nonfinite_and_bool() -> None:
    from alphasift.context import (
        summarize_candidate_identity,
        summarize_candidate_profile,
        summarize_event_profile,
        summarize_snapshot_context,
    )
    from alphasift.pipeline import _event_source_weights

    df = pd.DataFrame([
        {
            "code": "000001",
            "name": "平安银行",
            "change_pct": float("inf"),
            "amount": float("nan"),
            "volume_ratio": True,
            "factor_value_score": float("inf"),
            "screen_score": float("nan"),
            "board_heat_score": float("inf"),
            "industry": "银行",
        },
        {
            "code": "600000",
            "name": "浦发银行",
            "change_pct": 2.5,
            "amount": 5e8,
            "volume_ratio": 2.4,
            "factor_value_score": 82.0,
            "screen_score": 88.5,
            "board_heat_score": 76.0,
            "industry": "银行",
        },
    ])

    snap_txt = summarize_snapshot_context(df, title="测试全市场")
    assert "2.50%" in snap_txt and "500000000" in snap_txt and "100.0%" in snap_txt
    assert "nan" not in snap_txt.lower() and "inf" not in snap_txt.lower()

    prof_txt = summarize_candidate_profile(df)
    assert "价值82.0" in prof_txt and "88.5" in prof_txt and "600000浦发银行:76.0" in prof_txt
    assert "nan" not in prof_txt.lower() and "inf" not in prof_txt.lower()

    id_txt = summarize_candidate_identity(df, limit=True)  # type: ignore[arg-type]
    assert "000001 平安银行" in id_txt and "600000 浦发银行" in id_txt
    assert "nan" not in id_txt.lower() and "inf" not in id_txt.lower()

    ev_txt = summarize_event_profile({
        "source_weights": {"eastmoney": 1.5, "bad_nan": float("nan"), "bad_inf": float("inf"), "bad_bool": True},
    })
    assert "eastmoney=1.50" in ev_txt
    assert "bad_" not in ev_txt and "nan" not in ev_txt.lower() and "inf" not in ev_txt.lower()

    assert _event_source_weights({
        "source_weights": {"eastmoney": 1.5, "bad_nan": float("nan"), "bad_inf": float("inf"), "bad_bool": True},
    }) == {"eastmoney": 1.5}


def test_context_handles_duplicate_index_null_names_and_bad_max_chars():
    from alphasift.context import build_llm_context, summarize_candidate_profile, summarize_snapshot_context

    dup_df = pd.DataFrame(
        [
            {
                "code": "000001",
                "name": float("nan"),
                "change_pct": 1.0,
                "factor_value_score": 60.0,
                "board_heat_score": 55.0,
                "industry": "银行",
            },
            {
                "code": "600000",
                "name": pd.NA,
                "change_pct": 3.5,
                "factor_value_score": 85.0,
                "board_heat_score": 82.0,
                "industry": "银行",
            },
        ],
        index=[0, 0],
    )
    snap = summarize_snapshot_context(dup_df, title="重复索引")
    prof = summarize_candidate_profile(dup_df)
    assert "600000(3.50%)" in snap and "000001(1.00%)" in snap
    assert "600000(85.0)" in prof and "600000:82.0" in prof
    assert "nan" not in (snap + prof).lower() and "<na>" not in (snap + prof).lower()

    assert build_llm_context(base_context="市场平稳" * 20, max_chars=-5) == ""
    assert build_llm_context(base_context="市场平稳" * 20, max_chars=0) == ""
    assert "市场平稳" in build_llm_context(base_context="市场平稳" * 20, max_chars=True)  # type: ignore[arg-type]
    assert "市场平稳" in build_llm_context(base_context="市场平稳" * 20, max_chars=float("nan"))  # type: ignore[arg-type]


def test_context_handles_none_base_cn_columns_scalar_files_and_na_list_items(tmp_path):
    from alphasift.context import build_llm_context, summarize_candidate_identity, summarize_candidate_profile

    ctx_file = tmp_path / "note.txt"
    ctx_file.write_text("主线聚焦高股息", encoding="utf-8")

    cn_df = pd.DataFrame([
        {
            "代码": "600519",
            "name": float("nan"),
            "名称": "贵州茅台",
            "industry": "N/A",
            "行业": "白酒",
            "concepts": float("nan"),
            "概念": "消费龙头",
        }
    ])
    ctx = build_llm_context(
        base_context=None,  # type: ignore[arg-type]
        context_files=ctx_file,  # type: ignore[arg-type]
        candidate_df=cn_df,
        event_profile={"preferred_event_tags": [float("nan"), "N/A", "增持"]},  # type: ignore[dict-item]
    )
    assert "主线聚焦高股息" in ctx
    assert "600519 贵州茅台" in ctx
    assert "industry=白酒" in ctx
    assert "concepts=消费龙头" in ctx
    assert "偏好事件标签: 增持" in ctx
    assert "nan" not in ctx.lower() and "n/a" not in ctx.lower()

    identity = summarize_candidate_identity(cn_df)
    assert "600519 贵州茅台" in identity and "industry=白酒" in identity

    label_df = pd.DataFrame([{"code": "600519", "concepts": "N/A, -, 消费龙头"}])
    prof = summarize_candidate_profile(label_df)
    assert "概念线索: 消费龙头1" in prof


def test_context_guards_duplicate_columns_np_bool_series_and_invalid_path_rows():
    import numpy as np
    from alphasift.context import (
        _normalize_paths,
        build_llm_context,
        summarize_candidate_identity,
        summarize_candidate_profile,
        summarize_snapshot_context,
    )

    dup_df = pd.concat(
        [
            pd.DataFrame([
                {
                    "code": "600519",
                    "name": "贵州茅台",
                    "change_pct": 2.5,
                    "amount": 8e9,
                    "volume_ratio": np.bool_(True),
                    "factor_value_score": 88.0,
                    "screen_score": 84.0,
                    "industry": "白酒",
                    "board_heat_score": 80.0,
                }
            ]),
            pd.DataFrame([
                {
                    "code": "999999",
                    "name": "干扰",
                    "change_pct": -9.0,
                    "amount": 1.0,
                    "volume_ratio": 1.0,
                    "factor_value_score": 10.0,
                    "screen_score": 10.0,
                    "industry": "银行",
                    "board_heat_score": 10.0,
                }
            ]),
        ],
        axis=1,
    )
    assert _normalize_paths(True) == []  # type: ignore[arg-type]
    assert _normalize_paths(["", None, "  "]) == []  # type: ignore[list-item]

    ctx = build_llm_context(
        context_files=True,  # type: ignore[arg-type]
        candidate_context_files=["", "  "],
        candidate_context_rows=["bad-row", {"code": "600519", "summary": ("催化A", float("nan"))}],  # type: ignore[list-item]
        snapshot_df=dup_df,
        candidate_df=dup_df,
    )
    assert "600519 贵州茅台" in ctx
    assert "量比>=2占比" not in ctx
    assert "催化A" in ctx
    assert "干扰" not in ctx

    assert "600519贵州茅台(2.50%)" in summarize_snapshot_context(dup_df, title="测试")
    assert "600519 贵州茅台" in summarize_candidate_identity(dup_df)
    assert "600519贵州茅台(88.0)" in summarize_candidate_profile(dup_df)



@pytest.mark.parametrize("collected", [12, 15])
def test_candidate_evidence_in_final_prompt_is_independent_of_initial_rank(collected):
    from copy import deepcopy

    from alphasift.candidate_context import _ensure_context_row_enrichment
    from alphasift.pipeline import _df_to_picks
    from alphasift.ranker import _build_ranking_prompt

    candidates = pd.DataFrame([
        {"code": str(600000 + i), "name": f"样本{i}", "screen_score": 85 - i,
         "industry": "模拟行业", "price": 20, "change_pct": 0.1 * i}
        for i in range(1, 16)
    ])
    rows = []
    for i, code in enumerate(candidates.code[:collected], 1):
        row = {
            "code": code,
            "news": f"N{i:02d} " + "模拟行业资讯，观察需求变化。" * 20,
            "announcement": f"A{i:02d} " + ("收到立案调查通知。" if i == collected else "董事会决议。")
                            + "模拟公告正文，披露相关事项。" * 20,
            "source_count": 2,
            "source_status": {"announcement": "ok", "news": "ok", "fund_flow": "cooldown"},
        }
        _ensure_context_row_enrichment(row, requested_sources=["announcement", "news", "fund_flow"])
        rows.append(row)
    original = deepcopy(rows)
    lines = []
    for df in (candidates, candidates.iloc[::-1]):
        degradation = []
        context = build_llm_context(
            candidate_df=df, snapshot_df=df, candidate_context_rows=rows, degradation=degradation,
        )
        prompt = _build_ranking_prompt(_df_to_picks(df), "", context)
        assert len(context) <= 4000 and len(prompt) <= 24000
        assert context in prompt
        metrics = f"codes={collected}/{collected} pool=15 flags=1/1 announcements={collected}/{collected}"
        assert metrics in degradation[0][:140]
        assert "压缩摘要" not in prompt
        assert prompt.count("来源状态:资金流冷却") == collected
        assert "负面风险:监管" in prompt and "收到立案调查通知。" in prompt
        assert "立案" not in str(degradation) and "600012" not in str(degradation)
        for i in range(1, collected + 1):
            assert prompt.count(f"公告:A{i:02d} ") == prompt.count(f"新闻:N{i:02d} ") == 1
        lines.append(sorted(line for line in context.splitlines() if "公告:A" in line))
    assert lines[0] == lines[1]
    # The ranking guard reads the original structured flags separately.
    assert rows == original


def test_candidate_evidence_under_tiny_limits_preserves_flags_before_prose():
    df = pd.DataFrame([{"code": str(i), "screen_score": i} for i in range(1, 31)])
    rows = [{"code": str(i), "news": "市场动态" * 60} for i in range(1, 31)]
    rows[-1]["negative_event_flags"] = ["监管", "退市风险"]
    for limit in (500, 550, 800):
        degradation = []
        context = build_llm_context(
            candidate_df=df, candidate_context_rows=rows, degradation=degradation, max_chars=limit
        )
        assert len(context) <= limit
        assert "- 000030 负面风险:监管,退市风险" in context
        count = sum(line.startswith("- ") and "screen_score" not in line
                    for line in context.split("【候选抓取线索】")[1].splitlines())
        assert 0 < count < 30
        assert f"codes={count}/30 pool=30 flags=1/1" in degradation[0]


def test_candidate_external_evidence_shares_one_budget_per_code(tmp_path):
    df = pd.DataFrame([{"code": "BRK-B"}, {"code": "0700.HK"}, {"code": "600519"}])
    path = tmp_path / "evidence.csv"
    path.write_text(
        "code,news,negative_event_flags\n"
        + ("BRK-B,同一条较长新闻" + "模拟数据。" * 40 + ",\n") * 10
        + "0700.HK,公告更正,监管\n"
        + "600519,最新融资安排,\n"
        + "600000,无关内容,减持\n",
        encoding="utf-8",
    )
    degradation = []
    context = build_llm_context(
        candidate_df=df, candidate_context_files=[path], degradation=degradation, max_chars=500
    )
    assert context.count("同一条较长新闻") == 1
    assert "0700.HK 负面风险:监管" in context
    assert "最新融资安排" in context and "无关内容" not in context
    assert "external codes=3/3 pool=3 flags=1/1" in degradation[0]


def test_candidate_status_uses_an_allowlist_and_preserves_untrimmed_lines():
    df = pd.DataFrame([{"code": "000001", "name": "样本"}])
    row = {"code": "1", "news": "已澄清", "context_summary": "补充线索"}
    context = build_llm_context(candidate_df=df, candidate_context_rows=[row])
    assert "【候选抓取线索】\n- 000001 样本: 新闻:已澄清；压缩摘要:补充线索" in context
    row["source_status"] = {
        "announcement": "empty", "news": "error", "fund_flow": "fallback",
        "quote": ["unexpected"], "private": "token",
    }
    context = build_llm_context(candidate_df=df, candidate_context_rows=[row])
    assert "来源状态:公告无结果、新闻异常、资金流备用" in context
    assert "unexpected" not in context and "token" not in context


def test_candidate_input_counts_distinguish_status_only_rows_from_visible_announcements():
    df = pd.DataFrame([{"code": str(i)} for i in range(1, 5)])
    rows = [
        {"code": "1", "source_status": {"news": "error", "fund_flow": "cooldown"}},
        {"code": "2", "negative_event_flags": ["财务风险"]},
        {"code": "3", "announcements": "发布回购公告。" * 40, "news": "市场关注。" * 50},
    ]
    degradation = []
    context = build_llm_context(candidate_df=df, candidate_context_rows=rows, max_chars=500, degradation=degradation)
    assert "000001 来源状态:新闻异常、资金流冷却" in context
    assert "000002 负面风险:财务风险" in context
    assert "000003 公告:发布回购公告。" in context
    assert "codes=3/3 pool=4 flags=1/1 announcements=1/1" in degradation[0]


@pytest.mark.parametrize("field", ["fund_flow", "fundflow", "quote"])
def test_candidate_field_limit_never_splits_an_amount_even_in_short_prompts(field):
    df = pd.DataFrame([{"code": "600001"}])
    prefix = "日期=2026-12-11，" + "净额=12345678万元，" * 18
    amount = "超大单净流入-净额=-9876543210987654321.99万元"
    assert len(prefix) < 280 < len(prefix + amount)
    row = {"code": "600001", field: prefix + amount, "source_count": 1}
    if field == "fund_flow":
        row["context_summary"] = "资金流:" + (prefix + amount)[:280]
    ctx = build_llm_context(candidate_df=df, candidate_context_rows=[row])
    assert "净额=12345678万元…" in ctx
    assert "超大单净流入" not in ctx and "压缩摘要" not in ctx


def test_candidate_evidence_preserves_complete_fund_flow_amounts_in_dense_prompts():
    df = pd.DataFrame([
        {"code": str(i), "name": f"样本{i}", "industry": "模拟行业", "screen_score": i,
         "concepts": "热点概念" * 12, "board_heat_score": 90, "board_heat_summary": "模拟主题" * 15}
        for i in range(1, 16)
    ])
    amount = "主力净流入-净额=-12345678.99万元"
    flow = f"Tushare moneyflow_dc 日期=20261211，{amount}，主力净流入-净占比=8.15%"
    rows = [
        {"code": str(i), "news": "行业新闻。" * 50, "announcement": "董事会决议。" * 50,
         "fund_flow": flow, "source_status": {"fund_flow": "fallback"}}
        for i in range(1, 16)
    ]
    context = build_llm_context(
        candidate_df=df, snapshot_df=df, candidate_context_rows=rows, event_profile={"notes": "背景" * 150}
    )
    assert len(context) <= 4000
    assert context.count("资金流备用") == context.count(amount) == 15
    assert context.count("公告:董事会决议。") == context.count("新闻:行业新闻。") == 15
    assert context.count("主力净流入-净占比=") == context.count("主力净流入-净占比=8.15%")
