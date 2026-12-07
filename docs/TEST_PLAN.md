# テストと検証状況

## 開発用の確認

プロジェクトルートで実行する。実行時依存と開発依存は分離している。

```sh
.venv/bin/python -m pip install -r requirements-dev.txt
npm ci
.venv/bin/pytest -q
.venv/bin/ruff check .
npm run test:receipts
npm run check
npm run build
```

Pythonテストは合成データ・模擬セッションを使用し、ONNXやユーザー画像をfixtureに含めない。署名テストもモデル不要。前処理・NMS・座標復元、ゼロ警告、モデル登録、入力検証、日本語PDF、長文・改ページ・A4・候補数と確認後計数の分離を確認する。

## ブラウザー回帰

```sh
npx playwright install chromium
HOST=127.0.0.1 PORT=3000 ORIGIN=http://127.0.0.1:3000 BODY_SIZE_LIMIT=21M npm start
```

別ターミナルから順に実行する。

```sh
npm run test:reports
npm run test:registry
npm run test:admin
```

別ポートを使う場合、報告書と登録は `REPORT_TEST_URL`、管理画面は `ADMIN_TEST_URL` に完全なURLを指定する。

| コマンド | 主な確認 | モデル |
| --- | --- | --- |
| `test:reports` | 自動計数→PDF、改変拒否、確認結果の再利用、複数プレート、失敗後の再計数、ダウンロード、390px幅 | 正常経路は指定ONNXが必要。不在時は正常経路をスキップ |
| `test:registry` | マスター保存・更新・重複拒否・削除、患者変更時の確認解除、タブ同期、ドラッグ＆ドロップ、PDF | 指定ONNXが必要 |
| `test:admin` | Origin・名前・確認・容量・破損拒否、既存モデル保持、画面表示 | 正常登録表示は模擬レスポンス。実ONNXを登録しない |

独立したブラウザーで架空情報とメモリ内の合成画像だけを使用する。正常経路のスキップを計数成功として扱わない。空プレートの追加案内、架空データ確認前の画像選択が偽プレビューを残さないことも報告書テストで確認する。

## 確認済みの範囲（2026-12-07）

- Python 102件、署名2件、ruff、型チェック（0 errors/warnings）、本番ビルド。
- ローカルの指定モデル＋合成画像によるAI→PDFと、上記3つのChromium回帰。
- PDFの通常帳票・長文・複数プレートを描画し、文字の重なり・切れ・研究用表示を確認。末尾3セクション削除後の通常2ページも確認。
- 合成640×640画像での参考計測：AI 0.348秒、PDFを含む0.422秒、プロセス最大RSS164.2 MiB。単発の開発環境測定で、精度・実画像性能・指定ハードウェアの保証ではない。


Docker検証（2026-12-07）：linux/arm64イメージのビルド・起動、必要Pythonモジュールの読込、ONNX非同梱、Torch/Ultralytics不在、モデル未配置時の422を確認。指定モデルを読み取り専用マウントし、REPORT_TEST_URL=http://127.0.0.1:3201 npm run test:reportsで合成画像のAI→PDF回帰が成功。モデル書込ボリューム・永続化と指定M1/M2実機性能は未検証。

## 未検証と実施方法

元Validation52枚と参照出力が未提供のため、指定モデルの計数52/52一致・全ボックスIoU >= 0.90という統合パリティ条件は未検証。データ提供後に、同じ前後処理・固定設定で各画像の計数と座標を参照値へ比較し、差分と環境を記録する。

M1 8 GB / M2 16 GBの実機では、READMEのインストールから、初回・繰返し推論時間、プロセス最大RSS、画像→PDF、日本語表示を確認する。macOSでは `/usr/bin/time -l` 等を使い、OS・CPU・メモリ・依存バージョン・モデル識別子と測定条件を記録する。Dockerではlinux/arm64、メモリ上限、モデルの読み取り／書き込みと永続性も確認する。実プリンター・他ブラウザー／PDFビューアも未検証。

過去にベースライン確認のため元独立テスト群 `sp01/sp09/sp17/sp19` を閲覧済み。今回の開発の評価・調整には使用しない。単体テスト・ONNX形状検証・合成画像の動作確認を計数精度の根拠にしない。

## CI

GitHub ActionsはPython 3.11 / Node.js 22でpytest、ruff、npm ci、型チェック、ビルドを実行する。ONNXを提供しないため、実モデルのブラウザー正常経路やパリティはCIの合格範囲に含まれない。
