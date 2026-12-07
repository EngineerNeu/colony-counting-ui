# セットアップ詳細

基本のインストールは[README](../README.md)を参照してください。すべてプロジェクトルートで実行します。実行時にPyTorch・Ultralytics・GPU・外部AI APIキーは必要ありません。

## 本番ビルドをローカルで動かす

```sh
npm run check
npm run build
HOST=127.0.0.1 PORT=3000 ORIGIN=http://127.0.0.1:3000 BODY_SIZE_LIMIT=21M npm start
```

`http://127.0.0.1:3000` を開きます。「本番ビルド」は配布用のビルド形式を指し、医療現場の本番利用や外部公開への対応を意味しません。停止は起動したターミナルでCtrl+Cです。Pythonコード・依存ファイルとモデルも実行時に必要なため、`build/` だけを別フォルダーにコピーしても動作しません。

## 環境変数

| 変数 | 設定 |
| --- | --- |
| `PYTHON_BIN` | 未指定ならプロジェクトルートの `.venv/bin/python`。別のPythonを使う場合は実行ファイルの絶対パス |
| `HOST` | ローカル起動は `127.0.0.1` を明示 |
| `PORT` | 本番サーバーのポート。例：`3000` |
| `ORIGIN` | ブラウザーで開くURLとホスト名・ポートを完全一致させる |
| `BODY_SIZE_LIMIT` | 本番起動で `21M` を設定。個別のアプリ上限も別途適用 |

上の起動コマンドのように環境変数を渡してください。`npm start` が `.env` を自動読込することは前提にしていません。`localhost` と `127.0.0.1` は登録データの保存先も異なります。URLを変える場合はORIGINも合わせてください。

## Docker（linux/arm64）

Dockerを利用できる環境で、指定モデルを[モデル準備](../models/README.md)の手順で配置してから実行します。

```sh
docker build --platform linux/arm64 -t colony-sveltekit:local .
docker run --rm --platform linux/arm64 \
  -p 127.0.0.1:3000:3000 --memory=4g \
  -e ORIGIN=http://127.0.0.1:3000 \
  -v "$PWD/models/onnx:/app/models/onnx:ro" \
  colony-sveltekit:local
```

モデル・画像・PDFはイメージに同梱しません。この例のモデルマウントは読み取り専用です。コンテナ内の管理画面からモデルを登録・置換するには、nodeユーザーが書き込める永続ボリュームを別途用意する必要があります。まずホスト側で登録し、読み取り専用で使う手順を示しています。

コンテナ内ではHTTPサーバーを0.0.0.0で待ち受けますが、上のポート指定はホストのloopbackだけに公開します。`--memory=4g` は上限設定で、必要メモリや性能の保証ではありません。ARM64のビルド・起動と、読み取り専用モデルでの合成画像AI→PDFを確認済みです。書き込み用モデルボリュームや指定M1/M2実機性能は未検証です。詳細は[テスト計画](TEST_PLAN.md)に記載します。

## 更新時

アプリを停止し、ソース更新後に `npm ci`、Python依存のインストール、`npm run check`、`npm run build` を実行して起動し直します。モデルはGit管理外のローカルファイルとして維持してください。サーバー再起動後は画像を再計数して検査者確認とPDFを作り直します。
