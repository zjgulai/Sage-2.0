import assert from 'node:assert/strict';
import test from 'node:test';

import {
  evaluateDualGateStatus,
  filterCatalogAssets,
  matchWave2ReserveSpec,
  resolveFullCatalogAsset,
  SYNTHETIC_CATALOG_ITEMS,
} from '../src/lib/catalog-data.ts';
import {
  countTaxonomyTotals,
  findBizDomainById,
  parseStrictBizDomainId,
  parseStrictOneToTen,
} from '../src/lib/taxonomy-data.ts';
import { useCompareDockStore } from '../src/stores/useCompareDockStore.ts';
import {
  parseGapUrlPrefill,
  resetGapMutationGuardForTest,
  useGapFeedbackStore,
} from '../src/stores/useGapFeedbackStore.ts';
import {
  parseAndSanitizeDiscoverSearch,
  useSourcingFunnelStore,
} from '../src/stores/useSourcingFunnelStore.ts';
import {
  evaluateSeparationOfDuties,
  validateFinalDecisionAction,
} from '../src-internal/lib/review-sod.ts';
import { INITIAL_INTERNAL_REVIEW_RECORDS } from './review-fixtures.ts';

test('1. biz_domain=1 vs biz_domain=10 exact parsing without prefix collision & malformed inputs', () => {
  const totals = countTaxonomyTotals();
  assert.equal(totals.domains, 10);
  assert.equal(totals.subdomains, 52);
  assert.equal(totals.tasks, 117);

  const prefill1 = parseGapUrlPrefill('?biz_domain=1&asset_kind=workflow&q=新品冷启动');
  const prefill10 = parseGapUrlPrefill('?biz_domain=10&asset_kind=extension_package&q=EPR');

  assert.equal(prefill1.bizDomainId, 1);
  assert.equal(findBizDomainById(prefill1.bizDomainId)?.labelZh, '新市场进入');

  assert.equal(prefill10.bizDomainId, 10);
  assert.equal(findBizDomainById(prefill10.bizDomainId)?.labelZh, '出海准备与政策');
  assert.notEqual(prefill1.bizDomainId, prefill10.bizDomainId);

  // Malformed negative cases must never return NaN or truncate "10px"/"7abc"
  const malformedInputs = [
    '',
    '0',
    '11',
    '-3',
    '5.5',
    '7abc',
    '1. 新市场进入',
    '10. 出海准备与政策',
    'NaN',
    'Infinity',
  ];
  for (const bad of malformedInputs) {
    assert.equal(
      parseStrictBizDomainId(bad),
      null,
      `Expected null for malformed domain input "${bad}"`,
    );
    assert.equal(
      parseStrictOneToTen(bad, 5),
      5,
      `Expected fallback 5 for malformed 1..10 score "${bad}"`,
    );
  }
});

test('2. Real ASIN B09X123456 & secret sk-live-123456789 trigger interception and pass after one-click redaction', () => {
  resetGapMutationGuardForTest();
  const store = useGapFeedbackStore.getState();
  store.startNewDraft();
  store.setTriageRoute('unsupplied');
  store.setBizDomainId(10);
  store.setAssetKind('workflow');
  store.setRedactionConfirmed(true);

  const rawAsin = `B0${'9X123456'}`;
  const rawKey = `sk-live-${'123456789'}`;
  store.setScenarioTitle(`请核查商品 ${rawAsin} 的欧盟包装标识`);
  store.setExpectedOutcome(
    `测试商品 ${rawAsin} 使用接口密钥 ${rawKey} 与联系邮箱 ops@brand.example.com 导出报告`,
  );
  store.setProductInput(rawAsin);

  // Sensitive hits must lock and block payload generation
  const blockedState = useGapFeedbackStore.getState();
  assert.ok(blockedState.hits.length >= 3, 'Expected ASIN, key, and email hits');
  const blockedPayload = blockedState.buildSubmissionPayload();
  assert.equal(blockedPayload, null);
  assert.equal(useGapFeedbackStore.getState().validationError, 'SANITIZATION_REQUIRED');

  // One-click redaction replaces tokens with Chinese localized placeholders & cleans 6D product scope
  useGapFeedbackStore.getState().applyOneClickRedaction('zh');
  const cleanedState = useGapFeedbackStore.getState();
  assert.equal(cleanedState.hits.length, 0);
  assert.ok(!cleanedState.scenarioTitle.includes(rawAsin));
  assert.ok(!cleanedState.expectedOutcome.includes(rawAsin));
  assert.ok(!cleanedState.expectedOutcome.includes(rawKey));
  assert.ok(cleanedState.expectedOutcome.includes('[商品标识已脱敏]'));
  assert.ok(cleanedState.expectedOutcome.includes('[密钥已脱敏]'));
  assert.ok(cleanedState.expectedOutcome.includes('[联系方式已脱敏]'));

  const validPayload = cleanedState.buildSubmissionPayload();
  assert.ok(validPayload !== null, 'Expected valid submission payload after redaction');
  assert.equal(validPayload.attach_enterprise_data, false);
  assert.equal(validPayload.gap_route, 'unsupplied');
  assert.equal(validPayload.biz_domain_id, 10);
  assert.deepEqual(validPayload.operating_scope.product, ['SYN_REDACTED_PRODUCT']);
});

test('3. CON-01 guard blocks mixing composition bundles with atomic workflows and enforces max 4 items', () => {
  useCompareDockStore.getState().clearAll();

  // Select 1st atomic workflow
  useCompareDockStore.getState().toggleItem({
    slug: 'content-review',
    nameZh: '工业级内容审核',
    nameEn: 'Industrial-Grade Content Review',
    assetKind: 'workflow',
    layerGroup: 'atomic_asset',
  });
  assert.equal(useCompareDockStore.getState().items.length, 1);
  assert.equal(useCompareDockStore.getState().rejectionNotice, null);

  // Attempt to mix Wave 2 composition bundle into compare dock -> rejected by CON-01
  useCompareDockStore.getState().toggleItem({
    slug: 'bundle-new-product-launch',
    nameZh: '新品上市组合包',
    nameEn: 'New Product Launch Bundle',
    assetKind: 'bundle',
    layerGroup: 'solution_bundle',
  });
  assert.equal(useCompareDockStore.getState().items.length, 1);
  assert.equal(
    useCompareDockStore.getState().rejectionNotice?.code,
    'CON_01_CROSS_LAYER_FORBIDDEN',
  );

  // Fill up to 4 atomic assets, then 5th atomic asset returns MAX_4_REACHED
  for (const slug of [
    'user-sentiment-analysis',
    'voc-opportunity-insight',
    'ad-diagnosis',
  ]) {
    useCompareDockStore.getState().toggleItem({
      slug,
      nameZh: slug,
      nameEn: slug,
      assetKind: 'workflow',
      layerGroup: 'atomic_asset',
    });
  }
  assert.equal(useCompareDockStore.getState().items.length, 4);

  useCompareDockStore.getState().toggleItem({
    slug: 'data-collect',
    nameZh: '公开市场数据采集',
    nameEn: 'Public Market Data Collection',
    assetKind: 'workflow',
    layerGroup: 'atomic_asset',
  });
  assert.equal(useCompareDockStore.getState().items.length, 4);
  assert.equal(
    useCompareDockStore.getState().rejectionNotice?.code,
    'MAX_4_REACHED',
  );
  useCompareDockStore.getState().clearAll();
});

test('4. unconnected and missing_input triage routes strictly block gap payload generation & network calls', async () => {
  resetGapMutationGuardForTest();
  const store = useGapFeedbackStore.getState();
  store.startNewDraft();
  store.setScenarioTitle('多站点退货原因公开评价周报汇总');
  store.setExpectedOutcome('希望基于公开退货评价汇总尺码偏大与包装破损占比并输出改良建议。');
  store.setRedactionConfirmed(true);

  let networkCalls = 0;
  const spyFetch: typeof fetch = async () => {
    networkCalls += 1;
    return new Response(JSON.stringify({}), { status: 201 });
  };

  useGapFeedbackStore.getState().setTriageRoute('unconnected');
  assert.equal(useGapFeedbackStore.getState().buildSubmissionPayload(), null);
  await useGapFeedbackStore.getState().submitFeedback(spyFetch);
  assert.equal(networkCalls, 0);

  useGapFeedbackStore.getState().setTriageRoute('missing_input');
  assert.equal(useGapFeedbackStore.getState().buildSubmissionPayload(), null);
  await useGapFeedbackStore.getState().submitFeedback(spyFetch);
  assert.equal(networkCalls, 0);
});

test('5. Internal store-official Separation of Duties (SoD) blocks self-verify and self-publish when user_id matches', () => {
  const pendingRec = INITIAL_INTERNAL_REVIEW_RECORDS[1]!; // submittedById: staff_producer_lin, verifiedById: null
  const verifiedRec = INITIAL_INTERNAL_REVIEW_RECORDS[0]!; // submittedById: staff_producer_lin, verifiedById: staff_verifier_chen

  // Producer attempting self-verification -> blocked
  const selfVerifySod = evaluateSeparationOfDuties('staff_producer_lin', pendingRec);
  assert.equal(selfVerifySod.canVerify, false);
  assert.equal(selfVerifySod.verifyBlockedCode, 'SOD_SELF_VERIFY_FORBIDDEN');
  assert.equal(selfVerifySod.canDecide, false);
  assert.equal(
    selfVerifySod.decideBlockedCode,
    'AWAITING_INDEPENDENT_VERIFICATION',
  );

  // Independent verifier (different user_id) -> allowed to verify, still blocked from deciding before sign-off
  const indepVerifySod = evaluateSeparationOfDuties('staff_verifier_chen', pendingRec);
  assert.equal(indepVerifySod.canVerify, true);
  assert.equal(indepVerifySod.verifyBlockedCode, null);

  // On verified record: neither Producer nor Verifier can act as Publisher!
  const producerPublishSod = evaluateSeparationOfDuties(
    'staff_producer_lin',
    verifiedRec,
  );
  assert.equal(producerPublishSod.canDecide, false);
  assert.equal(
    producerPublishSod.decideBlockedCode,
    'SOD_SELF_PUBLISH_FORBIDDEN',
  );

  const verifierPublishSod = evaluateSeparationOfDuties(
    'staff_verifier_chen',
    verifiedRec,
  );
  assert.equal(verifierPublishSod.canDecide, false);
  assert.equal(
    verifierPublishSod.decideBlockedCode,
    'SOD_SELF_PUBLISH_FORBIDDEN',
  );

  // Third distinct staff user (staff_publisher_zhou) -> allowed to decide!
  const publisherSod = evaluateSeparationOfDuties(
    'staff_publisher_zhou',
    verifiedRec,
  );
  assert.equal(publisherSod.canDecide, true);
  assert.equal(
    validateFinalDecisionAction('staff_publisher_zhou', verifiedRec, 'publish', '')
      .allowed,
    true,
  );

  // Mandatory archival boundary_reason check for not_undertaken
  const missingBoundary = validateFinalDecisionAction(
    'staff_publisher_zhou',
    verifiedRec,
    'not_undertaken',
    '太短',
  );
  assert.equal(missingBoundary.allowed, false);
  assert.equal(missingBoundary.errorCode, 'BOUNDARY_REASON_REQUIRED');

  const validBoundary = validateFinalDecisionAction(
    'staff_publisher_zhou',
    verifiedRec,
    'not_undertaken',
    '涉及外部电商店铺高危写穿透操作，超出只读安全红线，归档不予承接。',
  );
  assert.equal(validBoundary.allowed, true);
});

test('6. Discover dual-gate anti-false-green, URL whitelist sanitization, pagination reset, alias & 0-result catch', () => {
  // Dual-gate: NEVER green when runtime_gate_state is preparing / degraded_sample_only / unknown
  const gatePreparing = evaluateDualGateStatus('runnable', 'preparing', 1);
  assert.equal(gatePreparing.isLiveRunnable, false);
  assert.notEqual(gatePreparing.badgeTone, 'success');

  const gateDegraded = evaluateDualGateStatus('runnable', 'degraded_sample_only', 1);
  assert.equal(gateDegraded.isLiveRunnable, false);
  assert.notEqual(gateDegraded.badgeTone, 'success');

  const gateUnknown = evaluateDualGateStatus('runnable', 'unknown', 1);
  assert.equal(gateUnknown.isLiveRunnable, false);
  assert.notEqual(gateUnknown.badgeTone, 'success');

  const gateRunnable = evaluateDualGateStatus('runnable', 'runnable', 1);
  assert.equal(gateRunnable.isLiveRunnable, true);
  assert.equal(gateRunnable.badgeTone, 'success');

  // Whitelist URL parsing for SourcingContextBanner
  const validUrl = parseAndSanitizeDiscoverSearch(
    '?matter_ref=M-204&match_tags=主图,合规,退货,第四项被截断&secret_token=xyz',
  );
  assert.equal(validUrl.matterRef, 'M-204');
  assert.deepEqual(validUrl.matchTags, ['主图', '合规', '退货']);
  assert.equal(validUrl.didSanitize, true);
  assert.ok(!validUrl.cleanedSearch.includes('secret_token'));

  const xssMatter = parseAndSanitizeDiscoverSearch(
    '?matter_ref=%3Cscript%3Ealert(1)%3C/script%3E',
  );
  assert.equal(xssMatter.matterRef, null);
  assert.equal(xssMatter.didSanitize, true);

  const asinMatter = parseAndSanitizeDiscoverSearch(
    `?matter=B0${'8N5WRWNW'}`,
  );
  assert.equal(asinMatter.matterRef, null);

  // Pagination reset on any filter/search mutation
  useSourcingFunnelStore.getState().resetFilters();
  useSourcingFunnelStore.getState().setPage(3);
  assert.equal(useSourcingFunnelStore.getState().page, 3);
  useSourcingFunnelStore.getState().setQuery('EPR');
  assert.equal(useSourcingFunnelStore.getState().page, 1);

  // 0-result search intelligent Wave 2 catch for "EPR" & "专利" + legacy alias resolution
  const eprHits = filterCatalogAssets(SYNTHETIC_CATALOG_ITEMS, {
    query: 'EPR',
    matchTags: [],
    selectedPlatforms: [],
    selectedSupplyStates: [],
    selectedActionTiers: [],
    selectedProblemFamilyId: null,
    selectedBizDomainId: null,
    selectedTaskKeyword: null,
    selectedAssetKinds: [],
  });
  assert.equal(eprHits.filter((i) => i.wave === 1).length, 0);
  assert.equal(matchWave2ReserveSpec('EPR').id, 'reserve-epr-packaging');
  assert.equal(matchWave2ReserveSpec('外观专利').id, 'reserve-patent-screening');

  assert.equal(
    resolveFullCatalogAsset('industrial-content-audit').slug,
    'content-review',
  );
});
