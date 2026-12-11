# Shorts Factory — 雑学ショート自動生成

毎朝 5:17（日本時間）に GitHub Actions が自動で動き、雑学ショート動画（縦型 1080×1920）を作ります。

1. Gemini が Google 検索で調べて雑学の台本を書き、Claude が Web 検索で事実を校閲・修正する（過去のテーマとは重複しない）
2. VOICEVOX（ずんだもん）でナレーションを作る
3. 写真・動画を Pexels / Pixabay から探し、見つからなければ Gemini で AI 画像を作り、それも無理なら図解にする
4. 字幕・図解・BGM・効果音を合成して MP4 にする
5. **Releases** に動画とコピペ用のタイトル・概要欄・タグを置く
6. YouTube に **非公開** で自動アップロード（設定手順: `docs/youtube_setup.md`）→ YouTube Studio で公開に切り替え

## 毎日の使い方

リポジトリの **Releases** を開き、その日の mp4 をダウンロードします。
ノートにあるタイトル・概要欄をコピーして、YouTube アプリから投稿してください。

- **今すぐ作る**：Actions → `daily-shorts` → `Run workflow`（本数も指定できます）
- **台本AIの比較**：`Run workflow` で「比較モード」にチェックすると、同じお題を Claude と Gemini の両方で台本化して2本ずつ作ります
- **台本AIの切り替え**：`config.json` の `script_writer` を `gemini+claude`（標準：Gemini が執筆→Claude が校閲）/ `claude` / `gemini` に（Claude を使わない構成は下の「Gemini だけで動かす」）
- **自動チェック**：毎回、Claude が完成動画のコマと台本を見て問題点を洗い出し、Releases のノートに載せます
- **サムネイル**：毎回 `〜.thumb.png`（AI画像＋キャッチコピー）を Releases に置きます。動画の最初の0.5秒も同じ画面なので、アプリの「カバー」で選べます
- **読み間違い対策**：VOICEVOX の実際の読みを Claude が確認し、誤読は `dictionary.json`（辞書）に登録します。手で追記もできます
- **自分で書いた台本を優先する**：`scripts/queue/` に JSON を置くと、次の回で使われます
- **使い終わった台本**：`scripts/archive/` に、作成済みテーマは `history.json` に残ります

## カット済み動画に図解を入れる（Premiere Pro 用）

自分でカットした動画に、話の内容に合わせた図解だけを重ねます。カット・声・BGM・字幕には手を付けません。
図解のデザインは毎日のショートと同じです。

1. **文字起こし**：`python transcribe.py 動画.mp4 transcript.json`（`pip install faster-whisper` が必要）
2. **図解の位置を決める**：文字起こしをもとに `placements.json` を作る（Claude に「この文字起こしで図解の位置を決めて」と頼めます）
3. **作る**：`python overlay.py 動画.mp4 placements.json -o 出力フォルダ`
4. **Premiere で開く**：元の動画を出力フォルダに入れ、「ファイル → 読み込み」で `timeline.xml` を開く
   （V1 = 元の動画、V2 = 図解、図解の頭にマーカー。オフラインになったら「メディアをリンク」）

出力：`graphics/*.mov`（背景が透明な図解。QuickTime Animation）、`timeline.xml`、確認用の `preview.mp4`

**自分のシーケンスに自動で置く**：Premiere Pro 用パネル `premiere_plugin/`（「図解を配置」）を入れると、開いているシーケンスの空きトラックに図解を自動で並べられます（出力の `premiere_items.json` を使用）。入れ方は `premiere_plugin/README.md`。

`placements.json` の書き方：

```json
{
 "name": "シーケンス名",
 "video_name": "元の動画のファイル名.mp4",
 "theme": {"accent": "#ff9f43"},
 "region": {"cy": 1250, "max_w": 920, "max_h": 620},
 "items": [
  {"start": 0.2, "end": 3.7, "say": "その時話している言葉（マーカーに入る）",
   "visual": {"type": "compare", "relation": "vs", "delays": [0.0, 1.25],
     "items": [{"label": "学校では", "emoji": "🏫", "value": "良い子", "color": "#2563eb"},
               {"label": "家では", "emoji": "🏠", "value": "大荒れ", "color": "#dc2626"}]}}
 ]
}
```

- `type` は `text` / `number` / `compare` / `list` / `pie` / `quiz` / `illustration`（中身は台本の `visual` と同じ）
- `text` と `number` は、イラスト・メインテロップ・サブテロップの間隔がすべて同じになるように並べます（`gap` で間隔を変更）
- `title_vs`：冒頭タイトル用。クリーム色のカードに、手描き風の学校と家のイラストと丸文字で「A では○○ でも B では××」と質問を出します
  （`{"type": "title_vs", "delays": [0, 1.3], "question_at": 2.5, "left": {"label": "学校では", "word": "良い子"},
  "right": {"label": "家では", "word": "大荒れ"}, "connector": "でも", "question": "これって何でしょう？"}`。
  左右は `face`（顔の絵文字）、`fx`（`sparkle` キラキラ / `sweat` 汗・小刻みに震える / `storm` 揺れ・稲妻）、`place`（`school` / `house`）を変えられ、
  `"connector": "→"` で矢印、`"question": null` で質問なし）
- `warm_list`：タイトルと同じカードの箇条書き。`title`（見出し）、`items`（`emoji`・`text`）、`delays`（各行が出る秒数）
- `warm_text`：タイトルと同じカードのテロップ。`emoji`（丸の中のイラスト）、`text`（改行可、`[ ]` は赤＋黄色マーカー）、`sub`（緑のボタン）。間隔はすべて同じ
- `warm_number`：タイトルと同じカードの数字。`label`、`value`、`unit`、`delay`（数字が出る秒数。それまでは「？」）
- `title_vs` に `"anim": "simple"` を付けると、揺れ・点滅なしの、ポンと出るだけの動きになります
- `delays`（compare・list）：各パーツが出る秒数（図解の頭から）。話すタイミングに合わせる。number は `delay`
- `region.cy`：図解の中心の高さ（1920 の中で）。顔にかからない位置に。図解ごとに `region` を書けば個別に変えられる
- `codec`：`animation`（標準）か `prores4444`
- 1 つだけ直したら `--only 2` で、その図解だけ作り直せる
- `--media-root C:/Users/…/出力フォルダ` を付けると、XML のファイルの場所を絶対パスで書きます（リンクし直しが不要になる）

## Gemini だけで動かす（Claude を使わない構成）

標準の構成（Gemini が執筆→Claude が校閲・チェック）はそのまま残っています。
Claude の費用をかけたくないときは、校閲・読み間違いチェック・画像チェック・完成動画の自動チェックも Gemini に任せる構成に切り替えられます。
この構成で必要なキーは `GEMINI_API_KEY` だけです（`ANTHROPIC_API_KEY` は不要）。

| 切り替え方 | 範囲 |
|---|---|
| Actions → `daily-shorts` → `Run workflow` の「使う AI」で `gemini` を選ぶ | その回だけ |
| Settings → Secrets and variables → Actions → **Variables** に `AI_BACKEND` = `gemini` を追加 | 毎朝の自動実行も含めてずっと |
| `config.json` の `ai_backend` を `gemini` に変更 | ずっと（`claude` に戻せば元どおり） |
| 手元で `python daily.py --backend gemini` | その回だけ |

- 校閲には一番新しい Gemini の **Pro** モデルを使います（`config.json` の `gemini.check_model` で変更可）。Pro が使えない・回数制限に達したときは Flash で校閲します。
- 比較モードは Claude が必要なので、Gemini だけの構成では無視されます。
- 無料枠は回数制限が厳しいので、Google AI Pro などに付いている毎月の Google Cloud クレジットを有効にして、有料枠の API キーにしておくのがおすすめです。
- Releases のノートには「Gemini 校閲メモ」と表示されます。費用は Google AI Studio の使用状況で確認してください。

## 3D アニメ風の映像にする

写真の代わりに、すべての場面を Gemini が描く「3D アニメ風」の画像にできます。毎回同じオリジナルのマスコット
（小さなドラゴン）が登場して、ナレーションの内容を演じます。画像はゆっくりズーム・移動して動きを付けます。
標準（写真中心）の作り方はそのまま残っています。

| 切り替え方 | 範囲 |
|---|---|
| Actions → `daily-shorts` → `Run workflow` の「映像スタイル」で `3d_anime` を選ぶ | その回だけ |
| Settings → Secrets and variables → Actions → **Variables** に `VISUAL_STYLE` = `3d_anime` を追加 | 毎朝の自動実行も含めてずっと |
| `config.json` の `visual_style.mode` を `3d_anime` に変更 | ずっと（`standard` に戻せば元どおり） |

- 必要なキーは `GEMINI_API_KEY` です（AI 画像を作るため）。
- 最初の回にマスコットの見本画像を作り、`assets/characters/mascot_3d.png` として保存します（自動でリポジトリに保存）。
  以降はこの画像を毎回 Gemini に見せるので、同じキャラクターが出ます。
- キャラクターを変えたいときは、`config.json` の `visual_style.character`（英語の説明）を書き換えて
  `mascot_3d.png` を消すか、好きな画像で `mascot_3d.png` を置き換えてください。
- AI 画像の枚数が増えるので（1本あたり場面数＋サムネイル分）、標準より Gemini の利用料が増えます。

## 初期設定：APIキー（Settings → Secrets and variables → Actions → New repository secret）

| Secret 名 | 用途 | 取得先 | 必須 |
|---|---|---|---|
| `ANTHROPIC_API_KEY` | 台本の校閲・各種チェック（Claude） | https://console.anthropic.com/ （支払い方法の登録が必要） | 標準構成で必須（Gemini だけの構成では不要） |
| `PEXELS_API_KEY` | 写真・動画素材（無料） | https://www.pexels.com/api/ | 推奨 |
| `PIXABAY_API_KEY` | 写真・動画素材（無料） | https://pixabay.com/api/docs/ （ログイン後に表示） | 推奨 |
| `GEMINI_API_KEY` | AI 画像生成・Gemini 台本（Gemini だけの構成では全部） | https://aistudio.google.com/apikey | 推奨（Gemini だけの構成では必須） |
| `GOOGLE_TTS_API_KEY` | Google の声を使う場合のみ | Google Cloud コンソール | 任意 |

キーが無い機能は自動で飛ばします（例：素材のキーが無ければ図解で代用）。

## 設定（config.json）

- `tts.backend`：`voicevox`（標準）/ `google` / `openjtalk`
- `tts.voicevox.speaker`：声の番号（3=ずんだもん、2=四国めたん、8=春日部つむぎ など）。変えたら `credit` も合わせて変更
- `daily.count`：1日に作る本数
- `outro`：最後に必ず付くフォロー呼びかけの場面
- `bgm/` に mp3 を置くと、BGM をランダムに使用（無ければ自動作曲）

VOICEVOX を使った動画は、概要欄にクレジット（例「VOICEVOX:ずんだもん」）が自動で入ります。
規約に必要な表記なので消さないでください。

## 手元で動かす場合

```bash
pip install -r requirements.txt      # ffmpeg, Noto CJK / Noto Color Emoji フォントも必要
python make.py scripts/queue/001_octopus.json --tts openjtalk
python daily.py                       # 毎日の処理を1回実行
```

## 台本 JSON の書き方

```jsonc
{
  "title": "画面上部の見出し（[ ]で強調）",
  "youtube_title": "投稿タイトル #shorts", "description": "概要欄", "tags": ["雑学"],
  "theme": { "bg": ["#0f2027", "#2c5364"], "accent": "#ffd600" },
  "pronunciations": { "3分の2": "さんぶんのに" },
  "scenes": [ { "narration": "読み上げ文（[ ]は字幕で強調）", "visual": { "type": "number", "value": 3, "unit": "つ", "label": "心臓の数" } } ]
}
```

visual の種類：`photo` / `video`（query, ai_prompt, fallback）、`ai`、`illustration`（emoji, text）、`number`（value, unit, label）、
`compare`（items: label, value, color, note）、`list`（items: emoji, text）、`pie`（segments: label, value, color / center）、`text`（text, emoji）。
