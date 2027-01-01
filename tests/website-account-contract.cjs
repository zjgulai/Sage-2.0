const assert = require('node:assert/strict');
const fs = require('node:fs');
const read = name => fs.readFileSync(new URL('../' + name, 'file://' + __filename), 'utf8');
const shell = read('src/pages/site-shell.js');
const notificationSource=read('src/pages/notifications.js'),notificationTypes=read('backend/commerce/models.py').split('class BillingNotification(models.Model):')[1].match(/TYPES = \(([\s\S]*?)\)\n/)[1].match(/'([a-z_]+)'/g).map(value=>value.slice(1,-1)),notificationLabels=notificationSource.match(/const labels=(\{[^\n]+\});/)[1];
for(const english of [false,true]){const labels=require('node:vm').runInNewContext('('+notificationLabels+')',{t:(zh,en)=>english?en:zh});for(const type of notificationTypes)assert.ok(typeof labels[type]==='string'&&labels[type].trim(),`Notification type ${type} requires an explicit ${english?'English':'Chinese'} label`);}
assert.ok(notificationSource.includes('Account notification: type unrecognized'),'Unknown future notification types remain explicit');
assert.ok(shell.includes("menu.addEventListener('pointerenter'"), 'Account menus open on mouse hover');
assert.ok(!shell.includes("link.textContent='咨询和演示'"), 'Shared shell must not rewrite download links into consultation');
const language=read('src/language-switch.html');
assert.ok(language.includes("root.addEventListener('pointerenter'"), 'Language menu opens on mouse hover');
assert.ok(language.includes("event.pointerType==='mouse'"), 'Touch interaction keeps the click alternative');
assert.ok(language.includes("event.key==='Escape'"), 'Language menu supports keyboard dismissal');
assert.ok(!read('src/pages/content-pages.css').includes('summary::after'), 'Account name has no dropdown arrow');
assert.ok(read('src/pages/content-pages.css').includes('.nav-account:not([open])>.account-dropdown{display:none}'), 'Closed account dropdown must not retain overflow geometry');
assert.ok(read('src/pages/content-pages.css').includes('.nav-account .account-dropdown{right:0;max-width:calc(100vw - 32px)}'), 'Account dropdown stays within the narrow viewport');
const v2Shell = read('src/pages/homepage-v2-shell.js');
assert.ok(v2Shell.includes('pageHref("download")') && v2Shell.includes('class="sage-action-download"'), 'homepage-v2-shell.js: topbar download opens the download page');
assert.ok(!v2Shell.includes('咨询和演示'), 'homepage-v2-shell.js: consultation stays out of the top navigation');
for(const navSlug of ['team','enterprise','pricing','docs'])assert.ok(v2Shell.includes(`pageHref("${navSlug}")`), `homepage-v2-shell.js: topbar nav links to ${navSlug}`);
assert.ok(v2Shell.includes('fetch("/api/consultations"'), 'homepage-v2-shell.js: shared consultation must persist through the API');
assert.ok(v2Shell.includes('"Idempotency-Key"'), 'homepage-v2-shell.js: unknown submit outcomes must retain the same request identity');
assert.ok(v2Shell.includes('receipt_id'), 'homepage-v2-shell.js: do not display success without a saved receipt');
for(const name of ['pages/profile.html','pages/trial.html']){
 const pageHtml=read('src/'+name);
 assert.ok(pageHtml.includes('id="sage-shell-header"'), `${name}: mounts shared v2 shell header`);
 assert.ok(pageHtml.includes('class="v2-account-subnav"'), `${name}: mounts shared account center sub-navigation`);
}
for(const name of ['billing']){
 const header=read('src/pages/'+name+'.js').match(/<header\b[\s\S]*?<\/header>/)[0];
 assert.ok(header.includes("href=\"${page('download')}\">"), `${name}: bilingual download route opens the download page`);
 assert.ok(!header.includes('咨询和演示'), `${name}: navigation download replaces consultation`);
}
assert.ok(!shell.includes('data-app-soon') && !shell.includes('appSoon') && !shell.includes('Sage App 即将上线'), 'Download entries open the download page now that the installer ships');
assert.ok(shell.includes("fetch('/api/consultations'"), 'Shared consultation must persist through the API');
assert.ok(shell.includes("'Idempotency-Key'"), 'Unknown submit outcomes must retain the same request identity');
assert.ok(shell.includes("receipt_id"), 'Do not display success without a saved receipt');
assert.ok(!read('src/app.js').includes("$('#r-contact-form').addEventListener('submit'"), 'Homepage must use the shared submission path');
const profile = read('src/pages/profile.js');
for (const route of ['/api/account/profile','/api/account/sessions','/api/account/preferences']) assert.ok(profile.includes(route), route);
assert.ok(profile.includes('/api/account/usage?offset='), 'Personal usage reads real authorized metadata');
assert.ok(!profile.includes('20 / 100'), 'Example balances must not be displayed as personal usage');
assert.ok(profile.includes('/api/billing/organization/usage?'), 'Business usage exposes metadata only');
assert.ok(profile.includes("navigator.clipboard.writeText"));
assert.ok(profile.includes("other_sessions:true"));
for (const route of ['/api/account/deletion-eligibility','/api/account/deletion-challenges','/api/account/delete']) assert.ok(profile.includes(route), route);
assert.ok(profile.includes('policy_version'), 'Deletion must submit the reviewed policy version');
assert.ok(profile.includes('available'), 'Deletion UI must honor server availability');
const profilePage=read('src/pages/profile.html');
assert.ok(!profilePage.includes('返回官网'), 'Personal settings keeps the original site navigation');
assert.ok(profilePage.includes('id="sage-shell-header"') && profilePage.includes('class="v2-account-subnav"'), 'Personal settings mounts v2 shell header and account subnav');
assert.ok(profile.includes("toggle.setAttribute('role','switch')"));
const auth=read('src/pages/auth.js');
const policyBody=shell.match(/window\.sagePasswordError=value=>\{([\s\S]*?)\n \};/);
assert.ok(policyBody,'Auth and profile share one new-password policy');
const policy=require('node:vm').runInNewContext('(value=>{'+policyBody[1]+'})',{text:(zh)=>zh});
for(const value of ['Aa9!pqr','Aa9!pqrstuvwxyz012','aa9!pqrs','AA9!PQRS','Aa!!pqrs','Aa99pqrs','Aa9!中文qr','Aa9!😀pqr',null,42])assert.ok(policy(value),'Reject invalid new passwords');
for(const code of [...Array(33).keys(),127])assert.ok(policy('Aa9!pqrs'+String.fromCharCode(code)),'Reject every ASCII control/space, including trailing LF');
for(const value of ['Aa9!pqrs\u00a0','Aa9!pqrs\ufeff','Aa9!pqrs\u200b'])assert.ok(policy(value),'Reject non-ASCII whitespace and invisible characters');
for(let code=33;code<=126;code++)if(!/[A-Za-z0-9]/.test(String.fromCharCode(code)))assert.equal(policy('Aa9'+String.fromCharCode(code)+'pqrs'),'');
assert.equal(policy('Aa9!pqrs'),'');assert.equal(policy('Az4!pqrsUV8@abcd'),'');
for(const source of [auth,profile]){assert.ok(source.includes('window.sagePasswordError'));assert.ok(!source.includes('password_confirmation'));assert.ok(!source.includes('确认新密码'));}
for(const route of ['/api/auth/register/start','/api/auth/register/verify','/api/auth/password-login','/api/auth/captcha','/api/auth/recovery/start','/api/auth/recovery/verify','/api/auth/recovery/complete','/api/auth/resend','/api/auth/cancel'])assert.ok(auth.includes(route),route);
for(const route of ['/api/auth/challenges','/api/auth/verify','/api/auth/password-challenges','/api/auth/password-reset'])assert.ok(!auth.includes("'"+route+"'"),'Anonymous auth does not call '+route);
for(const route of ['/api/auth/password-challenges','/api/auth/password-reset'])assert.ok(profile.includes(route),'Existing authenticated settings keeps '+route);
assert.ok(auth.includes('class="auth-heading"')&&!auth.includes('class="billing-nav"'),'Isolated approved auth heading has no marketing navigation');
assert.ok(read('src/pages/auth.html').includes('auth.css'),'Auth uses its own approved card styling');
assert.ok(auth.includes('registration_terms_url')&&auth.includes('registration_privacy_url'),'Actual legal URLs gate registration');
assert.ok(!auth.includes("page('docs')"),'Product docs are not legal text');
assert.ok(!auth.includes('localStorage')&&!auth.includes('sessionStorage'),'No application credential storage');
assert.ok(auth.includes('https://turing.captcha.qcloud.com/TJCaptcha.js')&&auth.includes("startsWith('trerror_')"),'Official lazy CAPTCHA loader rejects fallback tickets');
assert.ok(auth.includes('aria-describedby="auth-captcha-notice"')&&auth.includes('https://rule.tencent.com/rule/202402210001'),'CAPTCHA button describes the provider notice and official privacy rules before loading');
assert.ok(auth.includes('one-time-code')&&auth.includes('new-password')&&auth.includes('current-password')&&auth.includes('autocomplete="username"'),'Native password-manager semantics');
assert.ok(!auth.includes('maxlength="16"'),'Generated or pasted passwords cannot be silently truncated');
assert.ok(auth.includes('form.requestSubmit()')&&auth.includes('if(busy||submit.disabled)return'),'Six-digit auto-submit keeps the request guard');
assert.ok(auth.includes('safeReturn'), 'Password sign-in must retain the same-origin redirect allowlist');
const redirectBody=auth.slice(auth.indexOf('  function safeReturn('),auth.indexOf('  const destination='));
const redirect=require('node:vm').runInNewContext('(value=>{'+redirectBody+'return safeReturn(value);})',{
 location:{href:'http://127.0.0.1/pages/auth.html',origin:'http://127.0.0.1'},home:'../index.html',en:false,page:name=>name+'.html',URL});
for(const value of ['https://outside.invalid','//outside.invalid','javascript:alert(1)','/pages/profile.html\\outside','/pages/profile.html\n','/pages/%5cprofile.html','/pages/unknown.html','/api/auth/session'])assert.equal(redirect(value),'../index.html','Reject unsafe or unapproved return');
assert.equal(redirect('/pages/profile.html#usage'),'/pages/profile.html#usage');
assert.equal(redirect('trial'),'/pages/trial.html');
for(const value of ['/store/','/store/en/','/store/detail/content-review/','/store/en/detail/content-review/?x=1#top','/store/console/review/','/store/run/','/store/device/','/store/confirm/','/pages/store-industrial-content-audit.html','/pages/store-industrial-content-audit-en.html','/pages/store-product-storyboard.html','/pages/store-external-data-collection.html','/pages/store-viral-video-replication.html']){
 const expected=value.startsWith('/pages/')?value.replace(/(?:-en)?\.html$/,'.html'):value;
 assert.equal(redirect(value),expected,'Allow safe Store return '+value);
}
for(const value of ['//evil.invalid/store/','https://evil.invalid/store/','javascript:alert(1)','/store/../evil','/store/%2e%2e/evil','/store/%252e%252e/evil','/store/%5cevil','/store/evil\\path','/store/unknown.html','/store/a//b/','/pages/store-unknown.html','/pages/store-industrial-content-audit.htm']){
 assert.equal(redirect(value),'../index.html','Reject unsafe Store return '+value);
}
const redirectEn=require('node:vm').runInNewContext('(value=>{'+redirectBody+'return safeReturn(value);})',{
 location:{href:'http://127.0.0.1/pages/auth-en.html',origin:'http://127.0.0.1'},home:'../index-en.html',en:true,page:name=>name+'-en.html',URL});
assert.equal(redirectEn('/pages/store-industrial-content-audit.html'),'/pages/store-industrial-content-audit-en.html');
assert.equal(redirectEn('/pages/store-viral-video-replication.html'),'/pages/store-viral-video-replication-en.html');
assert.equal(redirectEn('/store/en/detail/content-review/'),'/store/en/detail/content-review/');
assert.equal(redirectEn('https://evil.invalid/store/'),'../index-en.html');
assert.equal(redirect('/pages/auth.html?desktop_activated=1'),'/pages/auth.html?desktop_activated=1','Allow exact desktop activation return');
assert.equal(redirect('/pages/auth-en.html?desktop_activated=1'),'/pages/auth.html?desktop_activated=1','Normalize language suffix on desktop activation return');
assert.equal(redirectEn('/pages/auth.html?desktop_activated=1'),'/pages/auth-en.html?desktop_activated=1','Normalize English language suffix on desktop activation return');
assert.equal(redirectEn('/pages/auth-en.html?desktop_activated=1'),'/pages/auth-en.html?desktop_activated=1','Allow English desktop activation return');
for(const value of ['/pages/auth.html','/pages/auth-en.html','/pages/auth.html?mode=register','/pages/auth.html?desktop_activated=1&extra=1','/pages/auth.html?desktop_activated=1#top','/pages/auth.html?desktop_activated=2','/pages/../pages/auth.html?desktop_activated=1']){
 assert.equal(redirect(value),'../index.html','Reject non-exact auth return '+value);
 assert.equal(redirectEn(value),'../index-en.html','Reject non-exact English auth return '+value);
}
assert.ok(auth.includes("params.get('return')||params.get('next')"),'Auth destination honors ?return= first and ?next= fallback');
assert.ok(auth.includes("desktop_activated")&&auth.includes("if(desktopActivated){form.hidden=true;"),'Authenticated ?desktop_activated=1 stays on page instead of redirecting away');
const authOidc=read('src/pages/auth-oidc.js');
assert.ok(!authOidc.includes('旧登录入口已关闭')&&!authOidc.includes('Legacy sign-in is closed'),'Old legacy-closed banner copy must not remain in auth-oidc.js');
assert.ok(!auth.includes('旧登录入口已关闭')&&!auth.includes('Legacy sign-in is closed'),'Old legacy-closed banner copy must not remain in auth.js');
assert.ok(!authOidc.includes('localStorage')&&!authOidc.includes('sessionStorage'),'auth-oidc.js keeps zero browser credential storage');
assert.ok(authOidc.includes("params.get('return') ||")&&authOidc.includes("params.get('next') ||"),'OIDC return_to honors ?return= priority and ?next= fallback');
assert.ok(authOidc.includes("location.pathname + '?desktop_activated=1'"),'Unauthenticated ?desktop_activated=1 falls back to itself after sign-in');
for(const token of ['auth-oidc-subtitle','auth-oidc-register','auth-desktop-activated','使用 Sage 账号登录','免费注册新账号','Sign in with Sage','Create a free account','云端账号已激活 · 请切回 Sage 桌面端继续使用','Cloud account activated · Switch back to the Sage desktop app to continue',"start('sign_in')","start('register')"]){
 assert.ok(authOidc.includes(token),'auth-oidc.js requires '+token);
}
const authCss=read('src/pages/auth.css');
assert.ok(!/(?:linear|radial|conic)-gradient\s*\(/i.test(authCss),'auth.css stays flat with zero gradients');
const v2AccountCssUrl=new URL('../src/pages/homepage-v2-account.css','file://'+__filename);
if(fs.existsSync(v2AccountCssUrl)){
 const v2AccountCss=fs.readFileSync(v2AccountCssUrl,'utf8');
 assert.ok(!/(?:linear|radial|conic)-gradient\s*\(/i.test(v2AccountCss),'homepage-v2-account.css stays flat with zero gradients');
 assert.ok(v2AccountCss.includes('body[data-sage-v2-page] #session-alert')&&v2AccountCss.includes('body[data-sage-v2-page] #session-retry'),'homepage-v2-account.css styles reachable #session-alert and #session-retry');
}

const vm=require('node:vm');

function makeClassList(){
 const set=new Set();
 return {
  add(...names){for(const n of names)if(n)set.add(n);},
  remove(...names){for(const n of names)set.delete(n);},
  contains(n){return set.has(n);},
  toggle(n,force){const next=force===undefined?!set.has(n):Boolean(force);if(next)set.add(n);else set.delete(n);return next;},
  _set:set,
 };
}

function makeMiniEl(tag='div',id=''){
 const attrs=new Map();
 if(id)attrs.set('id',id);
 const listeners=new Map();
 const el={
  tagName:String(tag).toUpperCase(),
  dataset:{},
  style:{setProperty(){}},
  attrs,
  children:[],
  classList:makeClassList(),
  hidden:false,
  disabled:false,
  checked:false,
  value:'',
  textContent:'',
  _innerHTML:'',
  isConnected:true,
  parentNode:null,
  set id(v){if(v)attrs.set('id',String(v));else attrs.delete('id');},
  get id(){return attrs.get('id')||'';},
  set className(v){el.classList._set.clear();for(const n of String(v||'').split(/\s+/))if(n)el.classList._set.add(n);},
  get className(){return [...el.classList._set].join(' ');},
  set href(v){attrs.set('href',String(v));},
  get href(){return attrs.get('href')||'';},
  set innerHTML(v){el._innerHTML=String(v);},
  get innerHTML(){return el._innerHTML;},
  setAttribute(k,v){attrs.set(k,String(v));if(k.startsWith('data-'))el.dataset[k.slice(5).replace(/-([a-z])/g,(_,c)=>c.toUpperCase())]=String(v);},
  getAttribute(k){return attrs.has(k)?attrs.get(k):null;},
  hasAttribute(k){return attrs.has(k);},
  removeAttribute(k){attrs.delete(k);},
  toggleAttribute(k,force){const next=force===undefined?!attrs.has(k):Boolean(force);if(next)attrs.set(k,'');else attrs.delete(k);return next;},
  append(...nodes){for(const n of nodes)if(n){el.children.push(n);if(typeof n==='object')n.parentNode=el;}},
  appendChild(n){el.append(n);return n;},
  prepend(...nodes){for(const n of nodes.reverse())if(n){el.children.unshift(n);if(typeof n==='object')n.parentNode=el;}},
  before(){},
  after(){},
  insertAdjacentHTML(){},
  remove(){if(el.parentNode&&Array.isArray(el.parentNode.children)){const i=el.parentNode.children.indexOf(el);if(i>=0)el.parentNode.children.splice(i,1);}el.isConnected=false;},
  addEventListener(type,fn){if(!listeners.has(type))listeners.set(type,[]);listeners.get(type).push(fn);},
  removeEventListener(type,fn){const list=listeners.get(type);if(!list)return;const i=list.indexOf(fn);if(i>=0)list.splice(i,1);},
  dispatch(type,ev={}){for(const fn of [...(listeners.get(type)||[])])fn({target:el,preventDefault(){},...ev});},
  querySelector(){return null;},
  querySelectorAll(){return [];},
  closest(){return null;},
  contains(){return false;},
  focus(){},
  scrollIntoView(){},
  getBoundingClientRect(){return {left:0,top:0,right:0,bottom:0,width:0,height:0};},
 };
 return el;
}

// 1. homepage-v2-shell.js authHref() preserves #hash and updates login links on hashchange/popstate.
{
 const headerEl=makeMiniEl('header','sage-shell-header');
 const footerEl=makeMiniEl('footer','sage-shell-footer');
 const bodyEl=makeMiniEl('body');
 bodyEl.setAttribute('data-sage-v2-page','billing');
 const loginDesktop=makeMiniEl('a');loginDesktop.className='sage-action-login';
 const loginMobile=makeMiniEl('a');
 const mobileAuthSlot=makeMiniEl('div','sage-mobile-auth-slot');mobileAuthSlot.querySelectorAll=sel=>sel==='a'?[loginMobile]:[];
 const loginFooter=makeMiniEl('a');loginFooter.setAttribute('data-auth-login-link','true');
 headerEl.querySelectorAll=sel=>{
  if(sel==='a.sage-action-login')return [loginDesktop];
  return [];
 };
 footerEl.querySelectorAll=sel=>sel==='a[data-auth-login-link="true"]'?[loginFooter]:[];
 const winListeners=new Map();
 const loc={pathname:'/pages/billing.html',search:'?pack=credits_pack_1k',hash:'#credits'};
 const win={
  location:loc,
  scrollY:0,
  innerWidth:1280,
  innerHeight:800,
  matchMedia:()=>({matches:false,addEventListener(){},removeEventListener(){}}),
  addEventListener(type,fn){if(!winListeners.has(type))winListeners.set(type,[]);winListeners.get(type).push(fn);},
  removeEventListener(){},
  dispatchEvent(){},
 };
 const doc={
  readyState:'complete',
  documentElement:{lang:'zh-CN'},
  body:bodyEl,
  getElementById:id=>({'sage-shell-header':headerEl,'sage-shell-footer':footerEl,'sage-mobile-auth-slot':mobileAuthSlot})[id]||null,
  querySelector:()=>null,
  querySelectorAll:()=>[],
  createElement:tag=>makeMiniEl(tag),
  addEventListener(){},
  removeEventListener(){},
 };
 vm.runInNewContext(v2Shell,{
  window:win,document:doc,location:loc,
  fetch:()=>Promise.resolve({ok:false,headers:{get:()=>''}}),
  CustomEvent:class{constructor(t,o){this.type=t;this.detail=o&&o.detail;}},
  AbortSignal:{timeout:()=>undefined},
  requestAnimationFrame:()=>1,cancelAnimationFrame:()=>{},setTimeout:()=>1,clearTimeout:()=>{},
  console,Math,Date,Number,String,Array,Object,Boolean,Error,JSON,RegExp,encodeURIComponent,URL,Promise,
 },{filename:'homepage-v2-shell-authhref.js'});
 assert.equal(
  win.SageV2Shell.authHref(),
  '/pages/auth.html?return=' + encodeURIComponent('/pages/billing.html?pack=credits_pack_1k#credits'),
  'authHref() preserves pathname + search + #credits hash',
 );
 assert.ok(headerEl.innerHTML.includes(encodeURIComponent('/pages/billing.html?pack=credits_pack_1k#credits')),'header login link preserves #credits');
 assert.ok(footerEl.innerHTML.includes('data-auth-login-link="true"'),'footer marks login link for dynamic sync');
 loc.search='';loc.hash='#organization';
 for(const fn of winListeners.get('hashchange')||[])fn();
 const expectedOrgHref='/pages/auth.html?return='+encodeURIComponent('/pages/billing.html#organization');
 assert.equal(loginDesktop.getAttribute('href'),expectedOrgHref,'desktop login link refreshes on hashchange to #organization');
 assert.equal(loginMobile.getAttribute('href'),expectedOrgHref,'mobile login link refreshes on hashchange to #organization');
 assert.equal(loginFooter.getAttribute('href'),expectedOrgHref,'footer login link refreshes on hashchange to #organization');
 loc.hash='#orders';
 for(const fn of winListeners.get('popstate')||[])fn();
 assert.equal(loginDesktop.getAttribute('href'),'/pages/auth.html?return='+encodeURIComponent('/pages/billing.html#orders'),'desktop login link refreshes on popstate');
}

// 2. pricing-v2.js findPurchaseMatch checks kind==="subscription" and renderCreditPacks emits exact ?pack= links.
(async () => {
 const pricingSrc=read('src/pages/pricing-v2.js');
 assert.ok(pricingSrc.includes('item.kind === "subscription"'),'pricing-v2.js findPurchaseMatch requires kind==="subscription"');
 assert.ok(pricingSrc.includes('function findPackPurchaseMatch('),'pricing-v2.js defines findPackPurchaseMatch');
 assert.ok(pricingSrc.includes('renderCreditPacks();'),'pricing-v2.js calls renderCreditPacks after purchase catalog loads');
 const pricingHtml=read('src/pages/pricing.html');
 for(const code of ['credits_pack_1k','credits_pack_5k','credits_pack_10k_biz','credits_pack_50k_biz']){
  assert.ok(pricingHtml.includes(`href="/pages/billing.html?pack=${code}#credits"`),`pricing.html static pack CTA for ${code} links to #credits`);
 }
 const makePricingDom = () => {
  const packCodes=['credits_pack_1k','credits_pack_5k','credits_pack_10k_biz','credits_pack_50k_biz'];
  const packAud={credits_pack_1k:'personal',credits_pack_5k:'personal',credits_pack_10k_biz:'business',credits_pack_50k_biz:'business'};
  const planCodes=['trial','pro','pro_plus','ultra','teams','enterprise'];
  const packCards=new Map();
  const planCards=new Map();
  for(const code of packCodes){
   const card=makeMiniEl('article');card.setAttribute('data-sku-code',code);card.setAttribute('data-pack-audience',packAud[code]);
   const creditsEl=makeMiniEl('h3');const priceEl=makeMiniEl('div');const ctaEl=makeMiniEl('a');
   card.querySelector=sel=>({'.pr-pack-credits':creditsEl,'.pr-pack-price':priceEl,'.pr-pack-cta':ctaEl})[sel]||null;
   packCards.set(code,{card,creditsEl,priceEl,ctaEl});
  }
  for(const code of planCodes){
   const card=makeMiniEl('article');card.setAttribute('data-plan-code',code);
   const ctaEl=makeMiniEl('a');
   card.querySelector=sel=>({'.pr-btn-equal':ctaEl,'.pr-price-val':makeMiniEl('span'),'.pr-price-unit':makeMiniEl('span'),'.pr-price-note':makeMiniEl('p'),'.pr-meta-slot strong':makeMiniEl('strong')})[sel]||null;
   planCards.set(code,{card,ctaEl});
  }
  const winListeners=new Map();
  const win={
   location:{origin:'http://127.0.0.1',pathname:'/pages/pricing.html',search:'',hash:''},
   SageV2Shell:{pageHref:(slug,suffix='')=>`/pages/${slug}.html${suffix}`,getSession:()=>null},
   addEventListener(t,fn){if(!winListeners.has(t))winListeners.set(t,[]);winListeners.get(t).push(fn);},
   dispatchEvent(ev){for(const fn of winListeners.get(ev.type)||[])fn(ev);},
   fetch:null,
  };
  const doc={
   readyState:'complete',
   documentElement:{lang:'zh-CN'},
   activeElement:null,
   querySelector(sel){
    let m=sel.match(/^\.pr-pack-card\[data-sku-code="([^"]+)"\]$/);
    if(m)return packCards.get(m[1])?.card||null;
    m=sel.match(/^\[data-plan-code="([^"]+)"\]$/);
    if(m)return planCards.get(m[1])?.card||null;
    return null;
   },
   querySelectorAll:()=>[],
   getElementById:()=>null,
   addEventListener(){},
  };
  return {win,doc,packCards,planCards};
 };
 // Closed checkout: packs point to billing.html?pack=<code>#credits, zero plan=pro fallback.
 const closedEnv=makePricingDom();
 closedEnv.win.fetch=url=>url==='/api/billing/catalog'
  ? Promise.resolve({ok:true,json:()=>Promise.resolve({checkout_enabled:false,plans:[],credit_packs:[]})})
  : Promise.resolve({ok:false,json:()=>Promise.resolve(null)});
 vm.runInNewContext(pricingSrc,{
  window:closedEnv.win,document:closedEnv.doc,location:closedEnv.win.location,history:{replaceState(){}},
  fetch:closedEnv.win.fetch,URLSearchParams,encodeURIComponent,Math,Number,String,Array,Object,JSON,Promise,Date,parseInt,parseFloat,isFinite,setTimeout,clearTimeout,console,
 },{filename:'pricing-v2-closed.js'});
 for(const code of ['credits_pack_1k','credits_pack_5k','credits_pack_10k_biz','credits_pack_50k_biz']){
  const cta=closedEnv.packCards.get(code).ctaEl;
  assert.equal(cta.getAttribute('href'),`/pages/billing.html?pack=${code}#credits`,`closed pricing pack ${code} links to billing #credits`);
  assert.ok(!cta.getAttribute('href').includes('plan=pro'),`closed pricing pack ${code} must never link to plan=pro`);
  assert.equal(cta.dataset.purchaseProduct,undefined,`closed pricing pack ${code} has no purchaseProduct`);
 }
 // Open checkout with purchaseBlocked=true (active subscription): packs STILL match credit UUIDs; pro subscription card must NOT match a credits item!
 const openEnv=makePricingDom();
 const packUuid='11111111-1111-4111-8111-111111111111';
 openEnv.win.fetch=url=>{
  if(url==='/api/billing/catalog')return Promise.resolve({ok:true,json:()=>Promise.resolve({checkout_enabled:true,plans:[{code:'pro',audience:'personal',monthly_amount_minor:19900,annual_amount_minor:199000,minimum_seats:1,credits:2000}],credit_packs:[{code:'credits_pack_1k',audience:'personal',unit_amount_minor:11900,credits:1000}]})});
  if(url==='/api/billing/purchase-catalog')return Promise.resolve({ok:true,json:()=>Promise.resolve({account_id:'acc-1',currency:'CNY',items:[
   {id:'22222222-2222-4222-8222-222222222222',kind:'credits',code:'pro',audience:'personal',billing_cycle:'monthly',quote_available:true},
   {id:packUuid,kind:'credits',code:'credits_pack_1k',audience:'personal',billing_cycle:'',quote_available:true},
  ]})});
  if(url==='/api/billing/subscriptions')return Promise.resolve({ok:true,json:()=>Promise.resolve({items:[{prepaid_through:new Date(Date.now()+86400000).toISOString(),auto_renew:false,cancellation_state:'none'}]})});
  return Promise.resolve({ok:false,json:()=>Promise.resolve(null)});
 };
 vm.runInNewContext(pricingSrc,{
  window:openEnv.win,document:openEnv.doc,location:openEnv.win.location,history:{replaceState(){}},
  fetch:openEnv.win.fetch,URLSearchParams,encodeURIComponent,Math,Number,String,Array,Object,JSON,Promise,Date,parseInt,parseFloat,isFinite,setTimeout,clearTimeout,console,
 },{filename:'pricing-v2-open.js'});
 await new Promise(r=>setImmediate(r));
 openEnv.win.dispatchEvent({type:'sage:session',detail:{authenticated:true,active_account_id:'acc-1'}});
 await new Promise(r=>setTimeout(r,20));
 const matchedPackCta=openEnv.packCards.get('credits_pack_1k').ctaEl;
 assert.equal(matchedPackCta.getAttribute('href'),`/pages/checkout.html?pack=credits_pack_1k&product=${packUuid}&seats=1`,'open pricing pack emits ?pack=&product=&seats=1 even when subscription purchaseBlocked=true');
 assert.equal(matchedPackCta.dataset.purchaseProduct,packUuid);
 const proCta=openEnv.planCards.get('pro').ctaEl;
 assert.equal(proCta.dataset.purchaseProduct,undefined,'subscription card must never bind to a credits item');
 assert.ok(!proCta.getAttribute('href').includes('22222222-2222-4222-8222-222222222222'),'pro card must ignore credits SKU collision');
 const unmatchedPackCta=openEnv.packCards.get('credits_pack_5k').ctaEl;
 assert.equal(unmatchedPackCta.getAttribute('href'),'/pages/checkout.html?pack=credits_pack_5k','open unmatched pack routes to checkout.html?pack=');
 assert.ok(!unmatchedPackCta.getAttribute('href').includes('plan=pro'),'open unmatched pack never falls back to plan=pro');

 // 3. billing.js behavioral contracts: pack= exact lock, dynamic checkout_enabled, 3s polling + visibilitychange + #purchase-option preservation, #session-retry on v2 pages.
 const billingSrc=read('src/pages/billing.js');
 const billingCatalogData=JSON.parse(read('src/pages/billing-catalog.json'));

 function runBillingVm({view='checkout',search='',hash='',catalogPatch={},sessionResp=null,routes={},v2Page=true,visibility='visible'}){
  const intervals=[];let nextTimerId=1;const clearedIntervals=[];const timeouts=[];const clearedTimeouts=[];
  const docListeners=new Map();const winListeners=new Map();const fetchCalls=[];
  const rootEl=makeMiniEl('div','billing-root');
  const bodyEl=makeMiniEl('body');bodyEl.dataset.billingPage=view;if(v2Page)bodyEl.setAttribute('data-sage-v2-page',view);
  const elById=new Map();
  let mainEl=makeMiniEl('main','main');
  let identityRow=null,menuEl=null,navAccount=null,navLogin=null,navSummarySpan=null;
  let purchaseOptionEl=null,purchasePaymentEl=null,purchaseStatusEl=null,purchaseControlsEl=null,purchaseSummaryEl=null,orderDetailEl=null;
  let sessionAlertEl=null;
  const resetShellRefs=()=>{
   mainEl=makeMiniEl('main','main');
   identityRow=makeMiniEl('div');
   menuEl=makeMiniEl('div');
   navAccount=makeMiniEl('details');
   navLogin=makeMiniEl('a');
   navSummarySpan=makeMiniEl('span');
   sessionAlertEl=null;
   purchaseControlsEl=makeMiniEl('div','purchase-controls');
   purchaseSummaryEl=makeMiniEl('section','purchase-summary');
   purchaseStatusEl=makeMiniEl('p','purchase-status');
   purchaseOptionEl=null;
   purchasePaymentEl=null;
   orderDetailEl=makeMiniEl('div','order-detail');
   const orderStatusBtn=makeMiniEl('button','order-status-refresh');
   const orderReviewBtn=makeMiniEl('button','order-review-refresh');
   const orderRefundBtn=makeMiniEl('button');
   orderDetailEl.querySelector=sel=>{
    if(sel==='#order-status-refresh')return orderStatusBtn;
    if(sel==='#order-review-refresh')return orderReviewBtn;
    if(sel==='[data-refund-history-refresh]')return orderRefundBtn;
    return null;
   };
   const priceStrong=makeMiniEl('strong');
   const moneySpan=makeMiniEl('span');
   const numSpan=makeMiniEl('span');
   moneySpan.querySelector=()=>numSpan;
   priceStrong.querySelector=()=>moneySpan;
   Object.defineProperty(purchaseControlsEl,'innerHTML',{
    get(){return purchaseControlsEl._innerHTML;},
    set(v){
     purchaseControlsEl._innerHTML=String(v);
     if(purchaseControlsEl._innerHTML.includes('id="purchase-option"')){
      purchaseOptionEl=makeMiniEl('select','purchase-option');
      const selMatch=purchaseControlsEl._innerHTML.match(/<option value="(\d+)" selected>/);
      purchaseOptionEl.value=selMatch?selMatch[1]:'0';
     } else purchaseOptionEl=null;
     purchaseControlsEl._prepare=makeMiniEl('button','purchase-prepare');
     purchaseControlsEl._recover=makeMiniEl('button','purchase-recover');
    },
   });
   const origAppend=purchaseControlsEl.append.bind(purchaseControlsEl);
   purchaseControlsEl.append=node=>{
    origAppend(node);
    if(node&&node.id==='purchase-payment'){
     purchasePaymentEl=node;
     const statusNode=makeMiniEl('p','purchase-payment-status');
     const refreshBtn=makeMiniEl('button','purchase-payment-refresh');
     const startBtn=makeMiniEl('button','purchase-payment-start');
     node.querySelector=sel=>{
      if(sel==='#purchase-payment-status')return statusNode;
      if(sel==='#purchase-payment-refresh')return refreshBtn;
      if(sel==='#purchase-payment-start')return startBtn;
      if(sel==='#purchase-payment-qr')return null;
      return null;
     };
    }
   };
   const origMainPrepend=mainEl.prepend.bind(mainEl);
   mainEl.prepend=node=>{
    origMainPrepend(node);
    if(node&&node.id==='session-alert')sessionAlertEl=node;
   };
   elById.set('purchase-controls',purchaseControlsEl);
   elById.set('purchase-summary',purchaseSummaryEl);
   elById.set('purchase-status',purchaseStatusEl);
   elById.set('order-detail',orderDetailEl);
   const accountLiveEl=makeMiniEl('div','account-live');
   const ordersRefreshBtn=makeMiniEl('button');
   const ordersRetryBtn=makeMiniEl('button');
   accountLiveEl.querySelector=sel=>{
    if(sel==='#order-detail')return orderDetailEl;
    if(sel==='[data-orders-refresh]')return ordersRefreshBtn;
    if(sel==='[data-orders-retry]')return ordersRetryBtn;
    if(sel==='#orders-list-title')return makeMiniEl('h3','orders-list-title');
    return null;
   };
   elById.set('account-live',accountLiveEl);
   elById.set('credit-packs',makeMiniEl('section','credit-packs'));
   elById.set('purchase-summary-total',priceStrong);
  };
  resetShellRefs();
  Object.defineProperty(rootEl,'innerHTML',{
   get(){return rootEl._innerHTML;},
   set(v){
    rootEl._innerHTML=String(v);
    resetShellRefs();
   },
  });
  const doc={
   title:'',
   readyState:'complete',
   documentElement:{lang:'zh-CN'},
   body:bodyEl,
   activeElement:bodyEl,
   visibilityState:visibility,
   createElement:tag=>makeMiniEl(tag),
   getElementById:id=>id==='billing-root'?rootEl:(elById.get(id)||null),
   querySelector(sel){
    if(sel==='#billing-root')return rootEl;
    if(sel==='.account-dropdown')return menuEl;
    if(sel==='.nav-account')return navAccount;
    if(sel==='.nav-login')return navLogin;
    if(sel==='.nav-account summary span')return navSummarySpan;
    if(sel==='.billing-identity .identity-row')return identityRow;
    if(sel==='main')return mainEl;
    if(sel==='#session-alert')return sessionAlertEl;
    if(sel==='#session-retry')return (sessionAlertEl&&sessionAlertEl.children.find(c=>c&&c.id==='session-retry'))||null;
    if(sel==='#purchase-summary')return purchaseSummaryEl;
    if(sel==='#purchase-summary .total strong')return elById.get('purchase-summary-total')||null;
    if(sel==='#purchase-controls')return purchaseControlsEl;
    if(sel==='#purchase-status')return purchaseStatusEl;
    if(sel==='#purchase-option')return purchaseOptionEl;
    if(sel==='#purchase-payment')return purchasePaymentEl;
    if(sel==='#purchase-prepare')return purchaseControlsEl._prepare||null;
    if(sel==='#purchase-recover')return purchaseControlsEl._recover||null;
    if(sel==='#order-detail')return orderDetailEl;
    if(sel==='#retry')return makeMiniEl('button','retry');
    if(sel==='#quote-status')return makeMiniEl('p','quote-status');
    if(sel==='#quote-amount')return makeMiniEl('strong','quote-amount');
    if(sel==='#quote-refresh')return makeMiniEl('button','quote-refresh');
    if(sel==='#checkout-seat-error')return makeMiniEl('p','checkout-seat-error');
    if(sel==='#account-live')return elById.get('account-live')||null;
    if(sel==='#credit-packs')return elById.get('credit-packs')||null;
    if(sel==='.checkout-heading h1')return makeMiniEl('h1');
    if(sel==='.plan-return')return makeMiniEl('a');
    if(sel==='#account-section-title')return makeMiniEl('h1','account-section-title');
    return null;
   },
   querySelectorAll:()=>[],
   addEventListener(t,fn){if(!docListeners.has(t))docListeners.set(t,[]);docListeners.get(t).push(fn);},
   removeEventListener(t,fn){const list=docListeners.get(t);if(!list)return;const i=list.indexOf(fn);if(i>=0)list.splice(i,1);},
   dispatchEvent(){},
  };
  const loc={pathname:`/pages/${view}.html`,search,hash};
  const win={
   addEventListener(t,fn){if(!winListeners.has(t))winListeners.set(t,[]);winListeners.get(t).push(fn);},
   removeEventListener(){},
   dispatchEvent(){},
   matchMedia:()=>({matches:false}),
  };
  const fetchImpl=(url,opts)=>{
   fetchCalls.push({url,method:(opts&&opts.method)||'GET',body:opts&&opts.body?JSON.parse(opts.body):null});
   if(url==='/api/billing/catalog')return Promise.resolve({ok:true,status:200,headers:{get:()=>'application/json'},json:()=>Promise.resolve({...billingCatalogData,...catalogPatch})});
   if(url==='/api/auth/session'){
    if(sessionResp instanceof Error)return Promise.reject(sessionResp);
    return Promise.resolve({ok:true,status:200,headers:{get:()=>'application/json'},json:()=>Promise.resolve(sessionResp||{authenticated:false,csrf_token:'tok',accounts:[]})});
   }
   const handler=routes[url];
   if(handler)return typeof handler==='function'?handler(opts):Promise.resolve({ok:true,status:200,headers:{get:()=>'application/json'},json:()=>Promise.resolve(handler)});
   return Promise.resolve({ok:false,status:404,headers:{get:()=>'application/json'},json:()=>Promise.resolve({error:{code:'NOT_FOUND'}})});
  };
  vm.runInNewContext(billingSrc,{
   window:win,document:doc,location:loc,history:{replaceState(){}},
   CustomEvent:class{constructor(t,o){this.type=t;this.detail=o&&o.detail;}},
   Event:class{constructor(t){this.type=t;}},
   crypto:{randomUUID:()=>'99999999-9999-4999-8999-999999999999'},
   fetch:fetchImpl,AbortSignal:{timeout:()=>undefined},
   URLSearchParams,URL,encodeURIComponent,Intl,BigInt,Symbol,Set,Map,Date,Math,Number,String,Array,Object,Boolean,Error,JSON,RegExp,
   requestAnimationFrame:fn=>fn(),
   setInterval:(fn,ms)=>{const id=nextTimerId++;intervals.push({id,fn,ms,cleared:false});return id;},
   clearInterval:id=>{clearedIntervals.push(id);const t=intervals.find(x=>x.id===id);if(t)t.cleared=true;},
   setTimeout:(fn,ms)=>{const id=nextTimerId++;timeouts.push({id,fn,ms,cleared:false});return id;},
   clearTimeout:id=>{clearedTimeouts.push(id);const t=timeouts.find(x=>x.id===id);if(t)t.cleared=true;},
   console,
  },{filename:`billing-${view}-${search}.js`});
  return {
   rootEl,doc,win,fetchCalls,intervals,clearedIntervals,timeouts,clearedTimeouts,
   getSessionAlert:()=>sessionAlertEl,
   getMenuHtml:()=>menuEl.innerHTML,
   getIdentityHtml:()=>identityRow.innerHTML,
   getPurchaseOption:()=>purchaseOptionEl,
   getPurchaseStatus:()=>purchaseStatusEl,
   getDocListenerCount:t=>(docListeners.get(t)||[]).length,
   fireDoc(t){for(const fn of [...(docListeners.get(t)||[])])fn();},
   fireWin(t){for(const fn of [...(winListeners.get(t)||[])])fn();},
  };
 }

 // 3a. All 4 credit packs stay locked to credit packs with zero plan_code:'pro' quote call.
 for(const code of ['credits_pack_1k','credits_pack_5k','credits_pack_10k_biz','credits_pack_50k_biz']){
  const env=runBillingVm({view:'checkout',search:`?pack=${code}`,catalogPatch:{checkout_enabled:false}});
  await new Promise(r=>setTimeout(r,20));
  assert.ok(env.rootEl.innerHTML.includes(`data-pack-preview="${code}"`),`billing.js renders pack preview for ${code}`);
  assert.ok(!env.fetchCalls.some(c=>c.url==='/api/billing/quotes'),`billing.js must NOT call /api/billing/quotes for ${code}`);
 }
 // Invalid pack and seats=2 fail closed.
 const badPackEnv=runBillingVm({view:'checkout',search:'?pack=invalid_pack'});
 await new Promise(r=>setTimeout(r,20));
 assert.ok(badPackEnv.rootEl.innerHTML.includes('加油包信息无效'),'billing.js rejects unknown pack=');
 const badSeatsEnv=runBillingVm({view:'checkout',search:'?pack=credits_pack_1k&seats=2'});
 await new Promise(r=>setTimeout(r,20));
 assert.ok(badSeatsEnv.rootEl.innerHTML.includes('限购 1 份'),'billing.js rejects seats!=1 for pack=');

 // Mismatched pack= and product= fails closed with NOT_FOUND.
 const mismatchUuid='33333333-3333-4333-8333-333333333333';
 const mismatchEnv=runBillingVm({
  view:'checkout',
  search:`?pack=credits_pack_1k&product=${mismatchUuid}&seats=1`,
  catalogPatch:{checkout_enabled:true},
  sessionResp:{authenticated:true,csrf_token:'tok',active_account_id:'acc-1',user:{id:'u-1'},accounts:[{id:'acc-1',kind:'personal',name:'个人账户',role:'owner'}]},
  routes:{'/api/billing/purchase-catalog':{account_id:'acc-1',currency:'CNY',items:[{id:mismatchUuid,kind:'subscription',code:'pro',billing_cycle:'monthly',audience:'personal',minimum_seats:1,unit_amount_minor:'19900',credits_quantity:'2000',currency:'CNY',quote_available:true,purchase_options:[{channel:'alipay',buyer_region:'CN',renewal:'none'}]}]}},
 });
 await new Promise(r=>setTimeout(r,20));
 assert.ok(mismatchEnv.getPurchaseStatus().textContent.includes('未找到'),'billing.js rejects mismatched pack= and product=');

 // 3b. Dynamic checkout_enabled: true vs false.
 const openRefEnv=runBillingVm({view:'checkout',search:'?plan=pro&cycle=monthly',catalogPatch:{checkout_enabled:true},sessionResp:{authenticated:false,csrf_token:'tok',accounts:[]}});
 await new Promise(r=>setTimeout(r,20));
 assert.ok(openRefEnv.rootEl.innerHTML.includes('线上自助收银已开放'),'open checkout renders open boundary');
 assert.ok(openRefEnv.rootEl.innerHTML.includes('登录并继续下单'),'open unauthenticated checkout renders sign-in CTA');
 assert.ok(!openRefEnv.rootEl.innerHTML.includes('暂未开放订阅'),'open checkout removes closed subscription button copy');
 assert.ok(openRefEnv.getIdentityHtml().includes('登录后即可获取报价并下单'),'open identity row reflects open checkout');
 const closedRefEnv=runBillingVm({view:'checkout',search:'?plan=pro&cycle=monthly',catalogPatch:{checkout_enabled:false},sessionResp:{authenticated:false,csrf_token:'tok',accounts:[]}});
 await new Promise(r=>setTimeout(r,20));
 assert.ok(closedRefEnv.rootEl.innerHTML.includes('订阅服务暂未开放购买'),'closed checkout keeps exact boundary copy');
 assert.ok(closedRefEnv.rootEl.innerHTML.includes('暂未开放订阅'),'closed checkout keeps closed button copy');

 // 3c. #session-retry rendered in <main> #session-alert (and omitted from hidden .billing-nav) on v2 pages even with empty sessionNotice.
 const unavailEnv=runBillingVm({view:'checkout',search:'?plan=pro',sessionResp:new Error('NET_DOWN'),v2Page:true});
 await new Promise(r=>setTimeout(r,20));
 const alertNode=unavailEnv.getSessionAlert();
 assert.ok(alertNode,'v2 unavailable session renders #session-alert in <main> even when sessionNotice is empty');
 assert.ok(alertNode.children.some(c=>c&&c.id==='session-retry'),'v2 #session-alert contains reachable #session-retry');
 assert.ok(!unavailEnv.getMenuHtml().includes('id="session-retry"'),'v2 hidden .billing-nav omits duplicate #session-retry');

 // 3d. #purchase-option preservation across visibilitychange without destructive reload.
 const packProdUuid='44444444-4444-4444-8444-444444444444';
 let catalogReads=0;
 const optEnv=runBillingVm({
  view:'checkout',
  search:`?pack=credits_pack_1k&product=${packProdUuid}&seats=1`,
  catalogPatch:{checkout_enabled:true},
  sessionResp:{authenticated:true,csrf_token:'tok',active_account_id:'acc-1',user:{id:'u-1'},accounts:[{id:'acc-1',kind:'personal',name:'个人账户',role:'owner'}]},
  routes:{'/api/billing/purchase-catalog':()=>{catalogReads++;return Promise.resolve({ok:true,status:200,headers:{get:()=>'application/json'},json:()=>Promise.resolve({account_id:'acc-1',currency:'CNY',items:[{id:packProdUuid,kind:'credits',code:'credits_pack_1k',billing_cycle:'',audience:'personal',minimum_seats:1,unit_amount_minor:'11900',credits_quantity:'1000',currency:'CNY',quote_available:true,purchase_options:[{channel:'alipay',buyer_region:'CN',renewal:'none'},{channel:'wechat',buyer_region:'CN',renewal:'none'}]}]})});}},
 });
 await new Promise(r=>setTimeout(r,20));
 const optSelect=optEnv.getPurchaseOption();
 assert.ok(optSelect,'purchaseCheckout renders #purchase-option');
 assert.equal(catalogReads,1);
 optSelect.value='1';optSelect.dispatch('change');
 optEnv.doc.visibilityState='hidden';optEnv.fireDoc('visibilitychange');
 optEnv.doc.visibilityState='visible';optEnv.fireDoc('visibilitychange');
 await new Promise(r=>setTimeout(r,20));
 assert.equal(catalogReads,1,'visibilitychange must not run destructive load() while on pre-quote #purchase-option');
 assert.equal(optEnv.getPurchaseOption().value,'1','#purchase-option retains selected wechat:CN option');
 assert.ok(optEnv.getDocListenerCount('visibilitychange')>=2,'visibilitychange listener attached before pagehide');
 optEnv.fireWin('pagehide');
 assert.equal(optEnv.getDocListenerCount('visibilitychange'),1,'purchaseCheckout removes its visibilitychange listener on pagehide');

 // 3e. 3s polling in renderPaymentStart pauses when hidden and clears on terminal state / order.paid_at.
 const quoteUuid='55555555-5555-4555-8555-555555555555';
 const orderUuid='66666666-6666-4666-8666-666666666666';
 let orderPollCount=0;
 const pollEnv=runBillingVm({
  view:'checkout',
  search:`?quote=${quoteUuid}`,
  catalogPatch:{checkout_enabled:true},
  sessionResp:{authenticated:true,csrf_token:'tok',active_account_id:'acc-1',user:{id:'u-1'},accounts:[{id:'acc-1',kind:'personal',name:'个人账户',role:'owner'}]},
  routes:{
   [`/api/billing/purchase-quotes/${quoteUuid}`]:{id:quoteUuid,account_id:'acc-1',currency:'CNY',amount_minor:11900,expires_at:new Date(Date.now()+600000).toISOString(),can_order:false,order_id:orderUuid,snapshot:{kind:'credits',code:'credits_pack_1k',version:1,credits_quantity:'1000',amount_minor:11900,channel:'alipay',billing_cycle:'',renewal:'none'}},
   [`/api/billing/orders/${orderUuid}`]:()=>{
    orderPollCount++;
    const terminal=orderPollCount>=3;
    return Promise.resolve({ok:true,status:200,headers:{get:()=>'application/json'},json:()=>Promise.resolve({
     order:{id:orderUuid,account_id:'acc-1',currency:'CNY',amount_minor:11900,status:terminal?'fulfilled':'pending_payment',paid_at:terminal?new Date().toISOString():null,snapshot:{channel:'alipay',kind:'credits',billing_cycle:'',renewal:'none'}},
     payment_attempt:{id:'77777777-7777-4777-8777-777777777777',channel:'alipay',status:terminal?'succeeded':'pending',needs_reconciliation:false},
     delivery:{status:terminal?'completed':'not_started'},
     payments:[],
     needs_review:false,
     payment_start:{available:false,order_id:orderUuid,account_id:'acc-1',channel:'alipay',environment:'LIVE'},
    })});
   },
  },
 });
 await new Promise(r=>setTimeout(r,20));
 const activePoll=pollEnv.intervals.find(x=>x.ms===3000&&!x.cleared);
 assert.ok(activePoll,'renderPaymentStart starts 3s polling interval for pending order');
 pollEnv.doc.visibilityState='hidden';pollEnv.fireDoc('visibilitychange');
 assert.ok(activePoll.cleared,'visibilitychange hidden clears 3s polling interval');
 pollEnv.doc.visibilityState='visible';pollEnv.fireDoc('visibilitychange');
 const resumedPoll=pollEnv.intervals.find(x=>x.ms===3000&&!x.cleared);
 assert.ok(resumedPoll,'visibilitychange visible resumes 3s polling interval');
 await resumedPoll.fn();
 assert.ok(orderPollCount>=2,'still pending tick polls once');
 await resumedPoll.fn();
 assert.ok(resumedPoll.cleared,'terminal order / paid_at clears 3s polling interval');

 // 3e-2. Expired WeChat QR must NOT start the 3s polling interval.
 const expQuoteUuid='a1111111-1111-4111-8111-111111111111';
 const expOrderUuid='a2222222-2222-4222-8222-222222222222';
 const expAttemptUuid='a3333333-3333-4333-8333-333333333333';
 const pastIso=new Date(Date.now()-60000).toISOString();
 const expQrEnv=runBillingVm({
  view:'checkout',
  search:`?quote=${expQuoteUuid}`,
  catalogPatch:{checkout_enabled:true},
  sessionResp:{authenticated:true,csrf_token:'tok',active_account_id:'acc-1',user:{id:'u-1'},accounts:[{id:'acc-1',kind:'personal',name:'个人账户',role:'owner'}]},
  routes:{
   [`/api/billing/purchase-quotes/${expQuoteUuid}`]:{id:expQuoteUuid,account_id:'acc-1',currency:'CNY',amount_minor:11900,expires_at:new Date(Date.now()+600000).toISOString(),can_order:false,order_id:expOrderUuid,snapshot:{kind:'credits',code:'credits_pack_1k',version:1,credits_quantity:'1000',amount_minor:11900,channel:'wechat',billing_cycle:'',renewal:'none'}},
   [`/api/billing/orders/${expOrderUuid}`]:{
    order:{id:expOrderUuid,account_id:'acc-1',currency:'CNY',amount_minor:11900,status:'pending_payment',paid_at:null,snapshot:{channel:'wechat',kind:'credits',billing_cycle:'',renewal:'none'}},
    payment_attempt:{id:expAttemptUuid,channel:'wechat',status:'pending',needs_reconciliation:false,expires_at:pastIso},
    payment_qr:{environment:'LIVE',channel:'wechat',account_id:'acc-1',order_id:expOrderUuid,attempt_id:expAttemptUuid,expires_at:pastIso,image_svg_base64:''},
    delivery:{status:'not_started'},
    payments:[],
    needs_review:false,
    payment_start:{available:false,order_id:expOrderUuid,account_id:'acc-1',channel:'wechat',environment:'LIVE'},
   },
  },
 });
 await new Promise(r=>setTimeout(r,20));
 assert.equal(expQrEnv.intervals.filter(x=>x.ms===3000&&!x.cleared).length,0,'expired WeChat QR must not start 3s polling interval');

 // 3f. account() with ?pack= and no hash selects credits & marks data-selected-pack, and policies.subscription reflects checkout_enabled:true.
 const packAcctEnv=runBillingVm({
  view:'account',
  search:'?pack=credits_pack_5k',
  hash:'',
  catalogPatch:{checkout_enabled:true},
  sessionResp:{authenticated:true,csrf_token:'tok',active_account_id:'acc-1',user:{id:'u-1'},accounts:[{id:'acc-1',kind:'personal',name:'个人账户',role:'owner'}]},
  routes:{
   '/api/billing/account':{account:{id:'acc-1',kind:'personal',name:'个人账户',role:'owner'},credits:{available:'0',reserved:'0',frozen:'0',consumed:'0',expired:'0',refunded:'0',batches:[]},orders:[],capabilities:{subscription:true}},
   '/api/billing/purchase-catalog':{account_id:'acc-1',currency:'CNY',items:[]},
  },
 });
 await new Promise(r=>setTimeout(r,20));
 assert.ok(packAcctEnv.rootEl.innerHTML.includes('id="credits"'),'billing.js selects #credits section when ?pack= is present without hash');
 assert.equal(packAcctEnv.doc.querySelector('#credit-packs').dataset.selectedPack,'credits_pack_5k','billing.js marks requested pack via data-selected-pack');

 // 3g. policies.subscription open vs closed.
 const subOpenEnv=runBillingVm({view:'account',hash:'#subscription',catalogPatch:{checkout_enabled:true},sessionResp:{authenticated:false,csrf_token:'tok',accounts:[]}});
 await new Promise(r=>setTimeout(r,20));
 assert.ok(subOpenEnv.rootEl.innerHTML.includes('新购与升级按当前已开放商品及报价规则办理。'),'policies.subscription reflects open checkout');
 const subClosedEnv=runBillingVm({view:'account',hash:'#subscription',catalogPatch:{checkout_enabled:false},sessionResp:{authenticated:false,csrf_token:'tok',accounts:[]}});
 await new Promise(r=>setTimeout(r,20));
 assert.ok(subClosedEnv.rootEl.innerHTML.includes('新购、升级和支付方式变更尚未开放。'),'policies.subscription preserves closed copy');

 // 3h. loadOrder 3s interval pauses on hidden and clears on hashchange / pagehide.
 const ordId='88888888-8888-4888-8888-888888888888';
 const ordEnv=runBillingVm({
  view:'account',
  search:`?order=${ordId}`,
  hash:'#orders',
  catalogPatch:{checkout_enabled:true},
  sessionResp:{authenticated:true,csrf_token:'tok',active_account_id:'acc-1',user:{id:'u-1'},accounts:[{id:'acc-1',kind:'personal',name:'个人账户',role:'owner'}]},
  routes:{
   '/api/billing/account':{account:{id:'acc-1',kind:'personal',name:'个人账户',role:'owner'},credits:{available:'0',reserved:'0',frozen:'0',consumed:'0',expired:'0',refunded:'0',batches:[]},orders:[],capabilities:{}},
   '/api/billing/orders?offset=0':{account_id:'acc-1',items:[{id:ordId,account_id:'acc-1',currency:'CNY',amount_minor:11900,status:'pending_payment',created_at:new Date().toISOString(),plan_code:'credits_pack_1k',snapshot:{kind:'credits'}}],next_offset:null},
   [`/api/billing/orders/${ordId}`]:{order:{id:ordId,account_id:'acc-1',currency:'CNY',amount_minor:11900,status:'pending_payment',paid_at:null,created_at:new Date().toISOString()},delivery:{status:'not_started'},payments:[],needs_review:false,payment_attempt:{status:'pending',needs_reconciliation:false},refunds:[]},
   [`/api/billing/orders/${ordId}/refund-assessment`]:{order_id:ordId,account_id:'acc-1',can_submit:false,currency:'CNY',reason:'payment_not_fulfilled',status:'unavailable'},
  },
 });
 await new Promise(r=>setTimeout(r,30));
 const ordPoll=ordEnv.intervals.find(x=>x.ms===3000&&!x.cleared);
 assert.ok(ordPoll,'loadOrder starts 3s polling interval for pending order');
 ordEnv.doc.visibilityState='hidden';ordEnv.fireDoc('visibilitychange');
 assert.ok(ordPoll.cleared,'loadOrder pauses 3s polling on hidden');
 ordEnv.doc.visibilityState='visible';ordEnv.fireDoc('visibilitychange');
 const ordResumed=ordEnv.intervals.find(x=>x.ms===3000&&!x.cleared);
 assert.ok(ordResumed,'loadOrder resumes 3s polling on visible');
 ordEnv.fireWin('hashchange');
 assert.ok(ordResumed.cleared,'loadOrder clears 3s polling on hashchange');

 console.log('Website account source contracts passed');
})().catch(err=>{console.error(err);process.exit(1);});
