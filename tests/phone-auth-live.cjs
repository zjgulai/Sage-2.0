/* Real loopback browser; legacy phone entry must stay closed without supplier calls. */
const assert = require('node:assert/strict');
const readline = require('node:readline');
const {launchBrowser} = require('./playwright-browser.cjs');
const base = new URL(process.env.SAGE_URL);
const {oidcFixture} = require('./oidc-browser-fixture.cjs');
const input = readline.createInterface({input: process.stdin, terminal: false});
const oidc = oidcFixture(base, input);

(async () => {
  const browser = await launchBrowser();
  const context = await browser.newContext();
  await oidc.install(context);
  const page = await context.newPage();
  page.setDefaultTimeout(10000);
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  try {
    await page.goto(new URL('/pages/auth.html?mode=register&method=phone&return=%2Fpages%2Fprofile.html', base).href);
    await page.locator('#auth-oidc').waitFor({state: 'visible'});
    assert.equal(await page.locator('#auth-oidc').isEnabled(), true);
    assert.equal(await page.locator('#auth-oidc-register').isVisible(), true);
    assert.equal(await page.locator('#auth-oidc-register').isEnabled(), true);
    assert.equal(await page.locator('#auth-oidc-subtitle').isVisible(), true);
    assert.equal((await page.locator('#auth-oidc-note').textContent()).trim(), '');
    const bodyText = await page.locator('body').innerText();
    assert.equal(bodyText.includes('旧登录入口已关闭'), false, 'Old legacy-closed banner must be removed');
    assert.equal(bodyText.includes('Legacy sign-in is closed'), false, 'Old English legacy-closed banner must be removed');
    for (const selector of ['#auth-form', '#auth-contact', '#auth-password', '#auth-verify', '#auth-captcha', '#auth-method']) {
      assert.equal(await page.locator(selector).isVisible(), false, 'Legacy phone entry must remain hidden: '+selector);
    }
    const response = await context.request.get(new URL('/api/auth/session', base).href);
    assert.equal(response.status(), 200);
    const session = await response.json();
    assert.equal(session.authenticated, false);
    assert.equal(session.capabilities.legacy_login, false);
    assert.equal(session.capabilities.phone_login, false);
    assert.equal(session.capabilities.phone_registration, false);
    assert.equal((await context.request.get(new URL('/api/account/profile', base).href)).status(), 401);
    oidc.assertClean();
    assert.deepEqual(errors, []);
  } finally {
    input.close();
    await browser.close();
  }
})().catch(error => {
  console.error(String(error.message || 'Browser failed').replace(/\b[0-9]{6}\b/g, '[redacted]'));
  input.close();
  process.exitCode = 1;
});
