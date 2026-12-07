<script lang="ts">
  import {onMount} from 'svelte';
  type ModelStatus = {status:'missing'|'ready'|'invalid'; size_bytes?:number; sha256?:string; input_shape?:unknown[]; output_shape?:unknown[]};
  let info: ModelStatus | null = null;
  let busy = false;
  let error = '';
  let success = '';
  let confirmed = false;
  let files: FileList;
  let fileInput: HTMLInputElement;
  async function refresh() {
    busy = true; error = ''; success = '';
    try {
      const response = await fetch('/admin/model',{cache:'no-store'});
      const result = await response.json();
      if (!response.ok) throw new Error(result.error);
      info = result;
    } catch(e) { info = null; error = e instanceof Error ? e.message : '登録状態を取得できません。'; }
    finally { busy = false; }
  }
  onMount(() => { refresh(); });
  async function upload() {
    error = ''; success = '';
    const file = files?.[0];
    if (!file || file.name !== 'yolo11n_aug_v1.onnx') { error = 'yolo11n_aug_v1.onnx を選択してください。'; return; }
    if (!file.size || file.size > 20 * 1024 * 1024) { error = 'モデルは空でない20 MiB以下のファイルにしてください。'; return; }
    if (!confirmed) { error = '指定チェックポイントの由来を確認してください。'; return; }
    busy = true;
    try {
      const response = await fetch('/admin/model',{method:'POST',headers:{'content-type':'application/octet-stream','x-model-filename':file.name,'x-checkpoint-confirmed':'yes'},body:file});
      const result = await response.json();
      if (!response.ok) throw new Error(result.error);
      info = result; success = 'モデルを登録しました。次の計数から使用します。再起動は不要です。';
      confirmed = false; fileInput.value = ''; files = undefined;
    } catch(e) { info = null; error = e instanceof Error ? e.message : '登録できませんでした。登録状態を再確認してください。'; }
    finally { busy = false; }
  }
</script>
<svelte:head><title>ツール管理者 | Colony Counting</title></svelte:head>
<header><a href="/">COLONY / 計数・報告書</a></header>
<main>
  <p class="eyebrow">ローカル環境の設定</p><h1>ツール管理者</h1><p><a href="/registry">病院・患者の登録情報を管理</a></p>
  <aside>この画面はローカル用です。ログイン認証・管理者権限の制御はありません。信頼できる端末で使用してください。</aside>
  <section aria-live="polite" aria-busy={busy}>
    <h2>登録モデル</h2>
    {#if info?.status === 'ready'}
      <p class="status">登録済み・CPU形式検証済み</p>
      <dl><dt>モデル</dt><dd>yolo11n_aug_v1</dd><dt>ファイルサイズ</dt><dd>{(info.size_bytes / 1024 / 1024).toFixed(2)} MiB</dd><dt>SHA-256</dt><dd class="hash">{info.sha256}</dd><dt>入力形状</dt><dd>{JSON.stringify(info.input_shape)}</dd><dt>出力形状</dt><dd>{JSON.stringify(info.output_shape)}</dd></dl>
    {:else if info?.status === 'missing'}<p>モデル未登録です。指定ONNXをアップロードしてください。</p>
    {:else if info?.status === 'invalid'}<p class="error">配置済みモデルを読み込めないか、対応形式ではありません。指定ONNXを登録し直してください。</p>
    {:else}<p>登録状態は未確認です。</p>{/if}
    <p>形式検証やハッシュ表示は、重みの由来・計数精度を保証しません。</p>
    <button type="button" disabled={busy} onclick={refresh}>登録状態を再確認</button>
  </section>
  <section>
    <h2>ONNXをアップロード</h2>
    <p>提出用チェックポイント <strong>yolo11n_aug_v1（元のtrain split）</strong> の単体ONNXを登録します。別モデルをファイル名だけ変更して登録しないでください。</p>
    <form onsubmit={(e) => {e.preventDefault(); upload();}}>
      <fieldset disabled={busy}>
        <label for="model">モデルファイル（20 MiB以下）</label>
        <input id="model" type="file" accept=".onnx" bind:files bind:this={fileInput} required onchange={() => {confirmed = false; error = ''; success = '';}} />
        <label class="confirm"><input type="checkbox" bind:checked={confirmed} required/> 指定チェックポイントのONNXであることを確認しました。登録済みの場合は、このファイルに置き換えます。</label>
        <button class="primary" type="submit" disabled={!files?.length || !confirmed}>{busy ? 'CPUで検証・登録中…' : '検証してモデルを登録'}</button>
      </fieldset>
    </form>
    <div aria-live="polite">{#if error}<p class="error" role="alert">{error}</p>{/if}{#if success}<p class="status" role="status">{success}</p>{/if}</div>
    <p>検証に失敗したファイルは登録せず、既存モデルを保持します。保存先：<code>models/onnx/yolo11n_aug_v1.onnx</code>。モデルは端末に保存されます。</p>
    <p>CPU専用／Confidence 0.35／NMS IoU 0.45／画像サイズ640／max_det 1500。推論設定は変更しません。</p>
  </section>
</main>
<style>
  :global(body){margin:0;background:#f4f7fa;color:#203549;font-family:-apple-system,BlinkMacSystemFont,sans-serif;line-height:1.7}header{display:flex;gap:24px;padding:20px 5%;background:white;border-bottom:1px solid #dce4ec}a{color:#14646a}main{max-width:900px;margin:auto;padding:30px 5%}h1{margin-top:0}h2{font-size:1.2rem}.eyebrow{color:#14646a}section{background:white;border:1px solid #dce4ec;border-radius:10px;padding:24px;margin:24px 0}aside{background:#fff5df;padding:16px;border-radius:6px}fieldset{border:0;padding:0;min-width:0}label{display:block}input[type=file]{display:block;max-width:100%;margin:12px 0 24px}button{font:inherit;border:1px solid #14646a;border-radius:6px;background:white;color:#14646a;padding:10px 18px;cursor:pointer;margin-top:12px}.primary{background:#14646a;color:white}button:disabled{opacity:.55;cursor:default}.error{color:#98252e;background:#fff0f0;padding:12px}.status{color:#165b4c;background:#ecf8f2;padding:12px}dl{display:grid;grid-template-columns:120px minmax(0,1fr);gap:10px}dd{margin:0;overflow-wrap:anywhere}.hash,code{overflow-wrap:anywhere;font-size:.85rem}p{font-size:.93rem}:global(:focus-visible){outline:3px solid #27868c;outline-offset:3px}@media(max-width:500px){section{padding:16px}dl{grid-template-columns:1fr;gap:4px}header{font-size:.85rem}}
</style>
