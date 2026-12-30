'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  resolveFullCatalogAsset,
  SYNTHETIC_CATALOG_ITEMS,
  type CatalogAssetDto,
} from '@/lib/catalog-data';
import { fetchCatalogDetailWithFallback } from '@/lib/catalog-live-factory';
import type { Locale } from '@/lib/i18n';
import type { AssetKind } from '@/lib/static-slugs';

export type LiveAssetStatus = 'loading' | 'resolved' | 'not_found' | 'error';

export interface LiveCatalogAssetState {
  readonly status: LiveAssetStatus;
  readonly item: CatalogAssetDto | null;
  readonly retry: () => void;
}

function findStaticMatch(rawSlug: string): CatalogAssetDto | null {
  const normalized = rawSlug.trim().toLowerCase();
  if (!normalized) return null;
  return (
    SYNTHETIC_CATALOG_ITEMS.find(
      (entry) =>
        entry.slug.toLowerCase() === normalized ||
        entry.aliases.some((alias) => alias.toLowerCase() === normalized),
    ) ?? null
  );
}

export function useLiveCatalogAsset(
  rawSlug: string | null | undefined,
  locale: Locale,
  preferredAssetKind: AssetKind | null = null,
): LiveCatalogAssetState {
  const slug = (rawSlug ?? '').trim();
  const staticMatch = useMemo(() => findStaticMatch(slug), [slug]);
  const [attempt, setAttempt] = useState(0);
  const requestKey = `${slug}::${locale}::${attempt}`;

  const [state, setState] = useState<{
    readonly key: string;
    readonly status: LiveAssetStatus;
    readonly item: CatalogAssetDto | null;
  }>({
    key: '',
    status: staticMatch ? 'resolved' : 'loading',
    item: staticMatch,
  });

  const retry = useCallback(() => {
    setAttempt((prev) => prev + 1);
  }, []);

  useEffect(() => {
    if (!slug) return;
    let active = true;
    void fetchCatalogDetailWithFallback(slug, locale).then((res) => {
      if (!active) return;
      if (res.state === 'resolved' && res.item) {
        setState({ key: requestKey, status: 'resolved', item: res.item });
        return;
      }
      if (staticMatch) {
        setState({ key: requestKey, status: 'resolved', item: staticMatch });
        return;
      }
      setState({ key: requestKey, status: res.state, item: null });
    });
    return () => {
      active = false;
    };
  }, [slug, locale, staticMatch, requestKey]);

  if (!slug) {
    return {
      status: 'resolved',
      item: resolveFullCatalogAsset(null, preferredAssetKind),
      retry,
    };
  }
  if (state.key === requestKey) {
    return { status: state.status, item: state.item, retry };
  }
  return {
    status: staticMatch ? 'resolved' : 'loading',
    item: staticMatch,
    retry,
  };
}
