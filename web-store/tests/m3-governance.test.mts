import assert from 'node:assert/strict';
import test from 'node:test';

import {
  SYNTHETIC_ACCESS_PLAN_CANDIDATES,
  SYNTHETIC_EXIT_RECORDS,
  SYNTHETIC_OWNED_CAPABILITIES,
  SYNTHETIC_VERSION_RECORDS,
} from '../src/lib/governance-data.ts';
import {
  aggregateHostAccessReceipt,
  assertZeroCredentialArtifact,
  evaluateExitSubmissionGuard,
  evaluateOwnedSevenGates,
  evaluateVersionUpdateDecision,
} from '../src/lib/governance-engine.ts';
import { parseAccessPlanUrlPrefill } from '../src/lib/store-governance-mappers.ts';
import {
  resetGovernanceStoreGuardsForTest,
  useGovernanceCenterStore,
} from '../src/stores/useGovernanceCenterStore.ts';
import { useSessionAccountStore } from '../src/stores/useSessionAccountStore.ts';

interface CapturedRequest {
  readonly url: string;
  readonly method: string;
  readonly headers: Readonly<Record<string, string>>;
  readonly body: unknown;
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function captureFetch(
  calls: CapturedRequest[],
  handler: (url: string, init: RequestInit) => Response | Promise<Response>,
): typeof fetch {
  return async (input, init) => {
    const url =
      typeof input === 'string'
        ? input
        : input instanceof URL
          ? input.toString()
          : input.url;
    const headers: Record<string, string> = {};
    if (
      init?.headers &&
      !(init.headers instanceof Headers) &&
      !Array.isArray(init.headers)
    ) {
      Object.assign(headers, init.headers as Record<string, string>);
    }
    let parsedBody: unknown = init?.body;
    if (typeof init?.body === 'string') {
      parsedBody = JSON.parse(init.body) as unknown;
    }
    calls.push({
      url,
      method: init?.method ?? 'GET',
      headers,
      body: parsedBody,
    });
    return handler(url, init ?? {});
  };
}

function seedGovernanceSession(): void {
  useSessionAccountStore.getState().applySessionPayload({
    authenticated: true,
    csrf_token: 'csrf-governance-test',
    active_account_id: 'acct-gov-1',
    accounts: [
      {
        id: 'acct-gov-1',
        name: '众妙之门 · 企业',
        kind: 'business',
        role: 'owner',
      },
    ],
  });
}

test('1. 7-dimension gates lock overall availability to false and emit 3-element remediation whenever any gate is not passed', () => {
  // All 6 prerequisite gates passed -> overall available = true
  const readyItem = SYNTHETIC_OWNED_CAPABILITIES[0]!;
  const readyReport = evaluateOwnedSevenGates(
    readyItem.slug,
    readyItem.nameZh,
    readyItem.nameEn,
    readyItem.sixGates,
  );
  assert.equal(readyReport.isOverallAvailable, true);
  assert.equal(readyReport.nonPassedCount, 0);
  assert.equal(readyReport.gates[6]?.dimension, 'available');
  assert.equal(readyReport.gates[6]?.state, 'passed');

  // Pending / blocked / unknown prerequisite gates -> overall available = false + actionable 3-part remediation
  const pendingItem = SYNTHETIC_OWNED_CAPABILITIES[1]!; // approved=pending, version_compatible=pending
  const pendingReport = evaluateOwnedSevenGates(
    pendingItem.slug,
    pendingItem.nameZh,
    pendingItem.nameEn,
    pendingItem.sixGates,
  );
  assert.equal(pendingReport.isOverallAvailable, false);
  assert.equal(pendingReport.gates[6]?.state, 'blocked');

  const approvedGate = pendingReport.gates.find((g) => g.dimension === 'approved');
  assert.ok(approvedGate?.remediation);
  assert.equal(approvedGate.remediation.ownerRoleLabelZh, '独立复核人');
  assert.equal(approvedGate.remediation.actionKind, 'copy_urge_summary');
  assert.ok(approvedGate.remediation.urgeSummaryZh?.includes(pendingItem.slug));

  const versionGate = pendingReport.gates.find(
    (g) => g.dimension === 'version_compatible',
  );
  assert.ok(versionGate?.remediation);
  assert.equal(versionGate.remediation.ownerRoleLabelZh, '企业主管理员');
  assert.equal(versionGate.remediation.actionKind, 'create_supplement_plan');
  assert.equal(
    versionGate.remediation.targetRoute,
    `/access/?slug=${pendingItem.slug}`,
  );

  // Revoked auth -> immediate fallback to connector-free manual trial
  const authBlockedItem = SYNTHETIC_OWNED_CAPABILITIES[2]!;
  const authBlockedReport = evaluateOwnedSevenGates(
    authBlockedItem.slug,
    authBlockedItem.nameZh,
    authBlockedItem.nameEn,
    authBlockedItem.sixGates,
  );
  assert.equal(authBlockedReport.isOverallAvailable, false);
  const authGate = authBlockedReport.gates.find(
    (g) => g.dimension === 'auth_valid',
  );
  assert.equal(authGate?.remediation?.actionKind, 'degrade_manual_trial');
  assert.ok(authGate?.remediation?.targetRoute?.startsWith('/trial/?slug='));
});

test('2. Access plan POST uses legal operating_scope/client_request_id and consumes real server plan & receipt', async () => {
  seedGovernanceSession();
  useGovernanceCenterStore
    .getState()
    .selectAccessCandidate('voc-opportunity-insight', 'v2.4.0');
  resetGovernanceStoreGuardsForTest(() => 'req-access-001');

  const issueCalls: CapturedRequest[] = [];
  const issueFetch = captureFetch(issueCalls, () =>
    jsonResponse(
      {
        access_plan: {
          plan_id: 'plan-uuid-1',
          plan_code: 'AP-20261223-7K9M',
          plan_kind: 'upgrade',
          plan_state: 'issued',
          receipt_overall_state: 'pending',
          issued_at: '2026-12-23T01:00:00Z',
          expires_at: '2026-12-24T01:00:00Z',
          launch_uri: 'sage://store/access-plan?code=AP-20261223-7K9M',
          offline_bundle: {
            envelope: {
              format: 'sage.store.access_plan_envelope.v1',
              payload: { plan_code: 'AP-20261223-7K9M', component_count: 1 },
              signature: 'deadbeefdeadbeefdeadbeefdeadbeef',
            },
          },
          latest_receipt: null,
          items: [
            {
              slug: 'voc-opportunity-insight',
              asset_kind: 'workflow',
              name_zh: '客户之声新品机会洞察',
              name_en: 'Voice-of-Customer Opportunity Insight',
              pinned_version: 'v2.4.0',
            },
          ],
        },
      },
      201,
    ),
  );

  const issued = await useGovernanceCenterStore
    .getState()
    .issueSignedAccessPlan('voc-opportunity-insight', 'v2.4.0', {
      fetchImpl: issueFetch,
    });
  assert.ok(issued);
  assert.equal(issued.planCode, 'AP-20261223-7K9M');
  assert.ok(issued.launchUri.startsWith('sage://store/access-plan?code=AP-'));
  assert.equal(assertZeroCredentialArtifact(issued.launchUri), true);
  assert.equal(assertZeroCredentialArtifact(issued.offlineEnvelopeJson), true);

  const issueReq = issueCalls[0]!;
  assert.equal(issueReq.method, 'POST');
  assert.equal(issueReq.url, '/api/store/v1/access-plans');
  const issueBody = issueReq.body as Record<string, unknown>;
  assert.equal(issueBody.plan_kind, 'upgrade');
  assert.deepEqual(issueBody.selected_slugs, ['voc-opportunity-insight']);
  assert.equal(issueBody.client_request_id, 'req-access-001');
  assert.equal('target_version' in issueBody, false);
  const scope = issueBody.operating_scope as Record<string, unknown>;
  assert.equal(scope.schema_version, '1.0');
  assert.deepEqual(scope.market, ['US']);
  assert.deepEqual(scope.channel, ['amazon']);
  assert.equal(issueReq.headers['X-CSRFToken'], 'csrf-governance-test');
  assert.equal(issueReq.headers['X-Billing-Account'], 'acct-gov-1');

  // Failed access-plan issue must surface StoreApiError and block sage:// launch
  resetGovernanceStoreGuardsForTest(() => 'req-access-002');
  const failedIssueFetch = captureFetch([], () =>
    jsonResponse(
      {
        error: 'INVALID_OPERATING_SCOPE',
        message: '经营范围缺少必填字段。',
      },
      422,
    ),
  );
  const failedIssue = await useGovernanceCenterStore
    .getState()
    .issueSignedAccessPlan('voc-opportunity-insight', 'v2.4.0', {
      fetchImpl: failedIssueFetch,
    });
  assert.equal(failedIssue, null);
  assert.equal(useGovernanceCenterStore.getState().issuedPlan, null);
  assert.match(
    useGovernanceCenterStore.getState().accessPlanError ?? '',
    /INVALID_OPERATING_SCOPE/,
  );

  // Receipt polling consumes real GET /api/store/v1/access-plans/<code>
  const receiptCalls: CapturedRequest[] = [];
  const receiptFetch = captureFetch(receiptCalls, () =>
    jsonResponse({
      access_plan: {
        plan_code: 'AP-20261223-7K9M',
        plan_kind: 'upgrade',
        plan_state: 'issued',
        receipt_overall_state: 'partial_blocked',
        issued_at: '2026-12-23T01:00:00Z',
        expires_at: '2026-12-24T01:00:00Z',
        launch_uri: 'sage://store/access-plan?code=AP-20261223-7K9M',
        offline_bundle: {
          envelope: {
            format: 'sage.store.access_plan_envelope.v1',
            payload: { plan_code: 'AP-20261223-7K9M' },
          },
        },
        latest_receipt: {
          receipt_id: 'rcpt-1',
          overall_state: 'partial_blocked',
          retained_safe_components: true,
          host_instance_id: 'host-1',
          host_version: '2.0.0',
          plan_sha256: 'abc123',
          reported_at: '2026-12-23T01:05:00Z',
          items: [
            {
              slug: 'voc-opportunity-insight',
              state: 'succeeded',
              retained_safe: true,
              reason_code: 'READY',
              message: 'mounted',
            },
            {
              slug: 'platform-general-compliance-pack',
              state: 'failed',
              retained_safe: true,
              reason_code: 'MISSING',
              message: 'not mounted',
            },
          ],
        },
        items: [{ slug: 'voc-opportunity-insight', pinned_version: 'v2.4.0' }],
      },
    }),
  );
  const polled = await useGovernanceCenterStore
    .getState()
    .pollAccessPlanReceipt('AP-20261223-7K9M', { fetchImpl: receiptFetch });
  assert.ok(polled?.latestReceipt);
  assert.equal(receiptCalls[0]?.method, 'GET');
  assert.equal(
    receiptCalls[0]?.url,
    '/api/store/v1/access-plans/AP-20261223-7K9M',
  );
  assert.equal(polled.latestReceipt.receiptId, 'rcpt-1');
  assert.equal(polled.latestReceipt.overallState, 'partial_blocked');
  assert.equal(polled.latestReceipt.rawItems.length, 2);
  assert.equal(
    useGovernanceCenterStore.getState().issuedPlan?.planCode,
    'AP-20261223-7K9M',
  );

  // Partial success + retainSafeComponents=true -> strictly 'partial_blocked' and full dispatch blocked
  const candidate = SYNTHETIC_ACCESS_PLAN_CANDIDATES[0]!;
  const partialAgg = aggregateHostAccessReceipt(candidate.receiptItems, true);
  assert.equal(partialAgg.overallState, 'partial_blocked');
  assert.equal(partialAgg.canDispatchFullSolution, false);
  assert.ok(partialAgg.retainedSafeCount >= 1);
  assert.ok(partialAgg.blockedOrPendingCount >= 1);
  assert.ok(
    partialAgg.partialRetentionNoticeZh?.includes('部分组件保留 ≠ 整套方案可用'),
  );
});

test('3. Version escalation detection blocks direct switch and generates /access/ upgrade URL parameters', () => {
  const escalated = SYNTHETIC_VERSION_RECORDS[0]!; // voc-opportunity-insight v2.3.1 -> v2.4.0 (adds TikTok Shop + JP)
  assert.equal(escalated.diff.hasPrivilegeEscalation, true);

  const evalZh = evaluateVersionUpdateDecision({
    slug: escalated.slug,
    currentReleaseVersion: escalated.currentReleaseVersion,
    targetReleaseVersion: escalated.latestReleaseVersion,
    activePlanCode: escalated.activePlanCode,
    strategy: 'FOLLOW',
    diff: escalated.diff,
    locale: 'zh',
  });
  assert.equal(evalZh.canDirectSwitch, false);
  assert.equal(evalZh.blockedCode, 'REQUIRES_UPGRADE_ACCESS_PLAN');
  assert.equal(
    evalZh.upgradeAccessHref,
    '/access/?slug=voc-opportunity-insight&upgrade_to=v2.4.0&mode=upgrade&from=AP-20261217-7K9M',
  );

  const evalEn = evaluateVersionUpdateDecision({
    slug: escalated.slug,
    currentReleaseVersion: escalated.currentReleaseVersion,
    targetReleaseVersion: escalated.latestReleaseVersion,
    activePlanCode: escalated.activePlanCode,
    strategy: 'EXTEND',
    diff: escalated.diff,
    locale: 'en',
  });
  assert.equal(evalEn.canDirectSwitch, false);
  assert.ok(evalEn.upgradeAccessHref?.startsWith('/en/access/?'));

  // Non-escalating compatible patch allows direct switch under FOLLOW
  const compatible = SYNTHETIC_VERSION_RECORDS[1]!;
  const compatEval = evaluateVersionUpdateDecision({
    slug: compatible.slug,
    currentReleaseVersion: compatible.currentReleaseVersion,
    targetReleaseVersion: compatible.latestReleaseVersion,
    activePlanCode: compatible.activePlanCode,
    strategy: 'FOLLOW',
    diff: compatible.diff,
    locale: 'zh',
  });
  assert.equal(compatEval.canDirectSwitch, true);
  assert.equal(compatEval.blockedCode, null);
});

test('4. Exit execute posts 6-step actions_matrix and only completes on real exit_ticket', async () => {
  seedGovernanceSession();
  resetGovernanceStoreGuardsForTest(() => 'req-exit-000');
  const exitRecord = SYNTHETIC_EXIT_RECORDS[0]!; // locked by #WO-108

  // 4a. Attempting to force-detach a component locked by #WO-108 -> blocked
  const lockBlocked = evaluateExitSubmissionGuard({
    slug: exitRecord.slug,
    selectedSteps: ['revoke_delegation', 'unmount_workspace_refs'],
    sharedLocks: exitRecord.sharedLocks,
    forceDetachComponentSlugs: ['platform-general-compliance-pack'],
    handoverAssignee: 'member-42',
  });
  assert.equal(lockBlocked.allowed, false);
  assert.equal(lockBlocked.errorCode, 'SHARED_DEPENDENCY_LOCKED');
  assert.ok(lockBlocked.errorMessageZh?.includes('#WO-108'));
  assert.equal(lockBlocked.payload, null);

  // 4b. Empty handover_assignee -> blocked in both pure guard and store submitExitOrder
  const emptyAssigneeBlocked = evaluateExitSubmissionGuard({
    slug: exitRecord.slug,
    selectedSteps: ['revoke_delegation', 'unmount_workspace_refs'],
    sharedLocks: exitRecord.sharedLocks,
    handoverAssignee: '   ',
  });
  assert.equal(emptyAssigneeBlocked.errorCode, 'HANDOVER_ASSIGNEE_REQUIRED');

  useGovernanceCenterStore.getState().setSelectedExitSlug(exitRecord.slug);
  useGovernanceCenterStore.getState().setHandoverAssignee('');
  let blockedFetchCalls = 0;
  const blockedFetch: typeof fetch = async () => {
    blockedFetchCalls += 1;
    return jsonResponse({});
  };
  const storeBlocked = await useGovernanceCenterStore
    .getState()
    .submitExitOrder(exitRecord.sharedLocks, blockedFetch);
  assert.equal(storeBlocked, false);
  assert.equal(blockedFetchCalls, 0);
  assert.ok(useGovernanceCenterStore.getState().exitValidationError);

  // 4c. Valid handover token -> real POST payload with 6-step actions_matrix, no illegal keys
  resetGovernanceStoreGuardsForTest(() => 'req-exit-001');
  const exitCalls: CapturedRequest[] = [];
  const exitOkFetch = captureFetch(exitCalls, () =>
    jsonResponse(
      {
        exit_ticket: {
          exit_id: 'exit-uuid-1',
          exit_code: 'EX-20261223-7K9M',
          overall_state: 'completed',
          target_slug: exitRecord.slug,
          purge_requested: true,
          idempotent_replay: false,
          steps: [],
        },
      },
      201,
    ),
  );
  useGovernanceCenterStore.getState().setHandoverAssignee('member-42');
  const storeAllowed = await useGovernanceCenterStore
    .getState()
    .submitExitOrder(exitRecord.sharedLocks, exitOkFetch);
  assert.equal(storeAllowed, true);
  assert.equal(useGovernanceCenterStore.getState().exitPhase, 'COMPLETED');
  assert.equal(
    useGovernanceCenterStore.getState().issuedExitCode,
    'EX-20261223-7K9M',
  );
  const exitReq = exitCalls[0]!;
  assert.equal(exitReq.method, 'POST');
  assert.equal(exitReq.url, '/api/store/v1/governance/exit/execute');
  const exitBody = exitReq.body as Record<string, unknown>;
  assert.equal(exitBody.slug, exitRecord.slug);
  assert.equal(exitBody.handover_assignee, 'member-42');
  assert.equal(exitBody.request_data_purge, true);
  assert.equal(exitBody.client_request_id, 'req-exit-001');
  assert.equal('selected_steps' in exitBody, false);
  assert.equal('retained_shared_components' in exitBody, false);
  assert.deepEqual(Object.keys(exitBody.actions_matrix as object).sort(), [
    'export_history_and_purge_request',
    'reconcile_obligations',
    'revoke_credentials',
    'stop_inflight_and_triggers',
    'terminate_entitlement_binding',
    'unmount_workspace_refs',
  ]);
  assert.equal(
    Object.values(exitBody.actions_matrix as Record<string, boolean>).every(
      Boolean,
    ),
    true,
  );

  // 4d. Backend 409 rejection keeps EDITING and surfaces error (never fake EX-)
  resetGovernanceStoreGuardsForTest(() => 'req-exit-002');
  useGovernanceCenterStore.getState().setSelectedExitSlug(exitRecord.slug);
  useGovernanceCenterStore.getState().setHandoverAssignee('member-42');
  const exitFailFetch = captureFetch([], () =>
    jsonResponse(
      { error: 'SHARED_DEPENDENCY_LOCKED', message: '存在共享依赖锁。' },
      409,
    ),
  );
  const failedSubmit = await useGovernanceCenterStore
    .getState()
    .submitExitOrder(exitRecord.sharedLocks, exitFailFetch);
  assert.equal(failedSubmit, false);
  assert.equal(useGovernanceCenterStore.getState().exitPhase, 'EDITING');
  assert.equal(useGovernanceCenterStore.getState().issuedExitCode, null);
  assert.match(
    useGovernanceCenterStore.getState().exitValidationError ?? '',
    /SHARED_DEPENDENCY_LOCKED/,
  );

  // 4e. Weak-network timeout -> UNKNOWN_PENDING_VERIFY; verify replays same client_request_id
  resetGovernanceStoreGuardsForTest(() => 'req-exit-003');
  useGovernanceCenterStore.getState().setSelectedExitSlug(exitRecord.slug);
  useGovernanceCenterStore.getState().setHandoverAssignee('member-42');
  let firstPostAttempted = false;
  let replayUrl = '';
  let replayMethod = '';
  let replayBody: Record<string, unknown> | null = null;
  const flakyFetch: typeof fetch = async (input, init) => {
    const url = typeof input === 'string' ? input : input.toString();
    const method = init?.method ?? 'GET';
    if (method !== 'POST') {
      throw new Error(`Unexpected ${method} ${url}`);
    }
    if (!firstPostAttempted) {
      firstPostAttempted = true;
      const err = new Error('Simulated timeout');
      err.name = 'TimeoutError';
      throw err;
    }
    replayUrl = url;
    replayMethod = method;
    replayBody = JSON.parse(String(init?.body)) as Record<string, unknown>;
    return jsonResponse(
      {
        exit_ticket: {
          exit_code: 'EX-20261223-REPLAY',
          overall_state: 'completed',
          target_slug: exitRecord.slug,
          purge_requested: true,
          idempotent_replay: true,
          steps: [],
        },
      },
      200,
    );
  };
  const pendingSubmit = await useGovernanceCenterStore
    .getState()
    .submitExitOrder(exitRecord.sharedLocks, flakyFetch);
  assert.equal(pendingSubmit, false);
  assert.equal(
    useGovernanceCenterStore.getState().exitPhase,
    'UNKNOWN_PENDING_VERIFY',
  );
  await useGovernanceCenterStore.getState().verifyPendingExitOrder(flakyFetch);
  assert.equal(useGovernanceCenterStore.getState().exitPhase, 'COMPLETED');
  assert.equal(
    useGovernanceCenterStore.getState().issuedExitCode,
    'EX-20261223-REPLAY',
  );
  assert.equal(replayUrl, '/api/store/v1/governance/exit/execute');
  assert.equal(replayMethod, 'POST');
  assert.equal(replayBody?.client_request_id, 'req-exit-003');

  // 4f. Entitlements subject verification lock: pending primary admin enterprise subject blocks activation
  useGovernanceCenterStore
    .getState()
    .setSelectedBillingEntityId('acct-ent-zhongmiao-02');
  assert.equal(
    useGovernanceCenterStore.getState().confirmActivateSelectedEntity(),
    false,
  );
  useGovernanceCenterStore
    .getState()
    .setSelectedBillingEntityId('acct-personal-verified-01');
  assert.equal(
    useGovernanceCenterStore.getState().confirmActivateSelectedEntity(),
    true,
  );
});

test('5. Version switch/pin only mutate local state after 2xx and surface escalation route', async () => {
  seedGovernanceSession();
  const listCalls: CapturedRequest[] = [];
  const listFetch = captureFetch(listCalls, (url) =>
    url.includes('?')
      ? jsonResponse(
          { error: { code: 'INVALID_REQUEST', message: '查询参数不合法。' } },
          422,
        )
      : jsonResponse({
      pin_disclaimers: ['Pinning only holds a version reference.'],
      items: [
        {
          slug: 'voc-opportunity-insight',
          asset_kind: 'workflow',
          name_zh: '客户之声新品机会洞察',
          name_en: 'Voice-of-Customer Opportunity Insight',
          pinned_version: 'v2.3.1',
          latest_release_version: 'v2.4.0',
          strategy: 'FOLLOW',
          active_plan_code: 'AP-20261217-7K9M',
          permission_escalation_detected: true,
          four_dim_diff: {
            permission_tier: { current: 'read_only', target: 'read_only', escalated: false },
            external_connections: { added_connectors: ['tiktok_shop'] },
            operating_scope: { expanded_dimensions: ['market'], narrowed_dimensions: [] },
            engine_interface_abi: { current_abi: '1.0', target_abi: '1.1', breaking: false },
          },
        },
        {
          slug: 'content-review',
          asset_kind: 'workflow',
          name_zh: '工业级内容审核',
          name_en: 'Industrial Content Review',
          pinned_version: 'v1.0.0',
          latest_release_version: 'v1.1.0',
          strategy: 'FOLLOW',
          active_plan_code: 'AP-20261217-7K9M',
          permission_escalation_detected: false,
          four_dim_diff: {
            permission_tier: { current: 'read_only', target: 'read_only', escalated: false },
            external_connections: { added_connectors: [] },
            operating_scope: { expanded_dimensions: [], narrowed_dimensions: [] },
            engine_interface_abi: { current_abi: '1.0', target_abi: '1.0', breaking: false },
          },
        },
      ],
      }),
  );
  await useGovernanceCenterStore.getState().loadVersions('zh', {
    fetchImpl: listFetch,
  });
  // Backend governance_versions_view rejects any query string -> must stay bare
  assert.equal(listCalls[0]?.url, '/api/store/v1/governance/versions');
  assert.equal(useGovernanceCenterStore.getState().versionsError, null);
  assert.equal(useGovernanceCenterStore.getState().versionRecords.length, 2);
  await useGovernanceCenterStore.getState().loadVersions('en', {
    fetchImpl: listFetch,
  });
  assert.equal(listCalls[1]?.url, '/api/store/v1/governance/versions');
  assert.equal(useGovernanceCenterStore.getState().versionsError, null);
  assert.equal(
    useGovernanceCenterStore.getState().versionRecords[0]?.diff
      .hasPrivilegeEscalation,
    true,
  );

  // Escalation 409 (real backend nested envelope) surfaces app-relative prefill route
  const escalationFetch = captureFetch([], () =>
    jsonResponse(
      {
        error: {
          code: 'REQUIRES_UPGRADE_ACCESS_PLAN',
          message:
            '检测到目标版本扩大了权限、外部连接器或 6 维经营范围，禁止静默切换，请重新签发升级接入计划。',
          permission_escalation_detected: true,
          upgrade_plan_prefill: {
            plan_kind: 'upgrade',
            supersedes_plan_code: 'AP-20261217-7K9M',
            selected_slugs: ['voc-opportunity-insight'],
            target_version: 'v2.4.0',
            target_route:
              '/store/access/?mode=upgrade&from=AP-20261217-7K9M&slug=voc-opportunity-insight',
          },
        },
        request_id: 'req-esc-1',
      },
      409,
    ),
  );
  const escalationRes = await useGovernanceCenterStore
    .getState()
    .switchVersion('voc-opportunity-insight', 'v2.4.0', 'FOLLOW', {
      fetchImpl: escalationFetch,
    });
  assert.equal(escalationRes.ok, false);
  assert.equal(escalationRes.errorCode, 'REQUIRES_UPGRADE_ACCESS_PLAN');
  assert.equal(
    escalationRes.upgradeRoute,
    '/access/?mode=upgrade&from=AP-20261217-7K9M&slug=voc-opportunity-insight&upgrade_to=v2.4.0',
  );
  assert.equal(
    escalationRes.upgradeRoute?.startsWith('/store'),
    false,
  );
  assert.equal(
    useGovernanceCenterStore.getState().versionUpgradeRoute,
    escalationRes.upgradeRoute,
  );
  assert.match(
    useGovernanceCenterStore.getState().versionActionError ?? '',
    /REQUIRES_UPGRADE_ACCESS_PLAN/,
  );
  assert.equal(
    useGovernanceCenterStore.getState().switchedVersionsBySlug[
      'voc-opportunity-insight'
    ],
    undefined,
  );

  // Compatible switch 2xx updates local state
  const switchCalls: CapturedRequest[] = [];
  const switchOkFetch = captureFetch(switchCalls, () =>
    jsonResponse({ version_binding: { slug: 'content-review', pinned_version: 'v1.1.0' } }, 200),
  );
  const switchRes = await useGovernanceCenterStore
    .getState()
    .switchVersion('content-review', 'v1.1.0', 'FOLLOW', {
      fetchImpl: switchOkFetch,
    });
  assert.equal(switchRes.ok, true);
  assert.equal(switchCalls[0]?.url, '/api/store/v1/governance/versions/switch');
  assert.equal(
    useGovernanceCenterStore.getState().switchedVersionsBySlug['content-review'],
    'v1.1.0',
  );
  assert.equal(
    useGovernanceCenterStore.getState().versionRecords.find(
      (r) => r.slug === 'content-review',
    )?.currentReleaseVersion,
    'v1.1.0',
  );

  // Pin 2xx records pinned slug; failure keeps pinned state unchanged
  const pinOkCalls: CapturedRequest[] = [];
  const pinOkFetch = captureFetch(pinOkCalls, () =>
    jsonResponse({ version_binding: { slug: 'content-review' } }, 200),
  );
  const pinRes = await useGovernanceCenterStore
    .getState()
    .togglePinVersion('content-review', { fetchImpl: pinOkFetch });
  assert.equal(pinRes.ok, true);
  assert.deepEqual(useGovernanceCenterStore.getState().pinnedSlugs, [
    'content-review',
  ]);
  const pinBody = pinOkCalls[0]?.body as Record<string, unknown>;
  assert.equal(pinBody.action, 'pin');
  assert.equal(pinBody.strategy, 'INDEPENDENT');

  const pinFailFetch = captureFetch([], () =>
    jsonResponse({ error: 'FORBIDDEN', message: '无权操作' }, 403),
  );
  const pinFailRes = await useGovernanceCenterStore
    .getState()
    .togglePinVersion('content-review', { fetchImpl: pinFailFetch });
  assert.equal(pinFailRes.ok, false);
  assert.deepEqual(useGovernanceCenterStore.getState().pinnedSlugs, [
    'content-review',
  ]);
  assert.match(
    useGovernanceCenterStore.getState().versionActionError ?? '',
    /FORBIDDEN/,
  );

  // 409 prefill route hydrates AccessPlan upgrade context (mode/from/upgrade_to)
  const prefill = parseAccessPlanUrlPrefill(
    new URL(escalationRes.upgradeRoute!, 'https://sage.local').searchParams,
  );
  assert.equal(prefill.slug, 'voc-opportunity-insight');
  assert.equal(prefill.upgradeTo, 'v2.4.0');
  assert.equal(prefill.planKind, 'upgrade');
  assert.equal(prefill.supersedesPlanCode, 'AP-20261217-7K9M');

  useGovernanceCenterStore.getState().selectAccessCandidate(
    prefill.slug!,
    prefill.upgradeTo,
    {
      planKind: prefill.planKind,
      supersedesPlanCode: prefill.supersedesPlanCode,
    },
  );
  resetGovernanceStoreGuardsForTest(() => 'req-access-upgrade-001');
  const upgradePlanCalls: CapturedRequest[] = [];
  const upgradePlanFetch = captureFetch(upgradePlanCalls, () =>
    jsonResponse(
      {
        access_plan: {
          plan_code: 'AP-20261223-UPGR',
          plan_kind: 'upgrade',
          plan_state: 'issued',
          receipt_overall_state: 'pending',
          issued_at: '2026-12-23T02:00:00Z',
          expires_at: '2026-12-24T02:00:00Z',
          launch_uri: 'sage://store/access-plan?code=AP-20261223-UPGR',
          latest_receipt: null,
          items: [
            {
              slug: 'voc-opportunity-insight',
              asset_kind: 'workflow',
              name_zh: '客户之声新品机会洞察',
              name_en: 'Voice-of-Customer Opportunity Insight',
              pinned_version: 'v2.4.0',
            },
          ],
        },
      },
      201,
    ),
  );
  const upgradePlan = await useGovernanceCenterStore
    .getState()
    .issueSignedAccessPlan('voc-opportunity-insight', prefill.upgradeTo, {
      fetchImpl: upgradePlanFetch,
    });
  assert.ok(upgradePlan);
  assert.equal(upgradePlan.planCode, 'AP-20261223-UPGR');
  const upgradeBody = upgradePlanCalls[0]?.body as Record<string, unknown>;
  assert.equal(upgradeBody.plan_kind, 'upgrade');
  assert.equal(upgradeBody.supersedes_plan_code, 'AP-20261217-7K9M');
  assert.equal(upgradeBody.client_request_id, 'req-access-upgrade-001');
  assert.equal('target_version' in upgradeBody, false);
});
