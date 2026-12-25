import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

import {
  buildDynamicExitTargets,
  extractHistoricalAccessPlans,
  mapCatalogToAccessCandidates,
  normalizeEntitlementsLivePayload,
  normalizeOwnedCapabilityRecords,
  receiptStateTone,
  resolveAccessPlanDeltaView,
} from '../src/lib/access-plan-live.ts';
import { SYNTHETIC_CATALOG_ITEMS } from '../src/lib/catalog-data.ts';
import {
  SYNTHETIC_ACCESS_PLAN_CANDIDATES,
  SYNTHETIC_BILLING_ENTITIES,
  SYNTHETIC_ENTITLEMENT_RECORDS,
  SYNTHETIC_EXIT_RECORDS,
  SYNTHETIC_OWNED_CAPABILITIES,
} from '../src/lib/governance-data.ts';
import { evaluateOwnedSevenGates } from '../src/lib/governance-engine.ts';
import { mapAccessPlanSnapshot } from '../src/lib/store-governance-mappers.ts';

function readSource(rel: string): string {
  return readFileSync(new URL(rel, import.meta.url), 'utf8');
}

test('1. EntitlementsView uses bare /api/store/v1/governance/entitlements and normalizer handles real backend envelope & items', () => {
  const entSrc = readSource('../src/components/governance/EntitlementsView.tsx');
  assert.equal(entSrc.includes("'/api/store/v1/governance/entitlements'"), true);
  assert.equal(entSrc.includes('?' + 'lang='), false);

  const backendEnvelope = {
    account: { id: 'acct-99', name: '众妙之门 · 华南企业', kind: 'business', role: 'owner' },
    entity_verification: {
      entity_kind: 'business',
      verification_state: 'enterprise_primary_admin_confirmed',
      primary_admin_confirmed: true,
      formal_activation_allowed: true,
    },
    funding: { available: '1250', scope: 'account' },
    quota_summary: {
      monthly_budget_credits: 8000,
      month_spent_credits: 320,
      month_reserved_credits: 140,
      active_api_keys_count: 5,
      api_keys_limit: 25,
    },
    trial_entitlements: [
      { workflow: 'content-review', trial_units: 7, trial_available: true },
    ],
  };

  const live = normalizeEntitlementsLivePayload(
    backendEnvelope,
    SYNTHETIC_CATALOG_ITEMS,
    SYNTHETIC_BILLING_ENTITIES,
    SYNTHETIC_ENTITLEMENT_RECORDS,
  );
  assert.equal(live.isLiveResponse, true);
  assert.equal(live.activeEntityId, 'acct-99');
  assert.equal(live.entities.length, 1);
  assert.equal(live.entities[0]?.verificationState, 'verified');
  assert.equal(live.entities[0]?.sharedPoolAvailableCredits, 1250);
  assert.equal(live.entities[0]?.reservedFrozenCredits, 140);
  assert.equal(live.entities[0]?.monthlyCapCredits, 8000);
  assert.equal(live.entities[0]?.activeApiKeysCount, 5);
  assert.equal(live.entities[0]?.apiKeysLimit, 25);

  const cr = live.records.find((r) => r.slug === 'content-review');
  assert.ok(cr);
  assert.equal(cr.freeTrialRemainingUnits, 7);
  assert.equal(cr.unitCredits, SYNTHETIC_CATALOG_ITEMS.find((c) => c.slug === 'content-review')?.pricing.unit_price_credits);

  // Pending admin + null monthly budget defaults safely to 0
  const pending = normalizeEntitlementsLivePayload(
    {
      account: { id: 'acct-100', name: '待确认企业', kind: 'business', role: 'member' },
      entity_verification: { entity_kind: 'business', formal_activation_allowed: false },
      funding: { available: 0 },
      quota_summary: { monthly_budget_credits: null, month_reserved_credits: 0, active_api_keys_count: 1 },
    },
    [],
    SYNTHETIC_BILLING_ENTITIES,
    SYNTHETIC_ENTITLEMENT_RECORDS,
  );
  assert.equal(pending.entities[0]?.verificationState, 'pending_primary_admin');
  assert.equal(pending.entities[0]?.monthlyCapCredits, 0);
  assert.equal(pending.entities[0]?.apiKeysLimit, 20);

  // Optional snake_case items list support
  const withItems = normalizeEntitlementsLivePayload(
    {
      items: [
        {
          slug: 'voc-opportunity-insight',
          asset_kind: 'workflow',
          biz_domain: 2,
          name_zh: '实时客户之声洞察',
          name_en: 'Live VoC Insight',
          license_state_zh: '实时许可有效',
          license_state_en: 'Live license active',
          free_trial_remaining_units: 3,
          unit_price_credits: 180,
        },
      ],
    },
    SYNTHETIC_CATALOG_ITEMS,
    SYNTHETIC_BILLING_ENTITIES,
    SYNTHETIC_ENTITLEMENT_RECORDS,
  );
  assert.equal(withItems.isLiveResponse, true);
  assert.equal(withItems.records.length, 1);
  assert.equal(withItems.records[0]?.unitCredits, 180);
  assert.equal(withItems.records[0]?.freeTrialRemainingUnits, 3);
});

test('2. normalizeOwnedCapabilityRecords handles backend snake_case gates_7d, camelCase fixtures, and real empty ledger', () => {
  const snakePayload = {
    account: { id: 'acct-1', name: '企业账户', kind: 'business', role: 'owner' },
    zero_second_ledger: true,
    total: 1,
    items: [
      {
        slug: 'content-review',
        asset_kind: 'workflow',
        biz_domain: 2,
        name: '工业级内容审核（实时）',
        name_zh: '工业级内容审核（实时）',
        name_en: 'Industrial Content Review (Live)',
        summary: '实时后端摘要',
        versions: { solution_release_version: 'v3.1.0' },
        adoption_sources: ['desktop_mounted', 'controlled_beta'],
        gates_7d: [
          { dimension: 'mounted', state: 'passed' },
          { dimension: 'engine_ready', state: 'not_applicable' },
          { dimension: 'quota_ready', state: 'passed' },
          { dimension: 'compliance_ready', state: 'passed' },
          { dimension: 'scoped', state: 'pending', blocker_reason: '需核验适用范围' },
          { dimension: 'authorized', state: 'blocked', blocker_reason: '连接器授权已撤回' },
          { dimension: 'available', state: 'blocked' },
        ],
      },
    ],
  };

  const normalized = normalizeOwnedCapabilityRecords(snakePayload, SYNTHETIC_OWNED_CAPABILITIES);
  assert.equal(normalized.isLiveResponse, true);
  assert.equal(normalized.records.length, 1);
  const rec = normalized.records[0]!;
  assert.equal(rec.pinnedReleaseVersion, 'v3.1.0');
  assert.equal(rec.sixGates.length, 6);
  const gateMap = Object.fromEntries(rec.sixGates.map((g) => [g.dimension, g.state]));
  assert.equal(gateMap.mounted, 'passed');
  assert.equal(gateMap.observable, 'passed'); // not_applicable -> passed
  assert.equal(gateMap.enabled, 'passed');
  assert.equal(gateMap.approved, 'passed');
  assert.equal(gateMap.version_compatible, 'pending');
  assert.equal(gateMap.auth_valid, 'blocked');

  const evaluated = evaluateOwnedSevenGates(rec.slug, rec.nameZh, rec.nameEn, rec.sixGates);
  assert.equal(evaluated.isOverallAvailable, false);
  assert.equal(evaluated.gates[6]?.state, 'blocked');

  // CamelCase OwnedCapabilityRecord fixtures pass through without crashing
  const camelNormalized = normalizeOwnedCapabilityRecords(
    { items: SYNTHETIC_OWNED_CAPABILITIES },
    [],
  );
  assert.equal(camelNormalized.isLiveResponse, true);
  assert.equal(camelNormalized.records.length, SYNTHETIC_OWNED_CAPABILITIES.length);
  assert.equal(camelNormalized.records[0]?.sixGates.length, 6);

  // Real empty backend ledger returns empty list with isLiveResponse = true
  const emptyLive = normalizeOwnedCapabilityRecords(
    { zero_second_ledger: true, total: 0, items: [] },
    SYNTHETIC_OWNED_CAPABILITIES,
  );
  assert.equal(emptyLive.isLiveResponse, true);
  assert.equal(emptyLive.records.length, 0);
});

test('3. buildDynamicExitTargets prefers live owned items, falls back to live catalog, then offline records', () => {
  const fromOwned = buildDynamicExitTargets(
    [SYNTHETIC_OWNED_CAPABILITIES[0]!],
    SYNTHETIC_CATALOG_ITEMS,
    SYNTHETIC_EXIT_RECORDS,
  );
  assert.equal(fromOwned.length, 1);
  assert.equal(fromOwned[0]?.slug, 'content-review');

  const fromCatalog = buildDynamicExitTargets(
    [],
    SYNTHETIC_CATALOG_ITEMS,
    SYNTHETIC_EXIT_RECORDS,
  );
  assert.ok(fromCatalog.length > 0);
  assert.equal(fromCatalog.every((item) => item.assetKind === 'workflow'), true);

  const offlineFallback = buildDynamicExitTargets([], [], SYNTHETIC_EXIT_RECORDS);
  assert.deepEqual(offlineFallback, SYNTHETIC_EXIT_RECORDS);
});

test('4. mapCatalogToAccessCandidates, extractHistoricalAccessPlans & resolveAccessPlanDeltaView drive live delta', () => {
  assert.equal(receiptStateTone('succeeded'), 'success');
  assert.equal(receiptStateTone('failed'), 'error');
  assert.equal(receiptStateTone('partial_blocked'), 'warning');
  assert.equal(receiptStateTone('unknown'), 'neutral');

  const candidates = mapCatalogToAccessCandidates(
    SYNTHETIC_CATALOG_ITEMS,
    SYNTHETIC_ACCESS_PLAN_CANDIDATES,
  );
  assert.ok(candidates.length >= 3);
  const gapSlugs = new Set(
    SYNTHETIC_CATALOG_ITEMS.filter((i) => i.declared_supply_state === 'explicit_gap').map((i) => i.slug),
  );
  assert.equal(candidates.some((c) => gapSlugs.has(c.slug)), false);

  const rawPlan = {
    plan_code: 'AP-20261225-LIVE',
    plan_state: 'issued',
    receipt_overall_state: 'pending',
    issued_at: '2026-12-25T10:00:00Z',
    launch_uri: 'sage://store/access-plan?code=AP-20261225-LIVE',
    items: [{ slug: 'voc-opportunity-insight', pinned_version: 'v2.4.0' }],
    reuse_diff: {
      reused_components: [
        { slug: 'platform-general-compliance-pack', asset_kind: 'knowledge_base', version: 'v1.2.0', sanbao_bucket: '知识中心' },
      ],
      added_components: [
        { slug: 'voc-opportunity-insight', asset_kind: 'workflow', version: 'v2.4.0', sanbao_bucket: '工作流' },
      ],
      permission_deltas: [
        { connector_type: 'amazon_public_reviews', required_tier: 'read_only' },
      ],
      quota_impact: {
        estimated_unit_credits: 160,
        available_credits: '980',
        live_deduction_enabled: false,
      },
    },
  };
  const history = extractHistoricalAccessPlans({ items: [rawPlan] });
  assert.equal(history.length, 1);
  assert.equal(history[0]?.planCode, 'AP-20261225-LIVE');

  const activeCand = candidates.find((c) => c.slug === 'voc-opportunity-insight') ?? candidates[0]!;
  const fallbackDelta = resolveAccessPlanDeltaView(activeCand, null, 'zh');
  assert.equal(fallbackDelta.isServerDelta, false);
  assert.equal(fallbackDelta.estimatedUnitCredits, activeCand.estimatedUnitCredits);

  const issued = mapAccessPlanSnapshot(rawPlan);
  const liveDeltaZh = resolveAccessPlanDeltaView(activeCand, issued, 'zh');
  assert.equal(liveDeltaZh.isServerDelta, true);
  assert.equal(liveDeltaZh.estimatedUnitCredits, 160);
  assert.equal(liveDeltaZh.availableCreditsText, '980');
  assert.equal(liveDeltaZh.liveDeductionEnabled, false);
  assert.ok(liveDeltaZh.reusedLines[0]?.includes('platform-general-compliance-pack'));
  assert.ok(liveDeltaZh.addedLines[0]?.includes('voc-opportunity-insight'));
  assert.ok(liveDeltaZh.authDeltaText.includes('amazon_public_reviews'));
});

test('5. Static compliance checks across all 5 Wave E governance files', () => {
  const files = [
    '../src/lib/access-plan-live.ts',
    '../src/components/governance/AccessPlanView.tsx',
    '../src/components/governance/EntitlementsView.tsx',
    '../src/components/governance/OwnedView.tsx',
    '../src/components/governance/ExitImpactView.tsx',
  ];
  const forbiddenTokens = [
    '?' + 'lang=',
    'EX-20261218' + '-',
    'AP-20261218' + '-',
    'target_' + 'version',
    'linear-gradient',
    'radial-gradient',
    'conic-gradient',
    'bg-gradient-to-',
  ];

  for (const rel of files) {
    const src = readSource(rel);
    const lines = src.split('\n').length;
    assert.ok(lines < 850, `${rel} exceeded 850 lines (${lines})`);
    if (rel.endsWith('AccessPlanView.tsx')) {
      assert.ok(lines < 700, `AccessPlanView.tsx must be < 700 lines (got ${lines})`);
      assert.match(src, /scheduleControlledFallback/);
      assert.match(src, /document\.visibilityState === 'hidden'/);
      assert.match(src, /addEventListener\('blur', onWindowBlur\)/);
      assert.match(src, /removeEventListener\('visibilitychange', onVisibilityChange\)/);
    }
    if (rel.endsWith('access-plan-live.ts')) {
      assert.ok(lines < 380, `access-plan-live.ts must be < 380 lines (got ${lines})`);
    }
    for (const token of forbiddenTokens) {
      assert.equal(src.includes(token), false, `${rel} leaked forbidden token ${token}`);
    }
  }
});
