# local parliament

Tooling to collect transcripts of Japanese prefectural assembly (都道府県議会) proceedings
into a corpus for research.

## Setup

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync
```

## Usage

```bash
uv run pt sites                       # list configured assembly sites
uv run pt scrape tokyo --limit 5      # collect into data/<prefecture>.jsonl
uv run pt stats data/東京都.jsonl      # summarise a collected corpus
uv run pt export data/東京都.jsonl     # rewrite the corpus as CSV
```

### Adding a prefecture

Sites are configuration, not code. Copy the template and fill in the selectors:

```bash
cp src/prefectural_transcripts/sites/_example.toml \
   src/prefectural_transcripts/sites/tokyo.toml
```

`pt inspect` fetches a page (through the cache) so you can work out selectors
against the real markup:

```bash
uv run pt inspect 'https://…/search?year=2025'
uv run pt inspect 'https://…/search?year=2025' --selector 'table.result tr'
```

Then check the result on a single meeting before running the full crawl:

```bash
uv run pt scrape tokyo --limit 1
```

## Output

One JSONL file per prefecture, one meeting per line — see `Meeting` in
`src/prefectural_transcripts/models.py`. Re-running a scrape resumes: meetings
already in the file are skipped, and every fetched page is cached under `cache/`,
so tuning selectors costs no extra requests.

### CSV

JSONL is the canonical store, but a flat table is easier for most analysis, so
the same records can be written as CSV — **one row per speech**, with the
meeting-level fields (date, session, committee, title, url) repeated on each row:

```bash
uv run pt scrape tokyo --csv          # writes data/東京都.jsonl and data/東京都.csv
uv run pt export data/東京都.jsonl     # or rebuild the CSV from the JSONL later
```

Columns: `prefecture, date, session, committee, title, url, speech_order,
speaker, role, text, retrieved_at, source_html_sha256`. Files are utf-8-sig so
Excel opens Japanese text correctly; a meeting that yielded no speeches still
gets one row, with the speech columns blank, rather than vanishing from the table.

`--csv` on a resumed run only appends the meetings fetched by that run — use
`pt export` to rebuild the whole table from the JSONL.

## Crawling politely

These are small public-sector servers publishing public records. Defaults are
deliberately conservative — 2 seconds between requests to a host, `robots.txt`
and `Crawl-delay` respected, all responses cached. Set a real contact address so
site operators can reach you:

```bash
export PT_CONTACT="you@university.example.ac.jp"
```

Other knobs: `PT_MIN_INTERVAL`, `PT_TIMEOUT`, `PT_MAX_RETRIES`, `PT_DATA_ROOT`.

## Development

```bash
uv run pytest          # tests (all offline)
uv run ruff check .
uv run ruff format .
uv run mypy
```

## 手動ダウンロード補助（Linux・macOS）

DB-Search の「本文」を1会議日・1号ずつ保存する場合に使えます。山梨県形式の
発言番号付きテキストが対象です。ブラウザ操作や通信は行いません。

```bash
uv run pt assist 山梨県
```

1. 表示された保存先（標準は `manual/assist/山梨県/inbox/`）をブラウザで指定します。
   自治体名はコマンドで指定した値を使います。別の自治体の資料は混ぜないでください。
2. まず1件の本文を手動で .txt として保存し、発言数・氏名・本文を原本と照合します。
   PDF、HTML、ZIP は対象外です。保存中に長く停止する場合は別のフォルダで
   ダウンロードを完了してから移してください。
3. Ctrl+C で終了します。保存済みのファイルだけ確認する場合は
   `uv run pt assist 山梨県 --once` を使います。標準では3秒間隔でサイズと更新日時が
   変わらないファイルを処理します。間隔は `--interval 10` のように変更できます。

自治体別フォルダ内の `archive/` に採用した原本を日付と内容のハッシュで保存し、
`output/` に自治体別の JSONL と CSV を出力します。元のファイルは変更しません。
再起動時は archive から出力を再生成するため、output の編集は失われます。
既存の data/ には追加しません。別の作業場所を使う場合は `--root` で専用の
ディレクトリを指定してください。

同日・同名の会議は最初の1件だけ採用し、内容が異なる場合は「要確認」と表示します。
発言番号の欠落、本文以外、解析失敗も取り込みません。話者不明は件数を表示して
取り込みます。末尾の欠落や会議日全体の未取得は検出できないため、公開一覧と照合してください。
