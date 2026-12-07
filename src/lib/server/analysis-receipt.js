import {createHmac, createHash, randomBytes, timingSafeEqual} from 'node:crypto';
const secret = randomBytes(32);
export const analysisKeys = ['aiUsed','candidateCount','model','checkpoint','confidence','nms','analyzedAt','analysisSource','inputSize','maxDet'];
const hash = value => createHash('sha256').update(value).digest('hex');
function evidence(image, analysis) {
  if(typeof image !== 'string' || typeof analysis?.overlayImage !== 'string') throw new Error('画像をAIで再計数してください。');
  return {original:hash(image),overlay:hash(analysis.overlayImage),...Object.fromEntries(analysisKeys.map(k => [k,analysis[k]]))};
}
export function issueReceipt(image, analysis) {
  const payload = Buffer.from(JSON.stringify(evidence(image,analysis))).toString('base64url');
  return payload + '.' + createHmac('sha256',secret).update(payload).digest('base64url');
}
export function verifyReceipt(image, analysis, token) {
  if(typeof token !== 'string' || token.length > 4096) throw new Error('全画像をAIで計数してからPDFを作成してください。');
  const parts = token.split('.');
  const [payload,signature] = parts;
  const actual = Buffer.from(signature || '', 'base64url');
  const expected = createHmac('sha256',secret).update(payload || '').digest();
  if(parts.length !== 2 || !/^[A-Za-z0-9_-]{43}$/.test(signature || '') || actual.length !== expected.length || !timingSafeEqual(actual,expected) ||
    payload !== Buffer.from(JSON.stringify(evidence(image,analysis))).toString('base64url'))
    throw new Error('AI計数結果を確認できません。画像を再計数し、検査者確認をやり直してください。');
}
