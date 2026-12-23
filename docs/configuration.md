# 配置参考

这份文档集中说明 `.env`、OpenAI 兼容 LLM 排序、数据源和 L3 后置分析器配置。最小运行不需要 LLM key，只要在命令里加 `--no-llm`。

## 最小配置

```bash
cp .env.example .env
```

不用 LLM 排序：

```bash
alphasift screen dual_low --no-llm
```

使用 LLM 排序时，填入任意一个供应商 key，并按需指定模型：

```env
GEMINI_API_KEY=...
LLM_MODEL=gemini/gemini-3.8-flash
```

使用 Tushare 兜底数据源时，填入：

```env
TUSHARE_TOKEN=...
```

## 环境变量

| 变量 | 必须 | 说明 | 默认值 |
|------|------|------|--------|
| `LLM_MODEL` | 推荐 | 主模型，格式 `provider/model` | `gemini/gemini-3.8-flash` |
| `LLM_FALLBACK_MODELS` | 否 | 备选模型，逗号分隔 | 默认主模型时为 `gemini/gemini-4-hydrogen` |
| `LLM_CHANNELS` | 否 | 多渠道配置，配合 `LLM_{NAME}_*` 使用 | - |
| `GEMINI_API_KEY` / `GEMINI_API_KEYS` / `OPENAI_API_KEY` / `DEEPSEEK_API_KEY` | 按供应商选择 | 供应商 API Key，Bedrock 见[下文](#amazon-bedrock) | - |
| `OPENAI_BASE_URL` / `OLLAMA_API_BASE` | 否 | OpenAI 兼容接口或 Ollama 地址 | - |
| `LLM_API_KEY` | 否 | 显式 API Key，会优先覆盖供应商 key | - |
| `LLM_BASE_URL` | 否 | 显式自定义 API 地址 | - |
| `LLM_CONTEXT` | 否 | 传给 LLM 的市场、新闻或主题上下文 | - |
| `LLM_TEMPERATURE` | 否 | LLM 排序温度，默认偏确定性 | `0.2` |
| `LLM_JSON_MODE` | 否 | 是否请求 JSON response_format，不支持时自动降级 | `true` |
| `LLM_SILENT` | 否 | 是否抑制 LLM HTTP 调试日志 | `true` |
| `LLM_RANK_WEIGHT` | 否 | LLM 排序对最终分数的权重 | `0.40` |
| `LLM_CANDIDATE_MULTIPLIER` | 否 | 送入 LLM 的候选倍数，相对 max_output | `6` |
| `LLM_MAX_CANDIDATES` | 否 | 单次最多送入 LLM 的候选数 | `30` |
| `LLM_MAX_RETRIES` | 否 | LLM 结构化输出不合格时的重试次数 | `1` |
| `LLM_MIN_COVERAGE` | 否 | LLM 输出必须覆盖候选池的最低比例 | `0.60` |
| `LLM_CONTEXT_MAX_CHARS` | 否 | 拼接后传给 LLM 的上下文最大长度 | `4000` |
| `LLM_TIMEOUT_SEC` | 否 | 单次 LLM 请求超时秒数 | `60` |
| `LLM_MAX_TOKENS` | 否 | 单次 LLM 最大输出 token 严格硬上限（绝不自动扩容）；若重度推理模型在默认值下截断，可显式调大（如 `16384`） | `8192` |
| `LLM_CANDIDATE_CONTEXT_ENABLED` | 否 | 是否默认对 LLM Top K 候选抓取新闻、公告、资金流线索 | `false` |
| `LLM_CANDIDATE_CONTEXT_MAX_CANDIDATES` | 否 | 候选级上下文最多抓取前 N 只 | `8` |
| `LLM_CANDIDATE_CONTEXT_PROVIDERS` | 否 | 候选级抓取来源，逗号分隔：`news,fund_flow,announcement,quote` | `news,fund_flow,announcement,quote` |
| `LLM_CANDIDATE_CONTEXT_CACHE_ENABLED` | 否 | 是否缓存候选级抓取上下文 | `true` |
| `LLM_CANDIDATE_CONTEXT_CACHE_TTL_HOURS` | 否 | 候选上下文最长缓存小时数，按北京时间跨日失效 | `24` |
| `LLM_CANDIDATE_CONTEXT_TUSHARE_FALLBACK` | 否 | 收盘后按需用 Tushare `moneyflow_dc` 补充个股资金流 | `false` |
| `INDUSTRY_MAP_FILES` | 否 | 本地 code->industry/concepts/board_heat 映射 CSV/JSON/JSONL，逗号分隔 | - |
| `INDUSTRY_PROVIDER` | 否 | 可选行业、概念、板块热度 provider，如 `akshare`；默认关闭 | `none` |
| `INDUSTRY_AUTO_BACKFILL` | 否 | A 股快照缺少行业字段时，自动用东财行业映射补全（本地缓存 7 天），让组合分散度控制能够生效 | `true` |
| `INDUSTRY_PROVIDER_MAX_BOARDS` | 否 | provider 模式最多反查板块数 | `80` |
| `SNAPSHOT_SOURCE_PRIORITY` | 否 | 数据源优先级，逗号分隔；不设置时若配置了 Tushare token 会优先 `tushare` | 无 token: `em_datacenter,sina,efinance,akshare_em` |
| `SNAPSHOT_FALLBACK_MAX_AGE_HOURS` | 否 | last-good 快照缓存最大可接受年龄；为空/`none` 表示不限制 | - |
| `ALPHASIFT_SOURCE_HEALTH_PATH` | 否 | 跨运行记录快照数据源成败的文件；最近 6 小时内失败过的源会排到后面再试。设为 `off` 关闭 | `$ALPHASIFT_DATA_DIR/source_health.json` |
| `ALPHASIFT_SOURCE_CALL_TIMEOUT_SEC` | 否 | 第三方 wrapper 数据源调用的全局等待超时；`0`/`off` 表示关闭 | - |
| `ALPHASIFT_SNAPSHOT_CALL_TIMEOUT_SEC` | 否 | 单个快照源的时间预算：`efinance`/`akshare_em`/`tushare` 的调用超时，以及 `sina`/`em_datacenter` 分页拉取的总时长上限 | `60` |
| `ALPHASIFT_DAILY_CALL_TIMEOUT_SEC` | 否 | 日 K wrapper 源 `akshare`/`baostock`/`tushare`/`yfinance` 的调用超时 | `20` |
| `ALPHASIFT_EASTMONEY_MIN_INTERVAL_SEC` | 否 | 东财直连 HTTP 请求最小串行间隔 | `1.0` |
| `ALPHASIFT_EASTMONEY_JITTER_SEC` | 否 | 每次东财直连请求额外加入的随机抖动 | `0.3` |
| `TUSHARE_TOKEN` / `TUSHARE_API_TOKEN` | 使用 `tushare` 时必须 | Tushare Pro token，用于最近交易日日线和 daily_basic 兜底 | - |
| `TUSHARE_TRADE_DATE` | 否 | 固定 Tushare 交易日，格式 `YYYYMMDD`，便于复现实验 | 自动取最近开市日 |
| `POST_ANALYZERS` | 否 | L3 后置分析器，设为 `none` 可关闭 | `scorecard` |
| `POST_ANALYSIS_MAX_PICKS` | 否 | DSA/HTTP 等高成本 L3 分析器最多处理前 N 只；本地 scorecard 默认处理全部输出 | `3` |
| `POST_ANALYZER_URL` | `external_http` 时必须 | 外部评分工具 HTTP 地址 | - |
| `POST_ANALYZER_TIMEOUT_SEC` | 否 | 外部评分工具超时秒数 | `120` |
| `DSA_API_URL` | `dsa` 分析器时必须 | DSA 服务地址或完整分析端点 | - |
| `DSA_REPORT_TYPE` | 否 | DSA 报告类型 | `detailed` |
| `DSA_MAX_PICKS` | 否 | 最多对前 N 只候选做深度分析 | `3` |
| `DSA_TIMEOUT_SEC` | 否 | DSA 单次请求超时秒数 | `120` |
| `DSA_FORCE_REFRESH` | 否 | 是否强制 DSA 忽略缓存 | `false` |
| `DSA_NOTIFY` | 否 | 是否允许 DSA 发送外部通知 | `false` |
| `DAILY_ENRICH_ENABLED` | 否 | 是否默认对 L1 后 Top N 候选补充日 K 特征 | `false` |
| `DAILY_ENRICH_MAX_CANDIDATES` | 否 | 日 K 增强最多处理候选数 | `100` |
| `DAILY_LOOKBACK_DAYS` | 否 | 日 K 特征回看天数 | `120` |
| `DAILY_SOURCE` | 否 | 日 K 数据源：`auto`、`tencent`、`sina`、`akshare`、`baostock` 或 `tushare`；`auto` 有 Tushare token 时使用 `tushare,tencent,sina,akshare,baostock`，否则使用 `tencent,sina,akshare,baostock` | `auto` |
| `DAILY_FETCH_RETRIES` | 否 | 单只候选日 K 拉取失败后的重试次数 | `2` |
| `DAILY_FETCH_MAX_WORKERS` | 否 | 日 K 拉取并发数，网络不稳时建议 `1`，稳定后可设 `2`/`4` | `1` |
| `RISK_ENABLED` | 否 | 是否启用独立风险层 | `true` |
| `RISK_MAX_PENALTY` | 否 | 风险层最大扣分 | `12` |
| `RISK_VETO_HIGH` | 否 | 是否直接剔除高风险候选 | `false` |
| `EVALUATION_COST_BPS` | 否 | T+N 评估收益扣除的往返成本，单位 bps | `0` |
| `EVALUATION_FOLLOW_THROUGH_PCT` | 否 | 形态后验中“突破延续”的最低收益百分比 | `3` |
| `EVALUATION_FAILED_BREAKOUT_PCT` | 否 | 形态后验中“突破失败”的最高收益百分比 | `-3` |
| `EVALUATION_PRICE_PATH_ENABLED` | 否 | 评估时是否抓取日 K 路径，计算最大回撤和最大浮盈 | `false` |
| `EVALUATION_PRICE_PATH_LOOKBACK_DAYS` | 否 | 价格路径日 K 回看天数 | `90` |
| `ALPHASIFT_DATA_DIR` | 否 | 运行记录和评估结果目录 | `./data` |
| `STRATEGIES_DIR` | 否 | 策略目录路径 | 自动查找 |

## OpenAI 兼容网关与渠道配置

AlphaSift 直接通过轻量 `requests` 客户端调用 OpenAI 兼容 `/chat/completions`（无外部 LLM SDK 依赖），主模型按 `LLM_MODEL > 首个渠道模型 > 供应商默认模型` 解析；`LLM_API_KEY` 与 `LLM_BASE_URL` 优先于主模型默认网关：

| 前缀 | 默认 Base URL | 密钥变量 |
|---|---|---|
| `openai` | `https://api.openai.com/v1` | `OPENAI_API_KEY` |
| `deepseek` | `https://api.deepseek.com` | `DEEPSEEK_API_KEY` |
| `gemini` | `https://generativelanguage.googleapis.com/v1beta/openai` | `GEMINI_API_KEYS` / `GEMINI_API_KEY` |
| `anthropic` | `https://api.anthropic.com/v1` | `ANTHROPIC_API_KEY` |
| `ollama` | `http://localhost:11434/v1` | 可不填 |
| `openrouter` | `https://openrouter.ai/api/v1` | `OPENROUTER_API_KEY` |
| `dashscope` / `qwen` | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `DASHSCOPE_API_KEY` / `QWEN_API_KEY` |
| `zhipu` | `https://open.bigmodel.cn/api/paas/v4` | `ZHIPU_API_KEY` / `ZAI_API_KEY` |
| `moonshot` | `https://api.moonshot.cn/v1` | `MOONSHOT_API_KEY` |
| `aihubmix` | `https://aihubmix.com/v1` | `AIHUBMIX_KEY` / `AIHUBMIX_API_KEY` |

如需配置多渠道与主备回退模型，请使用 `LLM_CHANNELS`：

```env
LLM_CHANNELS=primary,backup
LLM_PRIMARY_PROTOCOL=openai
LLM_PRIMARY_BASE_URL=https://api.deepseek.com/v1
LLM_PRIMARY_API_KEYS=key1,key2
LLM_PRIMARY_MODELS=deepseek-chat,deepseek-reasoner
LLM_BACKUP_PROTOCOL=openai
LLM_BACKUP_BASE_URL=https://api.openai.com/v1
LLM_BACKUP_API_KEY=your_openai_key
LLM_BACKUP_MODELS=gpt-4o-mini
```

### Amazon Bedrock

选股排序和 AI 日报共用 [Chat Completions](https://docs.aws.amazon.com/bedrock/latest/userguide/inference-chat-completions.html) 非流式文本接口。以下配置使用 Runtime 和美国跨区域推理配置文件。先确认账号有权在目标区域调用该模型。

```env
LLM_CHANNELS=primary
LLM_PRIMARY_PROTOCOL=bedrock-runtime
LLM_PRIMARY_MODELS=us.openai.gpt-5.4
AWS_REGION=us-east-1
AWS_BEARER_TOKEN_BEDROCK=your-bedrock-api-key
```

- **API Key**：默认 `LLM_PRIMARY_AUTH=bearer`，无需安装 AWS SDK。按 `LLM_PRIMARY_API_KEYS`、`LLM_PRIMARY_API_KEY`、`AWS_BEARER_TOKEN_BEDROCK` 的顺序选用密钥。缺少或拒绝密钥时不会自动借用主机 IAM 身份。
- **SigV4**：运行 `pip install 'alphasift[bedrock]'`（源码安装用 `pip install -e '.[bedrock]'`），移除渠道密钥，设置 `LLM_PRIMARY_AUTH=sigv4`。此时忽略环境中的 Bedrock API Key，使用 Botocore 凭证链。可用 `AWS_PROFILE` 选择配置文件，SSO 用户需先在终端完成 `aws sso login --profile <profile>`。能触发 AI 任务的用户会共用运行进程的身份和额度，请限制访问。
- **区域与地址**：优先使用 `AWS_REGION`，其次是 `AWS_DEFAULT_REGION`。客户端根据区域生成 AWS 公网地址，不接受渠道 `BASE_URL`，也不使用全局 `LLM_BASE_URL`、`LLM_API_KEY` 或 OpenAI 凭证。自建代理请继续使用 `openai` 渠道。
- **模型与回退**：示例中留空 `LLM_MODEL`，按 `LLM_PRIMARY_MODELS` 的顺序尝试原始模型 ID（逗号分隔）。使用 Mantle 时同时改为 `LLM_PRIMARY_PROTOCOL=bedrock-mantle` 和 `LLM_PRIMARY_MODELS=openai.gpt-5.4`。请按[模型卡](https://docs.aws.amazon.com/bedrock/latest/userguide/model-cards.html)选择对应接口的 ID。GPT-5/6 使用 `max_completion_tokens`，不发送温度。GPT-OSS 通过提示词请求 JSON 并沿用本地校验，避免 `json_object` 模式返回损坏的 JSON。

`alphasift doctor radar` 只检查本地配置，不验证 AWS 权限。`alphasift screen balanced_alpha --max-output 3` 有候选时会向 AWS 发送候选信息及上下文，调用会产生费用。可加 `--no-llm` 只跑规则。

### 加载外部配置

CLI 也支持显式加载外部 `.env`，可重复传入：

```bash
alphasift --env-file /path/to/daily_stock_analysis/.env \
  --env-file /path/to/daily_ai_assistant/.env \
  screen balanced_alpha
```

## 数据源配置

支持五种 A 股全市场快照数据源，自动按优先级降级。默认未配置 Tushare token 时使用：

```text
em_datacenter -> sina -> efinance -> akshare_em
```

若配置了 `TUSHARE_TOKEN` / `TUSHARE_API_TOKEN`，且没有手工设置 `SNAPSHOT_SOURCE_PRIORITY`，默认链路改为：

```text
tushare -> em_datacenter -> sina -> efinance -> akshare_em
```

| 数据源 | 接口 | 特点 |
|--------|------|------|
| `sina` | vip.stock.finance.sina.com.cn | 直连全市场源，含 PE/PB/换手率/市值字段 |
| `efinance` | push2.eastmoney.com | 实时推送，交易时段最快 |
| `akshare_em` | 82.push2.eastmoney.com | 实时推送，备选 |
| `em_datacenter` | data.eastmoney.com | 选股器 API，非交易时段可用 |
| `tushare` | Tushare Pro `daily` + `daily_basic` | 最近交易日数据，需 `TUSHARE_TOKEN`，非实时 |

周末或节假日 push2 接口不可用时，会自动降级到 `em_datacenter`。EastMoney 直连接口通过共享重试会话、串行限流和随机抖动访问，减少连接抖动和连续降级时的突发请求；这一点参考了 `a-stock-data` 对东财 `em_get()` 的防封建议。AlphaSift 对 efinance、AkShare、Baostock、Tushare、yfinance 这类第三方 wrapper 调用增加了 caller-side 超时；直接 HTTP 源继续使用请求级 timeout。重复失败的数据源会进入短期健康度熔断，后续运行会临时跳过该源；`doctor data-sources` 会同时输出原始 `source_health` counters 和面向 UI/agent 的 `health_summary`，按 healthy/failing/disabled/never_seen 分组展示。日 K live 源全失败时可读取过期但结构有效的 history cache，并用 `daily_stale/source_errors` 标记降级。如果某个数据源缺少当前策略必需字段，例如 PB，系统会跳过该源继续尝试后续来源。所有实时源失败时可读取 `snapshot.last_good.json`，并标记 `fallback_used/stale/stale_age_hours/source_errors`；如设置 `SNAPSHOT_FALLBACK_MAX_AGE_HOURS`，超过该年龄的缓存会被拒绝，避免长期重复使用过旧快照。

### 数据源能力矩阵

| 能力 | 默认链路 | 主要字段 |
|------|----------|----------|
| 日 K 增强 | 有 token: `tushare,tencent,sina,akshare,baostock`；无 token: `tencent,sina,akshare,baostock`，并按 source-health 动态后移不健康源 | OHLCV、前复权（支持源）、技术指标、20日波动/ATR/回撤、逐行 `daily_source` 来源标记、`daily_quality_score`/flags（含 `fetch_failed` 行级失败标记）、source-health 统计；screen degradation 会汇总日K来源、质量 flags、异常 source-health 与 hard-filter 淘汰摘要；低质量、拉取失败或 stale cache 行会进入最终风险扣分 |
| 全市场快照 | 有 token: `tushare,em_datacenter,sina,efinance,akshare_em`；无 token: `em_datacenter,sina,efinance,akshare_em` | 价格、涨跌幅、成交额、市值、PE/PB、换手率 |
| 候选级上下文 | `news,fund_flow,announcement,quote` | 新闻、资金流、公告、腾讯行情估值/换手率 |
| 失败降级 | source health 熔断 + daily history cache + snapshot last-good cache | stale/fallback/source_errors 元数据 |

### 候选情报缓存与资金流

同一缓存目录下，各策略按股票代码、来源及请求条数复用成功数据。有效期取设置的 TTL 和北京时间当天剩余时间中的较短者。空结果和错误最多缓存 5 分钟，之后再次运行时仅补采缺失或已过期的来源。补采不延长其他来源的有效期。资金流单次等待上限为 6 秒，限流或超时会触发进程内 5 分钟冷却，已有有效缓存仍可用。

有可用数据的候选行会带上 `source_status`。各来源分别记录 `ok`（有数据）、`empty`（无可用结果）、`error`（请求异常或日期不符）、`cooldown`（冷却跳过）或 `fallback`（采用备用资金流）。空结果不能证明没有公告，也不能当作资金净流入为零。每次收集都会按实际可用的来源重新计算置信度、策略权重分和事件风险标签。

如需开启可选备用源，先确认已配置 `TUSHARE_FLOW_TOKEN`（优先使用）、`TUSHARE_TOKEN` 或 `TUSHARE_API_TOKEN`，并具备 [Tushare 个股资金流向（DC）权限](https://tushare.pro/document/2?doc_id=349)。以下配置会启用候选采集和备用源。

```dotenv
LLM_CANDIDATE_CONTEXT_ENABLED=true
LLM_CANDIDATE_CONTEXT_PROVIDERS=news,announcement,fund_flow
LLM_CANDIDATE_CONTEXT_TUSHARE_FALLBACK=true
```

GitHub Actions 用户可在仓库 Variables 中设置 `LLM_CANDIDATE_CONTEXT_TUSHARE_FALLBACK=true`，并在 Secrets 中单独配置 `TUSHARE_FLOW_TOKEN`。跟踪工作流只在启用该选项的亚洲盘筛选步骤读取此密钥，不改变快照行情源的优先级。

仅当主来源缺失且 A 股当日收盘已结算时才尝试补充。每个进程每天最多通过[官方 HTTPS 接口](https://tushare.pro/document/1?doc_id=130)发起一次整日查询，失败当日不再重试，重启进程后计数重新开始。使用自定义 Tushare 网关时停用该补充，避免把网关凭证发送到其他主机。整批结果只保存在进程内存中。仅采用匹配当日、股票代码和交易所的记录，候选行情日期或指定的 `TUSHARE_TRADE_DATE` 也须与当日一致。补充内容标明来源、日期、主力净流入额（万元）和可用的净占比（%）。原始限流告警仍会保留。

### A 股离线日线包

| 环境变量 | 默认值 | 用途 |
|----------|--------|------|
| `ALPHASIFT_PACK_DIR` | `<ALPHASIFT_DATA_DIR>/pack/cn` | 包文件及按日期范围保存的 `.backfill/` 续传缓存 |
| `ALPHASIFT_PACK_REPO` | 未设置（默认禁用公开拉取） | 可选，仅当你自己在私有仓库维护打包资产时，供 `pack pull` 指向你的 `owner/repo`（配合 `GITHUB_TOKEN`） |
| `TICKPLUS_API_KEY` | 未设置 | 可选，与 daily_stock_analysis 同名。设置后 `scripts/build_pack.py update` 优先用 TickPlus 取当日日线；未设置时依次尝试现有快照源、腾讯批量行情（`qt.gtimg.cn`）与历史日线源 |

TickPlus `updatedaykline` 约提供最近一周的不复权日线，接口使用 HTTP 并在查询串传递密钥。本次仅用按文档字段构造的离线样例验证，尚未进行实盘接口验证。名称、行业、估值和市值等元数据来自构建或更新时的最新可用快照，源缺失的可选字段可省略。

### 通知推送与订阅

`alphasift daily-report --push` 支持 **1 行 `NOTIFY_URLS` 自动协议嗅探**（也兼容分渠道独立变量），内置 **12 种零额外依赖原生通道** + 可选 `apprise` 兜底，按 `trade_date` + `target` 幂等去重；未配置时静默跳过：

| 环境变量 / 协议格式 | 渠道 | 说明 |
|---|---|---|
| `NOTIFY_URLS`（最简 1 行） | 全渠道通配 | 逗号/换行分隔，自动识别：`qyapi.weixin.qq.com`（企微）、`open.feishu.cn`（飞书，支持 `#secret=`）、`oapi.dingtalk.com`（钉钉，支持 `#secret=`）、`pushplus://<token>[/<topic>]`（PushPlus 个人微信）、`sct://<sendkey>`（Server酱 / Server酱³）、`bark://<key>` 或 `api.day.app/<key>`（iOS Bark）、`mailto://user:pass@qq.com?to=a@b.com`（SMTP 邮件，自动识别 QQ/163/Gmail/Outlook/iCloud/Aliyun）、`tgram://<token>/<chat_id>`（Telegram）、`discord.com/api/webhooks/...`、`hooks.slack.com/services/...`、`ntfy://<topic>`、任意 HTTP(S)（Custom JSON，支持 `#token=`）及其他 URI（若安装 `apprise` 则自动接管 90+ 长尾平台） |
| `WECOM_WEBHOOK_URL` | 企业微信 | `< 1200` 字符预警优先 Markdown 群机器人卡片 |
| `FEISHU_WEBHOOK_URL` / `FEISHU_WEBHOOK_SECRET` | 飞书 | 交互式蓝色标题卡片，支持 HMAC-SHA256 签名 |
| `DINGTALK_WEBHOOK_URL` / `DINGTALK_WEBHOOK_SECRET` | 钉钉 | Markdown 消息，支持 URL query HMAC-SHA256 签名 |
| `PUSHPLUS_TOKEN` / `PUSHPLUS_TOPIC` | PushPlus | 个人微信一对一/群发推送 |
| `SERVERCHAN_SENDKEY` | Server酱 / ³ | 免建群个人微信推送（自动识别经典 `SCT` 与 Turbo³ `sctp<uid>t`） |
| `BARK_URL` | Bark (iOS) | 直接弹窗送达 iPhone（`api.day.app/<key>` 或自建地址） |
| `EMAIL_SENDER` / `EMAIL_PASSWORD` / `EMAIL_RECEIVERS` | 邮件 | 纯标准库 SMTP/SSL 推送（自动匹配常见邮箱 SMTP，或设 `EMAIL_SMTP_HOST`/`PORT`） |
| `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` | Telegram | Bot API 精简推送 |
| `DISCORD_WEBHOOK_URL` / `SLACK_WEBHOOK_URL` / `NTFY_URL` | Discord/Slack/ntfy | Embed 卡片 / Slack Markdown / ntfy 推送 |
| `CUSTOM_WEBHOOK_URL` / `CUSTOM_WEBHOOK_TOKEN` | 自定义 Webhook | POST 结构化 JSON（含 `trade_date`、`markdown`、`summary`），可选 Bearer Token |
| `ALPHASIFT_NOTIFY_STATE_PATH` / `ALPHASIFT_NOTIFY_TIMEOUT_SEC` | 账本与超时 | 默认 `<data_dir>/notify_state.json`，超时 `10s` |
| `ALPHASIFT_CANDIDATE_CONTEXT_CACHE_DIR` | 情报缓存目录 | 覆盖 L2 新闻/公告上下文缓存目录（CI 中指向临时 `state/`） |
| `ALPHASIFT_DASHBOARD_URL` | 卡片跳转基址 | 覆盖推送消息中的看板 URL（默认 `https://alphasift.zhulinsen.tech/`） |

可用 `alphasift notify status` 检查已就绪渠道（不打印任何密钥），用 `alphasift notify test` 验证连通性。公开看板同时在 `site/feed.xml` 提供零配置 Atom 1.0 RSS 订阅源。

## L3 后置分析器

默认启用本地 `scorecard`，即使不配置外部系统，也会有一层稳定、低成本的候选复核评分。

可选分析器：

| 分析器 | 来源 | 作用 |
|---|---|---|
| `scorecard` | 本地规则评分 | 默认启用，根据因子、LLM 置信度、催化和风险做轻量加减分 |
| `dsa` | 外部 daily_stock_analysis | 对最终候选做单股深度分析并提取建议、趋势和风险 |
| `external_http` | 自定义 HTTP 工具 | 接入其他策略、评分器或研究系统 |

命令示例：

```bash
alphasift screen balanced_alpha
alphasift screen dual_low --post-analyzer dsa
alphasift screen capital_heat --post-analyzer external_http
alphasift screen balanced_alpha --no-post-analysis
```

`daily_stock_analysis` 不属于本仓库。AlphaSift 只通过 `DSA_API_URL` 把它作为可选 L3 后端调用，并且只处理最终入围候选，不参与全市场初筛。
