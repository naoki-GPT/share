# YouTube Researcher

キーワードでYouTube動画を検索し、メタデータ・字幕をGoogle スプレッドシートに出力するツール。

## 取得できるデータ

| カラム | 内容 |
|--------|------|
| 投稿日時 | 動画の公開日時 |
| サムネイル | サムネイル画像（スプレッドシート内に表示） |
| タイトル | 動画タイトル |
| チャンネル名 | チャンネル名 |
| 登録者数 | チャンネル登録者数 |
| 再生回数 | 動画の再生回数 |
| 高評価数 | 高評価の数 |
| コメント数 | コメントの数 |
| エンゲージメント率 | (高評価+コメント)/再生回数 × 100 |
| 文字起こし | 動画の字幕全文（長い場合は複数列に分割） |
| 動画時間 | 動画の長さ |
| タグ | 設定されているタグ |
| 説明文 | 動画の説明欄 |
| 動画URL | YouTubeのURL |

---

## セットアップ手順

### 1. 依存パッケージのインストール

```bash
pip install -r requirements.txt
```

---

### 2. Google Cloud プロジェクトの作成

1. [Google Cloud Console](https://console.cloud.google.com/) にアクセス
2. 左上の「プロジェクトを選択」→「新しいプロジェクト」をクリック
3. プロジェクト名を入力（例: `youtube-researcher`）→「作成」

---

### 3. YouTube Data API の有効化とAPIキー取得

#### 3-1. APIを有効化

1. 左メニュー「APIとサービス」→「ライブラリ」
2. 検索欄に「YouTube Data API v3」と入力
3. 「YouTube Data API v3」をクリック
4. 「有効にする」ボタンをクリック

#### 3-2. APIキーを作成

1. 左メニュー「APIとサービス」→「認証情報」
2. 上部の「+ 認証情報を作成」→「APIキー」をクリック
3. APIキーが生成される → **コピーして控えておく**
4. （推奨）「キーを制限」をクリック → 「APIの制限」で「YouTube Data API v3」のみ選択 → 保存

---

### 4. Google Sheets API の有効化

1. 左メニュー「APIとサービス」→「ライブラリ」
2. 検索欄に「Google Sheets API」と入力
3. 「Google Sheets API」をクリック
4. 「有効にする」ボタンをクリック

---

### 5. サービスアカウントの作成（スプレッドシート書き込み用）

#### 5-1. サービスアカウント作成

1. 左メニュー「IAMと管理」→「サービスアカウント」
2. 上部の「+ サービスアカウントを作成」をクリック
3. サービスアカウント名を入力（例: `sheets-writer`）
4. 「作成して続行」をクリック
5. 権限の設定 → **省略してOK** →「続行」
6. アクセス権の設定 → **省略してOK** →「完了」

#### 5-2. JSON鍵ファイルをダウンロード

1. 作成したサービスアカウントの行をクリック
2. 「鍵」タブをクリック
3. 「鍵を追加」→「新しい鍵を作成」
4. 「JSON」を選択 →「作成」
5. JSONファイルが自動ダウンロードされる
6. **このファイルを `youtube-researcher` フォルダ内に移動**

---

### 6. .env ファイルの設定

`youtube-researcher` フォルダ内の `.env` ファイルを開き、以下を設定:

```
YOUTUBE_API_KEY=ここにステップ3で取得したAPIキーを貼り付け
GOOGLE_SHEETS_CREDENTIALS_PATH=ここにJSONファイルのパスを入力
```

**例（Windows）:**
```
YOUTUBE_API_KEY=AIzaSyBxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
GOOGLE_SHEETS_CREDENTIALS_PATH=C:\Users\yourname\youtube-researcher\your-project-xxxxx.json
```

**例（Mac/Linux）:**
```
YOUTUBE_API_KEY=AIzaSyBxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
GOOGLE_SHEETS_CREDENTIALS_PATH=/Users/yourname/youtube-researcher/your-project-xxxxx.json
```

---

### 7. スプレッドシートの準備

#### 7-1. スプレッドシートを作成

1. [Google Sheets](https://sheets.google.com/) にアクセス
2. 「空白」をクリックして新しいスプレッドシートを作成
3. URLからスプレッドシートIDをコピー
   - URL例: `https://docs.google.com/spreadsheets/d/【このIDをコピー】/edit`

#### 7-2. サービスアカウントと共有

1. スプレッドシート右上の「共有」ボタンをクリック
2. ダウンロードしたJSONファイルを開き、`client_email` の値をコピー
   - 例: `sheets-writer@your-project.iam.gserviceaccount.com`
3. このメールアドレスを「ユーザーを追加」欄に貼り付け
4. 権限を「編集者」に設定
5. 「送信」をクリック（通知は送信されません）

---

## 使い方

### 基本コマンド

```bash
python youtube_researcher.py --keyword "検索キーワード" --max-results 100 --sheet-id "スプレッドシートID"
```

### オプション一覧

| オプション | 説明 | デフォルト |
|-----------|------|-----------|
| `--keyword` | 検索キーワード（必須） | - |
| `--max-results` | 取得件数（最大） | 100 |
| `--sheet-id` | 出力先スプレッドシートID（必須） | - |
| `--sheet-name` | シート名 | "YouTube Research" |
| `--order` | 並び順（relevance/date/viewCount） | relevance |
| `--published-after` | この日時以降のみ（ISO形式） | なし |
| `--filter-title` | タイトルにキーワード含む動画のみ | false |

### 使用例

```bash
# 「副業」で検索、上位50件を取得
python youtube_researcher.py --keyword "副業" --max-results 50 --sheet-id "1Jqx5j..."

# 再生回数順で検索
python youtube_researcher.py --keyword "投資" --max-results 100 --order viewCount --sheet-id "1Jqx5j..."

# 2025年以降の動画のみ
python youtube_researcher.py --keyword "AI" --published-after "2025-01-01T00:00:00Z" --sheet-id "1Jqx5j..."
```

---

## API利用制限について

YouTube Data APIには1日あたりの無料枠（10,000単位）があります。

| 操作 | 消費単位 |
|------|---------|
| 動画検索（50件） | 100 |
| 動画詳細取得（50件） | 1 |
| チャンネル情報取得（50件） | 1 |

**100件取得の目安: 約300単位** → 1日30回以上実行可能

---

## トラブルシューティング

### 「YOUTUBE_API_KEY not set」エラー
→ `.env` ファイルに `YOUTUBE_API_KEY` が設定されているか確認

### 「Google Sheets API has not been used」エラー
→ Google Cloud ConsoleでGoogle Sheets APIを有効化する

### 「PermissionError」（スプレッドシート）
→ スプレッドシートをサービスアカウントのメールアドレスと共有しているか確認

### 字幕が取得できない
- 字幕がない動画は空欄になります
- 短時間に大量リクエストするとIPブロックされることがあります（数時間待てば解除）

---

## ファイル構成

```
youtube-researcher/
├── README.md              # このファイル
├── SKILL.md               # Claude Code用の指示
├── requirements.txt       # 依存パッケージ
├── youtube_researcher.py  # メインスクリプト
├── .env                   # 環境変数（※要設定）
└── *.json                 # サービスアカウント鍵（※要配置）
```
