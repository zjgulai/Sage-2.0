import { storeFetchJson, StoreApiError } from '../lib/api-client.ts';
import { SYNTHETIC_VERSION_RECORDS } from '../lib/governance-data.ts';
import type { VersionTrackStrategy } from '../lib/governance-engine.ts';
import { asRecord, asString } from '../lib/store-api-mappers.ts';
import { mapVersionListResponse } from '../lib/store-governance-mappers.ts';
import { describeStoreError } from '../lib/store-http.ts';
import type {
  GovernanceCenterState,
  GovernanceGet,
  GovernanceRequestOptions,
  GovernanceSet,
} from './governanceStoreTypes.ts';

function stripStoreBasePath(route: string): string {
  if (route === '/store') return '/';
  if (route.startsWith('/store/')) return route.slice('/store'.length);
  if (route.startsWith('/store?')) return `/${route.slice('/store'.length)}`;
  return route;
}

/**
 * Extracts the 409 REQUIRES_UPGRADE_ACCESS_PLAN prefill route from a real
 * backend error envelope ({error: {code, message, upgrade_plan_prefill}}).
 * Returns an app-relative route (Next basePath `/store` is stripped) with
 * `upgrade_to=<target_version>` appended so VersionUpdateView/Next Link never
 * double-prefix `/store/store/...` and AccessPlanView can hydrate upgrade state.
 */
export function upgradeRouteFromError(err: unknown): string | null {
  if (!(err instanceof StoreApiError)) return null;
  const body = asRecord(err.raw);
  const errorObj = asRecord(body?.error);
  const prefill =
    asRecord(errorObj?.upgrade_plan_prefill) ??
    asRecord(body?.upgrade_plan_prefill);
  const rawRoute = asString(prefill?.target_route);
  if (!rawRoute) return null;
  const appRoute = stripStoreBasePath(rawRoute);
  const targetVersion = asString(prefill?.target_version);
  try {
    const parsed = new URL(appRoute, 'https://store.local');
    if (targetVersion && !parsed.searchParams.has('upgrade_to')) {
      parsed.searchParams.set('upgrade_to', targetVersion);
    }
    return `${parsed.pathname}${parsed.search}${parsed.hash}`;
  } catch {
    return appRoute;
  }
}

export function createVersionActions(
  set: GovernanceSet,
  get: GovernanceGet,
): Pick<
  GovernanceCenterState,
  'loadVersions' | 'setVersionStrategy' | 'switchVersion' | 'togglePinVersion'
> {
  return {
    async loadVersions(_locale = 'zh', options: GovernanceRequestOptions = {}) {
      set({ versionsLoading: true, versionsError: null });
      try {
        // Backend governance_versions_view rejects any query string
        // (_require_get_member allowed_query=frozenset()) and already returns
        // bilingual name_zh/name_en fields.
        const raw = await storeFetchJson<unknown>(
          '/api/store/v1/governance/versions',
          {
            method: 'GET',
            fetchImpl: options.fetchImpl ?? globalThis.fetch,
            timeoutMs: options.timeoutMs ?? 5_000,
          },
        );
        const mapped = mapVersionListResponse(raw, SYNTHETIC_VERSION_RECORDS);
        const strategies: Record<string, VersionTrackStrategy> = {};
        const pinned: string[] = [];
        for (const rec of mapped.records) {
          strategies[rec.slug] = rec.defaultStrategy;
          if (rec.defaultStrategy === 'INDEPENDENT') pinned.push(rec.slug);
        }
        set((state) => ({
          versionRecords: mapped.records,
          versionPinDisclaimers: mapped.pinDisclaimers,
          strategiesBySlug: { ...state.strategiesBySlug, ...strategies },
          pinnedSlugs: pinned,
          versionsLoading: false,
          versionsError: null,
          dataSourceMode:
            mapped.records.length > 0 ? 'live_api' : state.dataSourceMode,
        }));
      } catch (err) {
        const info = describeStoreError(err);
        set({
          versionRecords: [],
          versionsLoading: false,
          versionsError: info.text,
        });
      }
    },

    setVersionStrategy(slug, strategy) {
      set((state) => ({
        strategiesBySlug: { ...state.strategiesBySlug, [slug]: strategy },
        versionActionError: null,
        versionUpgradeRoute: null,
      }));
    },

    async switchVersion(slug, targetVersion, strategy, options = {}) {
      const cur = get();
      const resolvedStrategy =
        strategy ??
        cur.versionRecords.find((r) => r.slug === slug)?.defaultStrategy ??
        cur.strategiesBySlug[slug] ??
        'FOLLOW';
      set({
        versionActionPending: true,
        versionActionError: null,
        versionUpgradeRoute: null,
      });
      try {
        await storeFetchJson<unknown>(
          '/api/store/v1/governance/versions/switch',
          {
            method: 'POST',
            body: {
              slug,
              strategy: resolvedStrategy,
              action: 'switch',
              target_version: targetVersion,
            },
            fetchImpl: options.fetchImpl ?? globalThis.fetch,
            timeoutMs: options.timeoutMs ?? 6_000,
          },
        );
        set((state) => ({
          versionActionPending: false,
          versionActionError: null,
          versionUpgradeRoute: null,
          strategiesBySlug: {
            ...state.strategiesBySlug,
            [slug]: resolvedStrategy,
          },
          switchedVersionsBySlug: {
            ...state.switchedVersionsBySlug,
            [slug]: targetVersion,
          },
          pinnedSlugs:
            resolvedStrategy === 'INDEPENDENT'
              ? state.pinnedSlugs.includes(slug)
                ? state.pinnedSlugs
                : [...state.pinnedSlugs, slug]
              : state.pinnedSlugs.filter((s) => s !== slug),
          versionRecords: state.versionRecords.map((r) =>
            r.slug === slug
              ? {
                  ...r,
                  currentReleaseVersion: targetVersion,
                  defaultStrategy: resolvedStrategy,
                }
              : r,
          ),
          dataSourceMode: 'live_api',
        }));
        return {
          ok: true,
          errorCode: null,
          errorText: null,
          upgradeRoute: null,
        };
      } catch (err) {
        const info = describeStoreError(err);
        const upgradeRoute = upgradeRouteFromError(err);
        set({
          versionActionPending: false,
          versionActionError: info.text,
          versionUpgradeRoute: upgradeRoute,
        });
        return {
          ok: false,
          errorCode: info.code,
          errorText: info.text,
          upgradeRoute,
        };
      }
    },

    async togglePinVersion(slug, options = {}) {
      const cur = get();
      const rec = cur.versionRecords.find((r) => r.slug === slug);
      const currentlyPinned =
        cur.pinnedSlugs.includes(slug) || rec?.defaultStrategy === 'INDEPENDENT';
      const targetVersion =
        rec?.currentReleaseVersion ??
        cur.switchedVersionsBySlug[slug] ??
        '—';
      if (!rec && !cur.switchedVersionsBySlug[slug]) {
        set({
          versionActionError: 'VERSION_RECORD_NOT_LOADED',
          versionUpgradeRoute: null,
        });
        return {
          ok: false,
          errorCode: 'VERSION_RECORD_NOT_LOADED',
          errorText: 'VERSION_RECORD_NOT_LOADED',
          upgradeRoute: null,
        };
      }
      const nextStrategy: VersionTrackStrategy = currentlyPinned
        ? 'FOLLOW'
        : 'INDEPENDENT';
      const action = currentlyPinned ? 'switch' : 'pin';
      set({
        versionActionPending: true,
        versionActionError: null,
        versionUpgradeRoute: null,
      });
      try {
        await storeFetchJson<unknown>(
          '/api/store/v1/governance/versions/switch',
          {
            method: 'POST',
            body: {
              slug,
              strategy: nextStrategy,
              action,
              target_version: targetVersion,
            },
            fetchImpl: options.fetchImpl ?? globalThis.fetch,
            timeoutMs: options.timeoutMs ?? 6_000,
          },
        );
        set((state) => ({
          versionActionPending: false,
          versionActionError: null,
          pinnedSlugs: currentlyPinned
            ? state.pinnedSlugs.filter((s) => s !== slug)
            : state.pinnedSlugs.includes(slug)
              ? state.pinnedSlugs
              : [...state.pinnedSlugs, slug],
          strategiesBySlug: {
            ...state.strategiesBySlug,
            [slug]: nextStrategy,
          },
          versionRecords: state.versionRecords.map((r) =>
            r.slug === slug ? { ...r, defaultStrategy: nextStrategy } : r,
          ),
        }));
        return {
          ok: true,
          errorCode: null,
          errorText: null,
          upgradeRoute: null,
        };
      } catch (err) {
        const info = describeStoreError(err);
        const upgradeRoute = upgradeRouteFromError(err);
        set({
          versionActionPending: false,
          versionActionError: info.text,
          versionUpgradeRoute: upgradeRoute,
        });
        return {
          ok: false,
          errorCode: info.code,
          errorText: info.text,
          upgradeRoute,
        };
      }
    },
  };
}
