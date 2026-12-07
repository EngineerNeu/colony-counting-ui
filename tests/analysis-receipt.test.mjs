import {test} from 'node:test';
import assert from 'node:assert/strict';
import {issueReceipt,verifyReceipt} from '../src/lib/server/analysis-receipt.js';
const analysis = {aiUsed:'使用',candidateCount:3,overlayImage:'synthetic-overlay',model:'yolo11n_aug_v1',checkpoint:'test-hash',confidence:0.35,nms:0.45,analyzedAt:'2026-12-07T12:00',analysisSource:'このアプリのCPU AI計数',inputSize:640,maxDet:1500};
test('receipt binds original, overlay, AI count and metadata; human correction is separate',() => {
  const token = issueReceipt('synthetic-image',analysis);
  assert.doesNotThrow(() => verifyReceipt('synthetic-image',{...analysis,confirmedCount:2,plateId:'DEMO'},token));
  for(const [key,value] of Object.entries({candidateCount:99,overlayImage:'changed',model:'other',confidence:0.5,analyzedAt:'changed',analysisSource:'manual',maxDet:1}))
    assert.throws(() => verifyReceipt('synthetic-image',{...analysis,[key]:value},token));
  assert.throws(() => verifyReceipt('other-image',analysis,token));
  for(const suffix of ['x','.','!']) assert.throws(() => verifyReceipt('synthetic-image',analysis,token+suffix));
  assert.throws(() => verifyReceipt('synthetic-image',analysis,undefined));
  assert.throws(() => verifyReceipt('synthetic-image',analysis,'bad'));
});
test('same image may have multiple independent analysis receipts',() => {
  const first = issueReceipt('same',analysis);
  const next = {...analysis,analyzedAt:'2026-12-07T12:01'};
  const second = issueReceipt('same',next);
  assert.doesNotThrow(() => verifyReceipt('same',analysis,first));
  assert.doesNotThrow(() => verifyReceipt('same',next,second));
  assert.throws(() => verifyReceipt('same',analysis,second));
});
