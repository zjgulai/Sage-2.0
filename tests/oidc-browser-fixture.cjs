/* Virtual external IdP only. All Sage requests use real loopback HTTP.
 * Authorization state/nonce/challenge travel to Python over private pipes;
 * neither browser nor helper manufactures a Sage session or an ID token. */
const assert = require('node:assert/strict');
const issuer = 'https://idp.example.invalid/oidc';

function oidcFixture(base, input) {
  assert.equal(base.protocol, 'http:');
  assert.equal(base.hostname, '127.0.0.1');
  let outcome = 'success';
  const failures = [], external = [], authWrites = [];
  const responseAt = (page, path) => page.waitForResponse(response =>
    new URL(response.url()).pathname === path && response.request().method() === 'POST');
  const session = async context => {
    const response = await context.request.get(new URL('/api/auth/session', base).href);
    assert.equal(response.status(), 200);
    return response.json();
  };
  async function install(context) {
    context.on('request', request => {
      const url = new URL(request.url());
      if (url.origin === base.origin && url.pathname.startsWith('/api/auth/') && request.method() !== 'GET') {
        authWrites.push(url.pathname);
      }
    });
    await context.route('**/*', async route => {
      const request = route.request(), url = new URL(request.url());
      if (url.origin === base.origin) return route.continue();
      if (url.origin !== new URL(issuer).origin) {
        external.push(url.origin); // No query strings or identity data in diagnostics.
        return route.abort();
      }
      try {
        assert.equal(request.method(), 'GET');
        if (url.pathname === '/oidc/auth') {
          const reply = new Promise((resolve, reject) => {
            const closed = () => reject(Error('OIDC fixture pipe closed'));
            input.once('close', closed);
            input.once('line', line => { input.off('close', closed); resolve(line); });
          });
          process.stdout.write('oidc authorize '+JSON.stringify({authorization_url: url.href, outcome})+'\n');
          const {callback_url} = JSON.parse(await reply), callback = new URL(callback_url);
          assert.equal(callback.origin, base.origin);
          assert.equal(callback.pathname, '/api/auth/oidc/callback');
          assert.equal(callback.searchParams.get('state'), url.searchParams.get('state'));
          assert.ok(callback.searchParams.get('code'));
          return route.fulfill({status: 302, headers: {location: callback.href}});
        }
        assert.equal(url.pathname, '/oidc/session/end');
        assert.equal(url.searchParams.get('client_id'), 'fixture-client');
        assert.equal(url.searchParams.get('id_token_hint').split('.').length, 3);
        const redirect = new URL(url.searchParams.get('post_logout_redirect_uri'));
        assert.equal(redirect.protocol, 'https:');
        assert.equal(redirect.host, base.host);
        assert.ok(['/pages/billing.html', '/pages/profile.html'].includes(redirect.pathname));
        redirect.protocol = 'http:';
        return route.fulfill({status: 302, headers: {location: redirect.href}});
      } catch (_) {
        failures.push('Virtual IdP protocol failed');
        return route.abort();
      }
    });
  }
  async function assertEntry(page) {
    await page.locator('#auth-oidc').waitFor({state: 'visible'});
    assert.equal(await page.locator('#auth-oidc').isEnabled(), true);
    assert.equal(await page.locator('#auth-oidc-register').isVisible(), true);
    assert.equal(await page.locator('#auth-oidc-register').isEnabled(), true);
    assert.equal(await page.locator('#auth-oidc-subtitle').isVisible(), true);
    assert.equal((await page.locator('#auth-oidc-note').textContent()).trim(), '');
    const bodyText = await page.locator('body').innerText();
    assert.equal(bodyText.includes('旧登录入口已关闭'), false, 'Old legacy-closed banner must be removed');
    assert.equal(bodyText.includes('Legacy sign-in is closed'), false, 'Old English legacy-closed banner must be removed');
    for (const selector of ['#auth-form', '#auth-contact', '#auth-password', '#auth-verify', '#auth-captcha']) {
      assert.equal(await page.locator(selector).isVisible(), false, 'Legacy entry must remain hidden: '+selector);
    }
    assert.equal((await page.context().request.get(new URL('/api/account/profile', base).href)).status(), 401);
  }
  async function login(page, {mode = 'register', returnTo = '/pages/profile.html', badNonce = false, method = ''} = {}) {
    outcome = badNonce ? 'bad_nonce' : 'success';
    const url = new URL('/pages/auth.html', base);
    url.search = new URLSearchParams({mode, return: returnTo, ...(method ? {method} : {})});
    await page.goto(url.href);
    await assertEntry(page);
    const before = (await page.context().cookies()).find(cookie => cookie.name === 'sessionid')?.value;
    const starting = responseAt(page, '/api/auth/oidc/start');
    const callback = page.waitForResponse(response => new URL(response.url()).origin === base.origin &&
      new URL(response.url()).pathname === '/api/auth/oidc/callback');
    callback.catch(() => {}); // The awaited promise still rejects if an earlier step closes the browser.
    await page.locator('#auth-oidc').click();
    const startResponse = await starting;
    assert.equal(startResponse.status(), 201, 'OIDC start must succeed before provider redirect');
    const returned = await callback;
    assert.equal(returned.status(), 303);
    assert.equal(returned.headers()['cache-control'], 'no-store');
    assert.equal(returned.headers()['referrer-policy'], 'no-referrer');
    if (badNonce) {
      assert.equal(returned.headers().location, '/pages/auth.html?oidc=rejected');
      await page.locator('#auth-oidc-note').filter({hasText: '身份验证未通过'}).waitFor();
      assert.equal(await page.locator('#auth-form').isVisible(), false);
      assert.equal(await page.locator('#auth-oidc').isEnabled(), true);
      assert.equal((await session(page.context())).authenticated, false);
      assert.equal((await page.context().request.get(new URL('/api/account/profile', base).href)).status(), 401);
      return;
    }
    assert.equal(returned.headers().location, returnTo);
    await page.waitForURL(new URL(returnTo, base).href);
    const current = await session(page.context());
    assert.equal(current.authenticated, true);
    assert.ok(current.user.id);
    const after = (await page.context().cookies()).find(cookie => cookie.name === 'sessionid')?.value;
    assert.ok(after);
    assert.notEqual(after, before, 'Callback must rotate the real Django session');
    assert.equal(new URL(page.url()).searchParams.has('code'), false);
    return current;
  }
  async function logout(page, returnTo = '/pages/profile.html') {
    if (await page.locator('#sage-shell-header').count() > 0) {
      await page.locator('#sage-account-toggle').waitFor({state: 'visible'});
    } else {
      await page.locator('button[aria-haspopup="menu"][aria-label="账户菜单"], .sage-account-menu summary').first().waitFor({state: 'visible'});
    }
    const response = responseAt(page, '/api/auth/logout');
    const returned = page.waitForEvent('framenavigated', frame => frame === page.mainFrame() &&
      frame.url() === new URL(returnTo, base).href);
    if (await page.locator('#sage-account-toggle').count() > 0) {
      await page.locator('#sage-account-toggle').click();
      await page.locator('#sage-account-dropdown [data-auth-logout="true"]').click();
    } else if (await page.locator('button[aria-haspopup="menu"][aria-label="账户菜单"]').count() > 0) {
      await page.locator('button[aria-haspopup="menu"][aria-label="账户菜单"]').click();
      await page.locator('#nav-account-menu').getByRole('menuitem', {name: '退出登录', exact: true}).click();
    } else {
      await page.locator('.sage-account-menu summary').click();
      await page.getByRole('button', {name: '退出登录', exact: true}).click();
    }
    assert.equal((await response).status(), 200);
    await returned;
    await page.waitForLoadState('load');
    assert.equal((await session(page.context())).authenticated, false);
    assert.equal((await page.context().request.get(new URL('/api/account/profile', base).href)).status(), 401);
  }
  function assertClean() {
    assert.deepEqual(failures, []);
    assert.deepEqual(external, [], 'Unexpected external browser request');
    assert.ok(authWrites.every(path => ['/api/auth/oidc/start', '/api/auth/logout'].includes(path)),
      'No legacy registration, CAPTCHA, OTP, password login or reset calls');
  }
  return {install, login, logout, session, assertClean};
}
module.exports = {oidcFixture};
