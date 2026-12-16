"""T-W4-08: Store 统一 MCP 暴露 ad-diagnosis（准备中，仅内测白名单可报价）。"""
from .models import StoreBetaAccess, StoreQuote
from .store_key_tests import StoreKeyBase


class AdDiagnosisMcpTests(StoreKeyBase):
    def setUp(self):
        super().setUp()
        self.key = self.new_key()['key']

    def _beta_key(self):
        StoreBetaAccess.objects.create(workflow_id='ad-diagnosis', account=self.account)
        return self.new_key(workflows=['ad-diagnosis'])['key']

    def test_requires_authentication(self):
        response = self.mcp(None, 'tools/call', {'name': 'sage_ad_diagnosis', 'arguments': {}})
        self.assertEqual(response.status_code, 401)

    def test_tool_is_listed(self):
        names = [tool['name'] for tool in self.mcp(self.key, 'tools/list').json()['result']['tools']]
        self.assertIn('sage_ad_diagnosis', names)

    def test_non_beta_returns_preparing(self):
        result = self.call(self.key, 'sage_ad_diagnosis', {})
        self.assertTrue(result['isError'])
        self.assertEqual(result['structuredContent']['error']['code'], 'WORKFLOW_NOT_READY')
        body = result['structuredContent']['error']['message']
        self.assertIn('准备', body)

    def test_beta_gets_zero_credit_quote_and_execution_is_runnable(self):
        key = self._beta_key()
        result = self.call(key, 'sage_ad_diagnosis', {'account_ref': 'amazon-us-1', 'objective': 'ACoS 偏高'})
        self.assertFalse(result['isError'], result)
        data = result['structuredContent']
        self.assertEqual(data['workflow'], 'ad-diagnosis')
        self.assertEqual((data['beta'], data['max_credits'], data['estimated_credits']), (True, 0, 0))
        self.assertEqual(data['execution'], 'runnable')
        self.assertIn('sage_run', data['message'])
        self.assertEqual(data['input']['account_ref'], 'amazon-us-1')

    def test_beta_account_with_unscoped_key_gets_a_structured_error(self):
        StoreBetaAccess.objects.create(workflow_id='ad-diagnosis', account=self.account)
        result = self.call(self.key, 'sage_ad_diagnosis', {})
        self.assertTrue(result['isError'])
        self.assertEqual(result['structuredContent']['error']['code'], 'WORKFLOW_NOT_ENABLED')

    def test_sage_run_without_configured_engine_fails_zero_charge(self):
        key = self._beta_key()
        quote = self.call(key, 'sage_ad_diagnosis', {})['structuredContent']
        result = self.call(key, 'sage_run', {'quote_id': quote['quote_id'], 'idempotency_key': 'ad-diagnosis-1'})
        self.assertFalse(result['isError'], result)
        data = result['structuredContent']
        self.assertEqual(data['state'], 'failed')
        self.assertEqual(data['failure_code'], 'ENGINE_UNAVAILABLE')
        self.assertEqual(data['charged'], 0)

    def test_beta_quote_uses_agent_source_and_hides_funding(self):
        key = self._beta_key()
        result = self.call(key, 'sage_ad_diagnosis', {'account_ref': 'amazon-us-1'})
        self.assertFalse(result['isError'], result)
        data = result['structuredContent']
        self.assertEqual(StoreQuote.objects.get(code=data['quote_id']).source, 'agent')
        self.assertNotIn('funding', data)
