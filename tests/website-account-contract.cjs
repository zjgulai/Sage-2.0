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
}
console.log('Website account source contracts passed');
