import { json } from '@sveltejs/kit';
import { runPython } from '#lib/server/python.js';
import type { RequestHandler } from './$types';
const headers = {'cache-control':'no-store', 'x-content-type-options':'nosniff'};
const limit = 20 * 1024 * 1024;
const filename = 'yolo11n_aug_v1.onnx';
async function execute(payload: Record<string, unknown>) {
  try {
    const result = await runPython({kind:'model_admin',...payload}) as Record<string,unknown>;
    return json(result,{status:result.error ? 422 : 200,headers});
  } catch {
    return json({error:'処理中、タイムアウト、またはPythonを起動できませんでした。しばらく待って登録状態を再確認してください。'}, {status:503,headers});
  }
}
export const GET: RequestHandler = async () => execute({operation:'status'});
export const POST: RequestHandler = async ({request}) => {
  if (request.headers.get('origin') !== new URL(request.url).origin)
    return json({error:'同じ管理画面から操作してください。'}, {status:403,headers});
  if (request.headers.get('content-type') !== 'application/octet-stream')
    return json({error:'ONNXファイルを選択してください。'}, {status:415,headers});
  if (request.headers.get('x-model-filename') !== filename || request.headers.get('x-checkpoint-confirmed') !== 'yes')
    return json({error:'指定モデルのファイル名と由来の確認が必要です。'}, {status:400,headers});
  if (Number(request.headers.get('content-length')) > limit)
    return json({error:'モデルは20 MiB以下にしてください。'}, {status:413,headers});
  try {
    const reader = request.body?.getReader();
    if (!reader) return json({error:'ファイルが空です。'}, {status:400,headers});
    const chunks: Uint8Array[] = []; let size = 0;
    while (true) {
      const {done,value} = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > limit) { await reader.cancel(); return json({error:'モデルは20 MiB以下にしてください。'}, {status:413,headers}); }
      chunks.push(value);
    }
    if (!size) return json({error:'ファイルが空です。'}, {status:400,headers});
    return execute({operation:'register',filename,confirmed:true,content:Buffer.concat(chunks).toString('base64')});
  } catch {
    return json({error:'アップロードを読み込めませんでした。'}, {status:400,headers});
  }
};
