"""T-W4-03: five insight handoffs and the AGT-043 copy/export hard gate (A6)."""
from . import store_drafts, store_runs
from .models import StoreDraft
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
