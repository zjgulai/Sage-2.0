"""Wave E end-to-end controlled supply activation & emergency rollback verification suite.

Verifies:
  1. `store_provision_review_staff` dry-run, pairwise/DB SoD fail-closed validation,
     and idempotent `--confirm` provisioning with unusable passwords.
  2. Three-role Separation of Duties (`submitted_by != verified_by != decided_by`).
  3. Master activation gate (`STORE_SUPPLY_ACTIVATION_ENABLED=False` by default) blocking
     HTTP `decide(publish)`, CLI `store_workflow_status listed`, and `store_supply_activate listed`.
  4. Controlled activation of all 6 MVP workflows under `STORE_SUPPLY_ACTIVATION_ENABLED=True`
     while `STORE_WORKFLOW_LIVE_CHARGE_ENABLED` remains strictly `False`, verifying formal prices
     and architecture-perspective `soul_capability_ids`.
  5. Placeholder-priced workflows (`storyboard` / `viral-remake`) remaining `preparing` and
     failing closed with `409 GATE_PRICING_PLACEHOLDER_BLOCKED`.
  6. Emergency circuit-breaker rollback (`listed -> preparing`) succeeding via both
     `store_workflow_status` and `store_supply_activate` when `STORE_SUPPLY_ACTIVATION_ENABLED=False`.
"""

from __future__ import annotations

from io import StringIO
import json
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, TestCase, override_settings

from .desktop_governance.models import CapabilityCandidateRecord
from .models import AuditEvent, StoreWorkflow
from .store_v2_registry import REGISTRY_BY_SLUG

PRODUCER_SPEC = 'zhi_yin:zhi_yin@synthetic.sage.invalid:职音'
VERIFIER_SPEC = 'li_liang:li_liang@synthetic.sage.invalid:李梁'
PUBLISHER_SPEC = 'zhou_jian:zhou_jian@synthetic.sage.invalid:周健'

MVP_WORKFLOW_EXPECTATIONS: tuple[tuple[str, int, list[str]], ...] = (
    ('voc-opportunity-insight', 200, ['D04-06']),
    ('user-sentiment-analysis', 200, ['D02-01']),
    ('data-collect', 20, ['D06-11']),
    ('voc-nps-estimation', 150, ['D04-06']),
    ('content-review', 10, ['D04-09']),
    ('ad-diagnosis', 200, ['D04-12']),
)

NON_MVP_WORKFLOWS: tuple[str, ...] = ('storyboard', 'viral-remake')


def _five_gates_passed_payload() -> dict:
    return {
        'gates_checklist': {
            'gate_1_contract_and_pricing': {
                'passed': True,
                'status': 'passed',
                'evidence': 'Wave E contract and formal pricing verified clean.',
            },
            'gate_2_clean_room_provenance': {
                'passed': True,
                'status': 'passed',
                'evidence': 'Zero customer brand or real SKU provenance verified.',
            },
            'gate_3_d64_synthetic_fixture': {
                'passed': True,
                'status': 'passed',
                'evidence': 'Synthetic benchmark SYN0000101-103 verified.',
            },
            'gate_4_cost_quota_and_appeal': {
                'passed': True,
                'status': 'passed',
                'evidence': 'Quota caps, ledger isolation, and appeal policy verified.',
            },
            'gate_5_d04_05_seller_redaction': {
                'passed': True,
                'status': 'passed',
                'evidence': 'D04-05 seller redaction scan verified zero leaks.',
            },
        }
    }


class StoreWaveEActivationTests(TestCase):
    def _run_provision(self, *args, **kwargs) -> dict:
        out = StringIO()
        call_command('store_provision_review_staff', *args, stdout=out, **kwargs)
        return json.loads(out.getvalue())

    def _staff_client(self, user) -> tuple[Client, dict[str, str]]:
        client = Client(enforce_csrf_checks=True)
        client.force_login(user)
        csrf_token = client.get('/api/auth/session').json()['csrf_token']
        return client, {'HTTP_X_CSRFTOKEN': csrf_token}

    def _submit_and_verify(
        self,
        producer_client: Client,
        producer_headers: dict[str, str],
        verifier_client: Client,
        verifier_headers: dict[str, str],
        slug: str,
    ) -> str:
        versions = REGISTRY_BY_SLUG[slug]['versions']
        created = producer_client.post(
            '/api/store/internal/official/reviews',
            data=json.dumps({
                'candidate_slug': slug,
                'asset_kind': 'workflow',
                'capability_standard_version': versions['capability_standard_version'],
                'solution_release_version': versions['solution_release_version'],
                'engine_interface_version': versions['engine_interface_version'],
                'submission_notes': f'Wave E synthetic fixture SYN0000101 admission for {slug}.',
            }),
            content_type='application/json',
            **producer_headers,
        )
        self.assertEqual(created.status_code, 201, created.content)
        review_number = created.json()['review']['review_number']

        verified = verifier_client.post(
            f'/api/store/internal/official/reviews/{review_number}/verify',
            data=json.dumps(_five_gates_passed_payload()),
            content_type='application/json',
            **verifier_headers,
        )
        self.assertEqual(verified.status_code, 200, verified.content)
        self.assertEqual(verified.json()['review']['verdict'], 'verified_ready')
        return review_number

    def test_wave_e_staff_provisioning_sod_activation_and_emergency_rollback(self):
        user_model = get_user_model()
        initial_user_count = user_model.objects.count()

        # 1. Dry-run creates 0 users; duplicate username/email fail closed
        dry_plan = self._run_provision(
            submitted_by=PRODUCER_SPEC,
            verified_by=VERIFIER_SPEC,
            decided_by=PUBLISHER_SPEC,
        )
        self.assertTrue(dry_plan['dry_run'])
        self.assertFalse(dry_plan['confirmed'])
        self.assertEqual(user_model.objects.count(), initial_user_count)

        with self.assertRaisesMessage(CommandError, 'SEPARATION_OF_DUTIES_VIOLATION'):
            self._run_provision(
                submitted_by=PRODUCER_SPEC,
                verified_by='ZHI_YIN:other@synthetic.sage.invalid:重名冲突',
                decided_by=PUBLISHER_SPEC,
                confirm=True,
            )

        with self.assertRaisesMessage(CommandError, 'SEPARATION_OF_DUTIES_VIOLATION'):
            self._run_provision(
                submitted_by=PRODUCER_SPEC,
                verified_by=VERIFIER_SPEC,
                decided_by='dup_mail:LI_LIANG@synthetic.sage.invalid:重邮冲突',
                confirm=True,
            )
        self.assertEqual(user_model.objects.count(), initial_user_count)

        # Idempotent --confirm provisioning of zhi_yin / li_liang / zhou_jian
        first_confirm = self._run_provision(
            submitted_by=PRODUCER_SPEC,
            verified_by=VERIFIER_SPEC,
            decided_by=PUBLISHER_SPEC,
            confirm=True,
        )
        self.assertFalse(first_confirm['dry_run'])
        self.assertTrue(first_confirm['confirmed'])
        self.assertEqual(first_confirm['distinct_staff_count'], 3)
        self.assertEqual(user_model.objects.count(), initial_user_count + 3)

        second_confirm = self._run_provision(
            submitted_by=PRODUCER_SPEC,
            verified_by=VERIFIER_SPEC,
            decided_by=PUBLISHER_SPEC,
            confirm=True,
        )
        self.assertEqual(user_model.objects.count(), initial_user_count + 3)
        self.assertEqual(
            [r['user_id'] for r in first_confirm['roles']],
            [r['user_id'] for r in second_confirm['roles']],
        )
        self.assertEqual(
            AuditEvent.objects.filter(action='store.review_staff_provisioned').count(),
            2,
        )

        zhi_yin = user_model.objects.get(username='zhi_yin')
        li_liang = user_model.objects.get(username='li_liang')
        zhou_jian = user_model.objects.get(username='zhou_jian')
        for actor, expected_name in (
            (zhi_yin, '职音'),
            (li_liang, '李梁'),
            (zhou_jian, '周健'),
        ):
            self.assertTrue(actor.is_staff)
            self.assertTrue(actor.is_active)
            self.assertFalse(actor.has_usable_password())
            self.assertEqual(actor.first_name, expected_name)
        self.assertEqual(len({zhi_yin.pk, li_liang.pk, zhou_jian.pk}), 3)

        c_prod, h_prod = self._staff_client(zhi_yin)
        c_ver, h_ver = self._staff_client(li_liang)
        c_pub, h_pub = self._staff_client(zhou_jian)

        # 2. Three-role SoD defense
        probe_versions = REGISTRY_BY_SLUG['content-review']['versions']
        probe_sub = c_prod.post(
            '/api/store/internal/official/reviews',
            data=json.dumps({
                'candidate_slug': 'content-review',
                'asset_kind': 'workflow',
                'capability_standard_version': probe_versions['capability_standard_version'],
                'solution_release_version': probe_versions['solution_release_version'],
                'engine_interface_version': probe_versions['engine_interface_version'],
                'submission_notes': 'Wave E SoD and master-switch guard probe SYN0000101.',
            }),
            content_type='application/json',
            **h_prod,
        )
        self.assertEqual(probe_sub.status_code, 201, probe_sub.content)
        probe_orv = probe_sub.json()['review']['review_number']

        self_verify = c_prod.post(
            f'/api/store/internal/official/reviews/{probe_orv}/verify',
            data=json.dumps(_five_gates_passed_payload()),
            content_type='application/json',
            **h_prod,
        )
        self.assertEqual(
            (self_verify.status_code, self_verify.json()['error']['code']),
            (409, 'SEPARATION_OF_DUTIES_VIOLATION'),
        )

        ver_ok = c_ver.post(
            f'/api/store/internal/official/reviews/{probe_orv}/verify',
            data=json.dumps(_five_gates_passed_payload()),
            content_type='application/json',
            **h_ver,
        )
        self.assertEqual(ver_ok.status_code, 200, ver_ok.content)

        verifier_publish = c_ver.post(
            f'/api/store/internal/official/reviews/{probe_orv}/decide',
            data=json.dumps({'verdict': 'publish', 'decision_reason': '独立验收人越权终裁探测'}),
            content_type='application/json',
            **h_ver,
        )
        self.assertEqual(
            (verifier_publish.status_code, verifier_publish.json()['error']['code']),
            (409, 'SEPARATION_OF_DUTIES_VIOLATION'),
        )

        # 3. Master activation switch default False blocks HTTP publish & both CLI activators
        self.assertFalse(settings.STORE_SUPPLY_ACTIVATION_ENABLED)
        self.assertFalse(settings.STORE_WORKFLOW_LIVE_CHARGE_ENABLED)

        disabled_pub = c_pub.post(
            f'/api/store/internal/official/reviews/{probe_orv}/decide',
            data=json.dumps({'verdict': 'publish', 'decision_reason': '总闸关闭态探测'}),
            content_type='application/json',
            **h_pub,
        )
        self.assertEqual(
            (disabled_pub.status_code, disabled_pub.json()['error']['code']),
            (409, 'STORE_SUPPLY_ACTIVATION_DISABLED'),
        )
        self.assertEqual(StoreWorkflow.objects.get(pk='content-review').status, 'preparing')

        with self.assertRaisesMessage(CommandError, 'STORE_SUPPLY_ACTIVATION_DISABLED'):
            call_command(
                'store_workflow_status',
                'content-review',
                'listed',
                operator='zhou_jian',
                reason='Master switch off must fail closed',
                confirm=True,
                stdout=StringIO(),
            )
        with self.assertRaisesMessage(CommandError, 'STORE_SUPPLY_ACTIVATION_DISABLED'):
            call_command(
                'store_supply_activate',
                'content-review',
                'listed',
                operator='zhou_jian',
                reason='Master switch off must fail closed',
                confirm=True,
                stdout=StringIO(),
            )

        # 4. Controlled activation of all 6 MVP workflows under STORE_SUPPLY_ACTIVATION_ENABLED=True
        with override_settings(STORE_SUPPLY_ACTIVATION_ENABLED=True):
            self.assertFalse(settings.STORE_WORKFLOW_LIVE_CHARGE_ENABLED)
            for slug, _, _ in MVP_WORKFLOW_EXPECTATIONS:
                orv = self._submit_and_verify(c_prod, h_prod, c_ver, h_ver, slug)
                decided = c_pub.post(
                    f'/api/store/internal/official/reviews/{orv}/decide',
                    data=json.dumps({
                        'verdict': 'publish',
                        'decision_reason': f'Wave E formal 3-staff 5-gate admission for {slug}.',
                    }),
                    content_type='application/json',
                    **h_pub,
                )
                self.assertEqual(decided.status_code, 200, decided.content)
                self.assertEqual(decided.json()['review']['verdict'], 'publish')

            # 5. Public catalog & staff architecture perspective assertions
            public_catalog = self.client.get('/api/store/v1/catalog').json()
            public_by_slug = {it['slug']: it for it in public_catalog['items']}

            arch_resp = c_pub.get('/api/store/v1/catalog?perspective=architecture')
            self.assertEqual(arch_resp.status_code, 200, arch_resp.content)
            arch_by_slug = {it['slug']: it for it in arch_resp.json()['items']}

            for slug, expected_price, expected_soul_caps in MVP_WORKFLOW_EXPECTATIONS:
                item = public_by_slug[slug]
                self.assertEqual(item['legacy_workflow_status'], 'listed', slug)
                self.assertEqual(item['declared_supply_state'], 'runnable', slug)
                self.assertIs(item['pricing']['price_placeholder'], False, slug)
                self.assertEqual(item['pricing']['unit_price_credits'], expected_price, slug)
                self.assertEqual(
                    arch_by_slug[slug]['trace_meta']['soul_capability_ids'],
                    expected_soul_caps,
                    slug,
                )

            # 6. storyboard (ST-002) & viral-remake (ST-005) stay preparing by default; placeholder guard verified via patch
            for blocked_slug in NON_MVP_WORKFLOWS:
                item = public_by_slug[blocked_slug]
                self.assertEqual(item['legacy_workflow_status'], 'preparing', blocked_slug)
                self.assertEqual(item['declared_supply_state'], 'preparing', blocked_slug)
                self.assertIs(item['pricing']['price_placeholder'], False, blocked_slug)

                blocked_orv = self._submit_and_verify(c_prod, h_prod, c_ver, h_ver, blocked_slug)
                with mock.patch.dict('backend.store_catalog.PRICES', {blocked_slug: (300, True)}):
                    blocked_res = c_pub.post(
                        f'/api/store/internal/official/reviews/{blocked_orv}/decide',
                        data=json.dumps({
                            'verdict': 'publish',
                            'decision_reason': f'Placeholder price guard probe for {blocked_slug}.',
                        }),
                        content_type='application/json',
                        **h_pub,
                    )
                self.assertEqual(
                    (blocked_res.status_code, blocked_res.json()['error']['code']),
                    (409, 'GATE_PRICING_PLACEHOLDER_BLOCKED'),
                    blocked_slug,
                )
                self.assertEqual(StoreWorkflow.objects.get(pk=blocked_slug).status, 'preparing')

        # 7. Outside override_settings (STORE_SUPPLY_ACTIVATION_ENABLED=False): emergency rollback works
        self.assertFalse(settings.STORE_SUPPLY_ACTIVATION_ENABLED)
        out_wf = StringIO()
        call_command(
            'store_workflow_status',
            'voc-opportunity-insight',
            'preparing',
            operator='zhou_jian',
            reason='Wave E emergency circuit breaker via store_workflow_status',
            confirm=True,
            stdout=out_wf,
        )
        wf_rb = json.loads(out_wf.getvalue())
        self.assertEqual(
            (wf_rb['from_status'], wf_rb['to_status'], wf_rb['changed']),
            ('listed', 'preparing', True),
        )
        self.assertEqual(StoreWorkflow.objects.get(pk='voc-opportunity-insight').status, 'preparing')
        latest_voc = (
            CapabilityCandidateRecord.objects.filter(slug='voc-opportunity-insight')
            .order_by('-recorded_at', '-id')
            .first()
        )
        self.assertIsNotNone(latest_voc)
        self.assertEqual(latest_voc.admission_state, 'withdrawn')

        out_sup = StringIO()
        call_command(
            'store_supply_activate',
            'content-review',
            'preparing',
            operator='zhou_jian',
            reason='Wave E emergency circuit breaker via store_supply_activate',
            confirm=True,
            stdout=out_sup,
        )
        sup_rb = json.loads(out_sup.getvalue())
        self.assertEqual(
            (sup_rb['from_status'], sup_rb['to_status'], sup_rb['changed']),
            ('listed', 'preparing', True),
        )
        self.assertEqual(StoreWorkflow.objects.get(pk='content-review').status, 'preparing')
        latest_cr = (
            CapabilityCandidateRecord.objects.filter(slug='content-review')
            .order_by('-recorded_at', '-id')
            .first()
        )
        self.assertIsNotNone(latest_cr)
        self.assertEqual(latest_cr.admission_state, 'withdrawn')
