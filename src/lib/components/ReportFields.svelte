<script lang="ts">
  import {groups, type Row} from '#lib/reports/model.ts';
  export let group: string;
  export let row: Row;
  export let prefix: string;
  export let keys: string[] | null = null;
  export let readonly = false;
</script>
<div class="fields">
  {#each groups[group].fields.filter(f => !keys || keys.includes(f.key)) as field}
    <label class:wide={field.type === 'textarea'} for={`${prefix}-${field.key}`}>{field.label}
      {#if readonly}<div class="value">{row[field.key] === '' || row[field.key] == null ? '未入力' : row[field.key]}</div>
      {:else if field.type === 'select'}
        <select id={`${prefix}-${field.key}`} bind:value={row[field.key]}>{#each field.options ?? [] as option}<option>{option}</option>{/each}</select>
      {:else if field.type === 'textarea'}
        <textarea id={`${prefix}-${field.key}`} bind:value={row[field.key]} maxlength={field.maxLength} rows="3"></textarea>
      {:else if field.type === 'number'}
        <input id={`${prefix}-${field.key}`} type="number" bind:value={row[field.key]} min={field.min} max={field.max} step={['temperature','duration','volume','dilution','confidence','nms'].includes(field.key) ? 'any' : '1'} />
      {:else}
        <input id={`${prefix}-${field.key}`} type={field.type} bind:value={row[field.key]} maxlength={field.maxLength} autocomplete="off" />
      {/if}
    </label>
  {/each}
</div>
<style>
  .value{padding:8px 0;font-weight:600;overflow-wrap:anywhere}.fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px}.wide{grid-column:1/-1}label{font-size:.88rem;color:#33485b}input,textarea,select{box-sizing:border-box;display:block;width:100%;font:inherit;color:#213547;background:white;border:1px solid #a8b8c8;border-radius:5px;padding:9px;margin-top:5px}
</style>
