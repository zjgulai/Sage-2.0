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
        self.assertTrue(all(draft.state == 'drafting' for draft in drafts))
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
        store_drafts.review_verdict(draft, 'rejected')
        self.assertEqual(draft.state, 'drafting')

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
