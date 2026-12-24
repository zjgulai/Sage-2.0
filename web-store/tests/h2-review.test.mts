import assert from 'node:assert/strict';
import fs from 'node:fs';
import test from 'node:test';

import { StoreApiError } from '../src/lib/api-client.ts';
import {
  applyGateDraftStatuses,
  buildVerifyGatesChecklist,
  describeInternalApiError,
  fetchInternalReviews,
  HARD_GATE_METADATA,
  mapInternalReviewEnvelope,
  mapInternalReviewRecord,
  mapInternalReviewsResponse,
  submitInternalDecision,
  submitInternalVerify,
} from '../src-internal/lib/review-api-mapper.ts';
import {
  areAllFiveHardGatesPassed,
  evaluateSeparationOfDuties,
  validateFinalDecisionAction,
} from '../src-internal/lib/review-sod.ts';
import { INITIAL_INTERNAL_REVIEW_RECORDS } from './review-fixtures.ts';

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function canonicalGateKeys(): string[] {
  return HARD_GATE_METADATA.map((meta) => meta.key);
}

test('1. Mapper maps full snake_case backend review payload to OfficialReviewRecordDto', () => {
  const keys = canonicalGateKeys();
  const raw = {
    id: 'uuid-1',
    review_number: 'ORV-20261224-0001',
    candidate_slug: 'content-review',
    candidate_name: '工业级内容审核候选包',
    asset_kind: 'workflow',
    versions: {
      capability_standard_version: '1.2.0',
      solution_release_version: '1.3.1',
      engine_interface_version: 'mcp-review-v1',
    },
    capability_standard_version: '1.2.0',
    solution_release_version: '1.3.1',
    engine_interface_version: 'mcp-review-v1',
    price_placeholder_cleared: true,
    submitted_by_id: 101,
    submitted_by_name: '制作员工甲',
    verified_by_id: '202',
    verified_by_name: '独验员工乙',
    decided_by_id: null,
    decided_by_name: null,
    verdict: 'verified_ready',
    verdict_reason: '',
    decision_reason: '',
    boundary_reason: '',
    gates_checklist: {
      [keys[0]!]: {
        label: 'gate1',
        passed: true,
        status: 'passed',
        evidence: '许可证合规',
      },
      [keys[1]!]: { status: 'passed', evidence: '剥离扫描通过' },
      [keys[2]!]: { passed: true, status: 'passed', evidence: '合成基准通过' },
      [keys[3]!]: { passed: false, status: 'failed', evidence: '盲测未通过' },
      [keys[4]!]: { passed: false, status: 'pending', evidence: '待复核' },
    },
  };

  const mapped = mapInternalReviewRecord(raw);
  assert.equal(mapped.reviewNumber, 'ORV-20261224-0001');
  assert.equal(mapped.candidateSlug, 'content-review');
  assert.equal(mapped.candidateName, '工业级内容审核候选包');
  assert.equal(mapped.assetKind, 'workflow');
  assert.equal(mapped.capabilityStandardVersion, '1.2.0');
  assert.equal(mapped.solutionReleaseVersion, '1.3.1');
  assert.equal(mapped.engineInterfaceVersion, 'mcp-review-v1');
  assert.equal(mapped.pricePlaceholderCleared, true);
  assert.equal(mapped.submittedById, '101');
  assert.equal(mapped.submittedByName, '制作员工甲');
  assert.equal(mapped.verifiedById, '202');
  assert.equal(mapped.verifiedByName, '独验员工乙');
  assert.equal(mapped.decidedById, null);
  assert.equal(mapped.decidedByName, null);
  assert.equal(mapped.state, 'verified_ready');
  assert.equal(mapped.gates[keys[0] as keyof typeof mapped.gates].status, 'passed');
  assert.equal(mapped.gates[keys[0] as keyof typeof mapped.gates].title, HARD_GATE_METADATA[0]!.title);
  assert.equal(mapped.gates[keys[0] as keyof typeof mapped.gates].description, HARD_GATE_METADATA[0]!.description);
  assert.equal(mapped.gates[keys[0] as keyof typeof mapped.gates].evidence, '许可证合规');
  assert.equal(mapped.gates[keys[3] as keyof typeof mapped.gates].status, 'failed');
  assert.equal(mapped.gates[keys[4] as keyof typeof mapped.gates].status, 'pending');
});

test('2. Mapper accepts backend gate aliases and conservatively fills missing gates/price', () => {
  const keys = canonicalGateKeys();
  const raw = {
    review_number: 'ORV-20261224-0002',
    candidate_slug: 'voc-opportunity-insight',
    asset_kind: 'workflow',
    versions: {
      capability_standard_version: '1.3.0',
      solution_release_version: '1.4.0-rc1',
      engine_interface_version: 'mcp-voc-insight-v1',
    },
    submitted_by_id: '301',
    submitted_by_name: '制作员工丙',
    verdict: 'pending_verification',
    gates_checklist: {
      gate_1_license_and_clean_room: { passed: true, status: 'passed', evidence: 'alias-g1' },
      brand_and_asin_redaction: { status: 'passed', evidence: 'alias-g2' },
      gate_3: { status: 'passed', evidence: 'alias-g3' },
    },
  };

  const mapped = mapInternalReviewRecord(raw);
  assert.equal(mapped.candidateName, 'voc-opportunity-insight');
  assert.equal(mapped.capabilityStandardVersion, '1.3.0');
  assert.equal(mapped.solutionReleaseVersion, '1.4.0-rc1');
  assert.equal(mapped.engineInterfaceVersion, 'mcp-voc-insight-v1');
  assert.equal(mapped.pricePlaceholderCleared, false);
  assert.equal(mapped.verifiedById, null);
  assert.equal(mapped.decidedById, null);
  assert.equal(mapped.gates[keys[0] as keyof typeof mapped.gates].status, 'passed');
  assert.equal(mapped.gates[keys[0] as keyof typeof mapped.gates].evidence, 'alias-g1');
  assert.equal(mapped.gates[keys[1] as keyof typeof mapped.gates].status, 'passed');
  assert.equal(mapped.gates[keys[2] as keyof typeof mapped.gates].status, 'passed');
  assert.equal(mapped.gates[keys[3] as keyof typeof mapped.gates].status, 'pending');
  assert.equal(mapped.gates[keys[4] as keyof typeof mapped.gates].status, 'pending');
  assert.equal(mapped.gates[keys[4] as keyof typeof mapped.gates].evidence, '');

  // Completely missing gates_checklist must not crash; all default pending.
  const sparse = mapInternalReviewRecord({ review_number: 'ORV-EMPTY' });
  for (const meta of HARD_GATE_METADATA) {
    assert.equal(sparse.gates[meta.key].status, 'pending');
  }
  assert.equal(sparse.pricePlaceholderCleared, false);
  assert.equal(sparse.state, 'pending_verification');
});

test('3. Mapper handles empty items and staff identity extraction without crashing', () => {
  const empty = mapInternalReviewsResponse({
    items: [],
    current_staff_user_id: '9001',
    current_staff_display_name: '审核员工丁',
    offset: 0,
    next_offset: null,
  });
  assert.equal(empty.items.length, 0);
  assert.deepEqual(empty.currentStaff, {
    userId: '9001',
    displayName: '审核员工丁',
  });

  const fallbackName = mapInternalReviewsResponse({
    items: [],
    current_staff_user_id: 42,
  });
  assert.deepEqual(fallbackName.currentStaff, {
    userId: '42',
    displayName: '42',
  });

  const noStaff = mapInternalReviewsResponse(null);
  assert.equal(noStaff.items.length, 0);
  assert.equal(noStaff.currentStaff, null);
});

test('4. Response envelope fail-closed when server omits review', () => {
  assert.throws(
    () => mapInternalReviewEnvelope(null),
    (error: unknown) =>
      error instanceof StoreApiError &&
      error.code === 'INVALID_SERVER_RESPONSE',
  );
  assert.throws(
    () => mapInternalReviewEnvelope({ ok: true }),
    (error: unknown) =>
      error instanceof StoreApiError &&
      error.code === 'INVALID_SERVER_RESPONSE',
  );
});

test('5. Gate draft statuses stay local until submitted and payload preserves server evidence', () => {
  const baseRecord = INITIAL_INTERNAL_REVIEW_RECORDS[1]!;
  const keys = canonicalGateKeys();
  const draft = { [keys[0] as (typeof baseRecord.gates extends Record<infer K, unknown> ? K : never)]: 'passed' as const };
  const effective = applyGateDraftStatuses(baseRecord.gates, draft);
  assert.equal(effective[keys[0] as keyof typeof effective].status, 'passed');
  // Original server record must not be mutated.
  assert.equal(baseRecord.gates[keys[0] as keyof typeof baseRecord.gates].status, 'pending');

  const payload = buildVerifyGatesChecklist(baseRecord.gates, draft);
  assert.equal(Object.keys(payload).length, 5);
  assert.equal(payload[keys[0]!]!.status, 'passed');
  assert.equal(payload[keys[1]!]!.status, baseRecord.gates[keys[1] as keyof typeof baseRecord.gates].status);
  assert.equal(payload[keys[0]!]!.evidence, baseRecord.gates[keys[0] as keyof typeof baseRecord.gates].evidence);
});

test('6. Separation of Duties and final decision validation remain strict', () => {
  const pendingRec = INITIAL_INTERNAL_REVIEW_RECORDS[1]!;
  const verifiedRec = INITIAL_INTERNAL_REVIEW_RECORDS[0]!;

  assert.equal(areAllFiveHardGatesPassed(verifiedRec.gates), true);
  assert.equal(areAllFiveHardGatesPassed(pendingRec.gates), false);

  const selfVerify = evaluateSeparationOfDuties('staff_producer_lin', pendingRec);
  assert.equal(selfVerify.canVerify, false);
  assert.equal(selfVerify.verifyBlockedCode, 'SOD_SELF_VERIFY_FORBIDDEN');
  assert.equal(selfVerify.canDecide, false);
  assert.equal(selfVerify.decideBlockedCode, 'AWAITING_INDEPENDENT_VERIFICATION');

  const unauthenticated = evaluateSeparationOfDuties(null, pendingRec);
  assert.equal(unauthenticated.canVerify, false);
  assert.equal(unauthenticated.verifyBlockedCode, 'UNAUTHENTICATED_STAFF');

  const indepVerify = evaluateSeparationOfDuties('staff_verifier_chen', pendingRec);
  assert.equal(indepVerify.canVerify, true);
  assert.equal(indepVerify.verifyBlockedCode, null);

  assert.equal(
    evaluateSeparationOfDuties('staff_producer_lin', verifiedRec).decideBlockedCode,
    'SOD_SELF_PUBLISH_FORBIDDEN',
  );
  assert.equal(
    evaluateSeparationOfDuties('staff_verifier_chen', verifiedRec).decideBlockedCode,
    'SOD_SELF_PUBLISH_FORBIDDEN',
  );

  const publisherSod = evaluateSeparationOfDuties('staff_publisher_zhou', verifiedRec);
  assert.equal(publisherSod.canDecide, true);
  assert.equal(
    validateFinalDecisionAction('staff_publisher_zhou', verifiedRec, 'publish', '').allowed,
    true,
  );

  // Placeholder price (false) blocks publish conservatively.
  const publishWithPlaceholder = validateFinalDecisionAction(
    'staff_publisher_zhou',
    { ...verifiedRec, pricePlaceholderCleared: false },
    'publish',
    '',
  );
  assert.equal(publishWithPlaceholder.allowed, false);
  assert.equal(publishWithPlaceholder.errorCode, 'PRICE_PLACEHOLDER_NOT_CLEARED');

  const missingBoundary = validateFinalDecisionAction(
    'staff_publisher_zhou',
    verifiedRec,
    'not_undertaken',
    '太短',
  );
  assert.equal(missingBoundary.allowed, false);
  assert.equal(missingBoundary.errorCode, 'BOUNDARY_REASON_REQUIRED');
});

test('7. API fail-closed: verify/decide reject non-2xx and missing review; 2xx maps real server review', async () => {
  const calls: { url: string; method: string; body: unknown }[] = [];
  const serverReview = {
    review_number: 'ORV-20261224-0100',
    candidate_slug: 'content-review',
    candidate_name: '服务端返回候选包',
    asset_kind: 'workflow',
    capability_standard_version: '1.2.0',
    solution_release_version: '1.3.1',
    engine_interface_version: 'mcp-review-v1',
    price_placeholder_cleared: true,
    submitted_by_id: '11',
    submitted_by_name: '服务制作人',
    verified_by_id: '22',
    verified_by_name: '服务独验人',
    decided_by_id: '33',
    decided_by_name: '服务终裁人',
    verdict: 'publish',
    decision_reason: '准入通过',
    boundary_reason: '',
    gates_checklist: Object.fromEntries(
      canonicalGateKeys().map((key) => [
        key,
        { status: 'passed', evidence: `server-evidence-${key}` },
      ]),
    ),
  };

  const makeFetch = (
    handler: (url: string, init: RequestInit) => Response,
  ): typeof fetch =>
    async (input, init) => {
      const url = typeof input === 'string' ? input : input instanceof URL ? input.toString() : input.url;
      const method = init?.method ?? 'GET';
      let body: unknown = init?.body;
      if (typeof body === 'string') {
        body = JSON.parse(body);
      }
      calls.push({ url, method, body });
      if (url === '/api/auth/session') {
        return jsonResponse({
          authenticated: true,
          csrf_token: 'test-csrf-token',
          accounts: [],
        });
      }
      return handler(url, init ?? {});
    };

  // GET list maps real response.
  const listMapped = await fetchInternalReviews({
    fetchImpl: makeFetch(() =>
      jsonResponse({
        items: [serverReview],
        current_staff_user_id: '22',
        current_staff_display_name: '服务独验人',
        offset: 0,
        next_offset: null,
      }),
    ),
  });
  assert.equal(listMapped.items.length, 1);
  assert.equal(listMapped.items[0]!.reviewNumber, 'ORV-20261224-0100');
  assert.equal(listMapped.items[0]!.state, 'publish');
  assert.equal(listMapped.currentStaff?.userId, '22');

  // Verify non-2xx (409 SoD) must reject and return no review.
  await assert.rejects(
    () =>
      submitInternalVerify('ORV-20261224-0100', {}, {
        fetchImpl: makeFetch(() =>
          jsonResponse(
            {
              error: {
                code: 'SEPARATION_OF_DUTIES_VIOLATION',
                message: '三权分离互斥冲突：制作提交人不得自行担任独立验收人。',
              },
            },
            409,
          ),
        ),
      }),
    (error: unknown) =>
      error instanceof StoreApiError &&
      error.status === 409 &&
      error.code === 'SEPARATION_OF_DUTIES_VIOLATION',
  );

  // Verify 2xx without review must fail closed.
  await assert.rejects(
    () =>
      submitInternalVerify('ORV-20261224-0100', {}, {
        fetchImpl: makeFetch(() => jsonResponse({ ok: true }, 200)),
      }),
    (error: unknown) =>
      error instanceof StoreApiError &&
      error.code === 'INVALID_SERVER_RESPONSE',
  );

  // Verify 2xx with real review maps server response.
  const verified = await submitInternalVerify(
    'ORV-20261224-0100',
    { gate_x: { status: 'passed', evidence: 'masked' } },
    {
      fetchImpl: makeFetch((url, init) => {
        assert.ok(url.endsWith('/ORV-20261224-0100/verify'));
        assert.equal(init.method, 'POST');
        return jsonResponse({ review: { ...serverReview, verdict: 'verified_ready' } }, 200);
      }),
    },
  );
  assert.equal(verified.state, 'verified_ready');
  assert.equal(verified.verifiedByName, '服务独验人');

  // Decide non-2xx (422) rejects; 2xx returns mapped server review and request carries decision fields.
  await assert.rejects(
    () =>
      submitInternalDecision(
        'ORV-20261224-0100',
        { verdict: 'publish', decision_reason: '', boundary_reason: '' },
        {
          fetchImpl: makeFetch(() =>
            jsonResponse(
              {
                error: {
                  code: 'ADMISSION_GATE_INCOMPLETE',
                  message: '五道准入硬门尚未全部核验通过，禁止签发上架。',
                },
              },
              422,
            ),
          ),
        },
      ),
    (error: unknown) =>
      error instanceof StoreApiError &&
      error.status === 422 &&
      error.code === 'ADMISSION_GATE_INCOMPLETE',
  );

  const decided = await submitInternalDecision(
    'ORV-20261224-0100',
    {
      verdict: 'publish',
      decision_reason: '五道硬门全过且正式定价已核定，准予发布',
      boundary_reason: '',
    },
    {
      fetchImpl: makeFetch((url, init) => {
        assert.ok(url.endsWith('/ORV-20261224-0100/decide'));
        assert.equal(init.method, 'POST');
        return jsonResponse({ review: serverReview }, 200);
      }),
    },
  );
  assert.equal(decided.state, 'publish');
  assert.equal(decided.decidedById, '33');
  assert.equal(decided.decidedByName, '服务终裁人');

  const decideCall = calls.filter((c) => c.url.endsWith('/decide')).at(-1);
  assert.deepEqual(decideCall?.body, {
    verdict: 'publish',
    decision_reason: '五道硬门全过且正式定价已核定，准予发布',
    boundary_reason: '',
  });

  const message = describeInternalApiError(
    new StoreApiError({
      status: 409,
      code: 'GATE_PRICING_PLACEHOLDER_BLOCKED',
      message: '关联工作流仍处于占位价',
    }),
    '终裁提交失败',
  );
  assert.ok(message.includes('关联工作流仍处于占位价'));
  assert.ok(message.includes('GATE_PRICING_PLACEHOLDER_BLOCKED'));
});

test('8. Production source/component/verify-script guards: zero fake staff names and fail-closed wiring', () => {
  const deskSource = fs.readFileSync(
    new URL('../src-internal/components/OfficialReviewDesk.tsx', import.meta.url),
    'utf8',
  );
  const sodSource = fs.readFileSync(
    new URL('../src-internal/lib/review-sod.ts', import.meta.url),
    'utf8',
  );
  const mapperSource = fs.readFileSync(
    new URL('../src-internal/lib/review-api-mapper.ts', import.meta.url),
    'utf8',
  );
  const verifyScriptSource = fs.readFileSync(
    new URL('../scripts/verify-m3-build.mjs', import.meta.url),
    'utf8',
  );

  const forbiddenInProduction = [
    'DEMO_STAFF_ACTORS',
    '林工',
    '陈审',
    '周签',
    'staff_producer_lin',
    'staff_verifier_chen',
    'staff_publisher_zhou',
    'INITIAL_INTERNAL_REVIEW_RECORDS',
    'Offline static mode',
  ];
  for (const token of forbiddenInProduction) {
    assert.ok(!deskSource.includes(token), `OfficialReviewDesk must not contain ${token}`);
    assert.ok(!mapperSource.includes(token), `review-api-mapper must not contain ${token}`);
  }
  for (const token of [
    'DEMO_STAFF_ACTORS',
    '林工',
    '陈审',
    '周签',
    'staff_producer_lin',
    'staff_verifier_chen',
    'staff_publisher_zhou',
    'INITIAL_INTERNAL_REVIEW_RECORDS',
  ]) {
    assert.ok(!sodSource.includes(token), `review-sod must not contain ${token}`);
  }

  // Initial records empty and currentStaff null; no records[0]! crash.
  assert.ok(deskSource.includes('useState<readonly OfficialReviewRecordDto[]>([])'));
  assert.ok(deskSource.includes('useState<InternalStaffIdentity | null>(null)'));
  assert.ok(!deskSource.includes('records[0]!'));
  assert.ok(!deskSource.includes('当前登录员工角色切换'));
  assert.ok(deskSource.includes('fetchInternalReviews'));
  assert.ok(deskSource.includes('submitInternalVerify'));
  assert.ok(deskSource.includes('submitInternalDecision'));
  assert.ok(deskSource.includes('setLoadError'));
  assert.ok(deskSource.includes('暂无内部官方供给评审单'));
  assert.ok(!/catch\s*\{\s*\/\//.test(deskSource));

  // Verify script retains forbidden-wording and fake-staff assertions + Chinese seller anchor.
  assert.ok(verifyScriptSource.includes('FAKE_STAFF_FORBIDDEN_SUBSTRINGS'));
  assert.ok(verifyScriptSource.includes('CHINESE_VISIBLE_FORBIDDEN_PATTERNS'));
  assert.ok(verifyScriptSource.includes('独立远程留存'));
  assert.ok(!verifyScriptSource.includes("remoteIndexHtml.includes('standalone')"));
});
