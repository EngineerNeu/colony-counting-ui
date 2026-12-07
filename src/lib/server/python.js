import { spawn } from 'node:child_process';
import { resolve } from 'node:path';

let busy = false;
export async function runPython(payload) {
  if (busy) throw new Error('別の処理を実行中です。少し待って再実行してください。');
  busy = true;
  try {
    return await new Promise((resolveResult, reject) => {
      const child = spawn(process.env.PYTHON_BIN || resolve('.venv/bin/python'), [resolve('web_bridge.py')], {
        stdio: ['pipe', 'pipe', 'ignore'], env: { ...process.env, OMP_NUM_THREADS: '1' }
      });
      let chunks = []; let size = 0; let failure;
      const timer = setTimeout(() => { failure = new Error('処理が120秒を超えました。入力と実行環境を確認し、管理画面では登録状態を再確認してください。'); child.kill('SIGKILL'); }, 120000);
      child.on('error', () => { clearTimeout(timer); reject(new Error('Pythonを起動できません。実行環境を確認してください。')); });
      child.stdin.on('error', () => {});
      child.stdout.on('data', (chunk) => {
        size += chunk.length;
        if (size > 128 * 1024 * 1024) {
          failure = new Error('出力が大きすぎます。画像を小さくしてください。'); child.kill('SIGKILL');
        } else chunks.push(chunk);
      });
      child.on('close', (code) => {
        clearTimeout(timer);
        if (failure) return reject(failure);
        if (code !== 0) return reject(new Error('CPU処理に失敗しました。Pythonの依存関係を確認してください。'));
        try { resolveResult(JSON.parse(Buffer.concat(chunks).toString('utf8'))); }
        catch { reject(new Error('処理結果を読み込めませんでした。')); }
      });
      child.stdin.end(JSON.stringify(payload));
    });
  } finally { busy = false; }
}
