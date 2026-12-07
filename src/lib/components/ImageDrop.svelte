<script lang="ts">
  import {onDestroy} from 'svelte';
  export let id: string;
  export let label: string;
  export let name = '';
  export let required = false;
  export let disabled = false;
  export let maxMiB = 5;
  export let maxPixels = 20000000;
  export let onfile: (file: File) => void | Promise<void> = () => {};
  export let onclear: () => void = () => {};
  export let onchecking: (value: boolean) => void = () => {};
  let input: HTMLInputElement;
  let dragging = false;
  let checking = false;
  let error = '';
  let preview = '';
  let revision = 0;
  onDestroy(() => {revision++; if(preview) URL.revokeObjectURL(preview);});
  function clear() {if(preview) URL.revokeObjectURL(preview); preview = '';input.value = '';onclear();}
  async function accept(files: FileList | null) {
    if(disabled || checking) return;
    const token = ++revision;
    error = '';checking = true;onchecking(true);
    try {
      if(!files || files.length !== 1) throw new Error('画像は1枚ずつ選択してください。');
      const file = files[0];
      if(!['image/png','image/jpeg'].includes(file.type) || !file.size || file.size > maxMiB*1024*1024) throw new Error(`PNG/JPEG・${maxMiB} MiB以下の画像を選択してください。`);
      const signature = new Uint8Array(await file.slice(0,8).arrayBuffer());
      const png = [137,80,78,71,13,10,26,10].every((v,i) => signature[i] === v);
      const jpeg = signature[0] === 255 && signature[1] === 216 && signature[2] === 255;
      if(!(file.type === 'image/png' ? png : jpeg)) throw new Error('画像形式とファイルの内容が一致しません。');
      let bitmap: ImageBitmap;
      try {bitmap = await createImageBitmap(file);} catch {throw new Error('破損した画像を読み込めません。');}
      const valid = Math.max(bitmap.width,bitmap.height) <= 8000 && bitmap.width*bitmap.height <= maxPixels;
      bitmap.close();
      if(!valid) throw new Error('画像の寸法・画素数が上限を超えています。');
      if(token !== revision) return;
      await onfile(file);
      if(token !== revision) return;
      const dt = new DataTransfer();dt.items.add(file);input.files = dt.files;
      if(preview) URL.revokeObjectURL(preview);
      preview = URL.createObjectURL(file);
    } catch(e) {if(token === revision) {error = e instanceof Error ? e.message : '画像を読み込めません。';clear();}}
    finally {if(token === revision) {checking = false;onchecking(false);}}
  }
</script>
<div class="drop" class:dragging class:locked={disabled || checking} role="group" aria-label={`${label}のドロップ領域`}
  ondragover={e => {e.preventDefault();dragging = !disabled && !checking;}}
  ondragleave={() => dragging = false}
  ondrop={e => {e.preventDefault();dragging = false;if(!disabled && !checking) accept(e.dataTransfer.files);}}>
  <label for={id}><strong>{label}</strong><span>{checking ? '画像を確認中…' : 'ここに画像をドラッグ＆ドロップ'}</span><small>またはファイルを選択 · PNG / JPEG · {maxMiB} MiB以下</small></label>
  <input {id} {name} {required} disabled={disabled || checking} bind:this={input} type="file" accept="image/png,image/jpeg" onchange={() => accept(input.files)}/>
  {#if preview}<img src={preview} alt={`${label}の選択プレビュー`}/>{/if}
  {#if error}<p class="error" role="alert">{error}</p>{/if}
</div>
<style>
.drop{box-sizing:border-box;border:1.5px dashed #82aab1;border-radius:10px;padding:18px;background:#f3f9fa;min-width:0;width:100%;transition:background .15s}.dragging{background:#dcefed;border-color:#176f72}.locked{opacity:.65}label{display:block;color:#254858;cursor:pointer}span,small{display:block;font-size:.85rem;margin-top:5px}small{color:#5c727e}input{display:block;max-width:100%;font:inherit;font-size:.85rem;margin-top:12px}img{display:block;max-width:100%;height:100px;object-fit:contain;margin-top:12px}.error{color:#982c38;font-size:.85rem}input:focus-visible{outline:3px solid #27868c}
</style>
