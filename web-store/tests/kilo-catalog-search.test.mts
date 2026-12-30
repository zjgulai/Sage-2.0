import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

import { IdempotentMutationGuard } from '../src/lib/api-client.ts';
import {
  fetchStarterPacksCatalog,
  issueArmingAccessPlan,
  MAX_ARMING_PLAN_ITEMS,
  normalizeCategoryKey,
} from '../src/lib/arming-catalog-defs.ts';
import {
  clearCatalogSearchCache,
  mapFrontendBizDomainToBackendParam,
  searchCatalogPage,
  SYNTHETIC_CATALOG_ITEMS,
} from '../src/lib/catalog-data.ts';
import { useSessionAccountStore } from '../src/stores/useSessionAccountStore.ts';
import {
  parseAndSanitizeDiscoverSearch,
  useSourcingFunnelStore,
} from '../src/stores/useSourcingFunnelStore.ts';

function jsonResp(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}

function makeCompactPayload(page: number, totalItems = 48): Record<string, unknown> {
  return {
    authenticated: true, account_id: 'acct-kilo-1', perspective: 'seller',
    summary_counts: { total: 186, by_kind: { workflow: 8, skill: 157 }, by_supply_state: { runnable: 158 } },
    pagination: { page, page_size: 24, total_items: totalItems, total_pages: Math.ceil(totalItems / 24) },
    facets: {
      by_kind: { workflow: 8, skill: 157 }, by_supply_state: { runnable: 158 }, by_biz_domain: { '4': 20 },
      by_plan_tier: { free: 10, pro: 44 }, by_channel: { amazon: 50 }, by_market: { US: 50 },
      by_skill_layer: { atomic: 120 }, by_seat_role: { 'amazon-store-operator': 4 },
    },
    items: [
      { slug: 'content-review', canonical_slug: 'content-review', asset_kind: 'workflow', biz_domain: 2,
        name_zh: '服务端内容审核', name_en: 'Server Content Review', summary: '紧凑列表摘要',
        declared_supply_state: 'runnable', runtime_gate_state: 'runnable' },
      { slug: `dynamic-kilo-skill-p${page}`, canonical_slug: `dynamic-kilo-skill-p${page}`, asset_kind: 'skill',
        biz_domain: 4, name_zh: `动态技能 P${page}`, name_en: `Dynamic Skill P${page}`, summary: '千级货架动态技能',
        declared_supply_state: 'runnable', runtime_gate_state: 'runnable', required_plan_tier: 'pro', tier_unlocked: true },
    ],
  };
}

test('1. mapFrontendBizDomainToBackendParam maps all 10 domains accurately', () => {
  const expected: Record<number, string> = {
    1: '9', 2: '2', 3: '5', 4: '4,8', 5: '5', 6: '5', 7: '6', 8: '3', 9: '1,9', 10: '7,10',
  };
  for (const [id, param] of Object.entries(expected)) {
    assert.equal(mapFrontendBizDomainToBackendParam(Number(id)), param);
  }
  for (const bad of [0, 11, null, undefined]) assert.equal(mapFrontendBizDomainToBackendParam(bad), null);
});

test('2. searchCatalogPage sends compact 24/page params, bridges filters, and hydrates items', async () => {
  clearCatalogSearchCache();
  useSessionAccountStore.getState().setActiveAccountId('acct-kilo-1');
  const seenUrls: string[] = [];
  const seenHeaders: Record<string, string>[] = [];
  const mockFetch: typeof fetch = async (input, init) => {
    seenUrls.push(typeof input === 'string' ? input : input.toString());
    seenHeaders.push({ ...((init?.headers ?? {}) as Record<string, string>) });
    return jsonResp(makeCompactPayload(2));
  };
  const res = await searchCatalogPage({
    locale: 'zh', page: 2, query: '主图', selectedTaskKeyword: '合规', matchTags: ['退货'],
    selectedBizDomainId: 4, selectedAssetKinds: ['skill'], selectedSupplyStates: ['runnable'],
    selectedPlatforms: ['meta_cross'], selectedProblemFamilyId: 'pf-compliance-audit',
    selectedPlanTier: 'pro', selectedSkillLayer: 'atomic',
    selectedSeatRole: 'amazon-store-operator', selectedCategory: '3c_electronics',
  }, { fetchImpl: mockFetch });

  const u = new URL(seenUrls[0]!, 'https://sagegogo.com');
  assert.equal(u.pathname, '/api/store/v1/catalog');
  assert.equal(u.searchParams.get('view'), 'compact');
  assert.equal(u.searchParams.get('page'), '2');
  assert.equal(u.searchParams.get('page_size'), '24');
  assert.equal(u.searchParams.get('include_facets'), '1');
  assert.equal(u.searchParams.get('biz_domain'), '4,8');
  assert.equal(u.searchParams.get('platform'), 'meta_ads');
  assert.equal(u.searchParams.get('asset_type'), 'skill');
  assert.equal(u.searchParams.get('supply_state'), 'runnable');
  assert.equal(u.searchParams.get('problem_family'), 'pf-compliance-audit');
  assert.equal(u.searchParams.get('plan_tier'), 'pro');
  assert.equal(u.searchParams.get('skill_layer'), 'atomic');
  assert.equal(u.searchParams.get('seat_role'), 'amazon-store-operator');
  assert.equal(u.searchParams.get('category'), '3c_electronics');
  assert.equal(u.searchParams.get('q'), '主图 合规 退货');
  assert.equal(seenHeaders[0]?.['X-Billing-Account'], 'acct-kilo-1');
  assert.equal(res.source, 'live_api');
  assert.equal(res.fromCache, false);
  assert.equal(res.items.length, 2);
  assert.equal(res.items[0]?.name_zh, '服务端内容审核');
  assert.equal(res.items[1]?.slug, 'dynamic-kilo-skill-p2');
  assert.equal(res.summaryTotal, 186);
  assert.equal(res.facets.by_seat_role['amazon-store-operator'], 4);
});

test('3. 32-page LRU cache hits, evicts oldest entry, expires TTL, and clears on account switch', async () => {
  clearCatalogSearchCache();
  useSessionAccountStore.getState().setActiveAccountId('acct-lru-a');
  let fetchCount = 0;
  let clock = 1_000;
  const mockFetch: typeof fetch = async (input) => {
    fetchCount += 1;
    const u = new URL(typeof input === 'string' ? input : input.toString(), 'https://sagegogo.com');
    return jsonResp(makeCompactPayload(Number(u.searchParams.get('page') ?? '1'), 1000));
  };
  for (let p = 1; p <= 32; p += 1) {
    const r = await searchCatalogPage({ locale: 'zh', page: p }, { fetchImpl: mockFetch, nowMs: () => clock });
    assert.equal(r.fromCache, false);
  }
  assert.equal(fetchCount, 32);
  assert.equal((await searchCatalogPage({ locale: 'zh', page: 1 }, { fetchImpl: mockFetch, nowMs: () => clock + 1000 })).fromCache, true);
  assert.equal(fetchCount, 32);
  await searchCatalogPage({ locale: 'zh', page: 33 }, { fetchImpl: mockFetch, nowMs: () => clock + 2000 });
  assert.equal(fetchCount, 33);
  assert.equal((await searchCatalogPage({ locale: 'zh', page: 1 }, { fetchImpl: mockFetch, nowMs: () => clock + 2500 })).fromCache, true);
  assert.equal((await searchCatalogPage({ locale: 'zh', page: 2 }, { fetchImpl: mockFetch, nowMs: () => clock + 2500 })).fromCache, false);
  assert.equal(fetchCount, 34);

  clock += 65_000;
  assert.equal((await searchCatalogPage({ locale: 'zh', page: 1 }, { fetchImpl: mockFetch, nowMs: () => clock })).fromCache, false);
  const beforeSwitch = fetchCount;
  useSessionAccountStore.getState().setActiveAccountId('acct-lru-b');
  const afterSwitch = await searchCatalogPage({ locale: 'zh', page: 1 }, { fetchImpl: mockFetch, nowMs: () => clock + 100 });
  assert.equal(afterSwitch.fromCache, false);
  assert.equal(fetchCount, beforeSwitch + 1);
});

test('4. 503, network outage, and unfiltered empty page 1 fall back offline cleanly', async () => {
  clearCatalogSearchCache();
  const s503 = await searchCatalogPage({ locale: 'zh', page: 1, offlinePageSize: 6 }, { fetchImpl: async () => jsonResp({ error: 'DOWN' }, 503) });
  assert.equal(s503.source, 'unknown_pending_verify');
  assert.equal(s503.fallbackNotice, 'server_unavailable');
  assert.equal(s503.items.length, 6);
  assert.equal(s503.totalItems, SYNTHETIC_CATALOG_ITEMS.length);

  const netErr = await searchCatalogPage({ locale: 'zh', page: 1, offlinePageSize: 12 }, { fetchImpl: async () => { throw new TypeError('offline'); } });
  assert.equal(netErr.source, 'synthetic_snapshot');
  assert.equal(netErr.fallbackNotice, 'network_unavailable');
  assert.equal(netErr.items.length, 12);

  const empty1 = await searchCatalogPage({ locale: 'zh', page: 1 }, { fetchImpl: async () => jsonResp({ items: [], pagination: { page: 1, page_size: 24, total_items: 0, total_pages: 0 } }) });
  assert.equal(empty1.source, 'synthetic_snapshot');
  assert.equal(empty1.fallbackNotice, 'empty_response');

  const liveZero = await searchCatalogPage({ locale: 'zh', page: 1, query: 'EPR' }, { fetchImpl: async () => jsonResp({ items: [], pagination: { page: 1, page_size: 24, total_items: 0, total_pages: 0 }, summary_counts: { total: 186, by_kind: {} } }) });
  assert.equal(liveZero.source, 'live_api');
  assert.equal(liveZero.fallbackNotice, null);
  assert.equal(liveZero.items.length, 0);
});

test('5. URL sanitization strips internal seat IDs, keeps semantic seat_role, and arming caps at 64', async () => {
  for (const bad of ['AGT-006', 'agt-006', 'MGT-001', 'EXT-001', 'specialist-seat-01', 'Upper-Role']) {
    const res = parseAndSanitizeDiscoverSearch(`?seat_role=${bad}`);
    assert.equal(res.seatRole, null, `must strip ${bad}`);
    assert.equal(res.didSanitize, true);
    assert.equal(res.cleanedSearch.includes('seat_role'), false);
  }
  const ok = parseAndSanitizeDiscoverSearch('?seat_role=amazon-store-operator&category=3c_electronics&skill_layer=role');
  assert.equal(ok.seatRole, 'amazon-store-operator');
  assert.equal(ok.category, '3c_electronics');
  assert.equal(ok.skillLayer, 'role');
  assert.equal(ok.didSanitize, false);

  useSourcingFunnelStore.getState().hydrateFromUrlSearch('?seat_role=amazon-store-operator&category=bulky_home&skill_layer=composite');
  assert.equal(useSourcingFunnelStore.getState().selectedSeatRole, 'amazon-store-operator');
  assert.equal(useSourcingFunnelStore.getState().selectedCategory, 'bulky_home');
  assert.equal(useSourcingFunnelStore.getState().selectedSkillLayer, 'composite');
  useSourcingFunnelStore.getState().resetFilters();
  assert.equal(useSourcingFunnelStore.getState().selectedSeatRole, null);
  assert.equal(useSourcingFunnelStore.getState().selectedCategory, null);
  assert.equal(useSourcingFunnelStore.getState().selectedSkillLayer, 'all');

  assert.equal(normalizeCategoryKey('bulky_home_furniture'), 'bulky_home');
  const offlinePacks = await fetchStarterPacksCatalog('zh', async () => { throw new TypeError('offline'); });
  assert.equal(offlinePacks.offlineFallback, true);
  assert.equal(offlinePacks.scenario_packs.length, 8);
  assert.equal(offlinePacks.category_packs.length, 5);

  let postedSlugsCount = 0;
  const guard = new IdempotentMutationGuard<unknown>();
  useSessionAccountStore.getState().applySessionPayload({ authenticated: true, csrf_token: 'csrf-arm', active_account_id: 'acct-arm' });
  const issued = await issueArmingAccessPlan({
    guard, activeAccountId: 'acct-arm', itemId: 'role:test',
    slugs: Array.from({ length: 80 }, (_, i) => `skill-${i}`),
    fetchImpl: async (_url, init) => {
      postedSlugsCount = (JSON.parse(String(init?.body ?? '{}')) as { selected_slugs?: string[] }).selected_slugs?.length ?? 0;
      return jsonResp({ access_plan: { plan_code: 'AP-20261230-KILO', launch_uri: 'sage://store/access-plan?code=AP-20261230-KILO', items: [] } }, 201);
    },
  });
  assert.equal(postedSlugsCount, MAX_ARMING_PLAN_ITEMS);
  assert.equal(issued.ok, true);
  if (issued.ok) assert.equal(issued.deepLink, 'sage://store/access-plan?code=AP-20261230-KILO');

  for (const rel of ['../src/components/catalog/ThreeAxisArmingSection.tsx', '../src/components/catalog/RoleArmingGridPanel.tsx']) {
    assert.equal(/gradient|bg-gradient-to-/.test(readFileSync(new URL(rel, import.meta.url), 'utf8')), false);
  }
});
