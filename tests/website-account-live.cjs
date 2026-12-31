/* Real loopback HTTP; only external IdP discovery/JWKS/token/redirects are fixtures. */
const assert = require('node:assert/strict'), readline = require('node:readline');
const {launchBrowser} = require('./playwright-browser.cjs'), base = new URL(process.env.SAGE_URL);
const {oidcFixture} = require('./oidc-browser-fixture.cjs');
const input = readline.createInterface({input: process.stdin, terminal: false});
const oidc = oidcFixture(base, input), outcomes = [];
const responseAt = (page, path, method = 'POST') => page.waitForResponse(response =>
  new URL(response.url()).pathname === path && response.request().method() === method);
(async () => {
  const browser = await launchBrowser();
  const first = await browser.newContext(), second = await browser.newContext(), guest = await browser.newContext();
  const errors = [], financialWrites = [];
  try {
    for (const context of [first, second, guest]) {
      await oidc.install(context);
      context.on('request', request => {
        const path = new URL(request.url()).pathname;
        if (path.startsWith('/api/billing/') && request.method() !== 'GET') financialWrites.push(path);
      });
    }
    const page = await first.newPage(), other = await second.newPage(), anonymous = await guest.newPage();
    for (const current of [page, other, anonymous]) {
      current.setDefaultTimeout(10000);
      current.on('pageerror', error => errors.push(error.message));
      current.on('response', response => {
        const path = new URL(response.url()).pathname;
        if (path.startsWith('/api/')) outcomes.push({path, status: response.status()});
      });
    }
    // A genuinely signed token with the wrong nonce must fail through the RP,
    // leave no authenticated session, and expose a usable retry button.
    await oidc.login(page, {badNonce: true});
    const rejected = new Promise(resolve => input.once('line', resolve));
    process.stdout.write('rejected fixture check\n');
    assert.equal(await rejected, 'rejection checked');
    const registered = await oidc.login(page);
    await page.locator('.profile-information').waitFor();
    const returning = await oidc.login(other, {mode: 'login'});
    assert.equal(returning.user.id, registered.user.id);
    await page.reload();
    await page.locator('.profile-information').waitFor();

    await page.locator('input[autocomplete=nickname]').fill('Browser fixture');
    const named = responseAt(page, '/api/account/profile', 'PATCH');
    await page.locator('input[autocomplete=nickname]').press('Enter');
    assert.equal((await named).status(), 200);
    await page.getByText('名称已保存。', {exact: true}).waitFor();
    for (const checked of [false, true]) {
      const preference = responseAt(page, '/api/account/preferences', 'PATCH');
      await page.locator('input[role=switch]').setChecked(checked);
      assert.equal((await preference).status(), 200);
      await page.getByText('通知偏好已保存。', {exact: true}).waitFor();
    }
    const sessions = await first.request.get(new URL('/api/account/sessions', base).href);
    assert.equal(sessions.status(), 200);
    assert.equal((await sessions.json()).items.length, 2);
    const revoking = responseAt(page, '/api/account/sessions/revoke');
    await page.getByRole('button', {name: '批量注销设备', exact: true}).click();
    assert.equal((await revoking).status(), 200);
    await page.getByText('其他设备已注销，当前设备保留。', {exact: true}).waitFor();
    assert.equal((await second.request.get(new URL('/api/account/profile', base).href)).status(), 401);
    assert.equal((await oidc.session(first)).authenticated, true);

    const image = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aD1sAAAAASUVORK5CYII=', 'base64');
    await page.locator('input[type=file]').setInputFiles({name: 'fixture.png', mimeType: 'image/png', buffer: image});
    const uploading = responseAt(page, '/api/account/avatar');
    await page.getByRole('button', {name: '确认上传', exact: true}).click();
    assert.equal((await uploading).status(), 200);
    await page.getByRole('img', {name: '当前头像', exact: true}).waitFor();
    assert.equal((await first.request.get(new URL('/api/account/avatar-image', base).href)).status(), 200);
    await page.getByLabel('编辑头像', {exact: true}).click();
    const removing = responseAt(page, '/api/account/avatar', 'DELETE');
    await page.getByRole('button', {name: '移除头像', exact: true}).click();
    assert.equal((await removing).status(), 200);
    await page.reload();
    await page.locator('.profile-information').waitFor();
    assert.equal(await page.locator('input[autocomplete=nickname]').inputValue(), 'Browser fixture');
    assert.equal(await page.locator('input[role=switch]').isChecked(), true);
    assert.equal(await page.getByRole('img', {name: '当前头像', exact: true}).count(), 0);

    await oidc.logout(page);
    const relogged = await oidc.login(page, {mode: 'login'});
    assert.equal(relogged.user.id, registered.user.id);
    await page.locator('.profile-information').waitFor();
    assert.equal(await page.locator('input[autocomplete=nickname]').inputValue(), 'Browser fixture');
    assert.equal(await page.locator('input[role=switch]').isChecked(), true);
    await page.getByRole('link', {name: '用量明细', exact: true}).click();
    await page.getByRole('cell', {name: '暂无记录。', exact: true}).waitFor();
    const usageResponse = await first.request.get(new URL('/api/account/usage?offset=0', base).href);
    assert.equal(usageResponse.status(), 200);
    const usage = await usageResponse.json();
    assert.deepEqual(usage.items, []);
    assert.equal(usage.total, 0);
    assert.equal(usage.next_offset, null);
    assert.ok(!(await page.locator('main').innerText()).includes('20 / 100'));

    for (const [current, company] of [[anonymous, 'Browser anonymous fixture'], [page, 'Browser signed-in fixture']]) {
      await current.goto(new URL('/', base).href);
      const contact = current.locator('#contact');
      const form = contact.locator('form');
      await form.locator('[name=company]').fill(company);
      await form.locator('[name=phone]').fill('+8613800000000');
      await form.locator('[name=goal]').fill('Browser question fixture');
      const submitting = responseAt(current, '/api/consultations');
      await form.locator('[type=submit]').click();
      const submitted = await submitting;
      assert.equal(submitted.status(), 201);
      const payload = await submitted.json();
      assert.ok(payload.receipt_id);
      await contact.getByText('已收到预约信息', {exact: true}).waitFor();
      await contact.locator('[data-receipt-id]').waitFor();
      assert.equal(await contact.locator('[data-receipt-id]').getAttribute('data-receipt-id'), payload.receipt_id);
    }
    await oidc.logout(page);
    assert.deepEqual(financialWrites, [], 'Usage, profile and consultations must cause no financial writes');
    oidc.assertClean();
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
    input.close();
  }
})().catch(error => {
  console.error(String(error.message || 'Browser failed').replace(/\b[0-9]{6}\b/g, '[redacted]'));
  console.error(JSON.stringify({apiOutcomes: outcomes}));
  process.exitCode = 1;
});
