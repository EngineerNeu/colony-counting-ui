<script lang="ts">
  import {onMount} from 'svelte';
  import ReportFields from '#lib/components/ReportFields.svelte';
  import {emptyRow, type Row} from '#lib/reports/model.ts';
  import {REGISTRY_KEY, emptyRegistry, readRegistry, saveRegistry, hospitalKeys, type Registry} from '#lib/reports/registry.ts';
  let registry: Registry = emptyRegistry();
  let hospital: Row = {...registry.hospital};
  let patient = emptyRow('patient');
  let editing = '';
  let confirmed = false;
  let error = '';
  let message = '';
  let query = '';
  let ready = false;
  let deleteId = '';
  let clearAll = false;
  function load() { try { registry = readRegistry(); hospital = {...registry.hospital}; ready = true; } catch(e) {error = e.message;} }
  onMount(() => {load();});
  function persist(update: (latest: Registry) => Registry) {
    error = ''; message = '';
    if (!confirmed) {error = '架空情報のみであることを確認してください。'; return false;}
    try {registry = saveRegistry(update(readRegistry())); message = 'このブラウザーに保存しました。'; return true;}
    catch(e) {error = e.message; return false;}
  }
  function saveHospital() {
    if (!String(hospital.hospital || '').trim()) {error = '病院名を入力してください。'; return;}
    persist(r => ({...r,hospital}));
  }
  function savePatient() {
    if (persist(r => {
      if (editing && !r.patients.some(p => p.patientId === editing)) throw new Error('この患者は別の画面で削除されています。再読み込みしてください。');
      return {...r,patients:[...r.patients.filter(p => p.patientId !== editing), {...patient}]};
    })) {patient = emptyRow('patient'); editing = '';}
  }
  function removePatient() {
    if (persist(r => ({...r,patients:r.patients.filter(p => p.patientId !== deleteId)}))) {
      if (editing === deleteId) {patient = emptyRow('patient'); editing = '';}
      deleteId = '';
    }
  }
  function resetAll() {
    try {localStorage.removeItem(REGISTRY_KEY); registry = emptyRegistry(); hospital = {...registry.hospital}; patient = emptyRow('patient'); editing = ''; clearAll = false; ready = true; error = ''; message = '登録情報を削除しました。';}
    catch {error = '登録情報を削除できません。ブラウザーの保存設定を確認してください。';}
  }
  $: filtered = registry.patients.filter(p => `${p.patientId} ${p.name}`.toLowerCase().includes(query.toLowerCase()));
</script>
<svelte:head><title>病院・患者登録 | 教育デモ</title></svelte:head>
<header><a href="/">計数・報告書へ</a><a href="/admin">ツール管理者</a></header>
<main><p class="eyebrow">REPORT DIRECTORY</p><h1>病院・患者登録</h1>
  <aside>研究・教育用の架空情報のみ登録してください。実患者情報は登録しないでください。登録情報はこのブラウザー内に保存します。同じURL・ブラウザーで再利用できますが、他の端末・別ポートとは共有しません。画像・報告書はここに保存しません。</aside>
  <label class="ack"><input type="checkbox" bind:checked={confirmed}/> 登録する病院・患者情報はすべて架空です</label>
  <div aria-live="polite">{#if error}<p class="error" role="alert">{error}</p>{/if}{#if message}<p role="status">{message}</p>{/if}</div>
  <section><h2>01　病院の共通設定</h2><p>病院名・検査部門はすべての報告書で固定します。診療科・依頼医は報告書ごとに入力します。</p>
    <form onsubmit={e => {e.preventDefault(); saveHospital();}}><ReportFields group="institution" row={hospital} prefix="registry-hospital" keys={hospitalKeys}/><button disabled={!ready || !confirmed}>病院情報を保存</button></form>
  </section>
  <section><h2>02　{editing ? '患者情報を編集' : '患者を登録'}</h2>
    <form onsubmit={e => {e.preventDefault(); savePatient();}}><ReportFields group="patient" bind:row={patient} prefix="registry-patient"/><button disabled={!ready || !confirmed}>{editing ? '患者情報を更新' : '患者を登録'}</button>
    {#if editing}<button type="button" class="secondary" onclick={() => {editing = '';patient = emptyRow('patient');}}>編集をキャンセル</button>{/if}</form>
  </section>
  <section><h2>03　登録患者（{registry.patients.length} / 100）</h2><label>患者ID・氏名で検索<input type="search" bind:value={query}/></label>
    <ul>{#each filtered as row}<li><div><strong>{row.name}</strong><small>{row.patientId} · {row.sex || '未回答'}</small></div><div><button class="secondary" onclick={() => {editing = String(row.patientId);patient = {...row};message = '';}}>編集：{row.patientId}</button><button class="secondary" onclick={() => deleteId = String(row.patientId)}>削除：{row.patientId}</button></div></li>{/each}</ul>
    {#if !filtered.length}<p>該当する登録患者はいません。</p>{/if}
    {#if deleteId}<div class="confirm"><p>選択した患者の登録情報を削除します。報告書での選択も解除されます。</p><button disabled={!confirmed} onclick={removePatient}>患者の削除を実行</button><button class="secondary" onclick={() => deleteId = ''}>キャンセル</button></div>{/if}
  </section>
  <details><summary>保存情報の管理</summary><p>ブラウザーのデータ消去でも登録情報は失われます。登録情報の暗号化・認証・監査機能はありません。</p><button class="secondary" onclick={() => clearAll = true}>登録情報をすべて削除</button>
    {#if clearAll}<p>病院設定と登録患者をすべて削除します。</p><button onclick={resetAll}>すべての削除を実行</button><button class="secondary" onclick={() => clearAll = false}>キャンセル</button>{/if}
  </details>
</main>
<style>
:global(body){margin:0;background:#f4f7fa;color:#203549;font-family:-apple-system,BlinkMacSystemFont,sans-serif;line-height:1.7}header{display:flex;gap:24px;padding:20px 5%;background:white}a{color:#14646a}main{max-width:1000px;margin:auto;padding:30px 5%}.eyebrow{letter-spacing:.15em;color:#14646a}h1{margin-top:0}h2{font-size:1.2rem}aside,.confirm{padding:16px;background:#fff5df;border-radius:8px}section{background:white;padding:24px;border-radius:10px;margin:24px 0;border:1px solid #dce4ec}.ack{display:block;margin:20px 0}button{font:inherit;background:#14646a;color:white;border:1px solid #14646a;border-radius:6px;padding:9px 14px;margin:12px 8px 0 0;cursor:pointer}button:disabled{opacity:.5}.secondary{background:white;color:#14646a}input[type=search]{display:block;width:100%;box-sizing:border-box;padding:10px;font:inherit;border:1px solid #a8b8c8;border-radius:6px}ul{padding:0;list-style:none}li{display:flex;justify-content:space-between;gap:14px;border-bottom:1px solid #e0e7eb;padding:14px 0;overflow-wrap:anywhere}small{display:block;color:#596d7d}.error{background:#ffeded;color:#942734;padding:12px}:global(:focus-visible){outline:3px solid #27868c;outline-offset:3px}@media(max-width:600px){li{display:block}section{padding:16px}}
</style>
