import definitions from './fields.json';
export type Value = string | number | null;
export type Row = Record<string, Value>;
export type Field = { key: string; label: string; type: string; options?: string[]; min?: number; max?: number; maxLength: number };
export const groups = definitions as Record<string, {title: string; fields: Field[]}>;
export type ReportState = 'draft' | 'review_pending' | 'reviewed' | 'approved_demo';
export const states: Record<ReportState, string> = {draft:'下書き', review_pending:'確認待ち', reviewed:'検査者確認済み', approved_demo:'デモ承認済み'};
export type Report = {
  version: '1.0'; demoOnly: boolean; status: ReportState;
  institution: Row; patient: Row; specimen: Row; findings: Row; review: Row;
  cultures: Row[]; plates: Row[]; morphologies: Row[];
};
export function emptyRow(group: string): Row {
  return Object.fromEntries(groups[group].fields.map(f => [f.key, f.options?.[0] ?? '']));
}
export function newReport(): Report {
  return {version:'1.0', demoOnly:false, status:'draft', institution:emptyRow('institution'), patient:emptyRow('patient'), specimen:emptyRow('specimen'), findings:emptyRow('findings'), review:emptyRow('review'), cultures:[{...emptyRow('culture'),cultureId:'C-1'}], plates:[{...emptyRow('plate'),plateId:'P-1',cultureId:'C-1',addedCount:0,excludedCount:0}], morphologies:[]};
}
export function demoReport(): Report {
  const r = newReport();
  Object.assign(r.institution, {hospital:'架空みらい病院（教育デモ）',laboratory:'架空検査部',department:'架空診療科',physician:'架空 依頼医',requestId:'DEMO-REQ-001',reportId:'DEMO-REPORT-001',requestedAt:'2026-12-01T09:00'});
  Object.assign(r.patient,{patientId:'DEMO-PATIENT-001',name:'架空 花子',age:40,encounter:'外来'});
  Object.assign(r.specimen,{specimenId:'DEMO-SPECIMEN-001',kind:'その他',site:'教育用模擬検体',condition:'架空の記録',collectedAt:'2026-12-01T09:00',receivedAt:'2026-12-01T10:00'});
  Object.assign(r.cultures[0],{medium:'模擬培地',temperature:35,atmosphere:'好気',startedAt:'2026-12-01T11:00',endedAt:'2026-12-02T11:00',duration:24});
  Object.assign(r.plates[0],{aiUsed:'未使用',candidateCount:'',addedCount:0,excludedCount:0,comment:'架空検体の入力例です。原画像を添付してAI計数してください。'});
  r.review.author='架空 作成者';
  r.findings.other='教育用の架空入力です。臨床判定は行いません。';
  return r;
}
export function suggestion(row: Row): number | null {
  if (row.aiUsed !== '使用' || row.candidateCount === '' || row.candidateCount == null) return null;
  const n = Number(row.candidateCount) + Number(row.addedCount || 0) - Number(row.excludedCount || 0);
  return Number.isInteger(n) && n >= 0 ? n : null;
}
