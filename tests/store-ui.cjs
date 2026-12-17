// Browser response fixtures only: no real customer data, email or database write.
// Adapted for TKT-12 cutover: legacy /pages/store*.html bridges redirect seamlessly to /store/*.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const dist=path.join(__dirname,'../dist');
const SHOTS='/tmp/dsgn/r30/shots';fs.mkdirSync(SHOTS,{recursive:true});
const SLUGS=[
 ['content-review','工业级内容审核','Industrial-grade content review'],
 ['storyboard','商品分镜','Product storyboard'],
 ['data-collect','外部数据采集','External data collection'],
 ['ad-diagnosis','广告诊断','Ad diagnosis'],
 ['viral-remake','爆款复刻','Viral video remake'],
 ['user-sentiment-analysis','用户情绪分析','User sentiment analysis'],
 ['voc-opportunity-insight','VOC 机会点洞察','VOC opportunity insight'],
 ['voc-nps-estimation','VOC NPS 测算','VOC NPS estimation'],
];
const MIME={
 '.html':'text/html; charset=utf-8',
 '.js':'text/javascript; charset=utf-8',
 '.css':'text/css; charset=utf-8',
 '.txt':'text/plain; charset=utf-8',
 '.svg':'image/svg+xml',
 '.png':'image/png',
 '.webp':'image/webp',
 '.woff2':'font/woff2',
 '.json':'application/json; charset=utf-8',
};
(async()=>{
 const browser=await chromium.launch({channel:'chrome'});
 const context=await browser.newContext({permissions:['clipboard-read','clipboard-write']});
 const page=await context.newPage();page.setDefaultTimeout(8000);
 const errors=[];page.on('pageerror',error=>errors.push(error.message));
 let authenticated=false,productUpdates=true,signups={},statuses=Object.fromEntries(SLUGS.map(([slug])=>[slug,'preparing'])),signupAttempts=0,lastSignup=null;
 const session=()=>({authenticated,user:authenticated?{id:'fixture-user',display_name:'Fixture user'}:null,csrf_token:'fixture-csrf'});
 const workflows=()=>({authenticated,product_updates:authenticated?productUpdates:null,items:SLUGS.map(([slug,zh,en])=>({slug,status:statuses[slug],name_zh:zh,name_en:en,signup:signups[slug]||null}))});
 await page.route('**/*',route=>{
  const req=route.request(),url=new URL(req.url()),json=(data,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(data)});
  if(url.pathname==='/api/auth/session')return json(session());
  if(url.pathname==='/api/store/workflows')return json(workflows());
  if(url.pathname==='/api/store/signups'){
   signupAttempts++;lastSignup=req.postDataJSON();assert.equal(req.headers()['x-csrftoken'],'fixture-csrf','signup sends the CSRF token');
   signups[lastSignup.workflow]={notify:lastSignup.notify,created_at:'2026-12-05T10:00:00+00:00'};
   return json({workflow:lastSignup.workflow,notify:lastSignup.notify,created_at:signups[lastSignup.workflow].created_at,created:true},201);
  }
  if(url.pathname==='/api/account/profile')return json({display_name:'Fixture user',email:'fixture@example.test',avatar_url:null});
  if(url.pathname==='/api/account/preferences')return json({product_updates:productUpdates});
  if(url.pathname==='/api/account/notifications/summary')return json({user_id:'fixture-user',unread_count:0});
  if(url.pathname==='/api/account/sessions')return json({items:[],next_offset:null});
  if(url.pathname==='/api/account/deletion-eligibility')return json({available:false,eligible:false,blockers:[],policy_version:'fixture-policy',request:null});
  if(url.pathname.startsWith('/api/'))return json({items:[]},200);
  let file=path.join(dist,decodeURIComponent(url.pathname));
  if(fs.existsSync(file)&&fs.statSync(file).isDirectory())file=path.join(file,'index.html');
  if(fs.existsSync(file)&&fs.statSync(file).isFile())return route.fulfill({contentType:MIME[path.extname(file)]||'application/octet-stream',body:fs.readFileSync(file)});
  return route.fulfill({status:404,body:''});
 });
 const shot=name=>page.screenshot({path:path.join(SHOTS,name),fullPage:true});

 // 1. Legacy catalog bridge (Chinese) -> /store/
 await page.setViewportSize({width:1440,height:1000});
 await page.goto('http://127.0.0.1/pages/store.html');
 await page.waitForURL('http://127.0.0.1/store/');
 await page.locator('[data-capability-card]').first().waitFor();
 assert.ok((await page.locator('[data-capability-card]').count())>=2,'catalog renders paginated capability cards');
 const searchInput=page.locator('input[type="search"]').first();
 await searchInput.fill('分镜');
 await page.locator('[data-capability-card="storyboard"]').waitFor();
 assert.equal(await page.locator('[data-capability-card]').count(),1,'search narrows the V2 catalog grid to storyboard');
 await searchInput.fill('');
 await shot('store-zh-1440.png');
 await page.setViewportSize({width:390,height:844});await page.waitForTimeout(200);await shot('store-zh-390.png');

 // 2. Legacy catalog bridge (English) -> /store/en/
 await page.setViewportSize({width:1440,height:1000});
 await page.goto('http://127.0.0.1/pages/store-en.html');
 await page.waitForURL('http://127.0.0.1/store/en/');
 await page.locator('[data-capability-card]').first().waitFor();
 await page.locator('input[type="search"]').first().fill('storyboard');
 await page.locator('[data-capability-card="storyboard"]').waitFor();
 assert.equal(await page.locator('[data-capability-card]').count(),1,'English search narrows to Product storyboard');
 await shot('store-en-1440.png');

 // 3. Detail bridge, anonymous: guest signup CTA routes to sign-in with return=/store/detail/viral-remake/
 await page.goto('http://127.0.0.1/pages/store-viral-remake.html');
 await page.waitForURL('http://127.0.0.1/store/detail/viral-remake/');
 const guestLink=page.locator('main a[href*="/pages/auth.html?return="]').first();
 await guestLink.waitFor();
 await shot('detail-zh-anonymous-1440.png');
 await Promise.all([page.waitForURL(/\/pages\/auth\.html\?return=/),guestLink.click()]);
 assert.ok(decodeURIComponent(page.url()).includes('auth.html?return=/store/detail/viral-remake/'),'anonymous signup returns to /store/detail/viral-remake/: '+page.url());

 // 4. Detail bridge, signed in: register demand with CSRF + follow profile#notifications link
 authenticated=true;productUpdates=false;
 await page.goto('http://127.0.0.1/pages/store-viral-remake.html');
 await page.waitForURL('http://127.0.0.1/store/detail/viral-remake/');
 const signupBtn=page.getByRole('button',{name:/登记上架通知/});
 await signupBtn.waitFor();
 await signupBtn.click();
 assert.deepEqual(lastSignup,{workflow:'viral-remake',notify:true},'signup posts workflow and notify flag');
 assert.equal(signupAttempts,1,'signup posted once');
 const notifySettingsLink=page.locator('a[href="/pages/profile.html#notifications"]');
 await notifySettingsLink.waitFor();
 await shot('detail-zh-done-1440.png');

 await Promise.all([page.waitForURL('**/pages/profile.html#notifications'),notifySettingsLink.click()]);
 const toggle=page.getByRole('switch',{name:'产品动态'});await toggle.waitFor();
 assert.equal(await toggle.isChecked(),false,'the switch shows product updates off');
 assert.equal(await page.locator('[data-profile-view="information"][aria-current="page"]').count()>0,true,'personal information stays current settings view');
 await shot('profile-notifications-zh-1440.png');

 // 5. English detail bridges: preparing signup flow (storyboard) + runnable detail flow (ad-diagnosis)
 signups={};authenticated=true;
 await page.goto('http://127.0.0.1/pages/store-storyboard-en.html');
 await page.waitForURL('http://127.0.0.1/store/en/detail/storyboard/');
 const enSignupBtn=page.getByRole('button',{name:/Subscribe for Launch Notice/i});
 await enSignupBtn.waitFor();
 await enSignupBtn.click();
 assert.deepEqual(lastSignup,{workflow:'storyboard',notify:true});
 await page.locator('a[href="/pages/profile-en.html#notifications"]').waitFor();
 await shot('detail-en-done-1440.png');
 await page.goto('http://127.0.0.1/pages/store-ad-diagnosis-en.html');
 await page.waitForURL('http://127.0.0.1/store/en/detail/ad-diagnosis/');
 await page.locator('[data-deliverable-anatomy="true"]').waitFor();

 // 6. Mobile 390x844 detail bridge check
 await page.setViewportSize({width:390,height:844});
 authenticated=false;
 await page.goto('http://127.0.0.1/pages/store-content-review.html');
 await page.waitForURL('http://127.0.0.1/store/detail/content-review/');
 await page.locator('[data-deliverable-anatomy="true"]').waitFor();
 const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>document.documentElement.clientWidth);
 assert.equal(overflow,false,'no horizontal overflow at 390px');
 await shot('detail-zh-anonymous-390.png');

 assert.deepEqual(errors,[],'no page errors: '+errors.join(' | '));
 await browser.close();

 // Static release checks: all 32 legacy bridge HTMLs + sitemap isolation
 const bridgeFiles=fs.readdirSync(path.join(dist,'pages')).filter(name=>/^store.*\.html$/.test(name));
 assert.equal(bridgeFiles.length,32,'expected 32 bilingual legacy bridge HTML files');
 for(const file of bridgeFiles){
  const html=fs.readFileSync(path.join(dist,'pages',file),'utf8');
  for(const term of ['SV-Agent','AD Agent','<h2>来源</h2>','<h2>Source</h2>','store-card__src'])assert.ok(!html.includes(term),file+' has no '+term);
  assert.ok(html.includes('<meta name="robots" content="noindex,nofollow">'),file+': noindex,nofollow');
  assert.ok(html.includes('深圳市众妙之门科技有限公司')&&html.includes('粤ICP备2026173751号'),file+': legal ICP footer');
 }
 assert.ok(!fs.readFileSync(path.join(dist,'sitemap.xml'),'utf8').includes('store'),'store stays out of the sitemap');
 console.log('Store UI contracts passed: 32 legacy bridges, V2 catalog & search, signup CSRF + profile notifications, English parity, noindex');
})().catch(error=>{console.error(error);process.exit(1);});
