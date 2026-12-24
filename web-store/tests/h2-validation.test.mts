import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import {
  ALLOWED_CHANNELS,
  canonicalSixDimScopeJson,
  ISO_3166_ALPHA2_MARKETS,
  SixDimScopeValidationError,
  validateSixDimScope,
} from '../src/lib/scope-validator.ts';
import {
  detectSensitiveTokens,
  D04_05_SELLER_SANITIZATION_RULES,
  D04_05_UI_WARNING_RULE_IDS,
  hasBlockingSanitizationHits,
  redactSensitiveText,
  redactSensitiveTextForLocale,
  SANITIZATION_RULES,
  sanitizeScopeProductTokens,
  scanSellerPayloadLeaks,
} from '../src/lib/sanitization.ts';
import {
  parseGapUrlPrefill,
  resetGapMutationGuardForTest,
  useGapFeedbackStore,
} from '../src/stores/useGapFeedbackStore.ts';
import { readGapReceipt } from '../src/stores/gapMutationActions.ts';
import { useSessionAccountStore } from '../src/stores/useSessionAccountStore.ts';

const root = new URL('../../', import.meta.url);
const backend = new URL('backend/', root).pathname;
const asin = 'B' + '0' + '9X123456';
const credential = 'sk-' + 'abcdefgh';
const provenanceA = 'B' + 'OS';
const provenanceB = 'S' + 'RC';
const baseScope = (): Record<string, unknown> => ({
  schema_version: '1.0', brand: ['aurora_syn'], market: ['DE', 'US'],
  channel: ['amazon', 'shopify'], product: ['SYN0000101'],
  period: { mode: 'unbounded' }, campaign: 'none',
});
const rangeScope = (start: unknown, end: unknown): Record<string, unknown> => ({
  ...baseScope(), period: { mode: 'date_range', start_date: start, end_date: end },
});

// Execute only selected constants and pure stdlib functions. Never import Django or run manage.py.
const pythonPrelude = String.raw`
import ast, json, re, sys
from pathlib import Path
root = Path(sys.argv[1])
def selected_constants(filename, names):
    tree = ast.parse((root / filename).read_text())
    scope = {'re': re}
    nodes = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets = [target.id for target in node.targets if isinstance(target, ast.Name)]
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            targets = [node.target.id]
        else:
            continue
        if any(target in names for target in targets):
            nodes.append(node)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), filename, 'exec'), scope)
    return scope
`;
function python<T>(script: string, input: unknown = null): T {
  return JSON.parse(execFileSync('python3', ['-c', pythonPrelude + script, backend], {
    input: JSON.stringify(input), encoding: 'utf8',
  })) as T;
}
const ruleSnapshot = python<{
  markets: string[]; channels: string[]; feedbackKeys: string[]; assetKinds: string[];
  gap: Array<{ rule: string; category: string; pattern: string; ignoreCase: boolean; placeholder: string }>;
  d04: Array<{ rule: string; pattern: string; ignoreCase: boolean }>;
  warnings: string[];
}>(String.raw`
scope = selected_constants('store_operating_scope.py', {'ISO_3166_ALPHA2_MARKETS', 'ALLOWED_CHANNELS'})
gap = selected_constants('store_v2_gaps.py', {'_PROV_TOKEN_A', '_PROV_TOKEN_B', 'SANITIZATION_RULES', 'ALLOWED_FEEDBACK_KEYS', 'ALLOWED_GAP_ASSET_KINDS'})
serializer = selected_constants('store_v2_serializers.py', {'_PROVENANCE_PREFIX_A', '_PROVENANCE_PREFIX_B', '_ENTERPRISE_TYPO', '_ASIN_PREFIX', '_ORIGIN_SV', '_ORIGIN_AD_SPACE', '_ORIGIN_AD_1', '_ORIGIN_AD_2', '_ORIGIN_PAPER', '_ORIGIN_PAPER_ALT', 'D04_05_UI_WARNING_RULE_IDS', 'D04_05_SELLER_SANITIZATION_RULES'})
print(json.dumps({
    'markets': sorted(scope['ISO_3166_ALPHA2_MARKETS']), 'channels': list(scope['ALLOWED_CHANNELS']),
    'feedbackKeys': sorted(gap['ALLOWED_FEEDBACK_KEYS']), 'assetKinds': sorted(gap['ALLOWED_GAP_ASSET_KINDS']),
    'gap': [{'rule': rule, 'category': category, 'pattern': rx.pattern, 'ignoreCase': bool(rx.flags & re.I), 'placeholder': placeholder} for rule, category, rx, placeholder in gap['SANITIZATION_RULES']],
    'd04': [{'rule': rule, 'pattern': rx.pattern, 'ignoreCase': bool(rx.flags & re.I)} for rule, rx in serializer['D04_05_SELLER_SANITIZATION_RULES']],
    'warnings': sorted(serializer['D04_05_UI_WARNING_RULE_IDS']),
}))
`);

function normalizeRegex(pattern: string): string {
  return pattern.replace(/^\(\?i\)/, '').replaceAll('\\/', '/').replaceAll("\\'", "'");
}

test('backend AST: exactly 249 ISO codes, channels, six gap rules and 24 ordered D04 rules', () => {
  assert.equal(ruleSnapshot.markets.length, 249);
  assert.deepEqual([...ISO_3166_ALPHA2_MARKETS].sort(), ruleSnapshot.markets);
  assert.equal(new Set(ISO_3166_ALPHA2_MARKETS).size, 249);
  assert.deepEqual([...ALLOWED_CHANNELS], ruleSnapshot.channels);
  assert.equal(SANITIZATION_RULES.length, 6);
  assert.equal(D04_05_SELLER_SANITIZATION_RULES.length, 24);
  assert.deepEqual(SANITIZATION_RULES.map(({ rule }) => rule), ruleSnapshot.gap.map(({ rule }) => rule));
  assert.deepEqual(D04_05_SELLER_SANITIZATION_RULES.map(({ rule }) => rule), ruleSnapshot.d04.map(({ rule }) => rule));
  SANITIZATION_RULES.forEach((actual, index) => {
    const expected = ruleSnapshot.gap[index]!;
    assert.equal(actual.category, expected.category);
    assert.equal(actual.placeholder, expected.placeholder);
    assert.equal(normalizeRegex(actual.pattern.source), normalizeRegex(expected.pattern), expected.rule);
    assert.equal(actual.pattern.ignoreCase, expected.ignoreCase, expected.rule);
  });
  D04_05_SELLER_SANITIZATION_RULES.forEach((actual, index) => {
    const expected = ruleSnapshot.d04[index]!;
    assert.equal(normalizeRegex(actual.pattern.source), normalizeRegex(expected.pattern), expected.rule);
    assert.equal(actual.pattern.ignoreCase, expected.ignoreCase, expected.rule);
  });
  assert.deepEqual([...D04_05_UI_WARNING_RULE_IDS].sort(), ruleSnapshot.warnings);
});

type ScopeOutcome = { ok: true; scope: unknown; canonical: string } |
  { ok: false; field: string; reasonCode: string; error: unknown; message: string };
function scopeOutcome(raw: unknown): ScopeOutcome {
  try {
    const scope = validateSixDimScope(raw, { forbidRealAsin: true });
    return { ok: true, scope, canonical: canonicalSixDimScopeJson(scope) };
  } catch (error) {
    assert.ok(error instanceof SixDimScopeValidationError);
    return { ok: false, field: error.field, reasonCode: error.reasonCode, error: error.toDict(), message: error.message };
  }
}

test('shared scope vectors: normalization, all reason codes, true Gregorian dates and 732-day ceiling', () => {
  const missing = baseScope(); delete missing.market;
  const vectors: unknown[] = [null, [], 'scope', 42, false, missing, { ...baseScope(), zzz: true, aaa: true },
    { ...baseScope(), schema_version: '2.0' }, baseScope(),
    { ...baseScope(), brand: ['zeta_syn', 'aurora_syn'], product: [' SYN0000102 ', 'SYN0000101'] }];
  for (const [field, limit] of [['brand', 50], ['market', 60], ['channel', 9], ['product', 200], ['campaign', 100]] as const) {
    for (const value of [null, false, 1, 'bad', {}, [], Array(limit + 1).fill('ab')]) {
      vectors.push({ ...baseScope(), [field]: value });
    }
    vectors.push({ ...baseScope(), [field]: ['ab', 'ab'] });
    vectors.push({ ...baseScope(), [field]: [false] });
  }
  for (const value of ['a', 'UpperBrand', 'a'.repeat(65), credential, 'ghp_' + 'a'.repeat(10), 'akia' + 'a'.repeat(12)]) {
    vectors.push({ ...baseScope(), brand: [value] });
  }
  for (const value of ['XX', 'UK', 'us', 'ZZ', 'USA', '']) vectors.push({ ...baseScope(), market: [value] });
  for (const value of ['ebay', 'AMAZON', '']) vectors.push({ ...baseScope(), channel: [value] });
  for (const value of ['a', 'p'.repeat(121), '../etc/file', 'bad<script>', credential, asin, 'ref:' + asin, 'safe..path']) {
    vectors.push({ ...baseScope(), product: [value] });
  }
  for (const value of ['*', 'none', 'a', 'a'.repeat(81), 'Bearer abcdefgh', credential, 'ghp_' + 'x'.repeat(10)]) {
    vectors.push({ ...baseScope(), campaign: [value] });
  }
  for (const field of ['brand', 'market', 'campaign'] as const) {
    for (const suffix of ['\n', '\r', '\r\n', '\u2028', '\u2029']) {
      vectors.push({ ...baseScope(), [field]: [field === 'market' ? 'US' + suffix : 'ab' + suffix] });
    }
  }
  for (const period of [null, [], 'unbounded', {}, { mode: 'unknown' }, { mode: 'unbounded', unknown: 1 },
    { mode: 'unbounded', days: 1 }, { mode: 'rolling_days' }, { mode: 'rolling_days', days: 1, start_date: '2026-01-01' },
    ...[true, false, 0, 367, 1.5, '30', null, 1, 366].map(days => ({ mode: 'rolling_days', days })),
    { mode: 'date_range' }, { mode: 'date_range', start_date: '2026-01-01', end_date: '2026-02-01', days: 1 }]) {
    vectors.push({ ...baseScope(), period });
  }
  for (const value of [null, false, '2026-2-01', '2026-02-31', '2026-02-29', '2026-00-01', '2026-13-01', '2026-01-00',
    '2026-04-31', '0000-01-01', '10000-01-01', '２０２６-０１-０１']) vectors.push(rangeScope(value, '2026-12-31'));
  vectors.push(rangeScope('2026-12-10', '2026-12-01'), rangeScope('2026-02-28', '2028-03-01'),
    rangeScope('0001-01-01', '0001-01-02'), rangeScope('0099-12-31', '0100-01-01'),
    rangeScope('2024-02-29', '2024-03-01'), rangeScope('1900-02-29', '1900-03-01'),
    rangeScope('2000-02-29', '2000-03-01'), rangeScope('9999-12-30', '9999-12-31'));
  for (const end of ['2028-01-01', '2028-01-02', '2028-01-03', '2028-01-04']) vectors.push(rangeScope('2026-01-01', end));
  for (const market of ISO_3166_ALPHA2_MARKETS) vectors.push({ ...baseScope(), market: [market] });
  const expected = python<ScopeOutcome[]>(String.raw`
import importlib.util
spec = importlib.util.spec_from_file_location('scope_parity_vectors', root / 'store_operating_scope.py')
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
out = []
for raw in json.load(sys.stdin):
    try:
        scope = module.validate_operating_scope(raw, forbid_real_asin=True)
        out.append({'ok': True, 'scope': module.serialize_operating_scope(scope), 'canonical': module.canonical_scope_json(scope)})
    except module.OperatingScopeValidationError as error:
        out.append({'ok': False, 'field': error.field, 'reasonCode': error.reason_code, 'error': error.to_dict(), 'message': str(error)})
print(json.dumps(out))
`, vectors);
  vectors.forEach((vector, index) => assert.deepEqual(scopeOutcome(vector), expected[index], `scope vector ${index}`));
  assert.ok(vectors.length > 380);
});

test('calendar boundaries are explicit: 730/731/732 pass, 733 rejects, invalid days reject', () => {
  for (const end of ['2028-01-01', '2028-01-02', '2028-01-03']) {
    assert.doesNotThrow(() => validateSixDimScope(rangeScope('2026-01-01', end)));
  }
  assert.throws(() => validateSixDimScope(rangeScope('2026-01-01', '2028-01-04')),
    (error: unknown) => error instanceof SixDimScopeValidationError && error.reasonCode === 'DATE_RANGE_SPAN_EXCEEDED');
  for (const invalid of ['2026-02-31', '2026-02-29', '2026-13-01', '2026-01-00']) {
    assert.throws(() => validateSixDimScope(rangeScope(invalid, '2026-12-31')),
      (error: unknown) => error instanceof SixDimScopeValidationError && error.reasonCode === 'INVALID_PERIOD_DATE');
  }
});

test('six gap rules share Python match spans and sensitive-token thresholds, redaction removes each hard hit', () => {
  const probes = [asin, asin.toLowerCase(), credential, 'sk-' + '1234567', 'ask-abcdefgh', '_sk-abcdefgh',
    'Bearer ' + 'abc.def+', 'AKIA' + 'A'.repeat(16), 'AKIA' + 'A'.repeat(12), 'ghp_' + 'a'.repeat(10),
    'person@example.test', '+86 13800138000', 'x13800138000y', '+123 12345678901234',
    '/Users/seller/report.csv', '/opt/internal/report.json', '/etc/hosts', '/var/log/store.log',
    '/home/seller/order.csv', '/private/data.csv', 'C:\\work\\orders.csv', 'a/opt/file',
    provenanceA, provenanceA + '_data', 'legacy_' + provenanceA, provenanceB + '-015', provenanceB + '_015'];
  const expected = python<Array<Array<{ start: number; end: number; text: string }>>>(String.raw`
gap = selected_constants('store_v2_gaps.py', {'_PROV_TOKEN_A', '_PROV_TOKEN_B', 'SANITIZATION_RULES'})
print(json.dumps([[{'start': m.start(), 'end': m.end(), 'text': m.group(0)} for m in rx.finditer(text)] for text in json.load(sys.stdin) for _, _, rx, _ in gap['SANITIZATION_RULES']]))
`, probes);
  probes.forEach((probe, probeIndex) => SANITIZATION_RULES.forEach((rule, ruleIndex) => {
    const matches = [...probe.matchAll(new RegExp(rule.pattern.source, rule.pattern.flags))].map(match => ({
      start: match.index, end: match.index! + match[0].length, text: match[0],
    }));
    assert.deepEqual(matches, expected[probeIndex * 6 + ruleIndex], `${rule.rule}: probe ${probeIndex}`);
  }));
  for (const probe of [asin, credential, 'person@example.test', '+86 13800138000', '/opt/internal/report.json', provenanceA]) {
    assert.ok(hasBlockingSanitizationHits(detectSensitiveTokens({ body: probe })));
    assert.equal(hasBlockingSanitizationHits(detectSensitiveTokens({ body: redactSensitiveText(probe) })), false);
  }
});

test('ASIN overlap and repeated ASIN deduplicate to one hit; core sample still exactly four', () => {
  const sample = `${asin} ${credential} seller@example.test +86 13800138000`;
  const hits = detectSensitiveTokens({ expectedOutcome: sample });
  assert.equal(hits.length, 4);
  assert.deepEqual(hits.map(hit => hit.rule), ['REAL_AMAZON_ASIN', 'API_SECRET_OR_TOKEN', 'EMAIL_ADDRESS', 'PHONE_NUMBER']);
  assert.equal(detectSensitiveTokens({ body: `${asin} ${asin.toLowerCase()} ${asin}` }).length, 1);
  assert.equal(redactSensitiveText(`${asin} ${asin}`).split('[REDACTED_ASIN]').length - 1, 2);
  assert.equal(redactSensitiveTextForLocale(credential, 'zh'), '[密钥已脱敏]');
  assert.deepEqual(sanitizeScopeProductTokens([asin, '../file', 'SYN0000101']), ['SYN0000101', 'SYN_REDACTED_PRODUCT']);
});

const d04Probes = ['ST-01', 'D04-05', 'SCN-ABC', 'BVS-01', 'CVS-02', 'K0-K8', 'WP-ABC',
  'Operating' + 'Scope', 'AGT-001', 'MGT-001', 'DUTY-ABC', 'P-1', 'UD-001', 'GAP-001',
  'SV' + '-Agent', 'paper' + '_to_skills', provenanceA, asin, 'ORV-20261223-ABC', 'FLOW-ABC',
  'SKILL-MGT-001-ABC', provenanceB + '-123', 'cost_micros', 'MCP JSON-RPC Cordis'];
test('all 24 D04 rules agree with Python; nested key/value paths and protocol warning are non-blocking', () => {
  const expected = python<Array<Array<string>>>(String.raw`
serializer = selected_constants('store_v2_serializers.py', {'_PROVENANCE_PREFIX_A', '_PROVENANCE_PREFIX_B', '_ENTERPRISE_TYPO', '_ASIN_PREFIX', '_ORIGIN_SV', '_ORIGIN_AD_SPACE', '_ORIGIN_AD_1', '_ORIGIN_AD_2', '_ORIGIN_PAPER', '_ORIGIN_PAPER_ALT', 'D04_05_UI_WARNING_RULE_IDS', 'D04_05_SELLER_SANITIZATION_RULES'})
print(json.dumps([[rule for rule, rx in serializer['D04_05_SELLER_SANITIZATION_RULES'] if rx.search(text)] for text in json.load(sys.stdin)]))
`, d04Probes);
  d04Probes.forEach((probe, index) => {
    const leaks = scanSellerPayloadLeaks({ items: [{ description: probe }] });
    assert.deepEqual(leaks.map(leak => leak.rule), expected[index]);
    assert.ok(leaks.every(leak => leak.path === '$.items[0].description'));
    assert.ok(leaks.some(leak => leak.rule === D04_05_SELLER_SANITIZATION_RULES[index]!.rule));
    assert.equal(hasBlockingSanitizationHits(detectSensitiveTokens({ body: probe })), index !== 23);
  });
  const warning = scanSellerPayloadLeaks('MCP JSON-RPC Cordis');
  assert.equal(warning.length, 1);
  assert.equal(warning[0]!.warning, true);
  assert.equal(redactSensitiveText('MCP JSON-RPC Cordis'), 'MCP JSON-RPC Cordis');
  assert.deepEqual(sanitizeScopeProductTokens(['MCP']), ['MCP']);
  assert.deepEqual(scanSellerPayloadLeaks({ 'cost_micros': 'plain' }).map(hit => hit.path), ['$.cost_micros']);
});

function prepareDraft(): void {
  resetGapMutationGuardForTest(() => '00000000-0000-4000-8000-000000000201');
  useGapFeedbackStore.setState({
    phase: 'EDITING', triageRoute: 'unsupplied', bizDomainId: 2, assetKind: 'workflow', impactScore: 5,
    scenarioTitle: '公开评价聚合分析', expectedOutcome: '希望通过公开评价汇总分析并返回可核验结果。',
    expectedDeliverable: '', sourceSearchQuery: '', brandInput: '*', marketInput: 'US, DE',
    selectedChannels: ['amazon', 'shopify'], productInput: '*', periodMode: 'rolling_30',
    attachEnterpriseData: false, redactionConfirmed: true, hits: [], receipt: null, validationError: null,
  });
  useSessionAccountStore.getState().applySessionPayload({ authenticated: false, csrf_token: 'csrf-test', active_account_id: null });
}
const receiptFor = (id: string) => ({ feedback_number: 'GFB-20261223-ABCD', client_request_id: id,
  registry_state: 'evaluating', public_visible: false, submitted_at: '2026-12-23T20:00:00Z' });

test('gap wire payload follows backend whitelist, sanitized_ack is true and protocol warning submits successfully', async () => {
  prepareDraft();
  useGapFeedbackStore.getState().setScenarioTitle('MCP 工具集成支持');
  assert.ok(useGapFeedbackStore.getState().hits.every(hit => hit.warning));
  assert.ok(useGapFeedbackStore.getState().buildSubmissionPayload());
  let calls = 0;
  await useGapFeedbackStore.getState().submitFeedback(async (_input, init) => {
    calls += 1;
    const body = JSON.parse(String(init?.body));
    assert.deepEqual(Object.keys(body).filter(key => !ruleSnapshot.feedbackKeys.includes(key)), []);
    assert.equal(body.sanitized_ack, true);
    assert.equal(body.attach_enterprise_data, false);
    assert.equal(body.biz_domain_id, undefined);
    return new Response(JSON.stringify({ receipt: receiptFor(body.client_request_id) }), { status: 201 });
  });
  assert.equal(calls, 1);
  assert.equal(useGapFeedbackStore.getState().phase, 'CONFIRMED_SUBMITTED');
  assert.equal(useGapFeedbackStore.getState().receipt?.feedback_number, 'GFB-20261223-ABCD');
});

test('gap text/domain guards and redaction block hard hits but do not invent success', () => {
  prepareDraft();
  useGapFeedbackStore.getState().setScenarioTitle('ab');
  assert.ok(useGapFeedbackStore.getState().buildSubmissionPayload(), 'backend title lower bound is 2');
  useGapFeedbackStore.getState().setScenarioTitle('a'.repeat(121));
  assert.equal(useGapFeedbackStore.getState().buildSubmissionPayload(), null);
  useGapFeedbackStore.getState().setScenarioTitle('正常业务场景');
  useGapFeedbackStore.getState().setMarketInput('XX');
  assert.equal(useGapFeedbackStore.getState().buildSubmissionPayload(), null);
  assert.match(useGapFeedbackStore.getState().validationError!, /INVALID_MARKET_CODE/);
  useGapFeedbackStore.getState().setMarketInput('US');
  useGapFeedbackStore.getState().setExpectedOutcome(`希望检查 ${asin} 与 ${credential} 后形成报告。`);
  assert.equal(useGapFeedbackStore.getState().buildSubmissionPayload(), null);
  useGapFeedbackStore.getState().applyOneClickRedaction('zh');
  assert.ok(useGapFeedbackStore.getState().buildSubmissionPayload());
  assert.equal(parseGapUrlPrefill('?asset_kind=bundle').assetKind, 'bundle');
  assert.deepEqual([...ruleSnapshot.assetKinds].sort(), ['bundle', 'extension_package', 'knowledge_base', 'skill', 'tool_service', 'workbench', 'workflow']);
});

test('only genuine complete matching server receipts confirm; empty 2xx and rejected responses remain unconfirmed', async () => {
  const id = '00000000-0000-4000-8000-000000000201';
  assert.ok(readGapReceipt({ receipt: receiptFor(id) }, id));
  for (const raw of [null, {}, { receipt: {} }, { receipt: { ...receiptFor(id), client_request_id: 'other' } },
    { receipt: { ...receiptFor(id), public_visible: 'false' } }, { receipt: { ...receiptFor(id), submitted_at: 'invalid' } }]) {
    assert.equal(readGapReceipt(raw, id), null);
  }
  prepareDraft();
  await useGapFeedbackStore.getState().submitFeedback(async () => new Response('{}', { status: 201 }));
  assert.equal(useGapFeedbackStore.getState().phase, 'UNKNOWN_PENDING_VERIFY');
  assert.equal(useGapFeedbackStore.getState().receipt, null);
  await useGapFeedbackStore.getState().verifyPendingReceipt(async () => new Response(JSON.stringify({ receipt: receiptFor(id) }), { status: 200 }));
  assert.equal(useGapFeedbackStore.getState().phase, 'CONFIRMED_SUBMITTED');
  prepareDraft();
  await useGapFeedbackStore.getState().submitFeedback(async () => new Response(JSON.stringify({ error: { code: 'SANITIZATION_FAILED', message: 'Blocked' } }), { status: 422 }));
  assert.equal(useGapFeedbackStore.getState().phase, 'EDITING');
  assert.equal(useGapFeedbackStore.getState().receipt, null);
  assert.match(useGapFeedbackStore.getState().validationError!, /SANITIZATION_FAILED/);
});

test('timeout freezes full draft; verification 404 replays the identical ID and account switch discards stale responses', async () => {
  prepareDraft();
  const before = useGapFeedbackStore.getState();
  await before.submitFeedback(async () => { throw Object.assign(new Error('timeout'), { name: 'TimeoutError' }); });
  const pendingId = useGapFeedbackStore.getState().clientRequestId;
  useGapFeedbackStore.getState().setScenarioTitle('changed');
  useGapFeedbackStore.getState().setExpectedOutcome('changed');
  useGapFeedbackStore.getState().applyUrlPrefill('?q=changed');
  useGapFeedbackStore.getState().clearPrefill();
  useGapFeedbackStore.getState().startNewDraft();
  assert.equal(useGapFeedbackStore.getState().scenarioTitle, before.scenarioTitle);
  assert.equal(useGapFeedbackStore.getState().phase, 'UNKNOWN_PENDING_VERIFY');
  let replayCalls = 0;
  await useGapFeedbackStore.getState().verifyPendingReceipt(async (_input, init) => {
    replayCalls += 1;
    if (init?.method === 'GET') return new Response(JSON.stringify({ error: 'GAP_RECEIPT_NOT_FOUND' }), { status: 404 });
    const body = JSON.parse(String(init?.body));
    assert.equal(body.client_request_id, pendingId);
    assert.equal(body.scenario_title, before.scenarioTitle);
    return new Response(JSON.stringify({ receipt: receiptFor(pendingId) }), { status: 201 });
  });
  assert.equal(replayCalls, 2);
  assert.equal(useGapFeedbackStore.getState().phase, 'CONFIRMED_SUBMITTED');
  prepareDraft();
  let release!: (response: Response) => void;
  const task = useGapFeedbackStore.getState().submitFeedback(async () => new Promise(resolve => { release = resolve; }));
  useGapFeedbackStore.getState().setScenarioTitle('blocked while submitting');
  assert.equal(useGapFeedbackStore.getState().scenarioTitle, before.scenarioTitle);
  useSessionAccountStore.getState().setActiveAccountId('00000000-0000-4000-8000-000000000302');
  release(new Response(JSON.stringify({ receipt: receiptFor(pendingId) }), { status: 201 }));
  await task;
  assert.equal(useGapFeedbackStore.getState().phase, 'EDITING');
  assert.equal(useGapFeedbackStore.getState().receipt, null);
});

test('UI warning gating is advisory and store split keeps all original exports/actions below 600 lines', () => {
  const ui = readFileSync(new URL('../src/components/gap/GapFeedbackPageView.tsx', import.meta.url), 'utf8');
  assert.ok(ui.includes('hasBlockingSanitizationHits(hits)'));
  assert.ok(ui.includes('data-sanitization-warning="true"'));
  assert.ok(ui.includes('role="status"'));
  const disabled = ui.slice(ui.indexOf('const isSubmitDisabled'), ui.indexOf('const matchedLiveWorkflows'));
  assert.ok(!disabled.includes('hits.length'));
  const store = readFileSync(new URL('../src/stores/useGapFeedbackStore.ts', import.meta.url), 'utf8');
  assert.ok(store.split('\n').length < 600);
  assert.ok(store.includes('createGapMutationActions(set, get)'));
  assert.ok(store.includes('createGapStateActions(set, get)'));
  assert.ok(!store.includes('async () => {}'));
});
