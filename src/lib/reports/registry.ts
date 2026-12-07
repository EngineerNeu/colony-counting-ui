import {emptyRow, groups, type Row} from './model.ts';
export const REGISTRY_KEY = 'colony-demo-registry-v1';
export const hospitalKeys = ['hospital','laboratory'];
export type Registry = {version:1; hospital: Row; patients: Row[]};
export function emptyRegistry(): Registry { return {version:1,hospital:{hospital:'',laboratory:''},patients:[]}; }
function validateRow(value: unknown, group: string, keys: string[]): Row {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error('登録情報の形式が不正です。');
  const row = value as Row;
  if (Object.keys(row).some(k => !keys.includes(k))) throw new Error('未対応の登録項目があります。');
  const result: Row = {};
  for (const f of groups[group].fields.filter(f => keys.includes(f.key))) {
    const v = row[f.key] ?? '';
    if (v === '') { result[f.key] = ''; continue; }
    if (f.type === 'number') {
      if (typeof v !== 'number' || !Number.isInteger(v) || v < f.min || v > f.max) throw new Error(`${f.label}の数値が不正です。`);
    } else {
      if (typeof v !== 'string' || v.length > f.maxLength) throw new Error(`${f.label}の文字数・形式が不正です。`);
      if (f.options && !f.options.includes(v)) throw new Error(`${f.label}を選択してください。`);
      if (f.type === 'date') {
        const date = new Date(v + 'T00:00:00Z');
        const today = new Date();
        const localToday = `${today.getFullYear()}-${String(today.getMonth()+1).padStart(2,'0')}-${String(today.getDate()).padStart(2,'0')}`;
        if (!/^\d{4}-\d{2}-\d{2}$/.test(v) || Number(v.slice(0,4)) < 1 || isNaN(date.getTime()) || date.toISOString().slice(0,10) !== v || v > localToday) throw new Error('生年月日を確認してください。');
      }
    }
    result[f.key] = typeof v === 'string' ? v.trim() : v;
  }
  return result;
}
export function validateRegistry(value: unknown): Registry {
  const data = value as Registry;
  if (!data || data.version !== 1 || !Array.isArray(data.patients) || data.patients.length > 100) throw new Error('登録情報が不正、または患者が100件を超えています。');
  const hospital = validateRow(data.hospital,'institution',hospitalKeys);
  const patients = data.patients.map(p => validateRow(p,'patient',groups.patient.fields.map(f => f.key)));
  const ids = new Set();
  for (const patient of patients) {
    if (!patient.patientId || !patient.name) throw new Error('患者IDと氏名を入力してください。');
    if (ids.has(patient.patientId)) throw new Error('患者IDが重複しています。');
    ids.add(patient.patientId);
  }
  return {version:1,hospital,patients};
}
export function readRegistry(): Registry {
  try {
    const raw = localStorage.getItem(REGISTRY_KEY);
    if (!raw) return emptyRegistry();
    if (raw.length > 500000) throw new Error();
    return validateRegistry(JSON.parse(raw));
  } catch { throw new Error('登録情報を読み込めません。ブラウザーの保存設定、または登録画面の「登録情報をすべて削除」を確認してください。'); }
}
export function saveRegistry(data: Registry): Registry {
  const checked = validateRegistry(data);
  try { localStorage.setItem(REGISTRY_KEY,JSON.stringify(checked)); }
  catch { throw new Error('ブラウザーに保存できません。保存設定・空き容量を確認してください。'); }
  return checked;
}
export function selectedPatient(registry: Registry, id: string): Row {
  return {...(registry.patients.find(p => p.patientId === id) || emptyRow('patient'))};
}
