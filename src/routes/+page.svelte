<script lang="ts">
  import { onDestroy, onMount } from 'svelte';
  import ReportFields from '#lib/components/ReportFields.svelte';
  import {newReport, demoReport, emptyRow, groups, states, suggestion, type Report, type Row} from '#lib/reports/model.ts';
  import ImageDrop from '#lib/components/ImageDrop.svelte';
  import {REGISTRY_KEY, readRegistry, saveRegistry, emptyRegistry, hospitalKeys, selectedPatient, type Registry} from '#lib/reports/registry.ts';
  let registry: Registry = emptyRegistry();
  let patientId = '';
  let registryError = '';
  let report: Report = newReport();
  const aiKeys = ['aiUsed','candidateCount','model','checkpoint','confidence','nms','analyzedAt','analysisSource','inputSize','maxDet'];
  let tokens = new WeakMap<Row,string>();
  let progress = '';
  let imageChecking = false;
  function clearAnalysis(row: Row) {
    tokens.delete(row);
    for(const key of aiKeys) row[key] = '';
    row.aiUsed = '未使用';row.overlayImage = '';row.reviewStatus = '未確認';row.confirmedCount = '';row.addedCount = 0;row.excludedCount = 0;
    report.status = 'draft';
    report.review = {...report.review,reviewer:'',reviewedAt:'',approver:'',approvedAt:''};
    report.plates.forEach(p => p.reviewStatus = '未確認');
    clearPreview(); report = report;
  }
  async function analyze(row: Row) {
    const image = String(row.originalImage || '');
    if(!image) throw new Error('すべてのプレートに原画像を登録してください。');
    clearAnalysis(row);
    const response = await fetch('/api/count',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({image,demoOnly:report.demoOnly}),cache:'no-store'});
    const result = await response.json();
    if(!response.ok) throw new Error(result.error || 'AI計数に失敗しました。');
    if(row.originalImage !== image || !report.plates.includes(row)) throw new Error('入力が変更されました。再計数してください。');
    Object.assign(row,result.analysis);tokens.set(row,result.receipt);report = report;
    imageView[report.plates.indexOf(row)] = 'overlayImage';
  }
  async function recount(row: Row) {
    busy = true;error = '';progress = 'CPUでAI計数中…';
    try {await analyze(row);} catch(e) {error = e instanceof Error ? e.message : 'AI計数に失敗しました。';}
    finally {busy = false;progress = '';}
  }
  function invalidateIdentity() {
    report.status = 'draft';
    report.review = {...report.review,reviewer:'',reviewedAt:'',approver:'',approvedAt:''};
    report.plates.forEach(p => {p.reviewStatus = '未確認';p.confirmedCount = '';});
    report = report;
    clearPreview();
  }
  function syncIdentity() {
    const patient = selectedPatient(registry,patientId);
    if(!patient.patientId) patientId = '';
    const changed = JSON.stringify(report.patient) !== JSON.stringify(patient) || hospitalKeys.some(k => report.institution[k] !== registry.hospital[k]);
    report.institution = {...report.institution,...registry.hospital};
    report.patient = patient;
    if(changed) invalidateIdentity();
  }
  function refreshRegistry() {
    try {registry = readRegistry();registryError = '';syncIdentity();}
    catch(e) {registryError = e.message;registry = emptyRegistry();patientId = '';syncIdentity();}
  }
  onMount(() => {
    refreshRegistry();
    const storage = (event: StorageEvent) => {if(event.key === REGISTRY_KEY || event.key === null) refreshRegistry();};
    window.addEventListener('storage',storage);window.addEventListener('focus',refreshRegistry);
    return () => {window.removeEventListener('storage',storage);window.removeEventListener('focus',refreshRegistry);};
  });
  function loadSample() {
    try {
      const sample = demoReport();
      const current = readRegistry();
      if(!current.hospital.hospital) current.hospital = {hospital:sample.institution.hospital,laboratory:sample.institution.laboratory};
      if(!current.patients.some(p => p.patientId === sample.patient.patientId)) current.patients.push({...sample.patient});
      registry = saveRegistry(current);registryError = '';patientId = String(sample.patient.patientId);
      replaceReport(sample);
    } catch(e) {registryError = e.message;}
  }
  let busy = false;
  let error = '';
  let issues: string[] = [];
  let pdfUrl = '';
  let previewSnapshot = '';
  let imageView: Record<number, string> = {};
  let expanded = '';
  let reportRevision = 0;
  $: currentSnapshot = JSON.stringify(report);
  $: stale = !!pdfUrl && currentSnapshot !== previewSnapshot;
  $: unconfirmed = report.plates.filter(p => p.reviewStatus !== '確認済み').length;
  function clearPreview() { if (pdfUrl) URL.revokeObjectURL(pdfUrl); pdfUrl = ''; issues = []; error = ''; }
  function replaceReport(next: Report) { tokens = new WeakMap<Row,string>(); reportRevision++; clearPreview(); report = next; imageView = {}; expanded = ''; syncIdentity(); }
  onDestroy(() => { if (pdfUrl) URL.revokeObjectURL(pdfUrl); });
  function edited(event: Event) {
    const target = event.target as HTMLInputElement;
    if (target.id === 'report-state' || target.id === 'demo-only') return;
    if (report.status === 'reviewed' || report.status === 'approved_demo') report.status = 'review_pending';
    // Changing a plate's evidence invalidates its prior count confirmation.
    const match = target.id.match(/^plate-(\d+)-(.+)$/);
    if (match && match[2] !== 'reviewStatus') report.plates[Number(match[1])].reviewStatus = '未確認';
  }
  async function api(data: unknown, operation: string) {
    const body = JSON.stringify({data,operation,receipts:report.plates.map(p => tokens.get(p) || '')});
    if (new Blob([body]).size > 20 * 1024 * 1024) throw new Error('画像を含む全体を20 MiB以下にしてください。');
    const response = await fetch('/reports/pdf', {method:'POST',headers:{'content-type':'application/json'},body,cache:'no-store'});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || '処理に失敗しました。');
    return result;
  }
  async function generate() {
    refreshRegistry();
    if(registryError || !registry.hospital.hospital || !patientId) {error = '病院情報を登録し、登録患者を選択してください。';return;}
    busy = true; error = '';
    try {
      if(!report.demoOnly) throw new Error('架空データのみであることを確認してください。');
      for(let i=0;i<report.plates.length;i++) {
        const row = report.plates[i];
        if(!row.originalImage) throw new Error(`プレート ${i+1} に原画像を登録してください。`);
        if(!tokens.has(row) || row.candidateCount === '' || row.aiUsed !== '使用') {
          progress = `プレート ${i+1} / ${report.plates.length} をCPUでAI計数中…`;
          await analyze(row);
        }
      }
      progress = '日本語A4 PDFを作成中…';
      const snapshot = JSON.stringify(report);
      const result = await api(JSON.parse(snapshot),'pdf');
      const bytes = Uint8Array.from(atob(result.pdf), c => c.charCodeAt(0));
      clearPreview(); pdfUrl = URL.createObjectURL(new Blob([bytes],{type:'application/pdf'}));
      previewSnapshot = snapshot; issues = result.issues;
    } catch(e) { error = e instanceof Error ? e.message : 'PDFを生成できません。'; }
    finally { busy = false;progress = ''; }
  }
  async function importJson(event: Event) {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    busy = true; error = '';
    try {
      if (!report.demoOnly) throw new Error('先に架空データのみであることを確認してください。');
      if (file.size > 20 * 1024 * 1024) throw new Error('JSONは20 MiB以下にしてください。');
      let data;
      try { data = JSON.parse(await file.text()); } catch { throw new Error('JSON形式を確認してください。'); }
      const result = await api(data,'validate');
      patientId = '';
      replaceReport(result.data);
      for(const row of report.plates) clearAnalysis(row);
      issues = [];
      error = 'JSONを取り込みました。登録患者を選択してください。原画像をこのアプリで再計数してPDFを作成します。';
    } catch(e) { error = e instanceof Error ? e.message : 'JSONを取り込めません。'; }
    finally { busy = false; input.value = ''; }
  }
  function exportJson() {
    const url = URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}));
    const a = document.createElement('a'); a.href = url; a.download = 'culture-demo.json'; a.click();
    setTimeout(() => URL.revokeObjectURL(url),1000);
  }
  async function upload(file: File, row: Row) {
    if(!report.demoOnly) throw new Error('先に画面上部の「架空データのみ」の確認にチェックし、画像を選び直してください。');
    busy = true;error = '';progress = '画像を読み込み中…';
    try {
      if(!report.demoOnly) throw new Error('先に架空データのみであることを確認してください。');
      const dataUrl = await new Promise<string>((resolve,reject) => {
        const reader = new FileReader();reader.onload = () => resolve(String(reader.result));reader.onerror = () => reject(new Error('画像を読み込めません。'));reader.readAsDataURL(file);
      });
      clearAnalysis(row);row.originalImage = dataUrl;plateHint = '';report = report;
      progress = 'CPUでAI計数中…';
      await analyze(row);
    } catch(e) {error = e instanceof Error ? e.message : '画像を計数できません。';}
    finally {busy = false;progress = '';}
  }
  let plateHint = '';
  function add(list: 'cultures' | 'plates' | 'morphologies', group: string) {
    if(list === 'plates') {
      const missing = report.plates.findIndex(row => !row.originalImage);
      if(missing >= 0) {
        plateHint = 'プレート ' + (missing + 1) + ' の画像枠は既にあります。「ファイルを選択」またはドラッグ＆ドロップで原画像を登録してください。';
        document.getElementById('plate-' + missing + '-originalImage')?.focus();
        return;
      }
      plateHint = '';
    }
    if (report[list].length < 10) { report[list] = [...report[list],emptyRow(group)]; report.status = 'draft'; }
  }
  function remove(list: 'cultures' | 'plates' | 'morphologies', index: number) {
    report[list] = report[list].filter((_,i) => i !== index); report.status = 'draft';
  }
</script>

<svelte:head><title>AIコロニー計数・報告書 | 教育デモ</title><meta name="referrer" content="no-referrer" /></svelte:head>
<header><a href="/">COLONY / 計数・報告書</a><a href="/registry">病院・患者登録</a><a href="/admin">ツール管理者</a><span>研究・教育用デモ</span></header>
<main>
  <p class="eyebrow">検体と培養結果の記録</p><h1>AIコロニー計数・報告書</h1><p>患者を選択 → 画像をドロップしてAI計数 → 検査者確認 → PDF作成。同じ画面で完了します。</p>
  <aside class="notice"><strong>研究・教育用／臨床診断には使用不可</strong><br/>実患者情報は入力しないでください。架空の患者・施設・検体のみを扱います。実在病院が発行する確定報告ではありません。病院・患者の登録情報はこのブラウザー内に保存します。画像・報告書はサーバーに保存しません。</aside>
  <form onsubmit={(e) => { e.preventDefault(); generate(); }} oninput={edited} autocomplete="off">
    <fieldset disabled={busy || imageChecking}>
      <div class="toolbar">
        <button type="button" onclick={() => {patientId = '';replaceReport(newReport());}}>新規報告書</button>
        <button type="button" onclick={loadSample}>架空サンプルを読み込む</button>
        <button type="button" onclick={exportJson}>デモJSONをダウンロード</button>
        <label>デモJSON取り込み<input type="file" accept="application/json,.json" onchange={importJson}/></label>
      </div>
      <label class="ack"><input id="demo-only" type="checkbox" bind:checked={report.demoOnly}/> 実患者情報を含まない架空データのみであることを確認しました</label>
      <p class="help">氏名や番号をファイル名に含めないでください。JSONはこの画面のダウンロード形式（version 1.0）に対応します。原画像は指定モデルでCPU解析します。候補数・検出画像・解析条件は自動反映します。JSONの候補数は引き継がず再計数します。</p>
      <section class="identity"><h2>病院・患者を選ぶ</h2><a href="/registry" target="_blank" rel="noopener">病院・患者の登録画面を開く</a><button type="button" onclick={refreshRegistry}>登録情報を再読み込み</button>
        {#if registryError}<p class="error" role="alert">{registryError}</p>{/if}
        <h3>病院情報（共通設定・固定）</h3><ReportFields group="institution" row={report.institution} prefix="fixed-hospital" keys={hospitalKeys} readonly/>
        <label for="patient-choice">登録患者を選択</label><select id="patient-choice" bind:value={patientId} onchange={syncIdentity}><option value="">患者を選択してください</option>{#each registry.patients as p}<option value={String(p.patientId)}>{p.patientId} — {p.name}</option>{/each}</select>
        <ReportFields group="patient" row={report.patient} prefix="selected-patient" readonly/>
        <p class="help">患者の変更時は確認後計数・検査者確認とPDFを解除します。サンプル読込では未登録の場合のみ架空の病院・患者を登録します。</p>
      </section>
      <section><h2>依頼情報</h2><ReportFields group="institution" bind:row={report.institution} prefix="institution" keys={groups.institution.fields.map(f => f.key).filter(k => !hospitalKeys.includes(k))}/></section>
      <section><h2>検体情報</h2><ReportFields group="specimen" bind:row={report.specimen} prefix="specimen"/></section>
      <section><h2>培養条件</h2>
        {#each report.cultures as row, i}
          <article><h3>培養条件 {i + 1}</h3><ReportFields group="culture" bind:row prefix={`culture-${i}`}/>
            <button type="button" disabled={report.cultures.length === 1} onclick={() => remove('cultures',i)}>この培養条件を削除</button></article>
        {/each}
        <button type="button" disabled={report.cultures.length >= 10} onclick={() => add('cultures','culture')}>培養条件を追加</button>
      </section>
      <section><h2>画像・コロニー計数</h2><p class="help">候補数はCFU/mLではありません。AIは菌種・病原性・薬剤感受性・感染症・陽性／陰性を推測しません。すべてのプレートの原画像をAIで計数します。</p>
        {#each report.plates as row, i (row)}
          {@const activeImage = row[imageView[i] || 'originalImage'] || row.overlayImage}
          <article><h3>プレート {i + 1}</h3>
            <p data-testid={`image-status-${i}`}>{row.originalImage ? '原画像：登録済み' : '原画像：未登録 — 下の「ファイルを選択」から画像を選んでください。'}</p>
            <p class="help">原画像を投入すると自動でAI計数します。PNG/JPEG・各5 MiB以下、長辺8000 px・2000万画素以下。画像添付前に架空データの確認にチェックしてください。</p>
            {#key `${reportRevision}-${i}`}<ImageDrop id={`plate-${i}-originalImage`} label="原画像" disabled={busy} onchecking={(value) => {imageChecking = value;if(value) clearPreview();}} onclear={() => {clearAnalysis(row);row.originalImage = '';report = report;}} onfile={(file) => upload(file,row)}/>{/key}
            <div class="counts"><p>AI候補数<strong data-testid={`candidate-${i}`}>{row.candidateCount === '' || row.candidateCount == null ? '未解析' : row.candidateCount}</strong><small>AIの参考値・検査者確認前</small></p><p>補正計数の候補<strong>{suggestion(row) ?? '算出なし'}</strong><small>候補数 ＋ 追加数 − 除外数</small></p><p>確認後計数<strong>{row.reviewStatus === '確認済み' && row.confirmedCount !== '' && row.confirmedCount != null && report.review.reviewer && report.review.reviewedAt ? row.confirmedCount : '未確認'}</strong></p></div>
            {#if row.originalImage && (row.candidateCount === '' || row.candidateCount == null) && !busy}<p class="notice">AI計数が完了していません。「この画像をAIで再計数」で再実行してください。失敗時はPDFを作成しません。</p>{/if}
            {#if row.originalImage}
              <div class="toolbar"><button type="button" onclick={() => recount(row)}>この画像をAIで再計数</button><button type="button" onclick={() => imageView[i] = 'originalImage'}>原画像を表示</button>
              {#if row.overlayImage}<button type="button" onclick={() => imageView[i] = 'overlayImage'}>検出枠付き画像を表示</button>{/if}
              <button type="button" onclick={() => {clearAnalysis(row);row.originalImage = '';reportRevision++;report = report;}}>画像とAI結果を削除</button></div>
            {/if}
            {#if activeImage}<button class="image-button" type="button" onclick={() => expanded = String(activeImage)}><img src={String(activeImage)} alt={`プレート ${i+1} の画像。クリックで拡大`}/><span>画像を拡大</span></button>{:else}<p>画像未登録です。</p>{/if}
            {#if row.aiUsed === '使用'}<p class="notice">本報告書のコロニー候補数の算出にはAI画像解析を使用しました。誤検出・見逃しの可能性があるため、検査者による確認状況と確認後計数を併せて参照してください。</p>{/if}
            {#if row.aiUsed === '使用' && row.candidateCount === 0}<p class="notice">候補数0はコロニー不在を意味しません。</p>{/if}
            <ReportFields group="plate" bind:row prefix={`plate-${i}`} keys={groups.plate.fields.map(f => f.key).filter(k => !aiKeys.includes(k))}/>
            {#if suggestion(row) !== null}<button type="button" onclick={() => {row.confirmedCount = suggestion(row);row.reviewStatus = '未確認';report.status = 'draft';report = report;}}>補正候補を確認後計数の入力欄へ転記（未確認）</button>{/if}
            <details><summary>AI解析条件・出所</summary><ReportFields group="plate" {row} prefix={`analysis-${i}`} keys={aiKeys} readonly/></details>
            <button type="button" disabled={report.plates.length === 1} onclick={() => remove('plates',i)}>このプレートを削除</button>
          </article>
        {/each}
        <p class="help">1枚目はプレート1の原画像欄に登録してください。「プレートを追加」は2枚目以降の画像枠を増やす操作です。</p>
        {#if plateHint}<p class="notice" role="status">{plateHint}</p>{/if}
        <button type="button" disabled={report.plates.length >= 10} onclick={() => add('plates','plate')}>プレートを追加</button>
      </section>
      <section><h2>形態所見（人が入力）</h2>
        {#each report.morphologies as row, i}<article><h3>形態所見 {i+1}</h3><ReportFields group="morphology" bind:row prefix={`morphology-${i}`}/><button type="button" onclick={() => remove('morphologies',i)}>この形態所見を削除</button></article>{/each}
        <button type="button" disabled={report.morphologies.length >= 10} onclick={() => add('morphologies','morphology')}>形態所見を追加</button>
      </section>
      {#each ['findings','review'] as name}<section><h2>{groups[name].title}</h2><ReportFields group={name} bind:row={report[name]} prefix={name}/></section>{/each}
      <section><h2>報告書を確認</h2><label>報告状態<select id="report-state" bind:value={report.status}>{#each Object.entries(states) as [value,label]}<option {value}>{label}</option>{/each}</select></label>
        <p>現在の状態：<strong>{states[report.status]}</strong> ／ 計数未確認：{unconfirmed} プレート</p>
        <p class="help">必須項目：病院名、依頼番号、報告書番号、架空患者ID・氏名、検体ID・種別、作成者、培養ID・培地、プレートID・対応培養ID。原画像のAI計数が必要です。計数済みの画像はその結果を利用し、未解析画像は自動で解析します。下書きは確認者などの未入力項目があってもPDF化できます。確認済みには全プレートの計数・画像品質、確認者・確認日時が必要です。デモ承認済みには承認者・承認日時も必要です。</p>
        <button class="primary" type="submit">{busy ? progress || '処理中…' : 'AI計数して日本語A4 PDFを作成'}</button>
      </section>
    </fieldset>
  </form>
  <section aria-live="polite" aria-busy={busy}>
    <h2>処理結果・PDFプレビュー</h2>
    {#if progress}<p role="status">{progress}</p>{/if}
    {#if error}<p role="alert" class="error">{error}</p>{/if}
    {#if issues.length}<details open><summary>生成／取り込み時の未入力・未確認事項（{issues.length}件）</summary><ul>{#each issues as issue}<li>{issue}</li>{/each}</ul></details>{/if}
    {#if stale}<p class="notice">入力が変更されました。前回のPDFは表示・ダウンロードできません。最新の入力で再生成してください。</p>{/if}
    {#if pdfUrl && !stale}<a class="download" href={pdfUrl} download="culture-report-demo.pdf">PDFをダウンロード（研究・教育用）</a><iframe title="日本語A4報告書PDFプレビュー" src={pdfUrl}></iframe>{:else}<p>PDFを生成すると、ここで最新の帳票を確認できます。</p>{/if}
  </section>
  <footer>病院・患者の登録情報はこのブラウザーに残ります。報告書の入力・画像はページを離れると失われます。サーバー保存・外部送信・認証・監査は行いません。PDF／JSONのダウンロードは利用者の端末に保存されます。デモ承認は臨床的な承認ではありません。</footer>
</main>
{#if expanded}<div class="zoom"><button type="button" onclick={() => expanded = ''}>拡大表示を閉じる</button><img src={expanded} alt="添付画像の拡大表示"/></div>{/if}
<style>
  :global(body){margin:0;background:#f4f7fa;color:#213547;font-family:-apple-system,BlinkMacSystemFont,'Noto Sans JP',sans-serif;line-height:1.65}header{flex-wrap:wrap;padding:18px 5%;background:white;border-bottom:1px solid #d4dee8;display:flex;justify-content:space-between;gap:16px}a{color:#14646a}main{max-width:1100px;margin:auto;padding:30px 5%}h1{font-size:2rem;margin-top:0}h2{font-size:1.2rem;margin-top:0}h3{font-size:1rem}.eyebrow{color:#14646a}.notice{padding:16px;background:#fff5df;border:1px solid #dfbf82;border-radius:6px}.help,small,footer{font-size:.85rem;color:#53677a}section{background:white;border:1px solid #d4dee8;border-radius:10px;padding:24px;margin:22px 0}article{border-left:3px solid #a9c4ce;padding:15px;margin:16px 0;background:#fafcfd}fieldset{border:0;padding:0;min-width:0}.toolbar{display:flex;flex-wrap:wrap;align-items:center;gap:12px}.toolbar label{font-size:.85rem}.toolbar input{display:block;max-width:260px}button,.download{font:inherit;font-size:.9rem;border:1px solid #9cabb9;border-radius:6px;background:white;color:#213547;padding:9px 15px;cursor:pointer;margin:6px 0}button:disabled{opacity:.5;cursor:default}.primary,.download{background:#14646a;border-color:#14646a;color:white}.download{display:inline-block;text-decoration:none}select{font:inherit;margin:0 12px;padding:8px}.ack{display:block;margin:20px 0;font-weight:600}.counts{display:flex;flex-wrap:wrap;gap:32px}.counts strong{display:block;font-size:1.8rem}.counts small{display:block}img{max-width:100%;max-height:360px;object-fit:contain}.image-button{display:block}.image-button span{display:block}.identity{border-top:4px solid #14646a}#patient-choice{max-width:100%;box-sizing:border-box;margin:12px 0;width:100%}iframe{width:100%;height:850px;border:1px solid #c4cfd8;display:block;margin-top:16px}.error{padding:16px;background:#ffeded;color:#9b2531}.zoom{position:fixed;inset:0;background:#142332f5;z-index:10;display:flex;flex-direction:column;align-items:center;padding:20px;overflow:auto}.zoom img{max-height:none;max-width:95%}.zoom button{position:sticky;top:0}:global(:focus-visible){outline:3px solid #27868c;outline-offset:3px}@media(max-width:600px){main{padding:20px 4%}section{padding:15px}h1{font-size:1.6rem}header{font-size:.8rem}iframe{height:600px}}
</style>
