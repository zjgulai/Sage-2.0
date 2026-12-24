"""Batch 4 red-team PSP drills: clock skew, WeChat replay, tampered amount, live prefix."""
import base64
import io
import json
import uuid
from datetime import datetime, timedelta, timezone as datetime_timezone
from urllib.parse import parse_qs, urlencode, urlsplit
from unittest.mock import patch

import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.db import connection
from django.test import Client, TransactionTestCase, override_settings
from django.utils import timezone

from backend import payments
from backend.commerce import billing
from backend.commerce.models import CreditRefund, Order, PaymentAttempt, PaymentAttemptEvent, PaymentFact
from backend.commerce.tests import fixture_account, fixture_product
from backend.models import Membership


class Batch4RedTeamPspTests(TransactionTestCase):
    """Adversarial PSP callback drills against real webhook, ledger and reconciliation paths."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.alipay_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.alipay_private_pem = cls.alipay_key.private_bytes(serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()).decode('ascii')
        cls.alipay_public_pem = cls.alipay_key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        cls.wechat_merchant_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.wechat_private_pem = cls.wechat_merchant_key.private_bytes(serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()).decode('ascii')
        cls.wechat_platform_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.wechat_public_pem = cls.wechat_platform_key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)

    def setUp(self):
        self.now = datetime(2026, 10, 16, 9, 0, tzinfo=datetime_timezone.utc)
        self.enterContext(patch('django.utils.timezone.now', return_value=self.now))
        self.alipay_sandbox = {
            'enabled': True, 'app_id': '2026000000000001', 'seller_id': '2088000000000001',
            'merchant_entity': 'fixture-shenzhen', 'private_key': self.alipay_private_pem,
            'public_key': self.alipay_public_pem, 'payment_ttl_seconds': 900,
        }
        self.alipay_live = {**self.alipay_sandbox, 'notify_origin': 'https://fixture.example'}
        self.wechat_native = {
            'enabled': True, 'app_id': 'wxSynthetic2026', 'mch_id': '1900000001',
            'merchant_entity': 'fixture-shenzhen', 'merchant_serial': 'AABB01',
            'private_key': self.wechat_private_pem, 'public_key': self.wechat_public_pem,
            'public_key_id': 'PUB_KEY_ID_20261016', 'api_v3_key': b'x' * 32,
            'notify_origin': 'https://fixture.example', 'payment_ttl_seconds': 900,
        }
        channels = {
            'alipay': {'enabled': True, 'currency': 'CNY', 'merchant_entity': 'fixture-shenzhen',
                'regions': ['CN'], 'capabilities': ['one_time']},
            'wechat': {'enabled': True, 'currency': 'CNY', 'merchant_entity': 'fixture-shenzhen',
                'regions': ['CN'], 'capabilities': ['one_time']},
        }
        self.enterContext(override_settings(
            ENVIRONMENT='test', BILLING_SALES_ENABLED=True, BILLING_APPROVED_CHANNELS=channels,
            BILLING_ALIPAY_SANDBOX=self.alipay_sandbox, BILLING_ALIPAY_LIVE=self.alipay_live,
            BILLING_ALIPAY_LIVE_ENABLED=False, BILLING_ALIPAY_LIVE_REFUND_ENABLED=False,
            BILLING_WECHAT_NATIVE=self.wechat_native, BILLING_WECHAT_LIVE_ENABLED=False,
            BILLING_WECHAT_LIVE_REFUND_ENABLED=False,
            BILLING_ALIPAY_EGRESS_PROXY='', BILLING_WECHAT_EGRESS_PROXY=''))
        for target in ('socket.socket.connect', 'socket.create_connection', 'socket.getaddrinfo'):
            self.enterContext(patch(target, side_effect=AssertionError('PSP drill must stay offline')))
        self.product = fixture_product()
        self.sent = []

    def _make_attempt(self, channel, *, production=False):
        name = 'psp-' + channel + '-' + uuid.uuid4().hex[:10]
        user, account = fixture_account(name)
        Membership.objects.create(user=user, account=account, role='owner')
        quote = billing.create_quote(account, user, self.product.pk, 1,
            self.now + timedelta(minutes=5), channel=channel, buyer_region='CN')
        order = Order.objects.get(pk=billing.create_order(account, user,
            {'quote_id': quote['id'], 'agreement_acceptance': 'fixture-1'},
            'psp-order-' + uuid.uuid4().hex)['id'])
        prepared = billing.prepare_payment_attempt(account, user, order.pk,
            'checkout:' + str(order.pk), expires_at=self.now + timedelta(minutes=10))
        attempt = PaymentAttempt.objects.get(pk=prepared['id'])
        if channel == 'alipay':
            configuration = self.alipay_live if production else self.alipay_sandbox
            context = {'channel': 'alipay', 'environment': 'LIVE' if production else 'SANDBOX',
                **{key: configuration[key] for key in ('app_id', 'seller_id', 'merchant_entity')}}
        else:
            context = {'channel': 'wechat', 'environment': 'LIVE',
                **{key: self.wechat_native[key] for key in ('app_id', 'mch_id', 'merchant_entity')}}
        self.assertTrue(billing.claim_payment_dispatch(account, attempt.pk,
            dispatch_context=context)['dispatch'])
        attempt.refresh_from_db()
        return account, order, attempt

    def _alipay_gmt(self, moment):
        return moment.astimezone(datetime_timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M:%S')

    def _alipay_notification(self, attempt, *, offset_seconds=0, trade_no=None,
                             total_amount='7.31', app_id=None, seller_id=None):
        paid_at = self.now + timedelta(seconds=offset_seconds)
        fields = {
            'app_id': app_id or self.alipay_sandbox['app_id'],
            'seller_id': seller_id or self.alipay_sandbox['seller_id'],
            'out_trade_no': str(attempt.pk),
            'trade_no': trade_no or ('2026' + uuid.uuid4().hex[:12]),
            'trade_status': 'TRADE_SUCCESS', 'total_amount': total_amount,
            'notify_type': 'trade_status_sync', 'gmt_payment': self._alipay_gmt(paid_at),
            'charset': 'utf-8', 'sign_type': 'RSA2',
        }
        content = '&'.join(f'{key}={fields[key]}' for key in sorted(fields)
            if key not in ('sign', 'sign_type') and fields[key] != '')
        fields['sign'] = base64.b64encode(self.alipay_key.sign(
            content.encode('utf-8'), padding.PKCS1v15(), hashes.SHA256())).decode('ascii')
        return urlencode(fields).encode('ascii')

    def _post_alipay_webhook(self, body):
        client = Client(enforce_csrf_checks=True, raise_request_exception=False)
        return client.post('/api/payments/webhooks/alipay', body,
            content_type='application/x-www-form-urlencoded')

    def _wechat_notification(self, attempt, *, success_time, transaction_id=None,
                             amount_total=731, currency='CNY', header_timestamp=None):
        transaction_id = transaction_id or ('420000' + uuid.uuid4().hex[:16])
        fields = {
            'appid': self.wechat_native['app_id'], 'mchid': self.wechat_native['mch_id'],
            'out_trade_no': attempt.pk.hex, 'trade_type': 'NATIVE', 'trade_state': 'SUCCESS',
            'amount': {'total': amount_total, 'currency': currency},
            'transaction_id': transaction_id, 'success_time': success_time,
        }
        nonce, aad = 'synthetic123', 'transaction'
        ciphertext = AESGCM(self.wechat_native['api_v3_key']).encrypt(nonce.encode(),
            json.dumps(fields, separators=(',', ':')).encode(), aad.encode())
        body = json.dumps({
            'id': 'synthetic-notify', 'event_type': 'TRANSACTION.SUCCESS',
            'resource_type': 'encrypt-resource',
            'resource': {'algorithm': 'AEAD_AES_256_GCM', 'nonce': nonce,
                'associated_data': aad, 'ciphertext': base64.b64encode(ciphertext).decode()},
        }, separators=(',', ':')).encode()
        timestamp = str(int((header_timestamp or self.now).timestamp()))
        header_nonce = 'synthetic_notification_nonce'
        signature = self.wechat_platform_key.sign(
            timestamp.encode() + b'\n' + header_nonce.encode() + b'\n' + body + b'\n',
            padding.PKCS1v15(), hashes.SHA256())
        headers = {'Wechatpay-Timestamp': timestamp, 'Wechatpay-Nonce': header_nonce,
            'Wechatpay-Serial': self.wechat_native['public_key_id'],
            'Wechatpay-Signature': base64.b64encode(signature).decode()}
        client = Client(enforce_csrf_checks=True, raise_request_exception=False)
        return client.post('/api/payments/webhooks/wechat', body, content_type='application/json',
            **{'HTTP_' + key.upper().replace('-', '_'): value for key, value in headers.items()})

    def _alipay_signed_response(self, operation, fields):
        content = json.dumps(fields, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
        signature = base64.b64encode(self.alipay_key.sign(
            content, padding.PKCS1v15(), hashes.SHA256())).decode('ascii')
        return (b'{"alipay_trade_' + operation.encode('ascii') + b'_response":' + content +
            b',"sign":"' + signature.encode('ascii') + b'"}')

    def _alipay_transport(self, *bodies):
        self.sent = []
        replies = iter(bodies)

        def send(session, request, **kwargs):
            self.assertFalse(connection.in_atomic_block)
            self.assertTrue(kwargs['verify'])
            self.assertFalse(kwargs['allow_redirects'])
            self.assertTrue(kwargs['stream'])
            self.assertEqual(kwargs['timeout'], (5, 15))
            self.assertEqual(dict(kwargs.get('proxies') or {}), {})
            parsed = urlsplit(request.url)
            self.assertEqual((parsed.scheme, parsed.netloc, parsed.path, parsed.query),
                ('https', 'openapi.alipay.com', '/gateway.do', ''))
            form = {key: values[0] for key, values in parse_qs(request.body).items()}
            signature = base64.b64decode(form.pop('sign'), validate=True)
            canonical = '&'.join(f'{key}={form[key]}' for key in sorted(form)).encode('utf-8')
            self.alipay_key.public_key().verify(signature, canonical,
                padding.PKCS1v15(), hashes.SHA256())
            self.sent.append(form['method'])
            response = requests.Response()
            response.status_code = 200
            response.raw = io.BytesIO(next(replies))
            response.url = request.url
            return response

        return patch.object(requests.Session, 'send', autospec=True, side_effect=send)

    def test_drill1_alipay_and_wechat_clock_skew_window(self):
        # Future provider timestamps inside the +30s NTP skew window are accepted;
        # +60s is rejected at the webhook boundary with no exception leak or money.
        self.assertEqual(payments.PAYMENT_CLOCK_SKEW_TOLERANCE_SECONDS, 30)
        for channel in ('alipay', 'wechat'):
            for offset_seconds, accepted in ((10, True), (25, True), (60, False)):
                with self.subTest(channel=channel, offset_seconds=offset_seconds):
                    if channel == 'alipay':
                        account, order, attempt = self._make_attempt('alipay')
                        response = self._post_alipay_webhook(
                            self._alipay_notification(attempt, offset_seconds=offset_seconds))
                        if accepted:
                            self.assertEqual(response.status_code, 200)
                            self.assertEqual(response.content, b'success')
                            fact = PaymentFact.objects.get(order=order)
                            self.assertEqual(fact.paid_at, self.now + timedelta(seconds=offset_seconds))
                            self.assertEqual(fact.disposition, 'accepted')
                            order.refresh_from_db()
                            self.assertEqual(order.status, 'fulfilled')
                            self.assertEqual(order.paid_at, self.now + timedelta(seconds=offset_seconds))
                            attempt.refresh_from_db()
                            self.assertEqual(attempt.state, 'succeeded')
                            self.assertTrue(attempt.events.filter(
                                event_key='sandbox-callback:' + fact.evidence_hash,
                                source='verified_callback', outcome='succeeded').exists())
                        else:
                            self.assertEqual(response.status_code, 400)
                            self.assertEqual(response.content, b'failure')
                            self.assertFalse(PaymentFact.objects.filter(order=order).exists())
                            order.refresh_from_db()
                            self.assertIsNone(order.paid_at)
                            self.assertEqual(order.status, 'pending_payment')
                            attempt.refresh_from_db()
                            self.assertEqual(attempt.state, 'pending')
                            self.assertFalse(attempt.events.exists())
                    else:
                        account, order, attempt = self._make_attempt('wechat')
                        success_time = (self.now + timedelta(seconds=offset_seconds)).isoformat()
                        response = self._wechat_notification(attempt, success_time=success_time)
                        if accepted:
                            self.assertEqual(response.status_code, 204)
                            fact = PaymentFact.objects.get(order=order)
                            self.assertEqual(fact.paid_at, self.now + timedelta(seconds=offset_seconds))
                            self.assertEqual(fact.disposition, 'accepted')
                            order.refresh_from_db()
                            self.assertEqual(order.status, 'fulfilled')
                            attempt.refresh_from_db()
                            self.assertEqual(attempt.state, 'succeeded')
                            self.assertTrue(attempt.events.filter(
                                event_key='wechat-callback:' + fact.evidence_hash,
                                source='verified_callback', outcome='succeeded').exists())
                        else:
                            self.assertEqual(response.status_code, 400)
                            self.assertNotIn(b'RECEIPT_CONFLICT', response.content)
                            self.assertFalse(PaymentFact.objects.filter(order=order).exists())
                            order.refresh_from_db()
                            self.assertIsNone(order.paid_at)
                            self.assertEqual(order.status, 'pending_payment')
                            attempt.refresh_from_db()
                            self.assertEqual(attempt.state, 'pending')
                            self.assertFalse(attempt.events.exists())

    def test_drill2_wechat_replay_fractional_second_jitter_is_idempotent(self):
        account, order, attempt = self._make_attempt('wechat')
        first_paid_at = self.now + timedelta(seconds=10, microseconds=123456)
        second_paid_at = self.now + timedelta(seconds=10, microseconds=654321)
        third_paid_at = self.now + timedelta(seconds=10, microseconds=123457)
        for idx, paid_at in enumerate((first_paid_at, second_paid_at, third_paid_at)):
            response = self._wechat_notification(
                attempt, success_time=paid_at.isoformat(), transaction_id='420000Synthetic2026')
            self.assertEqual(response.status_code, 204, f'replay #{idx} failed: {response.content!r}')
            self.assertNotIn(b'RECEIPT_CONFLICT', response.content)
            self.assertNotIn(b'PAYMENT_CALLBACK_FAILED', response.content)
        self.assertEqual(PaymentFact.objects.filter(order=order).count(), 1)
        fact = PaymentFact.objects.get(order=order)
        self.assertEqual(fact.paid_at, first_paid_at)
        self.assertEqual(fact.disposition, 'accepted')
        order.refresh_from_db()
        self.assertEqual(order.status, 'fulfilled')
        attempt.refresh_from_db()
        self.assertEqual(attempt.state, 'succeeded')
        self.assertFalse(attempt.needs_reconciliation)
        self.assertFalse(attempt.events.exclude(outcome='succeeded').exists())

    def test_drill3_tampered_amount_replay_hard_rejects(self):
        # WeChat: accepted payment replays with amount 732 -> 400, zero conflict rows.
        account, order, attempt = self._make_attempt('wechat')
        first = self._wechat_notification(attempt, success_time=self.now.isoformat(),
            transaction_id='420000Tamper2026')
        self.assertEqual(first.status_code, 204)
        self.assertEqual(PaymentFact.objects.filter(order=order).count(), 1)
        tampered = self._wechat_notification(attempt, success_time=self.now.isoformat(),
            transaction_id='420000Tamper2026', amount_total=732)
        self.assertEqual(tampered.status_code, 400)
        self.assertEqual(PaymentFact.objects.filter(order=order).count(), 1)
        fact = PaymentFact.objects.get(order=order)
        self.assertEqual(fact.amount_minor, 731)
        self.assertEqual(fact.transaction_reference, '420000Tamper2026')
        order.refresh_from_db()
        self.assertEqual(order.status, 'fulfilled')
        self.assertEqual(order.paid_at, self.now)
        with self.assertRaisesRegex(ValueError, '^RECEIPT_CONFLICT$'):
            billing.record_confirmed_payment(account, order.pk, channel='wechat',
                merchant_reference='fixture-shenzhen', transaction_reference='420000Tamper2026',
                amount_minor=732, currency='CNY', paid_at=self.now, evidence_hash='a' * 64)

        # Alipay: accepted payment replays with total_amount 7.32 -> 400 'failure'.
        account2, order2, attempt2 = self._make_attempt('alipay')
        first_alipay = self._post_alipay_webhook(self._alipay_notification(
            attempt2, offset_seconds=0, trade_no='20261016Tamper0001'))
        self.assertEqual(first_alipay.status_code, 200)
        self.assertEqual(first_alipay.content, b'success')
        self.assertEqual(PaymentFact.objects.filter(order=order2).count(), 1)
        tampered_alipay = self._post_alipay_webhook(self._alipay_notification(
            attempt2, offset_seconds=0, trade_no='20261016Tamper0001', total_amount='7.32'))
        self.assertEqual(tampered_alipay.status_code, 400)
        self.assertEqual(tampered_alipay.content, b'failure')
        self.assertEqual(PaymentFact.objects.filter(order=order2).count(), 1)
        fact2 = PaymentFact.objects.get(order=order2)
        self.assertEqual(fact2.amount_minor, 731)
        with self.assertRaisesRegex(ValueError, '^RECEIPT_CONFLICT$'):
            billing.record_confirmed_payment(account2, order2.pk, channel='alipay',
                merchant_reference='fixture-shenzhen',
                transaction_reference=fact2.transaction_reference,
                amount_minor=732, currency='CNY', paid_at=self.now, evidence_hash='b' * 64)

    def test_drill4_production_audit_rows_use_live_prefix(self):
        with override_settings(ENVIRONMENT='production', BILLING_ALIPAY_LIVE_ENABLED=True):
            account, order, attempt = self._make_attempt('alipay', production=True)
            body = self._alipay_notification(attempt, offset_seconds=10,
                trade_no='20261016LivePrefix01',
                app_id=self.alipay_live['app_id'], seller_id=self.alipay_live['seller_id'])
            response = self._post_alipay_webhook(body)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.content, b'success')
            fact = PaymentFact.objects.get(order=order)
            self.assertEqual(fact.disposition, 'accepted')
            self.assertEqual(payments._alipay_event_prefix(), 'live-')
            keys = list(attempt.events.values_list('event_key', flat=True))
            self.assertTrue(keys)
            self.assertTrue(all(key.startswith('live-') for key in keys), keys)
            self.assertIn('live-callback:' + fact.evidence_hash, keys)
            self.assertFalse(attempt.events.filter(event_key__startswith='sandbox-').exists())

    def test_drill4_production_reconciliation_and_refund_read_historical_sandbox_rows(self):
        with override_settings(ENVIRONMENT='production', BILLING_ALIPAY_LIVE_ENABLED=True):
            # Close/reconciliation path resolves historical sandbox-close-* rows.
            account, order, attempt = self._make_attempt('alipay', production=True)
            historical_evidence = 'c' * 64
            PaymentAttemptEvent.objects.create(attempt=attempt, event_key='sandbox-close-claim',
                source='local', outcome='unknown', request_hash='a' * 64, evidence_hash='', applied=True)
            PaymentAttemptEvent.objects.create(attempt=attempt, event_key='sandbox-close-accepted',
                source='provider_close', outcome='unknown', request_hash='b' * 64,
                evidence_hash=historical_evidence, applied=True)
            query_body = self._alipay_signed_response('query', {
                'code': '10000', 'out_trade_no': str(attempt.pk), 'total_amount': '7.31',
                'trade_status': 'TRADE_CLOSED',
                'app_id': self.alipay_live['app_id'], 'seller_id': self.alipay_live['seller_id']})
            with self._alipay_transport(query_body):
                result = payments.close_alipay_payment(account, attempt.pk)
            self.assertEqual(result['status'], 'cancelled')
            self.assertEqual(self.sent, ['alipay.trade.query'])
            accepted = attempt.events.get(event_key='sandbox-close-accepted')
            self.assertEqual(accepted.evidence_hash, historical_evidence)
            live_events = list(attempt.events.filter(event_key__startswith='live-')
                .values_list('event_key', flat=True))
            self.assertEqual(len(live_events), 1, live_events)
            self.assertTrue(live_events[0].startswith('live-query:')
                and live_events[0].endswith(':cancelled'), live_events)
            self.assertFalse(attempt.events.filter(
                event_key__in=('live-close-claim', 'live-close-accepted')).exists())

            # Refund read path resolves historical sandbox-refund-claim without resubmitting.
            account2, order2, attempt2 = self._make_attempt('alipay', production=True)
            payment_response = self._post_alipay_webhook(self._alipay_notification(
                attempt2, offset_seconds=0, trade_no='20261016Refund0001'))
            self.assertEqual(payment_response.status_code, 200)
            self.assertEqual(payment_response.content, b'success')
            self.assertEqual(PaymentFact.objects.filter(order=order2).count(), 1)
            reserved = billing.reserve_credit_refund(account2, order2.pk,
                'psp-refund-' + uuid.uuid4().hex, review_evidence_hash='d' * 64)
            refund = CreditRefund.objects.get(pk=reserved['id'])
            PaymentAttemptEvent.objects.create(attempt=attempt2,
                event_key='sandbox-refund-claim:' + str(refund.pk), source='local',
                outcome='unknown', request_hash='e' * 64, evidence_hash='', applied=True)
            refund_query_body = self._alipay_signed_response('fastpay_refund_query', {
                'code': '10000', 'refund_status': 'REFUND_SUCCESS',
                'out_trade_no': str(attempt2.pk), 'out_request_no': str(refund.pk),
                'trade_no': '20261016Refund0001',
                'total_amount': '7.31',
                'refund_amount': payments.alipay_amount(refund.amount_minor),
                'app_id': self.alipay_live['app_id'], 'seller_id': self.alipay_live['seller_id']})
            with self._alipay_transport(refund_query_body):
                resolved = payments.submit_alipay_refund(account2, refund.pk)
            self.assertEqual(resolved['state'], 'refunded')
            self.assertEqual(self.sent, ['alipay.trade.fastpay.refund.query'])
            refund.refresh_from_db()
            self.assertEqual(refund.state, 'refunded')
            self.assertTrue(attempt2.events.filter(
                event_key='sandbox-refund-claim:' + str(refund.pk)).exists())
            self.assertFalse(attempt2.events.filter(
                event_key__startswith='live-refund-').exists())
