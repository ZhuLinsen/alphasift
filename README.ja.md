<div align="center">

<a href="https://alphasift.zhulinsen.tech/?lang=ja">
  <img src="docs/assets/alphasift-logo.svg" alt="AlphaSift Logo" width="480">
</a>

[简体中文](README.md) | [English](README.en.md) | 日本語

# 🔎 AlphaSift

**AI クオンツ株式スクリーナー**

*世界7市場（中国A株・米国・香港・日本・韓国・台湾・インド）のマルチファクター選定 → AI 開示リスク再評価 → 公開 T+N 検証*

[![GitHub stars](https://img.shields.io/github/stars/ZhuLinsen/alphasift?style=social)](https://github.com/ZhuLinsen/alphasift/stargazers)
[![PyPI](https://img.shields.io/pypi/v/alphasift?color=2563eb)](https://pypi.org/project/alphasift/)
[![Live Dashboard](https://img.shields.io/badge/Live%20Dashboard-GitHub%20Pages-0ea5e9.svg)](https://alphasift.zhulinsen.tech/?lang=ja)
[![MCP Ready](https://img.shields.io/badge/MCP-STDIO%20Ready-8b5cf6.svg)](docs/ecosystem.md)
[![Glama MCP Server](https://glama.ai/mcp/servers/ZhuLinsen/alphasift/badges/score.svg)](https://glama.ai/mcp/servers/ZhuLinsen/alphasift)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3b82f6.svg)](https://www.python.org/downloads/)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache%202.0-10b981.svg)](LICENSE)

[**ライブダッシュボード**](https://alphasift.zhulinsen.tech/?lang=ja) · [**特長**](#-なぜ-alphasift-なのか) · [**30秒スタート**](#-30秒ゼロ摩擦スタート) · [**検証データ＆構成**](#-実証データ比較システムアーキテクチャ) · [**Quant Trio**](#-quant-trio関連プロジェクト) · [**Agent Skill**](SKILL.md)

</div>

> [!TIP]
> 🚀 **[daily_stock_analysis（73.6k★）](https://github.com/ZhuLinsen/daily_stock_analysis) 姉妹プロジェクト**：**AlphaSift** が全市場 `5,000+` 銘柄の一次スクリーニングと `T+N` 公開検証を担い、**DSA** が個別銘柄の詳細レポート、[**AlphaEvo**](https://github.com/ZhuLinsen/alphaevo) が進化的ファクター発掘を担います。

---

## 🖥️ インストール不要・本日の選定銘柄＆公開実績を見る

👉 **[公開ダッシュボードを開く（alphasift.zhulinsen.tech）](https://alphasift.zhulinsen.tech/?lang=ja)** — 毎営業日の大引け後に自動更新される 7市場コンセンサス銘柄、`T+5 / T+10 / T+20` 成績表、および **AI vs ルール同日対照結果** を確認できます。

<p align="center">
  <a href="https://alphasift.zhulinsen.tech/?lang=ja">
    <img src="docs/assets/dashboard-preview.gif" alt="AlphaSift ライブダッシュボード操作プレビュー" width="840">
  </a>
  <br><sub>画像クリックで公開ダッシュボードへ（Dark / Light テーマ・<code>中 | EN | 日</code> 即時切替対応）</sub>
</p>

<details>
<summary><strong>静止画キャプチャ・印刷対応日次レポート例（<code>alphasift daily-report --output-html</code>）を見る</strong></summary>

<table>
  <tr>
    <td width="50%" align="center">
      <a href="https://alphasift.zhulinsen.tech/?lang=ja&theme=dark">
        <img src="docs/assets/dashboard-ja.png" alt="AlphaSift ライブダッシュボード（ダーク・日本語）" width="100%">
      </a>
      <br><sub><b>Obsidian Dark ターミナル（日本語）</b> — 複数戦略コンセンサス、A 株7段階騰落分布、7市場ランキング</sub>
    </td>
    <td width="50%" align="center">
      <a href="https://alphasift.zhulinsen.tech/?lang=en&theme=light">
        <img src="docs/assets/dashboard-light.png" alt="AlphaSift ライブダッシュボード（ライト）" width="100%">
      </a>
      <br><sub><b>Editorial Paper Light</b> — ヘッダーの <code>中 | EN | 日</code> 言語切替＆検証台帳</sub>
    </td>
  </tr>
  <tr>
    <td colspan="2" align="center">
      <a href="docs/integrations.md">
        <img src="docs/assets/workbench-ui-en.png" alt="AlphaSift ローカル対話型 7市場 Workbench Studio (alphasift ui)" width="88%">
      </a>
      <br><sub><b>対話型ローカル Web スタジオ</b>（<code>alphasift ui</code>）— ワンクリックで7市場・12戦略を実行＆悪材料レッドラインをハイライト</sub>
    </td>
  </tr>
  <tr>
    <td colspan="2" align="center">
      <a href="docs/usage.md">
        <img src="docs/assets/daily-report.png" alt="AlphaSift 日次リサーチレポート" width="88%">
      </a>
      <br><sub><b>印刷対応スタンドアロン日次レポート</b>（<code>alphasift daily-report --output-html</code>）— 引け後要約、適時開示チェック、20日ローソク足検出</sub>
    </td>
  </tr>
</table>

</details>

> [!IMPORTANT]
> 🧪 **250日 Walk-Forward 実証チェック（5,582銘柄・180営業日・`next_open` + HAC / BH-FDR）**：一般的なチャート9パターン（ボックス上抜け・赤三兵など）を先読みなし厳密検証したところ、**無条件の通過率は `0/9`**（全9種とも日次平均超過リターンがマイナス、BH-FDR すべて未達）となり、アウトオブサンプルの H1→H2 相場レジーム＋低上値抵抗（`<15%`）併用フィルタ後でも **8/9** はマイナスまたはシグナルゼロのままでした（`bottom_volume_yang` のみ `+1.92%`、`t=1.56` で有意水準未達）。[実証レポートを見る →](docs/pattern-regime-research.md)

---

## ✨ なぜ AlphaSift なのか

多くの AI 銘柄ツールは指定銘柄のチャット要約や都合の良い過去チャートに留まります。**AlphaSift は全市場発掘・適時開示リスク制御・対話型ローカル UI・公開事後検証を一つの透明な仕組みに統合しています：**

1. **API キー不要で 7市場スクリーニング ＋ `alphasift ui`**：中国 A株・米国・香港・日本・韓国・台湾・インドに対応し、12 の YAML 戦略と 8業種ハードキャップ分散を実行。`alphasift ui` でローカルブラウザ版スタジオを即起動できます。
2. **悪材料レッドライン制限＆公開 `T+N` 台帳**：LLM 再ランク有効時（Gemini / DeepSeek / SiliconFlow / Volcengine / Ollama 等に対応）は適時開示・ニュース・資金フローを注入し、重大な悪材料銘柄をコードレベルで **`llm_score <= 35` に制限**。選定結果は公開 [`track-record`](https://github.com/ZhuLinsen/alphasift/tree/track-record) ブランチへ記録し、`next_open`・ストップ高除外口径で `AI vs ルール` の純増αを検証します。
3. **Coding Agent ネイティブ連携＆無料定期実行**：GitHub Actions での無料毎日実行＆12チャネル通知（Plan A 保護内蔵）に加え、依存ゼロの STDIO **MCP Server**（`uvx alphasift mcp`）と [`SKILL.md`](SKILL.md) で **Antigravity・Claude Code・Cursor・Codex・OpenClaw** に即接続できます。

---

## ⚡ 30秒ゼロ摩擦スタート

### 1. Antigravity・Claude Code・Cursor・Codex・OpenClaw と連携（ネイティブ MCP）

**`uvx` による事前インストール不要の直結**（または `pip install alphasift` 後）で、`15` ツール + `4` リソース + `4` 種の定型リサーチプロンプト（`cn_post_close_audit`、`pattern_walk_forward_check`、`rules_vs_ai_attribution`、`global_market_screen`）を備えた読み取り専用 STDIO MCP サーバーを 5 行の JSON で利用できます（外部通知は送信しません）：

```json
{
  "mcpServers": {
    "alphasift": { "command": "uvx", "args": ["alphasift", "mcp"] }
  }
}
```

> *事前インストール不要の `uvx` 例です。`pip install alphasift` で導入済みの場合は `"command"` を `"alphasift"` に変更してください。Agent Skill は `npx skills add ZhuLinsen/alphasift` でも導入できます（[skills.sh](https://skills.sh/zhulinsen/alphasift) 掲載済み）。Codex（`mcp_servers` TOML）や OpenClaw（`mcp.servers`）の設定形式は [docs/ecosystem.md](docs/ecosystem.md) を参照してください。*

**接続後のプロンプト例：**
- *「AlphaSift で割安かつ適時開示の悪材料がない中国A株 `dual_low` 上位5銘柄を抽出し、業種分散と根拠を要約して」*
- *「`dual_low` と `quality_value` のファクター配分・リスク上限を比較して、レンジ相場向けの戦略を提案して」*
- *「`global_value` で日本株と香港株を `--no-llm` でスクリーニングし、セクター別に並べて」*

---

### 2. ローカル CLI・Web Workbench (`/ui`)・Docker

[PyPI (`alphasift`)](https://pypi.org/project/alphasift/)、[`v0.5.0` Release](https://github.com/ZhuLinsen/alphasift/releases/tag/v0.5.0) の wheel、またはリポジトリから開発インストールできます：

```bash
# 方法 A：PyPI からインストール（pip / uvx 対応）
pip install alphasift

# 方法 B：ソースコードからインストール
git clone https://github.com/ZhuLinsen/alphasift.git && cd alphasift
pip install -e .
```

**API キー不要で今すぐ実行：**
```bash
alphasift ui                                    # ワンクリック 7市場対話型スタジオを起動 (/ui)
alphasift quickstart                            # 30秒デモ
alphasift screen dual_low --no-llm              # 中国A株ルールスクリーニング
alphasift screen global_value --market jp --no-llm   # 日本株バリュー選定
alphasift serve --host 127.0.0.1 --port 8765    # ブラウザ自動起動なしで API/UI 起動
# または GHCR ビルド済みコンテナ / Docker Compose で同一ループバックポート起動：
docker run --rm -p 127.0.0.1:8765:8765 ghcr.io/zhulinsen/alphasift:latest
# docker compose up --build -d
```

**AI 再ランク・250日リプレイ・日次 HTML レポート：**
```bash
cp .env.example .env                            # GEMINI_API_KEY / DEEPSEEK_API_KEY / OPENAI_API_KEY を設定
alphasift pack build --days 250                 # replay / daily-report 前にローカル CN 日次パックを構築
alphasift screen dual_low --save-run
alphasift evaluate-strategies --window 5,10,20 --explain
alphasift daily-report --pack-dir ./data/pack/cn --output-html daily_report.html --push
```

<details>
<summary><strong>1分 LLM プロバイダ設定（DeepSeek・SiliconFlow・DashScope・Ollama 等）</strong></summary>

OpenAI 互換 `/chat/completions` に直接接続します（全テンプレートと `TradingAgents` / `OpenAlice` 連携手順は [docs/integrations.md](docs/integrations.md)）：

```env
# DeepSeek
OPENAI_API_KEY=sk-your-deepseek-key
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL=deepseek/deepseek-chat

# ローカル Ollama（完全オフライン）
# OPENAI_API_KEY=ollama
# LLM_BASE_URL=http://127.0.0.1:11434/v1
# LLM_MODEL=openai/qwen2.5:14b
```

</details>

---

### 3. GitHub Actions で無料定期実行＆Fork 保護

1. 右上の **Fork** をクリックし（あわせて **Star ⭐** で毎日の検証更新をフォロー）、Fork 先の **Actions** タブで **Enable workflows** を有効化します（GitHub は Fork の定期実行を既定で無効にします）。
2. *Settings -> Secrets and variables -> Actions -> Secrets* に `GEMINI_API_KEY`（任意）および `NOTIFY_URLS`（任意）を追加します。
3. **Plan A Fork Pages 保護**：Fork 先では重複サイト公開を防ぐため、Variables に `ALPHASIFT_ENABLE_PAGES=true` を設定しない限り GitHub Pages デプロイをスキップし、スクリーニングと通知のみ動作します。詳細は [docs/deployment.md](docs/deployment.md)。

> ⭐ **公開 `next_open` T+N 検証台帳やゼロキー MCP が役に立ったら**、右上の **Star** で毎日のスコア更新をフォローしてください。新戦略の提案や運用共有は [Discussions](https://github.com/ZhuLinsen/alphasift/discussions) へどうぞ。

---

## 📊 実証データ・比較・システムアーキテクチャ

| 比較軸 | 一般スクリーナー (`TradingView` 等) | 個別銘柄議論＆監視 (`TradingAgents` / `OpenAlice` / `go-stock`) | デスクトップ検証 (`OSkhQuant`) | **AlphaSift（上流ファネル＆公開台帳）** |
|---|---|---|---|---|
| **対象範囲** | 1市場ずつ手動絞り込み | 指定済み銘柄の深掘り・アラート | ローカル Python バックテスト | **7市場 `5,000+` 銘柄一次抽出 ＋ `alphasift ui`** |
| **再現性と分散** | ブラックボックス | プロンプト主導 | 自作スクリプト | **12 YAML 戦略 ＋ 8業種ハードキャップ（重複 24.9%→1.8%）** |
| **AI コスト＆制限** | なし | 全市場へ直接使うとトークン高負荷 | 開示リスクフィルタなし | **ゼロキー L1 抽出 ＋ 悪材料 `<= 35` コード制限** |
| **事後検証＆連携** | なし | 個別レポート / 執行フレームワーク | オフライン単発検証 | **公開 `next_open` T+5/10/20 台帳 ＋ 15ツール MCP/Skill** |

> 💡 **併用ワークフロー**：まず **AlphaSift** (`--no-llm`) で全市場から業種分散・悪材料なしの Top 5 を抽出し（[docs/integrations.md](docs/integrations.md)）、その銘柄だけを `TradingAgents` や `daily_stock_analysis` に渡して深掘り議論させるのが最も高効率です。

- **直交分散の実測改善**：中国 A株 10 戦略に 8業種ハードキャップ（`max_same_bucket: 1`）を導入した結果、250日パック3時点検証で戦略間の平均重複率は **8.0%–24.9% → 0.9%–1.8%**（最大 **100% → 20%**）、銀行集中度は **22%–31.1% → 4.0%–9.1%** へ低減しました。
- **250日 `next_open` 実証パターン検出**：`2026-02-27 .. 2026-11-20`（180 営業日・5,582 銘柄、対 CSI 300・同日全 A 等重、全 **9** パターン）において、`active` 昇格には `T+5 標本 >= 200`・往復 `25bp` 控除後の両ベンチマーク比プラス純超過・Bartlett Newey-West HAC `t >= 2.0`・BH-FDR `q <= 0.05`・前後半 (`H1/H2 >= 15d & >= 30`) 同符号プラスを全て満たす必要があります。現在、**`赤三兵押し目確認`**・**`赤三兵`** を含む全 9 パターンは **`experimental` 試験観測**（`0/9` 昇格）として純超過と検証統計量を開示しており、負期待値パターンは日次カード内で自動折りたたみ表示されます。

```
+-------------------------------------------------------------------+
|  7市場スナップショット連携  +  非公開日足パック (actions/cache)   |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|  L1 決定的スクリーニング: YAML ハードフィルタ & マルチファクター  |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|  L2 情報連動レッドライン AI + 上位12銘柄文脈 (悪材料 <= 35 上限)  |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|  リスク制御層 & 8業種ハードキャップ分散 (max_same_bucket: 1)      |
+----------------+--------------------------------+-----------------+
                 |                                |
                 v                                v
+---------------------------------+  +------------------------------+
|  L3 分析 (scorecard / DSA)      |  |  track-record 公開監査台帳   |
|  印刷対応 HTML & 12チャネル通知 |  |  next_open T+5/10/20 検証    |
+---------------------------------+  +------------------------------+
```

---

<details>
<summary><strong>内蔵 12 戦略一覧（A 株 10 戦略 + 米国/グローバル 2 戦略）</strong></summary>

| 戦略名 | 市場 | スタイル | 主な狙い |
|---|---|---|---|
| `dual_low` | `cn` | バリュー | 中型低 PE/PB（時価総額 `5B–60B CNY`）、業種上限 `1` |
| `blue_chip_income` | `cn` | 高配当 | 超大型・高流動性・高配当（`>= 50B CNY`） |
| `quality_value` | `cn` | GARP | 中型成長×適正バリュエーション×MA20 トレンド維持（`8B–120B CNY`） |
| `low_volatility_quality` | `cn` | 防御 | 20 日ボラティリティ＆ドローダウン制御（要日足） |
| `balanced_alpha` | `cn` | 多因子 | マルチファクター総合＋業種分散 |
| `momentum_quality` | `cn` | トレンド品質 | 60 日トレンド確認＋ファンダ基準 |
| `shrink_pullback` | `cn` | 押し目 | 上昇基調中の出来高縮小 MA20 押し目（要日足） |
| `capital_heat` | `cn` | モメンタム | 売買代金回転率・資金流入（過熱追随を除外） |
| `oversold_reversal` | `cn` | リバーサル | 短期売られ過ぎからの自律反発 |
| `volume_breakout` | `cn` | ブレイクアウト | 出来高伴う 20 日高値ブレイク |
| `global_value` | `us, hk, jp, kr, tw, in` | グローバル | 通貨中立の割安低 PE/PB スクリーニング |
| `us_momentum_quality` | `us` | 米国株 | 米国大型株 (`>= $2B`) モメンタム＋クオリティ |

</details>

<details>
<summary><strong>1行 <code>NOTIFY_URLS</code> 通知チャネル一覧（12種標準対応）＆ Atom RSS</strong></summary>

1つの変数 **`NOTIFY_URLS`** にカンマまたは改行区切りで URL を指定するだけでプロトコルを自動判定します（追加パッケージ不要、従来の個別変数も完全互換）：

```bash
NOTIFY_URLS="pushplus://TOKEN,sct://SENDKEY,bark://api.day.app/KEY,mailto://sender@qq.com:auth@qq.com?to=a@qq.com,https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=..."
```

| チャネル | 1行 `NOTIFY_URLS` 書式 | 個別環境変数 |
|---|---|---|
| **PushPlus** | `pushplus://TOKEN[/TOPIC]` | `PUSHPLUS_TOKEN`, `PUSHPLUS_TOPIC` |
| **ServerChan / ServerChan3** | `sct://SENDKEY` (`SCT...` / `sctp123t...`) | `SERVERCHAN_SENDKEY` |
| **Bark** | `bark://KEY` / `bark://host/KEY` | `BARK_URL` |
| **Email SMTP** | `mailto://user:pass@host[:port]?to=a,b` | `EMAIL_SENDER`, `EMAIL_PASSWORD`, `EMAIL_RECEIVERS` |
| **WeCom** | `wecom://KEY` / Webhook URL | `WECOM_WEBHOOK_URL` |
| **Feishu** | `feishu://TOKEN[#secret=SEC]` | `FEISHU_WEBHOOK_URL`, `FEISHU_WEBHOOK_SECRET` |
| **DingTalk** | `dingtalk://TOKEN[#secret=SEC]` | `DINGTALK_WEBHOOK_URL`, `DINGTALK_WEBHOOK_SECRET` |
| **Telegram** | `tgram://BOT_TOKEN/CHAT_ID` | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` |
| **Discord** | `discord://ID/TOKEN` / Webhook URL | `DISCORD_WEBHOOK_URL` |
| **Slack** | `slack://T.../B.../...` / Webhook URL | `SLACK_WEBHOOK_URL` |
| **ntfy** | `ntfy://topic` / `https://ntfy.sh/topic` | `NTFY_URL` |
| **Custom JSON / Apprise** | `custom://https://...` / Apprise スキーム | `CUSTOM_WEBHOOK_URL`, `CUSTOM_WEBHOOK_TOKEN` |

確認コマンド：`alphasift notify status` / `alphasift notify test --dry-run`。フッターで Atom 1.0 RSS [`site/feed.xml`](https://alphasift.zhulinsen.tech/site/feed.xml) も配信しています。

</details>

<details>
<summary><strong>対応市場・2026-11-20 サンプル出力・主な環境変数</strong></summary>

| 市場 | スナップショット＆日足ソース | 補足事項 |
|---|---|---|
| `cn` | `em_datacenter -> sina -> efinance -> akshare_em`（`tushare` トークンで最優先） | 全 A 株対応、業種補完、適時開示・テーマ連携 |
| `us, hk, jp, tw, in` | Yahoo Finance スクリーナー + `yfinance` | 大型・中型流動性フィルター、非公式エンドポイント |
| `kr` | Yahoo Finance + Naver Finance | Naver で PE/PB 補完（`ALPHASIFT_KR_VALUATION=0` で無効化） |

- **2026-11-20 `--no-llm` サンプル**：A株 `dual_low`（`601997`, `601117`, `600741`, `603799`, `601233`）、香港 `global_value`（`0267.HK`, `0001.HK`, `1339.HK`, `1398.HK`, `0358.HK`）、日本 `global_value`（`9501.T`, `5401.T`, `1605.T`, `9104.T`, `9022.T`）。
- **主な環境変数**：`LLM_MODEL`（既定 `gemini/gemini-3.8-flash`）、`LLM_FALLBACK_MODELS`（`gemini/gemini-4-hydrogen`）、`GEMINI_API_KEY` / `DEEPSEEK_API_KEY` / `OPENAI_API_KEY`、`LLM_CANDIDATE_CONTEXT_ENABLED=true`、`NOTIFY_URLS`、`ALPHASIFT_ENABLE_PAGES=true`、`DSA_API_URL`（[詳細](docs/configuration.md)）。

</details>

---

## 🔗 Quant Trio（関連プロジェクト）

| プロジェクト | 役割 | 連携フロー |
|---|---|---|
| **[AlphaEvo](https://github.com/ZhuLinsen/alphaevo)** | 進化的ファクター発掘 | AST/LLM でアルファ遺伝子を探索し AlphaSift YAML へ蒸留 |
| **[AlphaSift](https://github.com/ZhuLinsen/alphasift)** | **7市場ファネル＆検証台帳** | `5,000+` 銘柄から厳選候補を抽出し `T+5 / 10 / 20` を公開記録 |
| **[daily_stock_analysis](https://github.com/ZhuLinsen/daily_stock_analysis)** | L3 個別銘柄深掘り AI | `DSA_API_URL` / MCP 経由で厳選銘柄の適時開示・投資判断を自動化 |

構成の詳細は [docs/ecosystem.md](docs/ecosystem.md) をご覧ください。

---

<details>
<summary><strong>📈 Star History</strong></summary>

<p align="center">
  <a href="https://www.star-history.com/#ZhuLinsen/alphasift&Date">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=ZhuLinsen/alphasift&type=Date&theme=dark" />
      <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=ZhuLinsen/alphasift&type=Date" />
      <img alt="Star History Chart" src="https://api.star-history.com/svg?repos=ZhuLinsen/alphasift&type=Date" width="760" />
    </picture>
  </a>
</p>

</details>

## 免責事項・ドキュメント・ライセンス

> 本プロジェクトは学習・調査・エンジニアリング検証を目的としており、投資助言や売買推奨を行うものではありません。

[使い方](docs/usage.md) · [連携・モデル設定](docs/integrations.md) · [設定](docs/configuration.md) · [レジーム実証研究](docs/pattern-regime-research.md) · [エコシステム＆MCP](docs/ecosystem.md) · [デプロイガイド](docs/deployment.md) · [戦略ガイド](docs/strategy-guide.md) · [スコアリング](docs/scoring.md) · [出力スキーマ](docs/result-schema.md) · [リファレンス](docs/reference.md) · [コントリビュート](CONTRIBUTING.md) · [セキュリティ](SECURITY.md) · [変更履歴](docs/CHANGELOG.md) · [SKILL.md](SKILL.md)

[Apache License 2.0](LICENSE) の下で公開されています。

## コミュニティ

[LINUX DO](https://linux.do/) コミュニティのサポートに感謝します。
