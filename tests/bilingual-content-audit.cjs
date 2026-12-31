const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const read=name=>fs.readFileSync(new URL('../'+name,'file://'+__filename),'utf8');
const chinese=read('src/pages/docs-page.js').split('window.SAGE_DOCS_EN : ')[1].split('\n  ];')[0]+'\n  ]';
const zh=vm.runInNewContext(chinese),context={window:{}};
vm.runInNewContext(read('src/pages/docs-articles-en.js'),context);const en=context.window.SAGE_DOCS_EN;
assert.equal(en.length,40);assert.equal(JSON.stringify(en.map(item=>item[0])),JSON.stringify(zh.map(item=>item[0])));
assert.equal(new Set(en.map(item=>item[1])).size,new Set(zh.map(item=>item[1])).size);
for(let i=0;i<40;i++){
 assert.equal(en[i][4].length,zh[i][4].length,en[i][0]);
 for(let j=0;j<zh[i][4].length;j++){
  assert.equal(en[i][4][j].length,zh[i][4][j].length,`${en[i][0]} section ${j}`);
  for(let k=1;k<zh[i][4][j].length;k++)if(typeof zh[i][4][j][k]==='object')assert.equal(en[i][4][j][k].list.length,zh[i][4][j][k].list.length);
 }
 assert.ok(!/[\u4e00-\u9fff]/.test(JSON.stringify(en[i])),en[i][0]);
}
for(const name of ['team','enterprise','docs']){
 const page=read('pages/'+name+'-en.html');assert.ok(page.includes('class="content-site'));assert.ok(page.includes('lang="en"'));
 const body=page.split('<main')[1].split('</main>')[0];assert.ok(!/[\u4e00-\u9fff]/.test(body),name);
 assert.ok(!page.includes('class="r-nav"'),name+' must use the approved shared navigation');
}
assert.ok(read('pages/docs-en.html').includes('src="docs-articles-en.js?v='));
const {execFileSync}=require('node:child_process'),os=require('node:os'),path=require('node:path');
const repoRoot=path.resolve(__dirname,'..');
const englishPages=['index-en.html',...fs.readdirSync(path.join(repoRoot,'pages')).filter(n=>n.endsWith('-en.html')).sort().map(n=>'pages/'+n)];
const tmpScript=path.join(os.tmpdir(),`sage-inline-audit-${process.pid}.js`);
let inlineChecked=0;
for(const file of englishPages){
 const abs=path.join(repoRoot,file);
 assert.ok(fs.existsSync(abs),`Missing English build page: ${file}`);
 const html=fs.readFileSync(abs,'utf8');
 for(const [,attrs,body] of html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)){
  if(/\bsrc\s*=/i.test(attrs)||!body.trim())continue;
  fs.writeFileSync(tmpScript,body,'utf8');
  try{execFileSync(process.execPath,['--check',tmpScript],{stdio:'pipe'});}
  catch(error){assert.fail(`${file}: inline <script> failed node --check: ${String(error.stderr||error.message).split('\n').slice(0,2).join(' ')}`);}
  inlineChecked++;
 }
 let visible=html
  .replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi,' ')
  .replace(/<style\b[^>]*>[\s\S]*?<\/style>/gi,' ')
  .replace(/<!--[\s\S]*?-->/g,' ')
  .replace(/<(?!(?:html|script|style)\b)([a-z][a-z0-9:-]*)\b[^>]*\bdata-fallback-lang\s*=\s*["']zh["'][^>]*>[\s\S]*?<\/\1>/gi,' ')
  .replace(/<(?!(?:html|script|style)\b)([a-z][a-z0-9:-]*)\b[^>]*\blang\s*=\s*["']zh-CN["'][^>]*>[\s\S]*?<\/\1>/gi,' ')
  .replace(/<[^>]+>/g,' ')
  .replace(/&[a-z#0-9]+;/gi,' ');
 const mixed=visible.match(/[A-Za-z][\u4e00-\u9fff]|[\u4e00-\u9fff][A-Za-z]/);
 assert.equal(mixed,null,`${file}: visible DOM contains mixed Chinese-English gibberish: ${mixed&&mixed[0]}`);
 const hanzi=visible.match(/[\u4e00-\u9fff]+/);
 assert.equal(hanzi,null,`${file}: visible DOM contains residual Chinese text: ${hanzi&&hanzi[0]}`);
 for(const bad of ['You的出海','按Results付费'])assert.ok(!html.includes(bad),`${file}: residual corrupted localization ${bad}`);
 const collapsed=[...html.matchAll(/\ben\s*\?\s*(['"])(.*?)\1\s*:\s*\1\2\1/g)].map(m=>m[0]);
 assert.equal(collapsed.length,0,`${file}: collapsed bilingual ternary: ${collapsed.slice(0,3).join(', ')}`);
}
fs.rmSync(tmpScript,{force:true});
const indexEnSize=fs.statSync(path.join(repoRoot,'index-en.html')).size;
assert.ok(indexEnSize<600*1024,`index-en.html must stay under 600KB, got ${indexEnSize} bytes`);
const trialEn=read('pages/trial-en.html');
assert.ok(trialEn.includes('href="auth-en.html?return=%2Fpages%2Ftrial-en.html"'),'trial-en.html must return to English trial page');
assert.ok(!trialEn.includes('return=%2Fpages%2Ftrial.html'),'trial-en.html must not return to Chinese trial page');
assert.ok(trialEn.includes('Enable JavaScript to view trial details and availability.'),'trial-en.html noscript must use neutral English copy');
assert.ok(!trialEn.includes('查看体验说明.')&&!trialEn.includes('真实任务尚未开放'),'trial-en.html must not keep corrupted or stale fallback copy');
for(const name of ['profile','notifications']){
 const page=read(`pages/${name}-en.html`);
 assert.ok(page.includes('return=%2Fpages%2Fprofile-en.html'),`${name}-en.html must return to English profile page`);
 assert.ok(!page.includes('return=%2Fpages%2Fprofile.html'),`${name}-en.html must not return to Chinese profile page`);
}
for(const [name,bad,good] of [
 ['pricing','Payments are not available','Enable JavaScript to view plans and current availability.'],
 ['checkout','Payments are not available','Enable JavaScript to view plans, prices and current availability.'],
 ['trial','Live tasks are not available','Enable JavaScript to view trial details and availability.'],
]){
 const page=read(`pages/${name}-en.html`);
 assert.ok(page.includes(good),`${name}-en.html noscript must use neutral availability copy`);
 assert.ok(!page.includes(bad),`${name}-en.html must not keep stale noscript copy`);
}

// STORE-08: English catalog and runtime-rendered homepage copy must be clean, not just the static DOM.
const collectStrings=(value,out=[])=>{if(typeof value==='string')out.push(value);else if(Array.isArray(value))value.forEach(item=>collectStrings(item,out));else if(value&&typeof value==='object')Object.values(value).forEach(item=>collectStrings(item,out));return out;};
const assertNoHanzi=(strings,label)=>{for(const text of strings){assert.ok(!/[\u4e00-\u9fff]/.test(text),`${label} contains Chinese: ${String(text).slice(0,80)}`);}};
const indexHtml=read('index-en.html');
const inlineScriptBodies=[...indexHtml.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)].filter(([,attrs,body])=>!/\bsrc\s*=/i.test(attrs)&&body.trim()).map(match=>match[2]);
const catalogScript=inlineScriptBodies.find(body=>/window\.SAGE_CATALOG\s*=\s*\{/.test(body));
assert.ok(catalogScript,'index-en.html must inline the SAGE_CATALOG data');
assert.ok(!/[\u4e00-\u9fff]/.test(catalogScript),'index-en.html inline catalog must contain no Chinese text');
const inlineCatalogContext={window:{}};
vm.runInNewContext(catalogScript,inlineCatalogContext);
const inlineCatalog=inlineCatalogContext.window.SAGE_CATALOG;
assert.equal(inlineCatalog.people.length,50);assert.equal(inlineCatalog.scenes.length,10);
assertNoHanzi(collectStrings(inlineCatalog),'index-en.html inline catalog');
const externalCatalogContext={window:{}};
vm.runInNewContext(read('pages/catalog-data-en.js'),externalCatalogContext);
const externalCatalog=externalCatalogContext.window.SAGE_CATALOG;
assert.equal(externalCatalog.people.length,50);assert.equal(externalCatalog.scenes.length,10);
assertNoHanzi(collectStrings(externalCatalog),'pages/catalog-data-en.js');
assert.equal(JSON.stringify(externalCatalog.scenes.map(scene=>scene.title)),JSON.stringify(inlineCatalog.scenes.map(scene=>scene.title)));
assert.equal(JSON.stringify(externalCatalog.people.map(person=>[person.name,person.role,person.output,person.domain])),JSON.stringify(inlineCatalog.people.map(person=>[person.name,person.role,person.output,person.domain])));

// Execute the built inline app script in a minimal DOM shim with lang="en" and capture every rendered string.
const runtimeStrings=[];
class AuditElement{
 constructor(selector=''){this.selector=selector;this.children=[];this.style={setProperty(){}};this.dataset={};this.attrs={};this.classList={contains(){return false},toggle(){}};this.listeners={};this._text='';this._html='';this.clientWidth=0;this.clientHeight=0;this.offsetWidth=0;this.offsetHeight=0;this.scrollLeft=0;this.hidden=false;this.paused=true;this.currentTime=0;this.duration=0;}
 set textContent(value){this._text=String(value);runtimeStrings.push(this._text);}
 get textContent(){return this._text;}
 set innerHTML(value){this._html=String(value);runtimeStrings.push(this._html);}
 get innerHTML(){return this._html;}
 set className(value){this._className=value;}
 append(...nodes){this.children.push(...nodes);}
 replaceChildren(...nodes){this.children=[...nodes];}
 addEventListener(type,handler){this.listeners[type]=handler;}
 setAttribute(name,value){this.attrs[name]=String(value);if(name==='aria-label')runtimeStrings.push(String(value));}
 getAttribute(name){return this.attrs[name];}
 replaceWith(node){this.replaced=node;}
 contains(){return false;}
 getAnimations(){return [];}
 animate(){}
 querySelector(selector){if(!this.queries)this.queries={};return this.queries[selector]||(this.queries[selector]=new AuditElement(selector));}
 querySelectorAll(){return [];}
 closest(){return null;}
 getBoundingClientRect(){return {left:0,top:0,right:0,bottom:0,width:0,height:0};}
 getContext(){return null;}
 focus(){}
 remove(){}
 prepend(){}
}
const createdElements=[];
const homepageElements=new Map();
const homepageElement=selector=>{if(!homepageElements.has(selector))homepageElements.set(selector,new AuditElement(selector));return homepageElements.get(selector);};
const assuranceButtons=['evidence','permission','receipt'].map(key=>{const button=new AuditElement('[data-assurance]');button.dataset.assurance=key;return button;});
const workSteps=[new AuditElement('li'),new AuditElement('li')];
workSteps.forEach(step=>{step.dataset.start='0';});
const bodyElement=new AuditElement('body');
bodyElement.dataset={};bodyElement.classList={contains:()=>true};
const homepageDocument={
 documentElement:{lang:'en'},body:bodyElement,hidden:false,activeElement:null,querySelector:homepageElement,
 querySelectorAll(selector){if(selector==='#work-steps li')return workSteps;if(selector==='[data-assurance]')return assuranceButtons;return [];},
 createElement(tag){const node=new AuditElement(tag);createdElements.push(node);return node;},addEventListener(){},removeEventListener(){},
};
const homepageWindow={SAGE_CATALOG:inlineCatalog,addEventListener(){},removeEventListener(){},dispatchEvent(){}};
const homepageSandbox={
 window:homepageWindow,document:homepageDocument,location:{pathname:'/index-en.html',search:'',hash:''},
 matchMedia:()=>({matches:false,addEventListener(){},removeEventListener(){}}),
 getComputedStyle:()=>({getPropertyValue:()=> '#3d5670'}),
 IntersectionObserver:class{observe(){}},
 Image:class{constructor(){this.complete=false;this.naturalWidth=0;this.naturalHeight=0;}addEventListener(){}},
 requestAnimationFrame:()=>1,cancelAnimationFrame:()=>{},setInterval:()=>1,clearInterval:()=>{},setTimeout:()=>1,clearTimeout:()=>{},
 addEventListener(){},removeEventListener(){},dispatchEvent(){},
 console,Math,Date,Number,String,Array,Object,Map,Set,Boolean,Error,JSON,RegExp,Uint8ClampedArray,Float32Array,parseInt,encodeURIComponent,
 AbortSignal:{timeout:()=>null},CustomEvent:class{},innerWidth:1200,devicePixelRatio:1,
};
const inlineShellApp=inlineScriptBodies.find(body=>body.includes('const data=window.SAGE_CATALOG;'));
assert.ok(inlineShellApp,'index-en.html must inline site-shell.js and app.js');
const appMarker=inlineShellApp.indexOf('const data=window.SAGE_CATALOG;');
const appStart=inlineShellApp.lastIndexOf("(() => {\n'use strict';",appMarker);
assert.ok(appStart>0,'index-en.html inline app script start was not found');
vm.runInNewContext(inlineShellApp.slice(appStart),homepageSandbox,{filename:'index-en-inline-app.js'});
assert.equal(homepageElement('#scene-title').textContent,'Validate new products');
assert.equal(homepageElement('#relay-title').textContent,'Opportunity evidence');
const relayPeopleText=homepageElement('#relay-people').children.flatMap(card=>card.children.map(node=>node._text)).join(' | ');
assert.ok(relayPeopleText.includes('Tinglan · Lead'),'English relay must render English roles');
assert.ok(homepageElement('#relay-next').textContent.startsWith('Hand off to: '),'English relay must render English handoff copy');
assert.ok(homepageElement('#output-one').textContent.endsWith(' deliverable'),'English relay must render English deliverable copy');
for(const button of assuranceButtons){
 button.listeners.click?.();
 const panel=homepageElement('#assurance-work').innerHTML;
 assert.ok(panel.includes('Product design illustration'),'English assurance panel must use English boundary label');
 assert.ok(!/[\u4e00-\u9fff]/.test(panel),'English assurance panel must contain no Chinese text');
}
assert.ok(homepageElement('#assurance-work').innerHTML.includes('Completion needs a verified execution record.'),'English receipt assurance card must render');
const nextButton=homepageElement('#next');
const renderedSceneTitles=[];
for(let index=0;index<10;index++){nextButton.listeners.click?.();renderedSceneTitles.push(homepageElement('#scene-title').textContent);}
assert.equal(new Set(renderedSceneTitles).size,10,'English homepage must render all 10 workflow scenes');
assertNoHanzi(renderedSceneTitles,'index-en.html rendered scene titles');
const globeFallback=createdElements.find(node=>node.attrs&&node.attrs.role==='img'&&node.attrs['aria-label']);
assert.ok(globeFallback,'globe fallback canvas must render an aria-label');
assert.equal(globeFallback.attrs['aria-label'],'Rotating globe showing global business roles');
assert.equal(homepageElement('#work-video-toggle').querySelector('.work-video-label').textContent,'Play demo');
assertNoHanzi(runtimeStrings,'index-en.html runtime-rendered DOM');
const mixedRuntime=runtimeStrings.find(text=>/[A-Za-z][\u4e00-\u9fff]|[\u4e00-\u9fff][A-Za-z]/.test(text));
assert.equal(mixedRuntime,undefined,`index-en.html runtime contains mixed Chinese-English text: ${mixedRuntime}`);

// STORE-08: ai-team-en.js fallback must be English when the English catalog is unavailable.
const staffDirectory=new AuditElement('#at-staff-directory');
vm.runInNewContext(read('pages/ai-team-en.js'),{
 window:{SAGE_CATALOG:null},document:{documentElement:{lang:'en'},querySelector:selector=>selector==='#at-staff-directory'?staffDirectory:null,querySelectorAll:()=>[],createElement:()=>new AuditElement()},
 matchMedia:()=>({matches:false,addEventListener(){}}),
},{filename:'ai-team-en.js'});
assert.equal(staffDirectory.textContent,'Digital employee directory failed to load. Refresh to retry.');
assertNoHanzi([staffDirectory.textContent],'pages/ai-team-en.js fallback');

// Auth-2b: Privacy policy sources must disclose first-time desktop sign-in provisioning with no Chinese leakage in EN.
const privacyZhSrc=read('src/legal/privacy.zh.html');
const privacyEnSrc=read('src/legal/privacy.en.html');
const privacyZhSignIn=privacyZhSrc.match(/<h3>3\. 注册与登录<\/h3>\s*<ul>([\s\S]*?)<\/ul>/);
assert.ok(privacyZhSignIn,'src/legal/privacy.zh.html must keep section 3. 注册与登录 list');
assert.ok(privacyZhSignIn[1].includes('桌面端首次登录自动建档')&&privacyZhSignIn[1].includes('Sage.app')&&privacyZhSignIn[1].includes('官网浏览器完成验证激活'),'src/legal/privacy.zh.html must include first-time desktop sign-in provisioning disclosure');
const privacyEnSignIn=privacyEnSrc.match(/<h3>2\.3 Registration and sign-in<\/h3>\s*<ul>([\s\S]*?)<\/ul>/);
assert.ok(privacyEnSignIn,'src/legal/privacy.en.html must keep section 2.3 Registration and sign-in list');
assert.ok(privacyEnSignIn[1].includes('First-time desktop sign-in provisioning')&&privacyEnSignIn[1].includes('Sage.app')&&privacyEnSignIn[1].includes('complete verification in your web browser'),'src/legal/privacy.en.html must include first-time desktop sign-in provisioning disclosure');
assert.ok(!/[\u4e00-\u9fff]/.test(privacyEnSignIn[1]),'src/legal/privacy.en.html section 2.3 must contain no Chinese text');
const privacyEnVisible=privacyEnSrc
 .replace(/<(?!(?:html|script|style)\b)([a-z][a-z0-9:-]*)\b[^>]*\blang\s*=\s*["']zh-CN["'][^>]*>[\s\S]*?<\/\1>/gi,' ')
 .replace(/<[^>]+>/g,' ');
const privacyEnHanzi=privacyEnVisible.match(/[\u4e00-\u9fff]+/);
assert.equal(privacyEnHanzi,null,`src/legal/privacy.en.html contains unexpected Chinese text: ${privacyEnHanzi&&privacyEnHanzi[0]}`);

console.log(`Bilingual content contracts passed: 40 matching articles, section/block parity, 9 chapters, approved page structure, ${englishPages.length} English pages, ${inlineChecked} inline scripts node --check OK, index-en.html ${indexEnSize} bytes, return URLs and neutral noscripts verified, catalog JSON ${collectStrings(inlineCatalog).length} strings and runtime DOM English verified, privacy source disclosures verified`);
