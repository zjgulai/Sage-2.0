import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

import {
  fetchCatalogWithFallback,
  filterCatalogAssets,
  SYNTHETIC_CATALOG_ITEMS,
} from '../src/lib/catalog-data.ts';
import {
  buildLiveCatalogItem,
  fetchCatalogDetailWithFallback,
  resolveFrontendBizDomainId,
} from '../src/lib/catalog-live-factory.ts';
import {
  MCP_TOOLS_CATALOG,
  PUBLIC_MCP_TOOLS_CATALOG,
} from '../src/lib/mcp-tools-catalog.ts';
import {
  formatExecutionContextLabel,
  formatRunStateLabel,
} from '../src/lib/formatters.ts';
import {
  SKILL_STARTER_PACKS,
  STARTER_PACK_MAX_ITEMS,
  matchesPlanTierFilter,
  resolveSkillStarterPacks,
} from '../src/lib/skill-starter-packs.ts';
import {
  parseAndSanitizeDiscoverSearch,
  useSourcingFunnelStore,
} from '../src/stores/useSourcingFunnelStore.ts';
import {
  resetRuntimeConsoleStoreForTest,
  useRuntimeConsoleStore,
} from '../src/stores/useRuntimeConsoleStore.ts';
import { useSessionAccountStore } from '../src/stores/useSessionAccountStore.ts';

function readSource(rel: string): string {
  return readFileSync(new URL(rel, import.meta.url), 'utf8');
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

interface CapturedAppealRequest {
  readonly url: string;
  readonly method: string;
  readonly body: unknown;
}

function runEnvelope(): Record<string, unknown> {
  return {
    run: {
      run_id: 'R2026122401',
      workflow: 'content-review',
      workflow_name_zh: '工业级内容审核',
      workflow_name_en: 'Industrial Content Review',
      execution_context: 'standalone',
      state: 'delivered',
      units: 2,
      reserved: '30',
      charged: '15',
      refunded: '0',
      created_at: '2026-12-23T01:00:00Z',
      appeal_deadline: '2026-12-26T01:00:00Z',
      can_cancel: false,
      can_accept: false,
      can_appeal: false,
      accepted_at: null,
      appeal: { state: 'open', materials: [] },
      unit_rows: [
        { position: 1, unit_id: 'unit-1', filename: 'hero.png', state: 'done' },
        { position: 2, unit_id: 'unit-2', filename: 'back.png', state: 'done' },
      ],
    },
    role: 'owner',
  };
}

test('STORE-28 submitAppeal posts units/file_ids arrays and only advances on 2xx', async () => {
  resetRuntimeConsoleStoreForTest();
  useSessionAccountStore.getState().applySessionPayload({
    authenticated: true,
    csrf_token: ['csrf', 'appeal', 'test'].join('-'),
    active_account_id: 'acct-appeal-1',
    accounts: [
      {
        id: 'acct-appeal-1',
        name: 'Appeal Test Account',
        kind: 'personal',
        role: 'owner',
      },
    ],
  });

  const calls: CapturedAppealRequest[] = [];
  const okFetch: typeof fetch = async (input, init) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.toString() : input.url;
    calls.push({
      url,
      method: init?.method ?? 'GET',
      body: typeof init?.body === 'string' ? (JSON.parse(init.body) as unknown) : init?.body,
    });
    return jsonResponse(runEnvelope(), 200);
  };

  const first = await useRuntimeConsoleStore.getState().submitAppeal(
    'R2026122401',
    {
      reason: '交付内容遗漏关键条款',
      units: ['1', '2'],
      fileIds: ['file-a', 'file-b'],
    },
    { fetchImpl: okFetch },
  );
  assert.equal(first.ok, true);
  assert.equal(calls[0]?.url, '/api/store/runs/R2026122401/appeal');
  assert.equal(calls[0]?.method, 'POST');
  assert.deepEqual(calls[0]?.body, {
    reason: '交付内容遗漏关键条款',
    units: ['1', '2'],
    file_ids: ['file-a', 'file-b'],
  });
  const opened = useRuntimeConsoleStore
    .getState()
    .runs.find((r) => r.runNumber === 'R2026122401');
  assert.equal(opened?.appealState, 'open');
  assert.equal(useRuntimeConsoleStore.getState().runActionError, null);

  const second = await useRuntimeConsoleStore.getState().submitAppeal(
    'R2026122401',
    {
      reason: '补充申诉说明',
      units: ['UNIT-02'],
    },
    { fetchImpl: okFetch },
  );
  assert.equal(second.ok, true);
  assert.deepEqual(calls[1]?.body, {
    reason: '补充申诉说明',
    units: ['2'],
    file_ids: [],
  });

  resetRuntimeConsoleStoreForTest();
  useSessionAccountStore.getState().applySessionPayload({
    authenticated: true,
    csrf_token: ['csrf', 'appeal', 'test'].join('-'),
    active_account_id: 'acct-appeal-1',
  });
  const rejectFetch: typeof fetch = async () =>
    jsonResponse({ error: 'APPEAL_WINDOW_CLOSED', message: '申诉窗口已关闭' }, 422);
  const rejected = await useRuntimeConsoleStore.getState().submitAppeal(
    'R2026122402',
    {
      reason: '超时未确认',
      units: ['1'],
      fileIds: ['file-x'],
    },
    { fetchImpl: rejectFetch },
  );
  assert.equal(rejected.ok, false);
  assert.equal(useRuntimeConsoleStore.getState().runs.length, 0);
  assert.ok(useRuntimeConsoleStore.getState().runActionError);
});

test('STORE-28/29 appeal modal loads real units, uploads appeal files and delays revoke', () => {
  const panels = readSource('../src/components/trial-remote/RunStopAndMatterPanels.tsx');
  const actions = readSource('../src/stores/runtimeConsoleRunActions.ts');
  const usage = readSource('../src/components/console/ConsoleUsageAndKeysView.tsx');

  assert.equal(/UNIT-01|UNIT-02|UNIT-03/.test(panels), false);
  assert.match(panels, /APPEAL_MAX_FILES = 5/);
  assert.match(panels, /loadRunDetail\(runNumber\)/);
  assert.match(panels, /uploadInputFile\(f, 'appeal'\)/);
  assert.match(panels, /units: selectedUnits/);
  assert.match(panels, /setTimeout\(\(\) => \{\s*URL\.revokeObjectURL\(url\);\s*\}, 1_000\)/);
  assert.match(panels, /selectedUnits\.length === 0/);
  assert.match(usage, /setTimeout\(\(\) => \{\s*URL\.revokeObjectURL\(url\);\s*\}, 1_000\)/);
  assert.match(actions, /body\.file_ids = input\.fileIds \? \[\.\.\.input\.fileIds\] : \[\]/);
});

test('STORE-30/31 shell logout is confirmed, mobile sign-in and copy are localized', () => {
  const shell = readSource('../src/components/shell/StoreShell.tsx');
  assert.match(shell, /storeFetchJson<\{/);
  assert.match(shell, /'\/api\/auth\/logout'/);
  assert.match(shell, /includeAccountHeader: false/);
  assert.match(shell, /session\.authenticated !== false/);
  assert.match(shell, /\/\^https:\\\/\\\/\/i\.test\(logoutUrl\)/);
  assert.match(shell, /window\.location\.assign\(logoutUrl\)/);
  assert.match(shell, /dict\.accountSignInMobile/);
  assert.match(shell, /dict\.accountMenuLabel/);
  assert.match(shell, /dict\.accountSignOut/);
  assert.match(shell, /dict\.dismissOk/);
  assert.match(shell, /dict\.primaryNavAria/);
  assert.match(shell, /dict\.mobilePillarsAria/);
  assert.equal(/>\s*OK\s*</.test(shell), false);
  assert.equal(/aria-label="Primary Store Navigation"/.test(shell), false);
  assert.equal(/aria-label="Mobile Pillars"/.test(shell), false);
});

test('STORE-31 console drawers/overview remove English fragments and raw enums', () => {
  const drawers = readSource('../src/components/console/ConsoleKeyDrawers.tsx');
  const overview = readSource('../src/components/console/ConsoleOverviewAndRunsView.tsx');
  assert.equal(drawers.includes('MCP 只读能力巡检密钥'), false);
  assert.equal(drawers.includes('MCP Read-Only Inspection Key'), false);
  assert.ok(drawers.includes('只读能力巡检密钥'));
  assert.equal(drawers.includes('aria-label="Per-run cap"'), false);
  assert.equal(drawers.includes('aria-label="Monthly budget"'), false);
  assert.equal(/>90d</.test(drawers), false);
  assert.equal(/>180d</.test(drawers), false);
  assert.equal(/>365d</.test(drawers), false);
  assert.ok(drawers.includes('单次运行上限'));
  assert.ok(drawers.includes('月度预算'));
  assert.ok(drawers.includes('90 天'));
  assert.ok(drawers.includes("'成功'"));
  assert.match(overview, /formatExecutionContextLabel\(run\.executionContext, locale\)/);
  assert.match(overview, /formatRunStateLabel\(run\.state, locale\)/);
  assert.equal(/\{run\.executionContext\}/.test(overview), false);
  assert.equal(/\{run\.state\}/.test(overview), false);
});

test('STORE-31 zh locale visible values are free of internal jargon', () => {
  const localeFiles = [
    'shell.messages.ts',
    'trial-remote.messages.ts',
    'device-console.messages.ts',
    'discover.messages.ts',
    'governance.messages.ts',
    'gap.messages.ts',
    'routes.messages.ts',
  ];
  const forbidden = ['standalone', 'Wave', 'JSON-RPC', 'TTL', 'UNKNOWN_PENDING_VERIFY', 'OWNER_REQUIRED', 'DEVICE_CODE_EXPIRED'];
  const stringLiteralRe = /'([^'\\]|\\.)*'|"([^"\\]|\\.)*"|`([^`\\]|\\.)*`/g;
  for (const file of localeFiles) {
    const source = readSource(`../src/locales/${file}`);
    const enIndex = source.indexOf('\n  en: {');
    assert.ok(enIndex > 0, `${file} should contain en block`);
    const zhBlock = source.slice(0, enIndex);
    const literals = zhBlock.match(stringLiteralRe) ?? [];
    for (const lit of literals) {
      for (const token of forbidden) {
        assert.equal(
          lit.includes(token),
          false,
          `${file} zh literal leaked forbidden token ${token}: ${lit}`,
        );
      }
    }
  }
});

test('STORE-28/29 formatter labels localize execution context and run state', () => {
  assert.equal(formatExecutionContextLabel('standalone', 'zh'), '独立留存');
  assert.equal(formatExecutionContextLabel('standalone', 'en'), 'Independent retention');
  assert.equal(formatExecutionContextLabel('matter_linked', 'zh'), '已关联事项');
  assert.equal(formatExecutionContextLabel('matter_linked', 'en'), 'Matter-linked');
  assert.equal(formatRunStateLabel('delivered', 'zh'), '已交付');
  assert.equal(formatRunStateLabel('delivered', 'en'), 'delivered');
  assert.equal(formatRunStateLabel('unknown_state', 'zh'), '进行中');
});

test('STORE-30 AccessPlanView suppresses 3.5s fallback on hidden/blur', () => {
  const access = readSource('../src/components/governance/AccessPlanView.tsx');
  assert.match(access, /scheduleControlledFallback/);
  assert.match(access, /document\.visibilityState === 'hidden'/);
  assert.match(access, /addEventListener\('blur', onWindowBlur\)/);
  assert.match(access, /removeEventListener\('visibilitychange', onVisibilityChange\)/);
  assert.equal(
    access.includes('window.setTimeout(() => {\n        setControlledFallbackOpen(true);\n      }, 3_500)'),
    false,
  );
});

test('STORE-40 backend official reviews expose staff identity and display fields', () => {
  const backend = readSource('../../backend/store_internal_official.py');
  assert.match(backend, /def _staff_display_name\(/);
  assert.match(backend, /'current_staff_user_id': str\(request\.user\.pk\)/);
  assert.match(backend, /'current_staff_display_name': _staff_display_name\(request\.user\)/);
  assert.match(backend, /'candidate_name': candidate_name/);
  assert.match(backend, /'price_placeholder_cleared': _review_price_placeholder_cleared\(record\)/);
  assert.match(backend, /'submitted_by_name': _staff_display_name\(submitted_by\)/);
  assert.match(backend, /'verified_by_name': _staff_display_name\(verified_by\)/);
  assert.match(backend, /'decided_by_name': _staff_display_name\(decided_by\)/);
});

test('STORE-28 task keyword filter no longer bypasses matching inside same biz domain', () => {
  const baseFilters = {
    query: '',
    matchTags: [],
    selectedPlatforms: [],
    selectedSupplyStates: [],
    selectedActionTiers: [],
    selectedProblemFamilyId: null,
    selectedBizDomainId: 2,
    selectedTaskKeyword: '完全不存在的任务词组合xyz',
    selectedAssetKinds: [],
  };
  const none = filterCatalogAssets(SYNTHETIC_CATALOG_ITEMS, baseFilters);
  assert.equal(
    none.length,
    0,
    'task keyword must filter even when item sits in the selected biz domain',
  );

  const matched = filterCatalogAssets(SYNTHETIC_CATALOG_ITEMS, {
    ...baseFilters,
    selectedTaskKeyword: '商品图',
  });
  assert.ok(matched.some((item) => item.slug === 'content-review'));
});

test('STORE-28/29 fetchCatalogWithFallback merges all server catalog fields', async () => {
  const serverItem = {
    slug: 'content-review',
    canonical_slug: 'content-review',
    aliases: ['industrial-content-audit', 'server-alias'],
    asset_kind: 'workflow',
    biz_domain: 2,
    name_zh: '服务端内容审核',
    name_en: 'Server Content Review',
    summary: '服务端返回摘要',
    capability_graph: {
      l1_domain: '产品与创新',
      l1_domain_zh: '服务端一级中文',
      l1_domain_en: 'Server L1 EN',
      l2_value_stream: '服务端二级中文',
      l3_capability_group: '服务端三级中文',
      l4_atomic_unit: '服务端四级中文',
    },
    versions: {
      capability_standard_version: '9.9.9',
      solution_release_version: '8.8.8',
      engine_interface_version: 'srv-v9',
    },
    pricing: {
      billing_mode: 'per_outcome_unit',
      unit_label: '每份服务端报告',
      unit_price_credits: 42,
      price_placeholder: false,
      display_text: '42 credits',
      not_charged_rules: '服务端免扣规则',
      trial_units: 7,
      trial_available: true,
      appeal_policy: '服务端申诉政策',
    },
    supported_operating_scope: {
      channels: ['amazon', 'shopify'],
      markets: '*',
    },
    supported_channels: ['amazon', 'shopify'],
    declared_supply_state: 'preparing',
    runtime_gate_state: 'degraded_sample_only',
    negative_boundaries: {
      not_done: '服务端不做事项',
      not_charged_rules: '服务端免扣规则',
    },
    dependencies: {
      all: [
        {
          asset_kind: 'knowledge_base',
          slug: 'platform-general-compliance-pack',
          label_zh: '服务端依赖',
          label_en: 'Server dependency',
          min_version: '2.0.0',
        },
      ],
      one: [],
      optional: [],
    },
    workspace_reuse: {
      evaluated: true,
      reused_count: 2,
      delta_count: 0,
      items: [
        {
          slug: 'platform-general-compliance-pack',
          asset_kind: 'knowledge_base',
          status: 'reused_in_workspace',
          source: 'server_source',
        },
      ],
    },
    gates_7d: [
      { dimension: 'mounted', order: 1, state: 'passed', blocker_reason: null, owner_role: 'workspace_admin', remediation_action: null },
      {
        dimension: 'available',
        order: 7,
        state: 'blocked',
        blocker_reason: '服务端阻塞原因',
        owner_role: 'account_owner',
        remediation_action: {
          action_code: 'REGISTER_DEMAND_OR_GAP',
          label_zh: '提交服务端缺口',
          label_en: 'Submit server gap',
          target_route: '/store/gap/?q=content-review',
        },
      },
    ],
    deliverable_anatomy: {
      synthetic: true,
      fixture_ref: 'SRV-001',
      benchmark_states: [
        {
          verdict_state: 'compliant',
          badge_label_zh: '符合',
          badge_label_en: 'Compliant',
          clause_code: 'SRV-01',
          clause_title: '服务端条款',
          evidence_excerpt: '服务端证据',
          billing_effect: '服务端计费',
        },
      ],
    },
  };

  const okFetch: typeof fetch = async () =>
    jsonResponse({ items: [serverItem] }, 200);
  const result = await fetchCatalogWithFallback('zh', okFetch);
  assert.equal(result.source, 'live_api');
  assert.equal(result.fallbackNotice, null);
  assert.equal(result.items.length, SYNTHETIC_CATALOG_ITEMS.length);

  const merged = result.items.find((item) => item.slug === 'content-review');
  assert.ok(merged);
  assert.equal(merged.name_zh, '服务端内容审核');
  assert.equal(merged.name_en, 'Server Content Review');
  assert.equal(merged.summary_zh, '服务端返回摘要');
  assert.ok(merged.aliases.includes('server-alias'));
  assert.equal(merged.capability_graph.l1_domain_zh, '服务端一级中文');
  assert.equal(merged.capability_graph.l1_domain_en, 'Server L1 EN');
  assert.equal(merged.capability_graph.l2_value_stream_zh, '服务端二级中文');
  assert.equal(merged.capability_graph.l3_capability_group_zh, '服务端三级中文');
  assert.equal(merged.capability_graph.l4_atomic_unit_zh, '服务端四级中文');
  assert.equal(merged.versions.capability_standard_version, '9.9.9');
  assert.equal(merged.versions.solution_release_version, '8.8.8');
  assert.equal(merged.versions.engine_interface_version, 'srv-v9');
  assert.equal(merged.pricing.unit_price_credits, 42);
  assert.equal(merged.pricing.price_placeholder, false);
  assert.equal(merged.pricing.unit_label_zh, '每份服务端报告');
  assert.equal(merged.pricing.not_charged_rules_zh, '服务端免扣规则');
  assert.equal(merged.pricing.trial_units, 7);
  assert.equal(merged.pricing.trial_available, true);
  assert.equal(merged.pricing.appeal_policy_zh, '服务端申诉政策');
  assert.deepEqual(merged.supported_channels, ['amazon', 'shopify']);
  assert.deepEqual(merged.platforms, ['amazon', 'shopify']);
  assert.equal(merged.declared_supply_state, 'preparing');
  assert.equal(merged.runtime_gate_state, 'degraded_sample_only');
  assert.deepEqual(merged.negative_boundaries_zh, ['服务端不做事项']);
  assert.equal(merged.dependencies.all[0]?.label_zh, '服务端依赖');
  assert.equal(merged.dependencies.all[0]?.min_version, '2.0.0');
  assert.equal(merged.workspace_reuse.evaluated, true);
  assert.equal(merged.workspace_reuse.reused_count, 2);
  assert.equal(merged.workspace_reuse.items[0]?.source_zh, 'server_source');
  assert.equal(merged.gates_7d.length, 2);
  const availableGate = merged.gates_7d.find((g) => g.dimension === 'available');
  assert.equal(availableGate?.blocker_reason_zh, '服务端阻塞原因');
  assert.equal(availableGate?.owner_role_zh, '账户所有者');
  assert.equal(availableGate?.target_route, '/store/gap/?q=content-review');
  assert.equal(availableGate?.action_label_zh, '提交服务端缺口');
  assert.equal(merged.deliverable_anatomy.fixture_ref, 'SRV-001');
  assert.equal(merged.deliverable_anatomy.benchmark_states[0]?.clause_code, 'SRV-01');
  assert.equal(merged.deliverable_anatomy.benchmark_states[0]?.clause_title_zh, '服务端条款');
  assert.equal(merged.deliverable_anatomy.benchmark_states[0]?.evidence_excerpt_zh, '服务端证据');
});

test('STORE-28 catalog request failures expose explicit offline snapshot notice', async () => {
  const serverErr: typeof fetch = async () =>
    jsonResponse({ error: 'UNAVAILABLE', message: 'down' }, 503);
  const unstable = await fetchCatalogWithFallback('zh', serverErr);
  assert.equal(unstable.source, 'unknown_pending_verify');
  assert.equal(unstable.fallbackNotice, 'server_unavailable');

  const networkErr: typeof fetch = async () => {
    throw new TypeError('network down');
  };
  const offline = await fetchCatalogWithFallback('zh', networkErr);
  assert.equal(offline.source, 'synthetic_snapshot');
  assert.equal(offline.fallbackNotice, 'network_unavailable');

  const emptyFetch: typeof fetch = async () => jsonResponse({ items: [] }, 200);
  const empty = await fetchCatalogWithFallback('zh', emptyFetch);
  assert.equal(empty.source, 'synthetic_snapshot');
  assert.equal(empty.fallbackNotice, 'empty_response');

  const discover = readSource('../src/components/catalog/DiscoverCatalogView.tsx');
  assert.equal(discover.includes('toggleUnknownSimulation'), false);
  assert.equal(discover.includes('simulateUnknownBtn'), false);
  assert.equal(discover.includes('restoreSnapshotBtn'), false);
  assert.match(discover, /data-catalog-offline-notice=\{fallbackNotice\}/);
  assert.match(discover, /dict\.funnel\.offlineSnapshotNotice/);
  assert.match(discover, /aria-label=\{dict\.cards\.paginationAria\}/);
  assert.match(discover, /selectedTaskKeyword !== null/);
});

test('MCP tool catalog single-source aligns with backend store_mcp.py and market.md', () => {
  const repoRoot = path.resolve(
    path.dirname(fileURLToPath(import.meta.url)),
    '../..',
  );
  const script = [
    'import ast, json, pathlib',
    'mcp = ast.parse(pathlib.Path("backend/store_mcp.py").read_text())',
    'tools = []',
    'hidden = []',
    'for node in mcp.body:',
    '    if isinstance(node, ast.Assign):',
    '        names = [t.id for t in node.targets if isinstance(t, ast.Name)]',
    '        if "ALL_TOOLS" in names or ("TOOLS" in names and isinstance(node.value, (ast.Tuple, ast.List))):',
    '            for el in node.value.elts:',
    '                tools.append([el.elts[0].value, el.elts[1].value, bool(el.elts[3].value)])',
    '        if "HIDDEN_STUB_TOOLS" in names:',
    '            for el in node.value.args[0].elts:',
    '                hidden.append(el.value)',
    'store = ast.parse(pathlib.Path("backend/store.py").read_text())',
    'workflows = []',
    'for node in store.body:',
    '    if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "WORKFLOW_CATALOG" for t in node.targets):',
    '        for el in node.value.elts:',
    '            workflows.append([v.value for v in el.elts])',
    'print(json.dumps({"tools": tools, "hidden": hidden, "workflows": workflows}, ensure_ascii=False))',
  ].join('\n');
  const py = spawnSync('python3', ['-c', script], {
    cwd: repoRoot,
    encoding: 'utf8',
  });
  assert.equal(py.status, 0, py.stderr);
  const parsed = JSON.parse(py.stdout) as {
    tools: [string, string, boolean][];
    hidden: string[];
    workflows: [string, string, string][];
  };

  assert.deepEqual(parsed.hidden, ['sage_provide_input']);
  assert.equal(parsed.tools.length, 11);
  assert.equal(MCP_TOOLS_CATALOG.length, 11);
  assert.deepEqual(
    MCP_TOOLS_CATALOG.map((tool) => tool.toolName),
    parsed.tools.map(([name]) => name),
  );
  MCP_TOOLS_CATALOG.forEach((tool, index) => {
    const [name, description, readOnly] = parsed.tools[index]!;
    assert.equal(tool.toolName, name);
    assert.equal(tool.summaryZh, description);
    assert.equal(tool.actionTier, readOnly ? 'L0' : 'L1');
  });

  const stub = MCP_TOOLS_CATALOG.find((t) => t.toolName === 'sage_provide_input');
  assert.ok(stub);
  assert.equal(stub.stub, true);
  assert.equal(stub.publicVisible, false);
  assert.equal(PUBLIC_MCP_TOOLS_CATALOG.length, 10);
  assert.equal(
    PUBLIC_MCP_TOOLS_CATALOG.some((t) => t.toolName === 'sage_provide_input'),
    false,
  );

  const market = readSource('../../install/market.md');
  assert.equal(parsed.workflows.length, 8);
  for (const [slug, nameZh, nameEn] of parsed.workflows) {
    assert.ok(
      market.includes(nameZh) || market.includes(nameEn),
      `install/market.md missing workflow ${slug} (${nameZh} / ${nameEn})`,
    );
  }
  for (const [name] of parsed.tools) {
    assert.ok(market.includes(name), `install/market.md missing MCP tool ${name}`);
  }

  const runtimeData = readSource('../src/lib/runtime-console-data.ts');
  const lineCount = runtimeData.split('\n').length;
  assert.ok(lineCount < 850, `runtime-console-data.ts has ${lineCount} lines`);
  assert.match(runtimeData, /from '\.\/mcp-tools-catalog\.ts'/);
});

test('Wave S-2A full-union catalog pagination, biz_domain alignment, wave & tier fields', async () => {
  const liveSkill = {
    slug: 'customer-review-evidence-audit',
    canonical_slug: 'customer-review-evidence-audit',
    asset_kind: 'skill',
    biz_domain: 6,
    problem_family: 'review_sentiment',
    interface_l4: 'desktop_mount',
    name_zh: '评论证据留痕与反证核查',
    name_en: 'Customer Review Evidence Audit',
    summary: '只读评论证据核查技能',
    capability_graph: {
      l1_domain: '服务与体验',
      l1_domain_zh: '服务与体验',
      l1_domain_en: 'Service & Experience',
    },
    declared_supply_state: 'preparing',
    runtime_gate_state: 'preparing',
    required_plan_tier: 'free',
    tier_unlocked: true,
  };
  const liveGapSkill = {
    slug: 'dynamic-gap-skill-preview',
    canonical_slug: 'dynamic-gap-skill-preview',
    asset_kind: 'skill',
    biz_domain: 6,
    capability_graph: { l1_domain_zh: '数据与AI运行' },
    declared_supply_state: 'explicit_gap',
    runtime_gate_state: 'not_executable',
  };
  const liveRunnableSkill = {
    slug: 'dynamic-runnable-skill',
    canonical_slug: 'dynamic-runnable-skill',
    asset_kind: 'skill',
    biz_domain: 1,
    capability_graph: { l1_domain_zh: '财务与合规' },
    declared_supply_state: 'runnable',
    runtime_gate_state: 'runnable',
    required_plan_tier: 'pro',
    tier_unlocked: false,
  };

  assert.equal(resolveFrontendBizDomainId(liveSkill), 7);
  assert.equal(resolveFrontendBizDomainId({ capability_graph: { l1_domain_zh: '数据与AI运行' } }), 4);
  assert.equal(resolveFrontendBizDomainId({ capability_graph: { l1_domain_zh: '财务与合规' } }), 10);
  assert.equal(resolveFrontendBizDomainId({ capability_graph: { l1_domain_zh: '经营与组织' } }), 9);

  const builtPrep = buildLiveCatalogItem(liveSkill, 'zh');
  const builtGap = buildLiveCatalogItem(liveGapSkill, 'zh');
  const builtRun = buildLiveCatalogItem(liveRunnableSkill, 'zh');
  assert.ok(builtPrep && builtGap && builtRun);
  assert.equal(builtPrep.wave, 1);
  assert.equal(builtPrep.biz_domain_id, 7);
  assert.equal(builtPrep.action_tier, 'L2');
  assert.equal(builtPrep.required_plan_tier, 'free');
  assert.equal(builtPrep.tier_unlocked, true);
  assert.deepEqual(builtPrep.problem_family_ids, ['pf-return-sentiment']);
  assert.equal(builtGap.wave, 2);
  assert.equal(builtGap.biz_domain_id, 4);
  assert.equal(builtRun.wave, 1);
  assert.equal(builtRun.biz_domain_id, 10);
  assert.equal(builtRun.required_plan_tier, 'pro');
  assert.equal(builtRun.tier_unlocked, false);

  const requestedUrls: string[] = [];
  const pagedFetch: typeof fetch = async (input) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.toString() : input.url;
    requestedUrls.push(url);
    if (url.includes('page=2')) {
      return jsonResponse({
        pagination: { page: 2, page_size: 200, total_pages: 2 },
        items: [liveGapSkill],
      });
    }
    return jsonResponse({
      pagination: { page: 1, page_size: 200, total_pages: 2 },
      items: [liveSkill, liveRunnableSkill],
    });
  };
  const union = await fetchCatalogWithFallback('zh', pagedFetch);
  assert.equal(union.source, 'live_api');
  assert.equal(requestedUrls.length, 2);
  assert.ok(requestedUrls[0]?.includes('page_size=200'));
  assert.ok(requestedUrls[1]?.includes('page=2'));
  assert.equal(union.items.length, SYNTHETIC_CATALOG_ITEMS.length + 3);
  const canary = union.items.find((i) => i.slug === 'customer-review-evidence-audit');
  assert.ok(canary);
  assert.equal(canary.biz_domain_id, 7);
  assert.equal(canary.wave, 1);
  assert.equal(canary.required_plan_tier, 'free');
  assert.equal(canary.tier_unlocked, true);
});

test('Wave S-2A live detail resolver and zero-404 card routing', async () => {
  const detailFetchOk: typeof fetch = async () =>
    jsonResponse({
      item: {
        slug: 'customer-review-evidence-audit',
        asset_kind: 'skill',
        biz_domain: 6,
        capability_graph: { l1_domain_zh: '服务与体验' },
        declared_supply_state: 'preparing',
        runtime_gate_state: 'preparing',
        required_plan_tier: 'free',
        tier_unlocked: true,
      },
    });
  const ok = await fetchCatalogDetailWithFallback('customer-review-evidence-audit', 'zh', detailFetchOk);
  assert.equal(ok.state, 'resolved');
  assert.equal(ok.item?.slug, 'customer-review-evidence-audit');
  assert.equal(ok.item?.biz_domain_id, 7);

  const detailFetch404: typeof fetch = async () =>
    jsonResponse({ error: 'ASSET_NOT_FOUND' }, 404);
  const miss = await fetchCatalogDetailWithFallback('non-existent-dynamic-skill', 'zh', detailFetch404);
  assert.equal(miss.state, 'not_found');
  assert.equal(miss.item, null);

  const cardSrc = readSource('../src/components/catalog/CapabilityCard.tsx');
  assert.match(cardSrc, /PRE_RENDERED_DETAIL_SLUGS/);
  assert.match(cardSrc, /PRE_RENDERED_SLUG_SET\.has\(item\.slug\)/);
  assert.match(cardSrc, /localizeHref\('\/detail\/', locale\)\}\?slug=\$\{encodeURIComponent\(item\.slug\)\}&asset_type=\$\{encodeURIComponent\(item\.asset_kind\)\}/);

  const detailSrc = readSource('../src/components/catalog/CapabilityDetailView.tsx');
  assert.match(detailSrc, /useLiveCatalogAsset/);
  assert.match(detailSrc, /PRE_RENDERED_SLUG_SET\.has\(dep\.slug\)/);
  assert.match(detailSrc, /PRE_RENDERED_SLUG_SET\.has\(slug\)/);

  const discoverSrc = readSource('../src/components/catalog/DiscoverCatalogView.tsx');
  assert.match(discoverSrc, /isMobileViewport \? 6 : 12/);
  assert.match(discoverSrc, /data-kind-count-pills="true"/);
  assert.match(discoverSrc, /item\.declared_supply_state !== 'explicit_gap'/);
  assert.equal(discoverSrc.includes('matchingWave1Count'), false);
});

test('starter packs filter runnable skills, auto-expand prefixes, split tier lock, and honor plan_tier filter', () => {
  const base = SYNTHETIC_CATALOG_ITEMS[0]!;
  const makeSkill = (slug: string, tier: string, unlocked: boolean, state: 'runnable' | 'preparing' | 'explicit_gap' = 'runnable') => ({
    ...base,
    slug,
    canonical_slug: slug,
    aliases: [],
    asset_kind: 'skill' as const,
    declared_supply_state: state,
    runtime_gate_state: state === 'runnable' ? ('runnable' as const) : ('preparing' as const),
    required_plan_tier: tier,
    tier_unlocked: unlocked,
  });
  const catalog = [
    { ...base, slug: 'rd-workflow-ignored', canonical_slug: 'rd-workflow-ignored', asset_kind: 'workflow' as const, declared_supply_state: 'runnable' as const },
    makeSkill('category-size-concentration-check', 'free', true),
    makeSkill('niche-demand-entry-scorer', 'pro', false),
    makeSkill('hero-image-click-hierarchy-brief', 'pro_plus', false, 'preparing'),
    makeSkill('rd-gap-ignored', 'free', true, 'explicit_gap'),
    makeSkill('guard-auto-1', 'ultra', false),
    makeSkill('crm-auto-1', 'teams', false),
    makeSkill('scm-auto-1', 'pro_plus', true),
    makeSkill('ceo-auto-1', 'enterprise', false),
    ...Array.from({ length: 28 }, (_, i) => makeSkill(`omni-extra-${i}`, 'pro', i % 2 === 0)),
  ];

  assert.equal(SKILL_STARTER_PACKS.length, 8);
  assert.equal(new Set(SKILL_STARTER_PACKS.map((p) => p.id)).size, 8);
  assert.ok(STARTER_PACK_MAX_ITEMS <= 28);

  const resolved = resolveSkillStarterPacks(catalog);
  const amazon = resolved.find((p) => p.id === 'amazon-bestseller-kit')!;
  assert.equal(amazon.allRunnableSkills.length, STARTER_PACK_MAX_ITEMS);
  assert.equal(amazon.allRunnableSkills[0]?.slug, 'category-size-concentration-check');
  assert.equal(amazon.allRunnableSkills[1]?.slug, 'niche-demand-entry-scorer');
  assert.ok(amazon.allRunnableSkills.every((s) => s.asset_kind === 'skill' && s.declared_supply_state === 'runnable'));
  assert.ok(amazon.installableSkills.every((s) => s.tier_unlocked !== false));
  assert.ok(amazon.lockedUpgradeSkills.every((s) => s.tier_unlocked === false));
  assert.equal(amazon.installableSkills.length + amazon.lockedUpgradeSkills.length, amazon.allRunnableSkills.length);
  assert.ok(resolved.find((p) => p.id === 'eu-us-compliance-shield-kit')!.allRunnableSkills.some((s) => s.slug === 'guard-auto-1'));
  assert.ok(resolved.find((p) => p.id === 'tiktok-viral-creator-kit')!.allRunnableSkills.some((s) => s.slug === 'crm-auto-1'));
  assert.ok(resolved.find((p) => p.id === 'supply-chain-qc-warehouse-kit')!.allRunnableSkills.some((s) => s.slug === 'scm-auto-1'));
  assert.ok(resolved.find((p) => p.id === 'executive-command-center-kit')!.allRunnableSkills.some((s) => s.slug === 'ceo-auto-1'));

  const baseFilter = {
    query: '',
    matchTags: [],
    selectedPlatforms: [],
    selectedSupplyStates: [],
    selectedActionTiers: [],
    selectedProblemFamilyId: null,
    selectedBizDomainId: null,
    selectedTaskKeyword: null,
    selectedAssetKinds: ['skill'],
  };
  assert.equal(filterCatalogAssets(catalog, { ...baseFilter, selectedPlanTier: 'free' }).length, 2);
  assert.equal(filterCatalogAssets(catalog, { ...baseFilter, selectedPlanTier: 'pro' }).length, 29);
  assert.equal(filterCatalogAssets(catalog, { ...baseFilter, selectedPlanTier: 'pro_plus' }).length, 2);
  assert.deepEqual(
    filterCatalogAssets(catalog, { ...baseFilter, selectedPlanTier: 'ultra' }).map((s) => s.slug),
    ['guard-auto-1', 'crm-auto-1', 'ceo-auto-1'],
  );
  assert.equal(matchesPlanTierFilter(makeSkill('t-check', 'teams', false), 'ultra'), true);

  assert.equal(parseAndSanitizeDiscoverSearch('?plan_tier=pro_plus').planTier, 'pro_plus');
  const badTier = parseAndSanitizeDiscoverSearch('?plan_tier=bogus');
  assert.equal(badTier.planTier, 'all');
  assert.equal(badTier.didSanitize, true);
  useSourcingFunnelStore.getState().selectPlanTier('ultra');
  assert.equal(useSourcingFunnelStore.getState().selectedPlanTier, 'ultra');
  useSourcingFunnelStore.getState().resetFilters();
  assert.equal(useSourcingFunnelStore.getState().selectedPlanTier, 'all');

  const packLibSrc = readSource('../src/lib/skill-starter-packs.ts');
  const packViewSrc = readSource('../src/components/catalog/SkillStarterPacksSection.tsx');
  const messagesSrc = readSource('../src/locales/discover.messages.ts');
  const zhBlock = messagesSrc.slice(messagesSrc.indexOf('zh:'), messagesSrc.indexOf('\n  en:'));
  const starterZhStart = zhBlock.indexOf('planTierFilterAria:');
  const starterZhSlice = zhBlock.slice(starterZhStart, zhBlock.indexOf('zeroResult:', starterZhStart));
  for (const banned of [
    /\bST-[A-Z0-9-]+\b/, /\bD(?:0[1-9]|10)(?:-[A-Z0-9]+)?\b/, /\bSCN-[A-Z0-9-]+\b/,
    /\bBVS-[A-Z0-9-]+\b/, /\bCVS-[A-Z0-9-]+\b/, /\bK[0-8](?:-[A-Z0-9]+)?\b/,
    /\bWP-[A-Z0-9-]+\b/, /\bOperatingScope\b/, /\bAGT-[A-Z0-9-]+\b/, /\bMGT-[A-Z0-9-]+\b/,
    /\bDUTY-[A-Z0-9-]+\b/, /\bUD-[A-Z0-9-]+\b/, /\bGAP-[A-Z0-9-]+\b/, /\bORV-[A-Z0-9-]+\b/,
    /\bFLOW-[A-Z0-9-]+\b/, /\bSRC-[A-Z0-9-]+\b/, /\bBOS\b/, /SV-Agent/, /AD Agent/,
    /AD-Growth/, /paper_to_skills/, /paper2skills/, /cost_micros/, /\bMCP\b/, /JSON-RPC/i,
    /\bCordis\b/, /\bB0[A-Z0-9]{8}\b/,
  ]) {
    assert.equal(banned.test(packLibSrc), false, `packLib leaked ${banned}`);
    assert.equal(banned.test(packViewSrc), false, `packView leaked ${banned}`);
  }
  for (const zhBanned of [/standalone/i, /(?:^|[^a-z])wave(?:[^a-z]|$)/i, /json-rpc/i, /(?:^|[^a-z])ttl(?:[^a-z]|$)/i, /\bmcp\b/i]) {
    assert.equal(zhBanned.test(starterZhSlice), false, `zh starter copy leaked ${zhBanned}`);
  }
  assert.equal(/gradient|bg-gradient-to-/.test(packViewSrc), false);
});
