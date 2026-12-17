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
import {
  resetGovernanceStoreGuardsForTest,
  useGovernanceCenterStore,
} from '../src/stores/useGovernanceCenterStore.ts';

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

test('2. AccessReceipt partial success with retained safe components locks overallState to partial_blocked & zero credentials', () => {
  // Empty / unreceived host receipt -> 'unknown' (Store never self-signs 'succeeded')
  const emptyAgg = aggregateHostAccessReceipt([], true);
  assert.equal(emptyAgg.overallState, 'unknown');
  assert.equal(emptyAgg.canDispatchFullSolution, false);

  // Issuing signed plan produces zero-credential URI & envelope without self-signing host receipt
  const issued = useGovernanceCenterStore
    .getState()
    .issueSignedAccessPlan('voc-opportunity-insight', 'v2.3.1');
  assert.ok(issued.launchUri.startsWith('sage://store/access-plan?code=AP-'));
  assert.equal(assertZeroCredentialArtifact(issued.launchUri), true);
  assert.equal(assertZeroCredentialArtifact(issued.offlineEnvelopeJson), true);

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

test('4. Exit matrix blocks submission on #WO-108 shared dependency force-detach or empty handover_assignee, plus billing subject lock', async () => {
  resetGovernanceStoreGuardsForTest();
  const exitRecord = SYNTHETIC_EXIT_RECORDS[0]!; // locked by #WO-108

  // 4a. Attempting to force-detach a component locked by #WO-108 -> blocked
  const lockBlocked = evaluateExitSubmissionGuard({
    slug: exitRecord.slug,
    selectedSteps: ['revoke_delegation', 'unmount_workspace_refs'],
    sharedLocks: exitRecord.sharedLocks,
    forceDetachComponentSlugs: ['platform-general-compliance-pack'],
    handoverAssignee: '林远',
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
  assert.equal(emptyAssigneeBlocked.allowed, false);
  assert.equal(emptyAssigneeBlocked.errorCode, 'HANDOVER_ASSIGNEE_REQUIRED');

  const store = useGovernanceCenterStore.getState();
  store.setSelectedExitSlug(exitRecord.slug);
  store.setHandoverAssignee('');
  const storeBlocked = await useGovernanceCenterStore
    .getState()
    .submitExitOrder(exitRecord.sharedLocks);
  assert.equal(storeBlocked, false);
  assert.ok(useGovernanceCenterStore.getState().exitValidationError);

  // 4c. Valid handover_assignee + #WO-108 retained safely -> allowed & idempotent submit succeeds
  useGovernanceCenterStore
    .getState()
    .setHandoverAssignee('林远 · 合规与选品主责');
  const storeAllowed = await useGovernanceCenterStore
    .getState()
    .submitExitOrder(exitRecord.sharedLocks);
  assert.equal(storeAllowed, true);
  assert.equal(useGovernanceCenterStore.getState().exitPhase, 'COMPLETED');
  assert.ok(
    useGovernanceCenterStore.getState().issuedExitCode?.startsWith('EX-'),
  );

  // 4d. Entitlements subject verification lock: pending primary admin enterprise subject blocks activation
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
