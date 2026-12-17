export type Locale = 'zh' | 'en';

export interface BilingualMessages<T> {
  readonly zh: T;
  readonly en: T;
}

export function defineMessages<T extends Record<string, unknown>>(
  messages: BilingualMessages<T>,
): BilingualMessages<T> {
  return messages;
}

export function pickLocale<T>(messages: BilingualMessages<T>, locale: Locale): T {
  return locale === 'en' ? messages.en : messages.zh;
}

/**
 * Compute app-relative path (for Next.js <Link>, which automatically prepends basePath "/store")
 * for switching between Chinese (/store/...) and English (/store/en/...) while preserving
 * exact sub-route, query string, and hash fragment.
 */
export function switchLocaleHref(
  rawPathname: string,
  targetLocale: Locale,
  search = '',
  hash = '',
): string {
  let path = rawPathname || '/';
  if (path === '/store' || path.startsWith('/store/')) {
    path = path.slice('/store'.length) || '/';
  }
  if (!path.startsWith('/')) {
    path = `/${path}`;
  }

  let bare = path;
  if (bare === '/en' || bare === '/en/') {
    bare = '/';
  } else if (bare.startsWith('/en/')) {
    bare = bare.slice('/en'.length);
  }

  if (bare !== '/' && !bare.endsWith('/')) {
    bare = `${bare}/`;
  }

  const localizedPath =
    targetLocale === 'en' ? (bare === '/' ? '/en/' : `/en${bare}`) : bare;

  const cleanSearch = search
    ? search.startsWith('?')
      ? search
      : `?${search}`
    : '';
  const cleanHash = hash ? (hash.startsWith('#') ? hash : `#${hash}`) : '';

  return `${localizedPath}${cleanSearch}${cleanHash}`;
}

export function localizeHref(appPath: string, locale: Locale): string {
  const normalized = appPath.startsWith('/') ? appPath : `/${appPath}`;
  if (locale === 'zh') {
    return normalized;
  }
  if (normalized === '/') {
    return '/en/';
  }
  if (normalized === '/en' || normalized.startsWith('/en/')) {
    return normalized;
  }
  return `/en${normalized}`;
}
