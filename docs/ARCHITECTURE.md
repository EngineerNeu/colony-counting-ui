# アーキテクチャ

## 構成

ブラウザー → SvelteKit JSON API → Python子プロセス（JSON stdin/stdout）→ CPU ONNX Runtime / ReportLab。

| 入口・ファイル | 役割 |
| --- | --- |
| `src/routes/+page.svelte` | 計数・報告書の統合UI |
| `/registry` | 架空の病院・患者マスター |
| `/admin`、`/admin/model` | モデル登録画面・状態取得／登録API |
| `POST /api/count` | 原画像のAI計数 |
| `POST /reports/pdf` | 入力検証またはPDF作成 |
| `/reports` | トップへの307リダイレクト |
| `src/lib/server/python.js` | Pythonプロセス管理 |
| `web_bridge.py` | 処理種別の振り分け |
| `inference.py` | 固定モデルの前後処理・CPU推論 |
| `clinical_report.py` | 報告書検証・複数ページPDF |
| `model_admin.py`、`model_management.py` | ONNX検証・保存 |
| `src/lib/reports/fields.json` | UI・Pythonで共有する項目定義 |

追加のPython HTTPサーバーは使用しない。配布はadapter-node。旧単体PDF関数と評価関数はテスト資産として残るが、現行UIの帳票は `clinical_report.py` を使用する。

## 推論とプロセス制御

各Python処理は同時1件、120秒上限、stdout読取128 MiB上限。stderrはユーザーデータや内部パスをログに出さないため破棄し、エラーは一般化する。各推論でモデルを読み込む。セッション共有・水平スケーリングは未対応。

CPUExecutionProvider、conf=0.35 / iou=0.45 / imgsz=640 / max_det=1500を固定。letterbox pad=114、bilinear、BGR→RGB、float32 /255、xywh→xyxy、単一クラスのスコア、confidence filtering、NMS、元画像座標への復元を維持する。推論前に原画像を表示用サイズへ縮小しない。表示オーバーレイだけ長辺1600 px以内のJPEGとし、PDF用原画像はEXIF方向を反映して再エンコードする。

## 解析結果とPDF

計数APIは原画像・検出画像のSHA-256と候補数・解析条件にHMAC署名したreceiptを返す。PDF APIは全プレートの画像・値とreceiptの一致を検証する。ブラウザーではプレートオブジェクト単位のWeakMapにreceiptを保持する。

キーは単一Nodeプロセスのメモリ内だけに存在し、再起動で変わる。JSON取り込みでは解析記録を解除し、再計数を要求する。receiptは医療上の電子署名・認証・精度保証ではない。確認後計数と検査者情報は別の入力検証を通す。

PDFはReportLab Platypusと日本語CIDフォントを使用し、長文の折返し・改ページ、画像比較、全ページの研究用フッターに対応する。データスキーマはversion 1.0、帳票デザインはCULTURE NOTE 2.0。入力のスナップショットと比較し、古いプレビュー・ダウンロードリンクを抑止する。

## データと境界

- 計数APIはJSON最大8 MiB、内部画像5 MiB以下。報告書APIはJSON全体20 MiB。モデルAPIは生バイナリ20 MiB。
- POSTは同一Originを要求する。認証・ユーザー分離の代わりではなく、信頼できるローカル用途に限定する。
- 報告書と画像はメモリ内処理。レスポンスはno-store。ユーザー画像・ONNX・個人情報をログやテストfixtureへ含めない。
- マスターは同一OriginのlocalStorage `colony-demo-registry-v1`。病院1組・患者最大100件。storageイベント、focus、再読込、PDF生成前に同期する。
- 病院・患者変更で確認後計数・確認者・承認者・PDFを解除する。JSON取り込みでは患者を再選択し、登録マスターは更新しない。
- 画像の形式・シグネチャ・寸法をブラウザーとPythonで検証する。Blob URLは更新・破棄時に解放する。

## モデル登録

固定ファイル名・由来確認・容量を検査し、CPU形式検証にはメモリ内bytesを使用する。成功後のみ同じ保存先ディレクトリの一時ファイルへ書き、fsync・os.replaceで置換する。通常失敗では既存モデルを保持する。タイムアウトと置換が重なった場合は状態再取得で確認する。形状や名前だけでモデルの由来は保証できない。

Dockerにはソース・依存だけを同梱し、ONNXはボリュームから読む。[セットアップ詳細](SETUP.md)を参照。
