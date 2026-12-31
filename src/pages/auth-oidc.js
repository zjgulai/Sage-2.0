(() => {
  'use strict';
  const en = document.documentElement.lang === 'en';
  const t = (zh, english) => en ? english : zh;
  const params = new URLSearchParams(location.search);
  const mode = params.get('mode') === 'register' ? 'register' : params.get('mode') === 'reset' ? 'reset' : 'login';
  const desktopActivated = params.get('desktop_activated') === '1';
  const returnTo =
    params.get('return') ||
    params.get('next') ||
    (desktopActivated ? location.pathname + '?desktop_activated=1' : (en ? '/index-en.html' : '/index.html'));
  const card = document.querySelector('.auth-card');
  const form = document.querySelector('#auth-form');
  if (!card || !form) return;

  const panel = document.createElement('div');
  panel.id = 'auth-oidc-panel';
  panel.hidden = true;

  const subtitle = document.createElement('p');
  subtitle.id = 'auth-oidc-subtitle';
  subtitle.className = 'auth-oidc-subtitle';
  subtitle.textContent = t(
    '统一身份认证，支持官网与 Sage 桌面端',
    'Unified authentication for the website and Sage desktop app'
  );

  const actions = document.createElement('div');
  actions.className = 'auth-oidc-actions';

  const button = document.createElement('button');
  button.id = 'auth-oidc';
  button.type = 'button';
  button.className = 'auth-oidc-primary';
  button.textContent = t('使用 Sage 账号登录', 'Sign in with Sage');

  const registerButton = document.createElement('button');
  registerButton.id = 'auth-oidc-register';
  registerButton.type = 'button';
  registerButton.className = 'auth-oidc-secondary';
  registerButton.textContent = t('免费注册新账号', 'Create a free account');

  actions.append(button, registerButton);

  const note = document.createElement('p');
  note.id = 'auth-oidc-note';
  note.className = 'auth-oidc-note';
  note.setAttribute('role', 'status');
  note.setAttribute('aria-live', 'polite');

  const legal = document.createElement('p');
  legal.id = 'auth-oidc-legal';
  legal.className = 'auth-oidc-legal';

  panel.append(subtitle, actions, note, legal);

  const activatedCard = document.createElement('div');
  activatedCard.id = 'auth-desktop-activated';
  activatedCard.className = 'auth-activated';
  activatedCard.hidden = true;

  const badge = document.createElement('div');
  badge.className = 'auth-activated-badge';
  badge.setAttribute('aria-hidden', 'true');
  badge.innerHTML = '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6L9 17l-5-5"/></svg>';

  const activatedTitle = document.createElement('p');
  activatedTitle.className = 'auth-activated-title';
  activatedTitle.textContent = t(
    '云端账号已激活 · 请切回 Sage 桌面端继续使用',
    'Cloud account activated · Switch back to the Sage desktop app to continue'
  );

  const activatedDesc = document.createElement('p');
  activatedDesc.className = 'auth-activated-desc';
  activatedDesc.textContent = t(
    '云端身份已完成关联，切回桌面端后即可继续使用，无需重复登录。',
    'Your cloud identity is linked. Switch back to the desktop app to continue without signing in again.'
  );

  const storeLink = document.createElement('a');
  storeLink.id = 'auth-activated-store';
  storeLink.className = 'auth-activated-link';
  storeLink.href = en ? '/store/en/' : '/store/';
  storeLink.textContent = t('前往 Sage Store', 'Go to Sage Store');

  activatedCard.append(badge, activatedTitle, activatedDesc, storeLink);
  card.insertBefore(panel, form);
  card.insertBefore(activatedCard, form);

  let session = null;
  let busy = false;

  function legalUrl(value, fallback) {
    if (typeof value !== 'string' || !value || /[\\\u0000-\u0020\u007f]/.test(value) || value.startsWith('//')) {
      return fallback;
    }
    try {
      const url = new URL(value, location.href);
      if (url.username || url.password) return fallback;
      if (url.protocol !== 'https:' && !(value.startsWith('/') && url.origin === location.origin)) return fallback;
      if (
        en &&
        (url.origin === location.origin || url.origin === 'https://sagegogo.com') &&
        /\/pages\/(?:terms|privacy)\.html$/.test(url.pathname)
      ) {
        url.pathname = url.pathname.replace(/\/pages\/(terms|privacy)\.html$/, '/pages/$1-en.html');
      }
      return url.href;
    } catch (_) {
      return fallback;
    }
  }

  function renderLegal(capabilities) {
    const termsHref = legalUrl(capabilities?.registration_terms_url, en ? 'terms-en.html' : 'terms.html');
    const privacyHref = legalUrl(capabilities?.registration_privacy_url, en ? 'privacy-en.html' : 'privacy.html');
    const termsLink = document.createElement('a');
    termsLink.href = termsHref;
    termsLink.target = '_blank';
    termsLink.rel = 'noopener';
    termsLink.textContent = t('服务条款', 'Terms of Service');
    const privacyLink = document.createElement('a');
    privacyLink.href = privacyHref;
    privacyLink.target = '_blank';
    privacyLink.rel = 'noopener';
    privacyLink.textContent = t('隐私政策', 'Privacy Policy');
    legal.replaceChildren(
      t('登录或注册即表示同意 ', 'By continuing, you agree to the '),
      termsLink,
      t(' 和 ', ' and '),
      privacyLink
    );
  }

  function applyUnifiedChrome() {
    card.classList.add('auth-card-unified');
    const logo = document.querySelector('.auth-heading img');
    if (logo && !logo.dataset.brandUpgraded) {
      logo.dataset.brandUpgraded = '1';
      logo.onerror = () => {
        logo.onerror = null;
        logo.src = '../assets/favicon.svg';
        logo.width = 48;
        logo.height = 48;
        logo.classList.remove('auth-brand-wordmark');
      };
      logo.src = '../assets/brand/sage-logo-product.svg';
      logo.width = 112;
      logo.height = 49;
      logo.classList.add('auth-brand-wordmark');
    }
  }

  function showNote(text, error = false) {
    note.textContent = text;
    note.classList.toggle('error', error);
  }

  function errorText(code) {
    return ({
      invalid_request: t('登录请求已失效，请重新开始。', 'The sign-in request expired. Start again.'),
      provider_error: t('登录提供方取消了本次登录。', 'The sign-in provider cancelled this request.'),
      rejected: t('身份验证未通过，请重新开始。', 'Identity verification failed. Start again.'),
      unavailable: t('统一登录暂不可用，请稍后再试。', 'Unified sign-in is unavailable. Try again later.'),
      identity_ambiguous: t('该身份匹配到多个账号，已停止自动绑定。', 'This identity matches multiple accounts. Automatic linking stopped.'),
      account_disabled: t('该账号已停用。', 'This account is disabled.'),
      account_unavailable: t('账号暂时不可用，请稍后再试。', 'The account is unavailable. Try again later.'),
      terms_unavailable: t('注册条款尚未发布，暂时不能注册。', 'Registration terms are not published yet.'),
      OIDC_UNAVAILABLE: t('统一登录尚未就绪。', 'Unified sign-in is not ready.'),
      TERMS_UNAVAILABLE: t('注册条款尚未发布，暂时不能注册。', 'Registration terms are not published yet.'),
    })[code] || t('登录未完成，请重试。', 'Sign-in did not complete. Try again.');
  }

  async function readSession() {
    if (window.sageInitialSession) return window.sageInitialSession;
    const response = await fetch('/api/auth/session', { credentials: 'same-origin', cache: 'no-store', headers: { Accept: 'application/json' } });
    if (!response.ok) throw Error('SESSION_UNAVAILABLE');
    return response.json();
  }

  async function start(intent) {
    if (busy || !session?.capabilities?.oidc_login) return;
    if (intent === 'register' && session?.capabilities?.oidc_registration !== true) {
      showNote(errorText('TERMS_UNAVAILABLE'), true);
      return;
    }
    busy = true;
    button.disabled = true;
    registerButton.disabled = true;
    showNote('');
    try {
      const body = {
        return_to: returnTo,
        language: en ? 'en' : 'zh',
        intent,
      };
      const version = session?.capabilities?.registration_terms_version;
      if (typeof version === 'string' && version) {
        body.agreement_acceptance = version;
      } else if (intent === 'register') {
        throw Error('TERMS_UNAVAILABLE');
      }
      const response = await fetch('/api/auth/oidc/start', {
        method: 'POST',
        credentials: 'same-origin',
        cache: 'no-store',
        headers: {
          Accept: 'application/json',
          'Content-Type': 'application/json',
          'X-CSRFToken': session.csrf_token,
        },
        body: JSON.stringify(body),
        signal: AbortSignal.timeout(15000),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw Error(result.error?.code || 'REQUEST_FAILED');
      const url = new URL(result.authorization_url);
      if (url.protocol !== 'https:' || url.username || url.password) throw Error('OIDC_REJECTED');
      location.assign(url.href);
    } catch (error) {
      showNote(errorText(error.message), true);
      busy = false;
      button.disabled = false;
      registerButton.disabled = session?.capabilities?.oidc_registration !== true;
    }
  }

  button.addEventListener('click', () => start('sign_in'));
  registerButton.addEventListener('click', () => start('register'));
  renderLegal(null);

  readSession().then((value) => {
    session = value;
    renderLegal(value?.capabilities);
    if (value.authenticated) {
      if (desktopActivated && mode !== 'reset') {
        applyUnifiedChrome();
        form.hidden = true;
        panel.hidden = true;
        const retry = document.querySelector('#auth-retry');
        const back = document.querySelector('#auth-back');
        const feedback = document.querySelector('#auth-feedback');
        if (retry) retry.hidden = true;
        if (back) back.hidden = true;
        if (feedback) {
          feedback.textContent = '';
          feedback.classList.remove('error');
        }
        const heading = document.querySelector('#auth-title');
        const activatedHeading = t('账号已激活', 'Account activated');
        if (heading) heading.textContent = activatedHeading;
        document.title = activatedHeading + ' · Sage';
        activatedCard.hidden = false;
      }
      return;
    }
    activatedCard.hidden = true;
    if (value.capabilities?.legacy_login === false) {
      applyUnifiedChrome();
      form.hidden = true;
      panel.hidden = false;
      if (value.capabilities?.oidc_login !== true) {
        button.disabled = true;
        registerButton.disabled = true;
        showNote(t('统一登录尚未就绪，请稍后再试。', 'Unified sign-in is not ready. Try again later.'), true);
        return;
      }
      showNote('');
    }
    if (value.capabilities?.oidc_login !== true) return;
    panel.hidden = false;
    if (value.capabilities?.oidc_registration !== true) {
      registerButton.disabled = true;
      showNote(t('注册条款尚未发布，暂时不能注册。', 'Registration terms are not published yet.'), true);
    }
    const code = params.get('oidc');
    if (code) {
      showNote(errorText(code), true);
      const clean = new URL(location.href);
      clean.searchParams.delete('oidc');
      history.replaceState(null, '', clean);
    }
  }).catch(() => {
    activatedCard.hidden = true;
    panel.hidden = false;
    button.disabled = true;
    registerButton.disabled = true;
    showNote(t('无法连接账户服务，请稍后再试。', 'Account services could not be reached. Try again later.'), true);
  });
})();
