# -*- coding: utf-8 -*-
"""Main pipeline — orchestrates L1 → L2 → result."""

import logging
import math
import uuid
from copy import deepcopy
from pathlib import Path

import pandas as pd

from alphasift.config import Config
from alphasift.candidate_context import collect_candidate_context
from alphasift.context import build_llm_context
from alphasift.daily import enrich_daily_features
from alphasift.dsa_provider import apply_dsa_provider_context
from alphasift.markets import get_market, latest_settled_close
from alphasift.filter import (
    apply_hard_filters,
    hard_filter_rejection_summary,
    hard_filter_waterfall,
    requires_daily_features,
    without_daily_filters,
)
from alphasift.industry import enrich_industry_concepts
from alphasift.models import Pick, ScreeningConfig, ScreenResult
from alphasift.normalize import (
    normalize_code,
    safe_bool as _safe_bool,
    safe_float as _safe_float,
    safe_int as _safe_int,
    safe_text,
)
from alphasift.daily import _DAILY_FEATURE_DEFAULTS
from alphasift.pack import (
    DailyPack,
    PackError,
    SnapshotStitchError,
    expected_trade_date,
    load_pack,
    pack_dir,
    stitch_snapshot,
)
from alphasift.pack_features import compute_pack_daily_features
from alphasift.post_analysis import normalize_post_analyzers, run_post_analyzers
from alphasift.ranker import rank_candidates_with_metadata, rank_risk_only
from alphasift.risk import (
    PORTFOLIO_DIVERSITY_SKIPPED_NOTE,
    apply_portfolio_overlay,
    apply_risk_overlay,
    summarize_portfolio_exposure,
)
from alphasift.scorer import compute_screen_scores, explain_topic_alignment, factor_score_columns
from alphasift.snapshot import _missing_required_columns, fetch_snapshot_with_fallback
from alphasift.strategy import apply_strategy_overrides, load_all_strategies

logger = logging.getLogger(__name__)


def screen(
    strategy: str,
    *,
    market: str = "cn",
    max_output: int | None = None,
    use_llm: bool = True,
    llm_context: str | None = None,
    llm_context_files: list[str | Path] | None = None,
    candidate_context_files: list[str | Path] | None = None,
    collect_llm_candidate_context: bool | None = None,
    record_risk_control: bool = False,
    candidate_context_max_candidates: int | None = None,
    candidate_context_providers: list[str] | None = None,
    candidate_context_trade_date: str | None = None,
    industry_map_files: list[str | Path] | None = None,
    industry_provider: str | None = None,
    post_analyzers: list[str] | None = None,
    post_analysis_max_picks: int | None = None,
    daily_enrich: bool | None = None,
    daily_enrich_max_candidates: int | None = None,
    explain_filters: bool = False,
    deep_analysis: bool = False,
    deep_analysis_max_picks: int | None = None,
    context: dict[str, object] | None = None,
    config: Config | None = None,
    snapshot_df: pd.DataFrame | None = None,
    allow_snapshot_refetch: bool = True,
    daily_pack: DailyPack | None = None,
    strategy_overrides: dict[str, object] | None = None,
) -> ScreenResult:
    """Execute stock screening with the given strategy.

    Args:
        strategy: Strategy name (matches a YAML file in strategies/).
        market: Market id from ``alphasift.markets`` (cn, us, hk, jp, kr, tw, in). A strategy must declare the
            market in its own market_scope to be runnable against it.
        max_output: Override max output count from strategy.
        use_llm: Whether to use LLM for L2 ranking.
        llm_context: Optional market/news/theme context supplied to the LLM ranker.
        llm_context_files: Optional text files appended to LLM context.
        candidate_context_files: Optional CSV/JSON/JSONL files keyed by code with candidate-level context.
        collect_llm_candidate_context: Whether to fetch Top-K candidate news/fund-flow context for LLM.
        record_risk_control: Save an isolated, pre-model red-flag control alongside successful AI picks.
        candidate_context_max_candidates: Max candidates to fetch external context for.
        candidate_context_providers: Optional provider names: news, fund_flow, announcement.
        candidate_context_trade_date: Independently verified CN session date for fund flow.
        industry_map_files: Optional code->industry/concepts files used before L1/L2.
        industry_provider: Optional provider for board mapping, e.g. "akshare".
        post_analyzers: Optional L3 analyzers, e.g. ["scorecard", "dsa"].
        post_analysis_max_picks: Override max number of picks sent to post analyzers.
        daily_enrich: Whether to enrich shortlisted candidates with daily K-line features.
        daily_enrich_max_candidates: Max candidates to enrich after snapshot filtering.
        explain_filters: Whether to include sequential hard-filter waterfall diagnostics.
        deep_analysis: Backward-compatible alias for post_analyzers=["dsa"].
        deep_analysis_max_picks: Backward-compatible max-picks alias for DSA.
        context: Optional host runtime context. DSA may provide LLM settings and
            callable data providers under context["dsa"].
        config: Runtime config. Defaults to Config.from_env().
        snapshot_df: Optional pre-fetched snapshot DataFrame to reuse across multiple
            screens of the same market. Copied internally; falls back to live
            snapshot fetch if empty or missing strategy-required columns unless
            ``allow_snapshot_refetch=False``.
        allow_snapshot_refetch: Whether to call ``fetch_snapshot_with_fallback``
            when ``snapshot_df`` is empty or lacks strategy-required columns.
            Track-record sessions set this to ``False`` so an unvalidated
            replacement snapshot can never bypass session freshness gates.

    Returns:
        ScreenResult with ranked picks.
    """
    if config is None:
        config = Config.from_env()

    market = get_market(market).id

    run_id = uuid.uuid4().hex[:12]
    degradation: list[str] = []

    # 1. Load strategy
    strategies = load_all_strategies(config.strategies_dir)
    if strategy not in strategies:
        available = ", ".join(strategies.keys()) or "(none)"
        raise ValueError(f"Strategy '{strategy}' not found. Available: {available}")

    strat = apply_strategy_overrides(strategies[strategy], strategy_overrides)
    screening = strat.screening
    if market not in screening.market_scope:
        raise ValueError(
            f"Strategy '{strategy}' does not support market '{market}'. "
            f"Supported: {', '.join(screening.market_scope)}"
        )
    output_count = _positive_int(max_output, _positive_int(screening.max_output, 10))
    analyzer_names = normalize_post_analyzers(
        post_analyzers if post_analyzers is not None else config.post_analyzers
    )
    if (_safe_bool(deep_analysis) is True) and "dsa" not in analyzer_names:
        analyzer_names.append("dsa")
    raw_max_picks = (
        post_analysis_max_picks
        if post_analysis_max_picks is not None
        else deep_analysis_max_picks
    )
    analyzer_max_picks = (
        (_positive_int(raw_max_picks, 0) or None)
        if raw_max_picks is not None
        else None
    )
    daily_needed = requires_daily_features(screening.hard_filters)
    daily_requested = (
        config.daily_enrich_enabled
        if daily_enrich is None
        else (_safe_bool(daily_enrich) is True)
    )
    daily_limit = _positive_int(
        daily_enrich_max_candidates,
        _positive_int(config.daily_enrich_max_candidates, 20),
    )
    snapshot_filters = without_daily_filters(screening.hard_filters) if daily_needed else screening.hard_filters

    # 2. Fetch snapshot (or isolate a valid pre-fetched snapshot for reuse)
    required_snapshot_columns = _required_snapshot_columns(snapshot_filters)
    if snapshot_df is not None:
        supplied_market = str(snapshot_df.attrs.get("market") or "").strip().lower()
        if supplied_market and supplied_market != market:
            raise ValueError(
                f"snapshot_df market {supplied_market!r} does not match requested market {market!r}"
            )
    missing_supplied = (
        _missing_required_columns(snapshot_df, required_snapshot_columns)
        if snapshot_df is not None and not snapshot_df.empty
        else []
    )
    if snapshot_df is not None and not snapshot_df.empty and not missing_supplied:
        working_snapshot = snapshot_df.copy()
        working_snapshot.attrs = {
            key: list(val) if isinstance(val, list) else val
            for key, val in snapshot_df.attrs.items()
        }
        snapshot_df = working_snapshot
    elif snapshot_df is not None and not allow_snapshot_refetch:
        detail = (
            f"missing required columns: {','.join(missing_supplied)}"
            if missing_supplied
            else "empty snapshot"
        )
        raise RuntimeError(
            f"Supplied snapshot for market {market!r} cannot run {strategy!r} ({detail})"
        )
    else:
        snapshot_df = fetch_snapshot_with_fallback(
            config.snapshot_source_priority,
            required_columns=required_snapshot_columns,
            fallback_snapshot_path=config.fallback_snapshot_path,
            fallback_max_age_hours=config.snapshot_fallback_max_age_hours,
            market=market,
            source_health_path=config.source_health_path,
        )
    effective_industry_map_files = (
        list(industry_map_files)
        if industry_map_files is not None
        else list(config.industry_map_files)
    )
    effective_industry_provider = (
        industry_provider
        if industry_provider is not None
        else config.industry_provider
    )
    effective_industry_provider = str(effective_industry_provider or "none").strip().lower()
    if market != "cn" and effective_industry_provider not in {"", "none", "off", "false"}:
        # Board providers (akshare / eastmoney) only know A-share codes.
        degradation.append(
            f"Industry provider {effective_industry_provider} skipped: A-share only (market={market})"
        )
        effective_industry_provider = "none"
    if effective_industry_map_files or effective_industry_provider not in {"", "none", "off", "false"}:
        snapshot_df, industry_notes = enrich_industry_concepts(
            snapshot_df,
            map_files=effective_industry_map_files,
            provider=effective_industry_provider,
            max_boards=config.industry_provider_max_boards,
            provider_cache_dir=config.industry_provider_cache_dir,
            provider_cache_ttl_hours=config.industry_provider_cache_ttl_hours,
        )
        degradation.extend(f"Industry/concepts enrichment: {item}" for item in industry_notes)
    elif (
        market == "cn"
        and config.industry_auto_backfill
        and _industry_coverage(snapshot_df) < _INDUSTRY_BACKFILL_MIN_COVERAGE
    ):
        # Routine backfill is not a degradation; only report it when the run
        # still lacks industry labels afterwards.
        snapshot_df, industry_notes = enrich_industry_concepts(
            snapshot_df,
            provider="eastmoney",
            provider_cache_dir=config.industry_provider_cache_dir,
        )
        if _industry_coverage(snapshot_df) < _INDUSTRY_BACKFILL_MIN_COVERAGE:
            degradation.extend(f"Industry auto-backfill: {item}" for item in industry_notes)
        else:
            for item in industry_notes:
                logger.info("Industry auto-backfill: %s", item)
    snapshot_count = len(snapshot_df)
    snapshot_source = str(snapshot_df.attrs.get("snapshot_source", ""))
    source_errors = [str(item) for item in snapshot_df.attrs.get("source_errors", [])]
    for item in snapshot_df.attrs.get("source_order_notes", []):
        logger.info("%s", item)
    degradation.extend(f"Snapshot source fallback: {item}" for item in source_errors)
    if bool(snapshot_df.attrs.get("fallback_used")):
        stale_age = snapshot_df.attrs.get("stale_age_hours")
        if stale_age is None:
            degradation.append("Snapshot source fallback: last_good_cache stale")
        else:
            degradation.append(
                f"Snapshot source fallback: last_good_cache stale_age_hours={stale_age}"
            )

    # 3. L1 hard filter. If a strategy needs daily features, first apply only
    # snapshot-safe filters, then enrich a narrowed candidate pool.
    if explain_filters:
        snapshot_waterfall = hard_filter_waterfall(
            snapshot_df,
            snapshot_filters,
            include_quantiles=True,
        )
        if snapshot_waterfall:
            degradation.append(
                "Snapshot hard-filter waterfall: "
                + _format_filter_waterfall(snapshot_waterfall)
            )
    df = apply_hard_filters(snapshot_df, snapshot_filters)
    after_filter_count = len(df)

    if df.empty:
        return ScreenResult(
            strategy=strategy,
            market=market,
            snapshot_count=snapshot_count,
            after_filter_count=0,
            run_id=run_id,
            track="rules",
            degradation=[*degradation, "No candidates after hard filter"],
            snapshot_source=snapshot_source,
            source_errors=source_errors,
            strategy_version=strat.version,
            strategy_category=strat.category,
            post_analyzers=analyzer_names,
            daily_enriched=False,
            risk_enabled=config.risk_enabled,
            portfolio_diversity_enabled=config.portfolio_diversity_enabled,
        )

    daily_enriched = False
    daily_enrich_count = 0
    daily_source_counts: dict[str, int] = {}
    daily_quality_flag_counts: dict[str, int] = {}
    if daily_needed or daily_requested:
        active_pack = _resolve_cn_daily_pack(
            market=market,
            snapshot_df=snapshot_df,
            config=config,
            daily_pack=daily_pack,
            degradation=degradation,
        )
        enriched: pd.DataFrame | None = None
        if active_pack is not None:
            try:
                quote_date = str(snapshot_df.attrs.get("quote_date") or "").strip()[:10] or None
                enriched, matched_count = _attach_pack_daily_features(
                    df, active_pack, as_of_date=quote_date
                )
                daily_enriched = True
                daily_enrich_count = matched_count
                if matched_count > 0:
                    daily_source_counts = {"pack": matched_count}
                daily_quality_flag_counts = _count_daily_quality_flags(enriched)
                used_date = quote_date if (quote_date and quote_date < active_pack.trade_date) else active_pack.trade_date
                enrich_summary = (
                    f"Daily K-line enrichment via CN pack ({used_date}) "
                    f"matched {matched_count} of {after_filter_count} snapshot-filtered candidates"
                )
                if explain_filters or matched_count < after_filter_count:
                    degradation.append(enrich_summary)
                else:
                    logger.info("%s", enrich_summary)
                if explain_filters:
                    degradation.append(f"Daily K-line sources: pack={matched_count}")
            except Exception as exc:
                degradation.append(f"CN daily pack fallback: {exc}")
                enriched = None

        if enriched is None:
            provisional = _sort_screened_candidates(compute_screen_scores(df, screening), screening)
            enrich_count = min(daily_limit, len(provisional))
            daily_candidates = provisional.head(enrich_count)
            # config.daily_source's "auto" chain (tushare/tencent/sina/akshare/baostock)
            # is CN-only and cannot resolve Yahoo symbols, so default non-CN runs to
            # the yfinance adapter unless the caller explicitly configured a source.
            effective_daily_source = (
                "yfinance" if market != "cn" and config.daily_source in ("auto", "")
                else config.daily_source
            )
            try:
                enriched = enrich_daily_features(
                    daily_candidates,
                    max_rows=enrich_count,
                    lookback_days=config.daily_lookback_days,
                    source=effective_daily_source,
                    fetch_retries=config.daily_fetch_retries,
                    max_workers=config.daily_fetch_max_workers,
                    cache_policy=lambda: _screening_daily_cache_kwargs(config, market),
                )
                daily_enriched = True
                daily_errors = [str(item) for item in enriched.attrs.get("daily_errors", [])]
                raw_success = enriched.attrs.get("daily_success_count", len(enriched))
                daily_enrich_count = 0 if isinstance(raw_success, bool) else max(_safe_int(raw_success) or 0, 0)
                daily_source_counts = dict(enriched.attrs.get("daily_source_counts", {}) or {})
                daily_quality_flag_counts = dict(enriched.attrs.get("daily_quality_flag_counts", {}) or {})
                daily_source_order_notes = [str(item) for item in enriched.attrs.get("daily_source_order_notes", [])]
                daily_source_health_notes = _daily_source_health_notes(
                    dict(enriched.attrs.get("daily_source_health", {}) or {})
                )
                enrich_summary = (
                    f"Daily K-line enrichment attempted {enrich_count} candidates, "
                    f"succeeded {daily_enrich_count} of {after_filter_count} snapshot-filtered candidates"
                )
                if explain_filters or daily_enrich_count < enrich_count:
                    degradation.append(enrich_summary)
                else:
                    logger.info("%s", enrich_summary)
                if daily_source_counts:
                    source_summary = ", ".join(
                        f"{name}={count}" for name, count in sorted(daily_source_counts.items())
                    )
                    if explain_filters:
                        degradation.append(f"Daily K-line sources: {source_summary}")
                    else:
                        logger.info("Daily K-line sources: %s", source_summary)
                if daily_quality_flag_counts:
                    flag_summary = ", ".join(
                        f"{name}={count}" for name, count in sorted(daily_quality_flag_counts.items())
                    )
                    degradation.append(f"Daily K-line quality flags: {flag_summary}")
                if daily_source_order_notes:
                    degradation.append("Daily K-line source ordering: " + " | ".join(daily_source_order_notes[:3]))
                if daily_source_health_notes:
                    degradation.append("Daily K-line source health: " + "; ".join(daily_source_health_notes))
                if daily_errors:
                    sample = " | ".join(daily_errors[:5])
                    suffix = f" | +{len(daily_errors) - 5} more" if len(daily_errors) > 5 else ""
                    degradation.append(f"Daily K-line enrichment row errors: {sample}{suffix}")
            except Exception as exc:
                if daily_needed:
                    raise RuntimeError(
                        "Daily K-line enrichment is required by this strategy but failed: "
                        f"{exc}"
                    ) from exc
                degradation.append(f"Daily K-line enrichment skipped: {exc}")
                enriched = None

        if enriched is not None:
            if daily_needed:
                if explain_filters:
                    daily_waterfall = hard_filter_waterfall(
                        enriched,
                        screening.hard_filters,
                        include_quantiles=True,
                    )
                    if daily_waterfall:
                        degradation.append(
                            "Daily hard-filter waterfall: "
                            + _format_filter_waterfall(daily_waterfall)
                        )
                    daily_filter_rejections = hard_filter_rejection_summary(
                        enriched,
                        screening.hard_filters,
                        limit=6,
                    )
                    df = apply_hard_filters(enriched, screening.hard_filters)
                    after_filter_count = len(df)
                    if daily_filter_rejections:
                        degradation.append(
                            "Daily hard-filter rejections: "
                            + "; ".join(daily_filter_rejections)
                        )
                else:
                    df = apply_hard_filters(enriched, screening.hard_filters)
                    after_filter_count = len(df)
            else:
                df = enriched

            if not df.empty and active_pack is not None and "daily_quality_flags" in df.columns:
                daily_quality_flag_counts = _count_daily_quality_flags(df)

    if df.empty:
        return ScreenResult(
            strategy=strategy,
            market=market,
            strategy_version=strat.version,
            strategy_category=strat.category,
            snapshot_count=snapshot_count,
            after_filter_count=0,
            run_id=run_id,
            track="rules",
            degradation=[*degradation, "No candidates after daily hard filter"],
            snapshot_source=snapshot_source,
            source_errors=source_errors,
            post_analyzers=analyzer_names,
            daily_enriched=daily_enriched,
            daily_enrich_count=daily_enrich_count,
            daily_source_counts=daily_source_counts,
            daily_quality_flag_counts=daily_quality_flag_counts,
            risk_enabled=config.risk_enabled,
            portfolio_diversity_enabled=config.portfolio_diversity_enabled,
        )

    # 4. Compute screen_score
    df = _sort_screened_candidates(compute_screen_scores(df, screening), screening)

    # 5. Take Top K for LLM ranking
    top_k = min(
        max(output_count * config.llm_candidate_multiplier, output_count),
        config.llm_max_candidates,
        len(df),
    )
    df_top = df.head(top_k)

    # 6. Build Pick list
    picks = _df_to_picks(df_top)

    # 6.5. Host-provided candidate context, e.g. DSA realtime quote,
    # fundamentals, and news. This runs before LLM ranking so L2 can use it.
    degradation.extend(apply_dsa_provider_context(picks, context))

    # 7. L2 LLM ranking
    risk_control = {}
    llm_ranked = False
    llm_market_view = ""
    llm_selection_logic = ""
    llm_portfolio_risk = ""
    llm_coverage: float | None = None
    llm_parse_errors: list[str] = []
    if use_llm and config.has_llm_config():
        candidate_context_rows: list[dict[str, object]] = []
        event_source_weights = _event_source_weights(screening.event_profile)
        should_collect_candidate_context = (
            config.llm_candidate_context_enabled
            if collect_llm_candidate_context is None
            else collect_llm_candidate_context
        )
        if should_collect_candidate_context and market != "cn":
            # News/announcement/fund-flow providers are A-share (EastMoney) only.
            degradation.append(
                f"Candidate context skipped: providers support market cn only (market={market})"
            )
        elif should_collect_candidate_context:
            candidate_context_rows, candidate_context_errors = collect_candidate_context(
                df_top,
                max_rows=(
                    candidate_context_max_candidates
                    or config.llm_candidate_context_max_candidates
                ),
                providers=(
                    candidate_context_providers
                    if candidate_context_providers is not None
                    else config.llm_candidate_context_providers
                ),
                news_limit=config.llm_candidate_context_news_limit,
                announcement_limit=config.llm_candidate_context_announcement_limit,
                cache_dir=(
                    (config.llm_candidate_context_cache_dir or (config.data_dir / "candidate_context"))
                    if config.llm_candidate_context_cache_enabled
                    else None
                ),
                cache_ttl_hours=config.llm_candidate_context_cache_ttl_hours,
                source_weights=event_source_weights,
                trade_date=candidate_context_trade_date,
            )
            degradation.append(
                f"Candidate context collected rows={len(candidate_context_rows)}"
            )
            if candidate_context_errors:
                sample = " | ".join(candidate_context_errors[:5])
                suffix = (
                    f" | +{len(candidate_context_errors) - 5} more"
                    if len(candidate_context_errors) > 5
                    else ""
                )
                degradation.append(f"Candidate context row errors: {sample}{suffix}")
        if record_risk_control and candidate_context_rows:
            try:
                risk_control = _build_risk_control(picks, candidate_context_rows, config, screening, output_count)
            except Exception as exc:  # optional telemetry cannot block the main ranking
                degradation.append(f"Risk control unavailable: {type(exc).__name__}")
        llm_context_degradation: list[str] = []
        effective_context = build_llm_context(
            base_context=llm_context if llm_context is not None else config.llm_context,
            context_files=llm_context_files,
            candidate_context_files=candidate_context_files,
            candidate_context_rows=candidate_context_rows,
            snapshot_df=snapshot_df,
            candidate_df=df_top,
            event_profile=screening.event_profile,
            max_chars=config.llm_context_max_chars,
            degradation=llm_context_degradation,
        )
        degradation.extend(llm_context_degradation)
        llm_prompt_degradation: list[str] = []
        llm_result = rank_candidates_with_metadata(
            picks,
            screening.ranking_hints,
            config.llm_api_key,
            config.llm_model,
            config.llm_base_url,
            context=effective_context,
            candidate_context_rows=candidate_context_rows,
            rank_weight=config.llm_rank_weight,
            max_retries=config.llm_max_retries,
            min_coverage=config.llm_min_coverage,
            fallback_models=config.llm_fallback_models,
            temperature=config.llm_temperature,
            json_mode=config.llm_json_mode,
            silent=config.llm_silent,
            channels=config.llm_channels,
            timeout_sec=config.llm_timeout_sec,
            max_tokens=config.llm_max_tokens,
            degradation=llm_prompt_degradation,
        )
        degradation.extend(llm_prompt_degradation)
        picks = llm_result.picks
        llm_market_view = llm_result.market_view
        llm_selection_logic = llm_result.selection_logic
        llm_portfolio_risk = llm_result.portfolio_risk
        llm_coverage = llm_result.coverage
        llm_parse_errors = llm_result.errors
        llm_ranked = bool(llm_result.ranked)
        if not llm_ranked:
            degradation.append("LLM ranking failed: fell back to screen_score")
            for i, p in enumerate(picks):
                p.rank = i + 1
                p.final_score = p.screen_score
    else:
        if use_llm and not config.has_llm_config():
            degradation.append("LLM ranking skipped: no LLM config")
        for i, p in enumerate(picks):
            p.rank = i + 1
            p.final_score = p.screen_score

    picks, portfolio_concentration_notes = _apply_overlays(picks, config, screening, degradation)

    # 10. Trim to max_output (retaining deferred candidates for exposure diagnostics)
    overflow_picks = picks[output_count:]
    picks = picks[:output_count]

    # 11. Optional L3 post-analysis, DSA is only one possible analyzer.
    if analyzer_names:
        picks, post_degradation = run_post_analyzers(
            picks,
            analyzer_names=analyzer_names,
            run_id=run_id,
            config=config,
            max_picks=analyzer_max_picks,
            scorecard_profile=screening.scorecard_profile,
        )
        degradation.extend(post_degradation)

    raw_bucket_cap = (screening.portfolio_profile or {}).get("max_same_bucket")
    effective_bucket_cap = (
        int(raw_bucket_cap)
        if isinstance(raw_bucket_cap, (int, float))
        and not isinstance(raw_bucket_cap, bool)
        and math.isfinite(float(raw_bucket_cap))
        and int(raw_bucket_cap) > 0
        else config.portfolio_max_same_llm_sector
    )
    portfolio_topic_exposure, overconcentrated_topics, replacement_candidates = summarize_portfolio_exposure(
        picks,
        candidate_pool=overflow_picks,
        max_same_bucket=effective_bucket_cap,
        buckets=(screening.portfolio_profile or {}).get("buckets"),
    )

    return ScreenResult(
        strategy=strategy,
        market=market,
        strategy_version=strat.version,
        strategy_category=strat.category,
        snapshot_count=snapshot_count,
        after_filter_count=after_filter_count,
        picks=picks,
        run_id=run_id,
        track="ai" if llm_ranked else "rules",
        llm_ranked=llm_ranked,
        risk_control=risk_control if llm_ranked else {},
        llm_market_view=llm_market_view,
        llm_selection_logic=llm_selection_logic,
        llm_portfolio_risk=llm_portfolio_risk,
        llm_coverage=llm_coverage,
        llm_parse_errors=llm_parse_errors,
        degradation=degradation,
        snapshot_source=snapshot_source,
        source_errors=source_errors,
        deep_analysis_requested=("dsa" in analyzer_names),
        post_analyzers=analyzer_names,
        daily_enriched=daily_enriched,
        daily_enrich_count=daily_enrich_count,
        daily_source_counts=daily_source_counts,
        daily_quality_flag_counts=daily_quality_flag_counts,
        risk_enabled=config.risk_enabled,
        portfolio_diversity_enabled=config.portfolio_diversity_enabled,
        portfolio_concentration_notes=portfolio_concentration_notes,
        portfolio_topic_exposure=portfolio_topic_exposure,
        overconcentrated_topics=overconcentrated_topics,
        replacement_candidates=replacement_candidates,
    )


def _apply_overlays(
    picks: list[Pick], config: Config, screening: ScreeningConfig, degradation: list[str],
) -> tuple[list[Pick], list[str]]:
    # 8. Independent risk overlay
    if config.risk_enabled:
        picks, risk_degradation = apply_risk_overlay(
            picks,
            max_penalty=config.risk_max_penalty,
            veto_high_risk=config.risk_veto_high,
            profile=screening.risk_profile,
        )
        degradation.extend(risk_degradation)

    # 9. LLM-driven portfolio overlay. This runs before trimming so an
    # over-crowded sector can make room for a comparable candidate elsewhere.
    portfolio_concentration_notes: list[str] = []
    if config.portfolio_diversity_enabled:
        picks, portfolio_concentration_notes = apply_portfolio_overlay(
            picks,
            max_same_sector=config.portfolio_max_same_llm_sector,
            concentration_penalty=config.portfolio_concentration_penalty,
            profile=screening.portfolio_profile,
        )
        if PORTFOLIO_DIVERSITY_SKIPPED_NOTE in portfolio_concentration_notes:
            degradation.append(PORTFOLIO_DIVERSITY_SKIPPED_NOTE)

    return picks, portfolio_concentration_notes


def _build_risk_control(
    picks: list[Pick], rows: list[dict[str, object]], config: Config,
    screening: ScreeningConfig, output_count: int,
) -> dict[str, object]:
    """Freeze the control before the LLM, without copying provider text to the ledger."""
    control, flagged, weight = rank_risk_only(picks, rows, config.llm_rank_weight)
    control, _ = _apply_overlays(control, config, screening, [])
    # An independently screened rules run can differ on a retry. Store the
    # expected rule selection so the comparison can reject a mismatched day.
    baseline, _ = _apply_overlays(deepcopy(picks), config, screening, [])
    observed = {normalize_code(row.get("code")) for row in rows if isinstance(row, dict)}
    return {
        "rank_weight": weight,
        "candidate_count": len(picks),
        "context_count": sum(p.code in observed for p in picks),
        "flagged_codes": flagged,
        "rules_codes": [p.code for p in baseline[:output_count]],
        "picks": [
            {"code": p.code, "name": p.name, "price": p.price, "screen_score": p.screen_score,
             "final_score": p.final_score, "rank": p.rank}
            for p in control[:output_count]
        ],
    }


def _df_to_picks(df: pd.DataFrame) -> list[Pick]:
    """Convert DataFrame rows to Pick objects."""
    picks = []
    factor_cols = factor_score_columns()
    for i, (_, row) in enumerate(df.iterrows()):
        factor_scores = {
            factor: _safe_float(row.get(col)) or 0.0
            for factor, col in factor_cols.items()
            if col in df.columns
        }
        raw_industry = row.get("industry", row.get("行业", row.get("所属行业", "")))
        raw_concepts = row.get("concepts", row.get("概念", row.get("概念题材", "")))
        raw_board_summary = row.get("board_heat_summary")
        align = explain_topic_alignment(raw_industry, raw_concepts, raw_board_summary)
        industry_val = _safe_text(raw_industry)
        concepts_val = _safe_text(raw_concepts)
        board_summary_val = _safe_text(raw_board_summary)
        screen_val = _safe_float(row.get("screen_score")) or 0.0
        picks.append(Pick(
            rank=i + 1,
            code=normalize_code(row.get("code", row.get("代码", "")), allow_ticker=True),
            name=_safe_text(row.get("name", row.get("名称", row.get("股票名称", "")))),
            screen_score=screen_val,
            final_score=screen_val,
            price=_safe_float(row.get("price", row.get("最新价"))) or 0.0,
            change_pct=_safe_float(row.get("change_pct", row.get("涨跌幅"))) or 0.0,
            amount=_safe_float(row.get("amount", row.get("成交额"))) or 0.0,
            total_mv=_safe_float(row.get("total_mv", row.get("总市值"))),
            turnover_rate=_safe_float(row.get("turnover_rate", row.get("换手率"))),
            volume_ratio=_safe_float(row.get("volume_ratio", row.get("量比"))),
            pe_ratio=_safe_float(row.get("pe_ratio", row.get("市盈率"))),
            pb_ratio=_safe_float(row.get("pb_ratio", row.get("市净率"))),
            industry=industry_val,
            concepts=concepts_val,
            industry_rank=_safe_int(row.get("industry_rank")),
            industry_change_pct=_safe_float(row.get("industry_change_pct")),
            industry_heat_score=_safe_float(row.get("industry_heat_score")),
            concept_heat_score=_safe_float(row.get("concept_heat_score")),
            board_heat_score=_safe_float(row.get("board_heat_score")),
            board_heat_latest_score=_safe_float(row.get("board_heat_latest_score")),
            board_heat_trend_score=_safe_float(row.get("board_heat_trend_score")),
            board_heat_persistence_score=_safe_float(row.get("board_heat_persistence_score")),
            board_heat_cooling_score=_safe_float(row.get("board_heat_cooling_score")),
            board_heat_observations=_safe_int(row.get("board_heat_observations")),
            board_heat_state=_safe_text(row.get("board_heat_state")),
            board_heat_summary=board_summary_val,
            change_60d=_safe_float(row.get("change_60d")),
            signal_score=_safe_float(row.get("signal_score")),
            ma_bullish=_safe_bool(row.get("ma_bullish")),
            price_above_ma20=_safe_bool(row.get("price_above_ma20")),
            macd_status=_safe_text(row.get("macd_status")),
            rsi_status=_safe_text(row.get("rsi_status")),
            breakout_20d_pct=_safe_float(row.get("breakout_20d_pct")),
            range_20d_pct=_safe_float(row.get("range_20d_pct")),
            volume_ratio_20d=_safe_float(row.get("volume_ratio_20d")),
            body_pct=_safe_float(row.get("body_pct")),
            pullback_to_ma20_pct=_safe_float(row.get("pullback_to_ma20_pct")),
            consolidation_days_20d=_safe_int(row.get("consolidation_days_20d")),
            volatility_20d_pct=_safe_float(row.get("volatility_20d_pct")),
            max_drawdown_20d_pct=_safe_float(row.get("max_drawdown_20d_pct")),
            atr_20_pct=_safe_float(row.get("atr_20_pct")),
            daily_quality_score=_safe_float(row.get("daily_quality_score")),
            daily_quality_flags=_safe_text(row.get("daily_quality_flags")),
            daily_source=_safe_text(row.get("daily_source")),
            factor_scores=factor_scores,
            topic_alignment_status=str(align["status"]),
            topic_alignment_role=str(align["role"]),
            topic_alignment_reason=str(align["reason"]),
            matched_topics=list(align["matched_topics"]),
            unmatched_topics=list(align["unmatched_topics"]),
        ))
    return picks


def _sort_screened_candidates(df: pd.DataFrame, screening=None) -> pd.DataFrame:
    """Sort scored candidates deterministically with factor-aware tie breakers."""
    factor_order = ["stability", "activity", "momentum", "value"]
    if screening is not None and screening.factor_weights:
        factor_order = [
            factor
            for factor, _weight in sorted(
                screening.factor_weights.items(),
                key=lambda item: (-(_safe_float(item[1]) or 0.0), str(item[0])),
            )
        ]
    sort_columns = [
        column
        for column in ["screen_score"] + [f"factor_{factor}_score" for factor in factor_order]
        if column in df.columns
    ]
    ascending = [False] * len(sort_columns)
    if "code" in df.columns:
        sort_columns.append("code")
        ascending.append(True)
    if not sort_columns:
        return df
    return df.sort_values(sort_columns, ascending=ascending, kind="mergesort")


def _screening_daily_cache_kwargs(config: Config, market: str) -> dict[str, object]:
    """Daily-history cache settings for screening.

    After the latest close has settled, a history fetched since then that
    reaches that session cannot change before the next open, so it is
    reused. During the session (and just before the open) nothing is read
    as fresh or written: a partial-day bar must not reach evaluation, which
    shares the cache. If every source fails, the last cached history is
    still used, flagged ``stale_cache``. Called per fetch, so a batch that
    runs across the open switches over.
    """
    if config.daily_history_cache_dir is None:
        return {"cache_dir": None}
    settled = latest_settled_close(market)
    if settled is None:
        return {"cache_dir": config.daily_history_cache_dir, "cache_ttl_seconds": 0.0, "cache_write": False}
    session, elapsed = settled
    return {
        "cache_dir": config.daily_history_cache_dir,
        "cache_ttl_seconds": min(elapsed, float(config.daily_history_cache_ttl_hours) * 3600.0),
        "cache_min_last_date": session,
    }


def _required_snapshot_columns(filters) -> list[str]:
    columns: list[str] = []
    if filters.exclude_st:
        columns.append("name")
    if filters.amount_min is not None:
        columns.append("amount")
    if filters.avg_amount_usd_min is not None:
        columns.append("avg_amount_usd")
    if filters.price_min is not None or filters.price_max is not None:
        columns.append("price")
    if filters.market_cap_min is not None or filters.market_cap_max is not None:
        columns.append("total_mv")
    if filters.pe_ttm_min is not None or filters.pe_ttm_max is not None:
        columns.append("pe_ratio")
    if filters.pb_min is not None or filters.pb_max is not None:
        columns.append("pb_ratio")
    if filters.volume_ratio_min is not None:
        columns.append("volume_ratio")
    if filters.turnover_rate_min is not None:
        columns.append("turnover_rate")
    if filters.change_pct_min is not None or filters.change_pct_max is not None:
        columns.append("change_pct")
    return list(dict.fromkeys(columns))


def _event_source_weights(event_profile: dict[str, object]) -> dict[str, float] | None:
    value = (event_profile or {}).get("source_weights")
    if not isinstance(value, dict):
        return None
    result: dict[str, float] = {}
    for key, raw in value.items():
        parsed = _safe_float(raw)
        if parsed is not None:
            result[str(key)] = parsed
    return result or None


def _daily_source_health_notes(health: dict[str, object], *, limit: int = 4) -> list[str]:
    source_states: list[tuple[tuple[int, float, float, str], str, dict[object, object]]] = []
    for source, raw_state in health.items():
        if not isinstance(raw_state, dict):
            continue
        failures = _safe_float(raw_state.get("failures")) or 0.0
        total_failures = _safe_float(raw_state.get("total_failures")) or 0.0
        disabled = bool(raw_state.get("disabled"))
        if not disabled and failures <= 0 and total_failures <= 0:
            continue
        severity_key = (
            0 if disabled else 1 if failures > 0 else 2,
            -failures,
            -total_failures,
            str(source),
        )
        source_states.append((severity_key, str(source), raw_state))

    notes: list[str] = []
    for _severity_key, source, raw_state in sorted(source_states):
        failures = _safe_float(raw_state.get("failures")) or 0.0
        total_failures = _safe_float(raw_state.get("total_failures")) or 0.0
        disabled = bool(raw_state.get("disabled"))
        last_rows = _safe_float(raw_state.get("last_rows")) or 0.0
        parts: list[str] = []
        if disabled:
            parts.append("disabled")
        if failures > 0:
            parts.append(f"failures={failures:g}")
        elif total_failures > 0:
            parts.append(f"total_failures={total_failures:g}")
        if last_rows > 0:
            parts.append(f"last_rows={last_rows:g}")
        if parts:
            notes.append(f"{source} " + ",".join(parts))
        if len(notes) >= limit:
            break
    hidden_count = len(source_states) - len(notes)
    if hidden_count > 0:
        notes.append(f"+{hidden_count} more")
    return notes


def _format_filter_waterfall(steps: list[dict[str, object]], *, limit: int = 8) -> str:
    parts: list[str] = []
    for step in steps[:limit]:
        text = (
            f"{step.get('filter')} {step.get('before')}->{step.get('after')} "
            f"removed={step.get('removed')}"
        )
        samples = step.get("samples")
        if isinstance(samples, list) and samples:
            sample_names = [
                str(item.get("name") or item.get("code") or item.get("value") or "")
                for item in samples
                if isinstance(item, dict)
            ]
            sample_names = [item for item in sample_names if item]
            if sample_names:
                text += f" samples={','.join(sample_names[:3])}"
        if step.get("suggestion"):
            text += f" next={step.get('suggestion')}"
        parts.append(text)
    hidden = len(steps) - len(parts)
    if hidden > 0:
        parts.append(f"+{hidden} more")
    return "; ".join(parts)


def _resolve_cn_daily_pack(
    *,
    market: str,
    snapshot_df: pd.DataFrame,
    config: Config,
    daily_pack: DailyPack | None,
    degradation: list[str],
) -> DailyPack | None:
    if not get_market(market).supports_daily_pack:
        return None
    if daily_pack is None and not config.daily_pack_enabled:
        return None
    if daily_pack is not None:
        active_pack = daily_pack
    else:
        pack_path = config.daily_pack_dir or pack_dir(config)
        if not (pack_path / "manifest.json").is_file():
            return None
        try:
            active_pack = load_pack(pack_path)
        except (PackError, OSError) as exc:
            degradation.append(f"CN daily pack fallback: {exc}")
            return None

    quote_date = str(snapshot_df.attrs.get("quote_date") or "").strip()[:10]
    target_date = quote_date or expected_trade_date()
    if active_pack.trade_date < target_date:
        try:
            active_pack = stitch_snapshot(active_pack, snapshot_df, trade_date=target_date)
        except SnapshotStitchError as exc:
            degradation.append(
                f"CN daily pack stale ({active_pack.trade_date} < {target_date}; {exc}); "
                "falling back to per-code daily enrichment"
            )
            return None
        if active_pack.trade_date < target_date:
            degradation.append(
                f"CN daily pack stale ({active_pack.trade_date} < {target_date}); "
                "falling back to per-code daily enrichment"
            )
            return None
    return active_pack


def _attach_pack_daily_features(
    df: pd.DataFrame,
    active_pack: DailyPack,
    *,
    as_of_date: str | None = None,
) -> tuple[pd.DataFrame, int]:
    enriched = df.copy()
    code_col = "code" if "code" in enriched.columns else "代码"
    norm_codes = [normalize_code(v, allow_ticker=False) for v in enriched[code_col]]
    target_trade_date: str | None = None
    if as_of_date and as_of_date < active_pack.trade_date:
        eligible = [str(d) for d in active_pack.dates if str(d) <= as_of_date]
        if eligible:
            target_trade_date = eligible[-1]
    features_df = compute_pack_daily_features(
        active_pack, codes=norm_codes, trade_date=target_trade_date
    )
    by_code = features_df.set_index("code").to_dict(orient="index") if not features_df.empty else {}
    matched = sum(1 for c in norm_codes if c in by_code)

    columns: dict[str, list[object]] = {col: [] for col in _DAILY_FEATURE_DEFAULTS}
    for code in norm_codes:
        feat = by_code.get(code)
        if feat is None:
            for col, default in _DAILY_FEATURE_DEFAULTS.items():
                if col == "daily_quality_score":
                    columns[col].append(0.0)
                elif col == "daily_quality_flags":
                    columns[col].append("missing_in_pack")
                else:
                    columns[col].append(default)
        else:
            for col, default in _DAILY_FEATURE_DEFAULTS.items():
                columns[col].append(feat.get(col, default))

    for col, values in columns.items():
        enriched[col] = values
    return enriched, matched


def _count_daily_quality_flags(df: pd.DataFrame) -> dict[str, int]:
    """Count non-empty daily K-line quality flags across rows."""
    counts: dict[str, int] = {}
    if df.empty or "daily_quality_flags" not in df.columns:
        return counts
    for raw_flags in df["daily_quality_flags"]:
        if pd.isna(raw_flags):
            continue
        for part in str(raw_flags).replace(";", ",").replace("|", ",").split(","):
            flag = _safe_text(part)
            if flag and flag.lower() not in {"none", "ok"}:
                counts[flag] = counts.get(flag, 0) + 1
    return counts


def _positive_int(value: object, default: int) -> int:
    if isinstance(value, bool):
        return default
    parsed = _safe_int(value)
    return parsed if parsed is not None and parsed > 0 else default


def _safe_text(v: object) -> str:
    text = safe_text(v, max_len=120)
    if not text or text.lower() == "n/a":
        return ""
    return text


_INDUSTRY_BACKFILL_MIN_COVERAGE = 0.5


def _industry_coverage(df: pd.DataFrame) -> float:
    """Share of snapshot rows that carry a non-empty, non-placeholder industry label."""
    if df.empty or "industry" not in df.columns:
        return 0.0
    valid = [
        bool((cleaned := _safe_text(val)) and cleaned != "-")
        for val in df["industry"]
    ]
    return float(sum(valid) / len(valid))
