# Meowa Game Assets Skill

[English](README.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · **日本語** · [Tiếng Việt](README.vi.md)

あらゆるゲームエンジンで使える標準アセットを生成する**フルスタックのゲーム開発アセットツールキット**です。**Godot**向けの専用サポート（マップ・タイルセット、エフェクト書き出し、統合ワークフロー）を備えています。**ゲーム企画・設計**、**ドット絵・高解像度イラスト**、**キャラクターデザイン**、**フレームアニメ・Spine 2D・Live2D**、**UI**、**マップ・タイルセット・テクスチャ**、**エフェクト（VFX）**、**効果音（SE）・BGM・ボイス**、**補助アセットツール**まで幅広くカバーし、なかでも**ドット絵、キャラクターデザイン、フレームアニメ**に定評があります。

- **無料の内蔵ツール＆制作ガイド（アカウント不要・API Key不要）：** プロシージャルなエフェクト工房（`vfx/`、Godot 4エクスポート対応）、コード合成による405種のゲーム効果音（`sfx/`）、不定形パーツ分割、90種パレットのドット絵色替え、ローカル法線マップ生成、オフラインマッププレビュー（`scripts/`）、自己完結型の**Live2Dハイブリッドレイヤー＆ソフトボディ物理ツールキット**（`tutorials/live2d/`、オフラインインタラクティブプレビュー・レイヤー付きPSD書き出し・ポータブルZIP書き出し対応）、さらに英語版の**実戦向けゲーム制作ワークフロー集**（`tutorials/`：ドット絵ゲーム指針、キャラデザ、フレームアニメ＆後処理、高解像度からのドット絵化、レイヤー分け、マップ仕上げ、エンジン統合）を同梱しています。
- **クラウドAIGC＆企画（`/api/v2` CLI `meowa.py`）：** [meowa.ai](https://meowa.ai)でアカウント登録（**新規登録で無料お試しクレジット付き**）し、[Meowa API Keys](https://meowa.ai/#/api-keys)でAPI Keyを作成してください。無料の内蔵ツールとガイドのみを使う場合、登録は不要です。

## ディレクトリ構成

```text
skills/game-assets/
├── SKILL.md                       # エントリポイント：機能概要、構成マップ、事前チェック＆ルーティング
├── meowa.py                       # 統合/api/v2 CLI（クレジット消費なしの `check` 事前チェック含む）
├── api/                           # モジュール化された/api/v2ハンドラー＆堅牢なダウンロード／クライアント層
├── references/                    # API・ツール個別マニュアル（クラウド利用時はcapability-routing.mdとmodel-guide.mdから）
├── tutorials/                     # 英語のエンドツーエンド制作ワークフロー＆キット（入口はtutorials/README.md）
├── scripts/                       # 無料オフラインPythonツール（アカウント不要）：split-components、palette-remap、normal-map、map-preview、reskin-strips
├── vfx/                           # 無料オフラインエフェクト工房（Node.js 18+、npm install不要、Godot 4書き出し対応）
├── sfx/                           # 無料オフライン効果音工房（405種の合成効果音、Node.js 18+、npm install不要）
├── assets/                        # 同梱静的データ（ゲーム用パレット90種、マップ配置デモ）
├── agents/openai.yaml             # エージェントインターフェース定義
├── web_parameter_contract.json    # Web <-> V2 <-> CLIパラメータ整合コントラクト
└── release.json                   # 全ファイルSHA-256整合性マニフェスト（artifact_policy_version: 2）
```

### コンテキスト予算とメンテナンス

エージェントは[SKILL.md](skills/game-assets/SKILL.md)の非`.md`コンテキスト予算ルールに従います（同梱スクリプトやランタイムはCLIから実行し、HTMLデモはブラウザで開く。ガイドから明示された小さなスキーマやデバッグ時のみソースを参照）。`skills/game-assets/`配下は英語で一元管理しています。ワークフロー追加・翻訳・リリース手順は[CONTRIBUTING.md](CONTRIBUTING.md)と[GLOSSARY.md](GLOSSARY.md)を参照してください。

## インストールと更新

```bash
git clone https://github.com/Meowa-AI/meowa-skills.git
cd meowa-skills

mkdir -p "${CODEX_HOME:-$HOME/.codex}/skills/game-assets"
cp -R skills/game-assets/. "${CODEX_HOME:-$HOME/.codex}/skills/game-assets/"
```

**依存関係（使う機能のみインストール）：**

- **クラウドAIGC CLI（`meowa.py`）：** Python 3 + `python3 -m pip install requests Pillow`
- **無料Pythonツール（`scripts/`）：** `split-components.py`、`palette-remap.py`、`map-preview.py`は**Python 3標準ライブラリのみ**（追加インストール不要）。`normal-map.py`は`numpy`、`scipy`、`Pillow`が必要
- **無料オフラインのエフェクト／効果音工房（`vfx/`、`sfx/`）：** 任意の**Node.js 18+**のみ（バンドル済みJSエンジン同梱、**`npm install`不要**）

既存インストールを更新する際は、`skills/game-assets/`ディレクトリ全体をクリーンに差し替えてください（単一ファイルの上書きや旧フォルダへの上乗せは不要な旧ファイルが残る原因になります。`.env`はスキルフォルダ外に配置してください）：

```bash
git pull --ff-only
DEST="${CODEX_HOME:-$HOME/.codex}/skills/game-assets"
rm -rf "$DEST" && cp -R skills/game-assets "$DEST"
python3 "$DEST/meowa.py" check
```

## 認証と事前チェック

クラウドAIGCを使う場合は、[meowa.ai](https://meowa.ai)で登録（**無料お試しクレジット付き**）し、[Meowa API Keys](https://meowa.ai/#/api-keys)でAPI Keyを発行します：

```bash
export MEOWA_API_KEY="ma_live_xxxxxxxxxxxxxxxxxxxx"
# （MEOWART_API_KEYも利用可能）
```

またはGit無視対象の`.env`ファイルに`MEOWA_API_KEY="ma_live_..."`を記述してください。チャット欄への貼り付けやコマンドライン引数での直接指定は避けてください。（`scripts/`、`vfx/`、`sfx/`の無料ローカルツールのみ使う場合はスキップできます。）

クレジット消費なしの事前チェックを実行し、依存関係・パッケージ整合性・API到達性・スキルバージョンの鮮度・API Keyの有効性を確認します：

```bash
# クラウドAIGC環境チェック
python3 skills/game-assets/meowa.py check

# 無料ローカルツール専用チェック（アカウント不要・オフライン）
python3 skills/game-assets/meowa.py check --offline
```

## クイックスタート

```bash
# 無料オフラインツール（API Key不要）
node skills/game-assets/sfx/cli.mjs render pf_coin --out ./outputs/coin.wav
node skills/game-assets/vfx/cli.cjs render ice/frost-nova --out ./outputs/frost --godot

# /api/v2経由のクラウドAIGC
python3 skills/game-assets/meowa.py check
python3 skills/game-assets/meowa.py pricing
python3 skills/game-assets/meowa.py pixel templates

python3 skills/game-assets/meowa.py pixel template-generate \
  --template <preset_id> \
  --prompt "A readable pixel-art forest potion icon" \
  --aspect-ratio 1:1 \
  --output-dir ./outputs/forest-potion
```

完了したジョブは、検証済みの最終成果物とサニタイズ済みマニフェスト`final_outputs.json`のみを`--output-dir`配下に保存します。ランナーは非HTTPSダウンロードを拒否し、クロスオリジンリダイレクト時に認証情報を除去し、書き込み前に`Content-Type`を検証します。生のレスポンスや署名付きURLは保存しません。

[ドット絵キャラクターの着せ替えテンプレートを作成する](skills/game-assets/tutorials/frame-animation/custom-reskin-templates.md)。未整理の素材をエージェントに渡すと、動作と向きごとにフレームを横一列に並べて名前を付け、視点と方向数を設定します。素材の整理にはローカルで `reskin-strips.py` と Pillow を使います。利用できる公開済みテンプレートは `python3 skills/game-assets/meowa.py pixel reskin-templates --custom` で確認できます。

[承認した Meowa のフレームアニメをテンプレートにする](skills/game-assets/tutorials/frame-animation/animation-to-template.md)。動作と向きごとに使いたいバージョンを選べます。エージェントが複数の向きを含むアニメを分割し、選んだ動作だけでほかのキャラクターの着せ替えに使えるテンプレートを作成します。

## オフライン検証テスト

```bash
python3 -m pytest -q tests/
```

事前チェック、ディレクトリ役割、ルーティング、運用ルールの詳細は[SKILL.md](skills/game-assets/SKILL.md)をご覧ください。[MITライセンス](LICENSE)の下で提供されています。
