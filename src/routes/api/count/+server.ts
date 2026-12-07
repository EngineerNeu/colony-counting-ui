import {json} from '@sveltejs/kit';
import {runPython} from '#lib/server/python.js';
import {issueReceipt} from '#lib/server/analysis-receipt.js';
import type {RequestHandler} from './$types';
const headers = {'cache-control':'no-store','x-content-type-options':'nosniff'};
export const POST: RequestHandler = async ({request}) => {
  if(request.headers.get('origin') !== new URL(request.url).origin) return json({error:'同じ画面から操作してください。'},{status:403,headers});
  if(!request.headers.get('content-type')?.startsWith('application/json')) return json({error:'JSON形式で送信してください。'},{status:415,headers});
  try {
    const reader = request.body?.getReader();
    if(!reader) return json({error:'画像がありません。'},{status:400,headers});
    const chunks: Uint8Array[] = [];let size=0;
    while(true) {
      const {done,value} = await reader.read();if(done) break;
      size+=value.byteLength;
      if(size>8*1024*1024) {await reader.cancel();return json({error:'画像は5 MiB以下にしてください。'},{status:413,headers});}
      chunks.push(value);
    }
    let payload;
    try {payload = JSON.parse(Buffer.concat(chunks).toString('utf8'));} catch {return json({error:'入力を読み込めません。'},{status:400,headers});}
    if(!payload || typeof payload.image !== 'string' || payload.demoOnly !== true) return json({error:'画像と架空データの確認が必要です。'},{status:400,headers});
    const result = await runPython({kind:'clinical_count',image:payload.image,demoOnly:true}) as {error?:string;analysis?:Record<string,unknown>;reasons?:string[]};
    if(result.error) return json({error:result.error},{status:422,headers});
    return json({...result,receipt:issueReceipt(payload.image,result.analysis)},{headers});
  } catch {return json({error:'AI計数を実行できません。処理中の場合は待って再実行し、Python・モデル環境を確認してください。'},{status:503,headers});}
};
