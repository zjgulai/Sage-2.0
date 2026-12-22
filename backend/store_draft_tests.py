"""T-W4-03: five insight handoffs and the AGT-043 copy/export hard gate (A6)."""
from django.test import SimpleTestCase

from . import store_drafts, store_runs
from .models import AuditEvent, StoreDraft
from .store_draft_precheck import check_draft_compliance
from .store_sentiment_tests import FakeEngine, SentimentBase


class DraftBase(SentimentBase):
    def delivered_run(self):
        run = self.start_and_drive(FakeEngine(60))
        self.assertEqual(run.state, 'delivered')
        return run


class DraftServiceTests(DraftBase):
    def test_five_handoffs_four_gated_echo_exempt(self):
        run = self.delivered_run()
        drafts = store_drafts.drafts_for_run(run)
        self.assertEqual([draft.insight_key for draft in drafts], ['assortment', 'narrative', 'competitor', 'market'])
        self.assertEqual([item['expert_id'] for item in store_drafts.HANDOFFS],
                         ['AGT-022', 'AGT-030', 'AGT-039', 'AGT-038', 'AGT-021'])
        self.assertTrue(all(draft.state == 'lvh_reviewing' for draft in drafts))
        self.assertTrue(all(draft.title == '宣称风险提示' for draft in drafts))

    def test_drafting_and_reviewing_have_no_copy_or_export(self):
        run = self.delivered_run()
        draft = store_drafts.drafts_for_run(run)[0]
        for state in ('drafting', 'lvh_reviewing'):
            StoreDraft.objects.filter(pk=draft.pk).update(state=state)
            for action in ('copy', 'export'):
                with self.assertRaises(store_drafts.DraftError) as raised:
                    store_drafts.copy_or_export(run, draft.pk, action)
                self.assertEqual((raised.exception.code, raised.exception.status), ('REVIEW_REQUIRED', 403))

    def test_only_ready_unlocks_and_unreviewed_body_stays_hidden(self):
        run = self.delivered_run()
        draft = store_drafts.drafts_for_run(run)[0]
        self.assertEqual(store_drafts.draft_dict(draft)['body'], '')
        store_drafts.start_review(draft)
        self.assertEqual(draft.state, 'lvh_reviewing')
        store_drafts.review_verdict(draft, 'ready')
        result = store_drafts.copy_or_export(run, draft.pk, 'export')
        self.assertEqual((result['state'], result['title']), ('reviewed_ready', '宣称风险提示'))
        self.assertIn('assortment', result['body'])
        with self.assertRaises(store_drafts.DraftError):
            store_drafts.review_verdict(draft, 'rejected')
        draft.refresh_from_db()
        self.assertEqual(draft.state, 'reviewed_ready')

    def test_server_side_gate_over_http(self):
        run = self.delivered_run()
        draft = store_drafts.drafts_for_run(run)[0]
        listed = self.client.get('/api/store/runs/' + run.number + '/drafts',
                                 HTTP_X_BILLING_ACCOUNT=str(self.account.pk))
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.json()['drafts']), 4)
        self.assertEqual(len(listed.json()['handoffs']), 5)
        refused = self.post('/api/store/drafts/' + str(draft.pk) + '/copy', {})
        self.assertEqual(refused.status_code, 403)
        self.assertEqual(refused.json()['error']['code'], 'REVIEW_REQUIRED')
        StoreDraft.objects.filter(pk=draft.pk).update(state='reviewed_ready')
        allowed = self.post('/api/store/drafts/' + str(draft.pk) + '/export', {})
        self.assertEqual(allowed.status_code, 200, allowed.content)
        self.assertEqual(allowed.json()['draft']['state'], 'reviewed_ready')

    def test_invalid_draft_id_returns_404(self):
        response = self.post('/api/store/drafts/not-a-uuid/copy', {})
        self.assertEqual((response.status_code, response.json()['error']['code']), (404, 'NOT_FOUND'))

class DraftReviewCommandTests(DraftBase):
    """Operators move drafts through review from the command line, like appeal decisions."""

    def run_command(self, *args):
        import json
        from io import StringIO
        from django.core.management import call_command
        out = StringIO()
        call_command('store_draft_review', *args, stdout=out)
        return json.loads(out.getvalue())

    def test_new_drafts_wait_in_review_and_are_listed(self):
        run = self.delivered_run()
        drafts = store_drafts.drafts_for_run(run)
        self.assertTrue(all(draft.state == 'lvh_reviewing' for draft in drafts))
        listed = self.run_command()
        self.assertEqual(sorted(item['draft_id'] for item in listed['pending']), sorted(str(d.pk) for d in drafts))
        first = next(item for item in listed['pending'] if item['draft_id'] == str(drafts[0].pk))
        self.assertEqual((first['run'], first['state']), (run.number, 'lvh_reviewing'))
        self.assertIn(drafts[0].insight_key, first['body'])

    def test_ready_needs_operator_reason_and_confirm_then_unlocks_copy(self):
        from django.core.management.base import CommandError
        run = self.delivered_run()
        draft = store_drafts.drafts_for_run(run)[0]
        with self.assertRaises(CommandError):
            self.run_command(str(draft.pk), '--ready', '--reason', '无绝对化宣称')
        dry = self.run_command(str(draft.pk), '--ready', '--operator', 'ops-a', '--reason', '无绝对化宣称')
        self.assertTrue(dry['dry_run'])
        draft.refresh_from_db()
        self.assertEqual(draft.state, 'lvh_reviewing')
        done = self.run_command(str(draft.pk), '--ready', '--operator', 'ops-a', '--reason', '无绝对化宣称', '--confirm')
        self.assertEqual(done['state'], 'reviewed_ready')
        draft.refresh_from_db()
        self.assertEqual((draft.state, draft.reviewed_by, draft.review_note), ('reviewed_ready', 'ops-a', '无绝对化宣称'))
        self.assertIsNotNone(draft.reviewed_at)
        allowed = self.post('/api/store/drafts/' + str(draft.pk) + '/copy', {})
        self.assertEqual(allowed.status_code, 200, allowed.content)
        self.assertNotIn(str(draft.pk), [item['draft_id'] for item in self.run_command()['pending']])

    def test_reject_keeps_copy_locked(self):
        run = self.delivered_run()
        draft = store_drafts.drafts_for_run(run)[0]
        done = self.run_command(str(draft.pk), '--reject', '--operator', 'ops-b', '--reason', '含疗效宣称', '--confirm')
        self.assertEqual(done['state'], 'drafting')
        refused = self.post('/api/store/drafts/' + str(draft.pk) + '/export', {})
        self.assertEqual((refused.status_code, refused.json()['error']['code']), (403, 'REVIEW_REQUIRED'))

    def test_only_drafts_in_review_can_be_decided(self):
        from django.core.management.base import CommandError
        run = self.delivered_run()
        first, second = store_drafts.drafts_for_run(run)[:2]
        self.run_command(str(first.pk), '--ready', '--operator', 'ops-a', '--reason', '通过', '--confirm')
        with self.assertRaises(CommandError) as raised:
            self.run_command(str(first.pk), '--reject', '--operator', 'ops-b', '--reason', '撤回', '--confirm')
        self.assertIn('DRAFT_NOT_IN_REVIEW', str(raised.exception))
        first.refresh_from_db()
        self.assertEqual((first.state, first.reviewed_by), ('reviewed_ready', 'ops-a'))
        self.run_command(str(second.pk), '--reject', '--operator', 'ops-b', '--reason', '含疗效宣称', '--confirm')
        for flags in (('--ready', '--confirm'), ('--ready',), ('--reject', '--confirm')):
            with self.assertRaises(CommandError):
                self.run_command(str(second.pk), *flags, '--operator', 'ops-c', '--reason', '再看')
        second.refresh_from_db()
        self.assertEqual((second.state, second.reviewed_by), ('drafting', 'ops-b'))

    def test_rejected_drafts_leave_the_pending_list(self):
        run = self.delivered_run()
        draft = store_drafts.drafts_for_run(run)[0]
        self.run_command(str(draft.pk), '--reject', '--operator', 'ops-b', '--reason', '含疗效宣称', '--confirm')
        self.assertNotIn(str(draft.pk), [item['draft_id'] for item in self.run_command()['pending']])
        draft.refresh_from_db()
        store_drafts.start_review(draft)
        self.assertIn(str(draft.pk), [item['draft_id'] for item in self.run_command()['pending']])

    def test_service_refuses_a_verdict_outside_review(self):
        run = self.delivered_run()
        draft = store_drafts.drafts_for_run(run)[0]
        StoreDraft.objects.filter(pk=draft.pk).update(state='reviewed_ready')
        with self.assertRaises(store_drafts.DraftError) as raised:
            store_drafts.review_verdict(draft, 'rejected', operator='x', note='y')
        self.assertEqual((raised.exception.code, raised.exception.status), ('DRAFT_NOT_IN_REVIEW', 409))
        draft.refresh_from_db()
        self.assertEqual(draft.state, 'reviewed_ready')
    def test_unknown_draft_and_conflicting_flags_are_refused(self):
        from django.core.management.base import CommandError
        run = self.delivered_run()
        draft = store_drafts.drafts_for_run(run)[0]
        with self.assertRaises(CommandError):
            self.run_command('00000000-0000-0000-0000-000000000000', '--ready', '--operator', 'x', '--reason', 'y')
        with self.assertRaises(CommandError):
            self.run_command(str(draft.pk), '--ready', '--reject', '--operator', 'x', '--reason', 'y')

    def test_list_pending_returns_precheck_summary(self):
        run = self.delivered_run()
        drafts = store_drafts.drafts_for_run(run)
        listed = self.run_command('--list-pending')
        self.assertEqual(len(listed['pending']), 4)
        self.assertEqual(sorted(item['draft_id'] for item in listed['pending']),
                         sorted(str(d.pk) for d in drafts))
        self.assertTrue(all(item['precheck'] == {'clean': True, 'risk_flags': []}
                            for item in listed['pending']))
        default_listed = self.run_command()
        self.assertTrue(all('precheck' in item for item in default_listed['pending']))
        limited = self.run_command('--list-pending', '--run', run.number, '--limit', '2')
        self.assertEqual(len(limited['pending']), 2)
        StoreDraft.objects.filter(pk=drafts[0].pk).update(body='全网最低 100% 治愈保证')
        risky = self.run_command('--list-pending', '--run', run.number)
        risky_item = next(item for item in risky['pending'] if item['draft_id'] == str(drafts[0].pk))
        self.assertFalse(risky_item['precheck']['clean'])
        self.assertIn('forbidden_claim', risky_item['precheck']['risk_flags'])

    def test_auto_verify_clean_validates_arguments(self):
        from django.core.management.base import CommandError
        run = self.delivered_run()
        draft = store_drafts.drafts_for_run(run)[0]
        with self.assertRaises(CommandError):
            self.run_command('--auto-verify-clean')
        with self.assertRaises(CommandError):
            self.run_command('--auto-verify-clean', '--operator', '   ')
        with self.assertRaises(CommandError):
            self.run_command('--auto-verify-clean', '--operator', 'x' * 121)
        for extra in ((str(draft.pk),), ('--ready',), ('--reject',), ('--list-pending',)):
            with self.assertRaises(CommandError) as raised:
                self.run_command('--auto-verify-clean', '--operator', 'ops-auto', *extra)
            self.assertIn('INVALID_ARGUMENT', str(raised.exception))
        with self.assertRaises(CommandError) as raised:
            self.run_command(str(draft.pk), '--list-pending')
        self.assertIn('INVALID_ARGUMENT', str(raised.exception))

    def test_auto_verify_clean_dry_run_changes_nothing(self):
        run = self.delivered_run()
        drafts = store_drafts.drafts_for_run(run)
        before = AuditEvent.objects.filter(action='store.draft_auto_verified').count()
        result = self.run_command('--auto-verify-clean', '--operator', 'ops-auto')
        self.assertEqual(result['mode'], 'auto-verify-clean')
        self.assertTrue(result['dry_run'])
        self.assertEqual(result['operator'], 'ops-auto')
        self.assertEqual(result['counts'], {'auto_verified': 4, 'needs_manual_review': 0})
        self.assertEqual(len(result['auto_verified']), 4)
        self.assertTrue(all(item['precheck']['clean'] for item in result['auto_verified']))
        for draft in drafts:
            draft.refresh_from_db()
            self.assertEqual((draft.state, draft.reviewed_by, draft.reviewed_at),
                             ('lvh_reviewing', '', None))
        self.assertEqual(AuditEvent.objects.filter(action='store.draft_auto_verified').count(), before)
        refused = self.post('/api/store/drafts/' + str(drafts[0].pk) + '/copy', {})
        self.assertEqual((refused.status_code, refused.json()['error']['code']), (403, 'REVIEW_REQUIRED'))

    def test_auto_verify_clean_confirm_verifies_only_clean_and_audits(self):
        run = self.delivered_run()
        drafts = store_drafts.drafts_for_run(run)
        risky_claim, risky_id = drafts[1], drafts[2]
        StoreDraft.objects.filter(pk=risky_claim.pk).update(body='全网最低 100% 治愈保证')
        StoreDraft.objects.filter(pk=risky_id.pk).update(body='内部编号 AGT-022 不可对外')
        before = AuditEvent.objects.filter(action='store.draft_auto_verified').count()
        result = self.run_command('--auto-verify-clean', '--operator', 'ops-auto', '--confirm')
        self.assertFalse(result['dry_run'])
        self.assertEqual(result['counts'], {'auto_verified': 2, 'needs_manual_review': 2})
        auto_ids = {item['draft_id'] for item in result['auto_verified']}
        manual_by_id = {item['draft_id']: item for item in result['needs_manual_review']}
        self.assertEqual(auto_ids, {str(drafts[0].pk), str(drafts[3].pk)})
        self.assertEqual(set(manual_by_id), {str(risky_claim.pk), str(risky_id.pk)})
        self.assertIn('forbidden_claim', manual_by_id[str(risky_claim.pk)]['risk_flags'])
        self.assertIn('internal_identifier', manual_by_id[str(risky_id.pk)]['risk_flags'])
        for draft in (drafts[0], drafts[3]):
            draft.refresh_from_db()
            self.assertEqual(draft.state, 'reviewed_ready')
            self.assertEqual(draft.reviewed_by, 'ops-auto')
            self.assertEqual(draft.review_note,
                             'auto-verify-clean: zero forbidden terms and zero overreach claims')
            self.assertIsNotNone(draft.reviewed_at)
        for draft in (risky_claim, risky_id):
            draft.refresh_from_db()
            self.assertEqual((draft.state, draft.reviewed_by, draft.reviewed_at),
                             ('lvh_reviewing', '', None))
        copied = self.post('/api/store/drafts/' + str(drafts[0].pk) + '/copy', {})
        self.assertEqual(copied.status_code, 200, copied.content)
        exported = self.post('/api/store/drafts/' + str(drafts[3].pk) + '/export', {})
        self.assertEqual(exported.status_code, 200, exported.content)
        for draft in (risky_claim, risky_id):
            refused = self.post('/api/store/drafts/' + str(draft.pk) + '/copy', {})
            self.assertEqual((refused.status_code, refused.json()['error']['code']), (403, 'REVIEW_REQUIRED'))
        events = list(AuditEvent.objects.filter(action='store.draft_auto_verified').order_by('created_at', 'id'))
        self.assertEqual(len(events), before + 2)
        new_events = events[before:]
        self.assertTrue(all(event.actor_id is None for event in new_events))
        self.assertTrue(all(event.account_id == run.account_id for event in new_events))
        self.assertEqual(len({event.request_id for event in new_events}), 2)

    def test_auto_verify_clean_respects_run_limit_and_reason(self):
        run = self.delivered_run()
        result = self.run_command('--auto-verify-clean', '--operator', 'ops-auto',
                                  '--reason', 'batch clean', '--run', run.number, '--limit', '1', '--confirm')
        self.assertEqual(result['counts'], {'auto_verified': 1, 'needs_manual_review': 0})
        verified = StoreDraft.objects.get(pk=result['auto_verified'][0]['draft_id'])
        self.assertEqual((verified.state, verified.reviewed_by, verified.review_note),
                         ('reviewed_ready', 'ops-auto', 'batch clean'))
        other = self.run_command('--auto-verify-clean', '--operator', 'ops-auto', '--run', 'RUN-NOT-EXIST')
        self.assertEqual(other['counts'], {'auto_verified': 0, 'needs_manual_review': 0})


class DraftPrecheckTests(SimpleTestCase):
    def test_precheck_flags_risky_and_keeps_normal_copy_clean(self):
        from types import SimpleNamespace
        clean_cases = (
            'assortment 的对外文案草稿',
            '第一步：梳理高频差评；最新趋势与最终报告。',
            '消费者评论痛点与新品机会诊断：识别高频差评根因并生成商品页改版建议。',
        )
        for body in clean_cases:
            self.assertEqual(check_draft_compliance(SimpleNamespace(title='宣称风险提示', body=body)),
                             {'clean': True, 'risk_flags': []})
        risky_cases = (
            (SimpleNamespace(title='宣称风险提示', body='   '), 'empty_body'),
            (SimpleNamespace(title='', body='正常文案'), 'empty_title'),
            (SimpleNamespace(title='宣称风险提示', body='x' * 10001), 'body_too_long'),
            (SimpleNamespace(title='宣称风险提示', body='全网最低 100% 治愈保证'), 'forbidden_claim'),
            (SimpleNamespace(title='宣称风险提示', body='guaranteed cure, risk-free'), 'forbidden_claim'),
            (SimpleNamespace(title='宣称风险提示', body='编号AGT-022不可对外'), 'internal_identifier'),
            (SimpleNamespace(title='宣称风险提示', body='前往 ST-03 页面查看'), 'internal_identifier'),
            (SimpleNamespace(title='宣称风险提示', body='详见 https://example.com/a'), 'external_url'),
        )
        for draft, flag in risky_cases:
            result = check_draft_compliance(draft)
            self.assertFalse(result['clean'], (draft, result))
            self.assertIn(flag, result['risk_flags'])
