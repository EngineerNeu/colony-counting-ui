import { json } from '@sveltejs/kit';
import { runPython } from '#lib/server/python.js';
import {verifyReceipt} from '#lib/server/analysis-receipt.js';
import type { RequestHandler } from './$types';
const LIMIT = 20 * 1024 * 1024;
export const POST: RequestHandler = async ({ request }) => {
  const headers = { 'cache-control':'no-store', 'x-content-type-options':'nosniff' };
  // Cookie-free local demo still requires same-origin requests.
  if (request.headers.get('origin') !== new URL(request.url).origin)
    return json({error:'同じ画面から操作してください。'}, {status:403,headers});
  if (!request.headers.get('content-type')?.startsWith('application/json'))
    return json({error:'JSON形式で送信してください。'}, {status:415,headers});
  try {
    const reader = request.body?.getReader();
    if (!reader) return json({error:'入力がありません。'}, {status:400,headers});
    let size = 0;
    const chunks: Uint8Array[] = [];
    while (true) {
      const {done,value} = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > LIMIT) { await reader.cancel(); return json({error:'画像を含む送信全体を20 MiB以下にしてください。'}, {status:413,headers}); }
      chunks.push(value);
    }
    let payload;
    try { payload = JSON.parse(Buffer.concat(chunks).toString('utf8')); }
    catch { return json({error:'JSONを読み込めません。'}, {status:400,headers}); }
    if (!payload || typeof payload !== 'object') return json({error:'入力形式が不正です。'}, {status:400,headers});
    if(payload.operation !== 'validate') {
      if(!Array.isArray(payload.data?.plates) || !payload.data.plates.length || payload.data.plates.length > 10)
        return json({error:'計数するプレートを1〜10枚指定してください。'},{status:422,headers});
      try {
        payload.data.plates.forEach((plate, i) => verifyReceipt(plate.originalImage,plate,payload.receipts?.[i]));
      } catch(error) { return json({error:error.message},{status:422,headers}); }
    }
    const result = await runPython({kind:'clinical_report',operation:payload.operation === 'validate' ? 'validate' : 'pdf',data:payload.data}) as {error?:string; pdf?:string; issues?:string[]; data?:unknown};
    if (result.error) return json({error:result.error},{status:422,headers});
    return json(result,{headers});
  } catch {
    return json({error:'報告書を処理できませんでした。入力サイズとPython環境を確認してください。'}, {status:503,headers});
  }
};
