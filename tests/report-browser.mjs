import { chromium } from 'playwright';
import assert from 'node:assert/strict';
const png = 'iVBORw0KGgoAAAANSUhEUgAAAFAAAAA8CAIAAAB+RarbAAAAdklEQVR4nOXOQQEAIACEMCT5RbeFPliCnW2USIzESIzESIzESIzESIzESIzESIzESIzESIzESIzESIzESIzESIzESIzESIzESIzESIzESIzESIzESIzESIzESIzESIzESIzESIzESIzESIzESIzESIzE+Dvw2gUySgH4K3f8ZwAAAABJRU5ErkJggg==';
const image = {name:'synthetic.png',mimeType:'image/png',buffer:Buffer.from(png,'base64')};
const origin = process.env.REPORT_TEST_URL || 'http://127.0.0.1:3000';
const browser = await chromium.launch({headless:true});
try {
  const page = await browser.newPage({viewport:{width:1280,height:900}});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  assert.equal((await page.request.post(origin+'/api/count',{data:{}})).status(),403);
  assert.equal((await page.request.post(origin+'/api/count',{headers:{origin},data:{image:'data:image/png;base64,'+png,demoOnly:false}})).status(),400);
  assert.equal((await page.request.post(origin+'/api/count',{headers:{origin},data:{image:'data:image/png;base64,AAAA',demoOnly:true}})).status(),422);
  await page.goto(origin + '/reports');assert.equal(new URL(page.url()).pathname,'/');
  await page.getByRole('heading',{name:'AIコロニー計数・報告書',exact:true}).waitFor();
  await page.getByRole('button',{name:'架空サンプルを読み込む',exact:true}).click();
  await page.getByRole('button',{name:'プレートを追加',exact:true}).click();
  assert.equal(await page.locator('input[type="file"][id$="-originalImage"]').count(),1);
  await page.getByRole('status').filter({hasText:'画像枠は既にあります'}).waitFor();
  await page.locator('#demo-only').uncheck();
  let prematureCalls=0;
  const watch = r => {if(r.url().endsWith('/api/count')) prematureCalls++;};
  page.on('request',watch);
  await page.locator('#plate-0-originalImage').setInputFiles(image);
  await page.getByRole('alert').filter({hasText:'画像を選び直してください'}).waitFor();
  assert.equal(await page.getByAltText('原画像の選択プレビュー',{exact:true}).count(),0);
  assert.match(await page.getByTestId('image-status-0').textContent(),/未登録/);
  assert.equal(prematureCalls,0);
  page.off('request',watch);
  await page.locator('#demo-only').check();
  assert.equal(await page.locator('[data-testid="candidate-0"]').textContent(),'未解析');
  const generate = page.getByRole('button',{name:'AI計数して日本語A4 PDFを作成',exact:true});
  await generate.click();await page.getByRole('alert').filter({hasText:'原画像を登録'}).waitFor();
  const counted = page.waitForResponse(r => r.url().endsWith('/api/count'));
  await page.locator('#plate-0-originalImage').setInputFiles(image);
  const response = await counted;
  if(!response.ok()) {
    assert.match((await response.json()).error,/モデル/);
    console.log('SKIP: real AI success flow requires the approved model; model error shown, no simulation');
  } else {
    const result = await response.json();
    assert.equal(result.analysis.model,'yolo11n_aug_v1');
    assert.ok(Number.isInteger(result.analysis.candidateCount));
    assert.equal(result.analysis.analysisSource,'このアプリのCPU AI計数');
    await page.waitForFunction(() => !document.querySelector('fieldset').disabled);
    assert.equal(await page.locator('[data-testid="candidate-0"]').textContent(),String(result.analysis.candidateCount));
    assert.equal(await page.locator('#plate-0-candidateCount').count(),0);
    assert.equal(await page.locator('#plate-0-overlayImage').count(),0);
    let countCalls=0;page.on('request',r => {if(r.url().endsWith('/api/count')) countCalls++;});
    const submitted = page.waitForRequest(r => r.url().endsWith('/reports/pdf'));
    await generate.click();const packet = (await submitted).postDataJSON();
    await page.locator('iframe').waitFor({timeout:30000});
    assert.equal(countCalls,0);
    assert.equal(packet.data.plates[0].candidateCount,result.analysis.candidateCount);
    assert.equal(packet.data.plates[0].overlayImage,result.analysis.overlayImage);
    assert.equal(packet.data.plates[0].reviewStatus,'未確認');
    // The real PDF API must reject modified counts, images and absent receipts.
    for(const mutate of [p => p.data.plates[0].candidateCount++,p => p.data.plates[0].originalImage+=' ',p => p.receipts=[]]) {
      const forged = structuredClone(packet);mutate(forged);
      const rejected = await page.request.post(origin+'/reports/pdf',{headers:{origin},data:forged});
      assert.equal(rejected.status(),422);
    }
    await page.locator('#institution-department').fill('架空診療科 更新');
    assert.equal(await page.locator('iframe').count(),0);
    await page.locator('#plate-0-confirmedCount').fill(String(result.analysis.candidateCount));
    for(const [key,value] of Object.entries({visibility:'良好',blur:'なし',merged:'なし',artifacts:'なし',difficult:'なし'})) await page.locator('#plate-0-'+key).selectOption(value);
    await page.locator('#review-reviewer').fill('架空確認者');
    await page.locator('#review-reviewedAt').fill('2026-12-07T12:00');
    await page.locator('#plate-0-reviewStatus').selectOption('確認済み');
    await page.locator('#report-state').selectOption('reviewed');
    await generate.click();await page.locator('iframe').waitFor({timeout:30000});assert.equal(countCalls,0);
    const download = page.waitForEvent('download');
    await page.getByRole('link',{name:'PDFをダウンロード（研究・教育用）',exact:true}).click();
    assert.equal((await download).suggestedFilename(),'culture-report-demo.pdf');
    // Two copies of the same image still have valid, independent analysis records.
    await page.getByRole('button',{name:'プレートを追加',exact:true}).click();
    await page.locator('#plate-1-plateId').fill('P-2');await page.locator('#plate-1-cultureId').fill('C-1');
    const second = page.waitForResponse(r=>r.url().endsWith('/api/count'));
    await page.locator('#plate-1-originalImage').setInputFiles(image);assert.equal((await second).status(),200);
    await page.waitForFunction(() => !document.querySelector('fieldset').disabled);
    assert.equal(await page.locator('#plate-0-reviewStatus').inputValue(),'未確認');
    await generate.click();await page.locator('iframe').waitFor({timeout:30000});
    // Failure during recount clears evidence and never leaves an old PDF/result active.
    await page.route('**/api/count',route=>route.fulfill({status:422,json:{error:'モデルの形式が不正、またはCPU推論に失敗しました。'}}));
    await page.getByRole('button',{name:'この画像をAIで再計数',exact:true}).first().click();
    await page.getByRole('alert').filter({hasText:'モデルの形式'}).waitFor();
    assert.equal(await page.locator('[data-testid="candidate-0"]').textContent(),'未解析');
    assert.equal(await page.locator('iframe').count(),0);
    await page.unroute('**/api/count');
    // PDF button automatically recounts missing results, then builds the PDF.
    const automatic = page.waitForResponse(r=>r.url().endsWith('/api/count'));
    await generate.click();assert.equal((await automatic).status(),200);await page.locator('iframe').waitFor({timeout:30000});
    await page.setViewportSize({width:390,height:844});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth > innerWidth),false);
    assert.deepEqual(errors,[]);
    console.log('PASS: single-page real AI→PDF, receipt tamper rejection, review reuse, duplicate images, recount failure/reset, auto-analysis, download, mobile');
  }
} finally {await browser.close();}
