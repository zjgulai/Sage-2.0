"""Declarative 6-class Catalog API (/api/store/v1/catalog & /api/store/v1/catalog/<slug>).

Fuses real-time DB StoreWorkflow status, StoreBetaAccess, StoreTrialUse, desktop_governance
read-only workspace state, and CapabilityCandidateRecord ledger projections with the
versioned 6-class asset registry while enforcing D04-05 outbound redaction.
"""

from __future__ import annotations

from fractions import Fraction
import math
import uuid
from typing import Any

from django.conf import settings
from django.http import HttpRequest, JsonResponse

from . import store_catalog, store_review, store_runs, store_sdp01_adapter, store_sentiment, store_v13_executors
from .desktop_governance.models import (
    CapabilityCandidateRecord,
    CompetencyEvidenceRecord,
    ConnectorConnection,
    KnowledgeBase,
    WorkflowRef,
)
from .http import error
from .models import (
    Membership,
    StoreAccessReceipt,
    StoreApiKey,
    StoreDemandSignup,
    StoreWorkflow,
)
from .store_skill_tier_policy import project_skill_tier_metadata
from .store_v2_registry import (
    ASSET_KINDS,
    ASSET_REGISTRY,
    BIZ_DOMAIN_BY_ID,
    BIZ_DOMAIN_ID_BY_LABEL,
    REGISTRY_BY_SLUG,
    SOLUTION_BUNDLES,
    load_specialist_composition,
    resolve_bundle_public_seat_labels,
    resolve_registry_slug,
)
from .store_v2_serializers import (
    resolve_catalog_perspective,
    seller_json_response,
    staff_trace_json_response,
)

ALLOWED_LIST_PARAMS: frozenset[str] = frozenset({
    'lang',
    'kind',
    'asset_type',
    'domain',
    'biz_domain',
    'problem_family',
    'platform',
    'channel',
    'market',
    'state',
    'supply_state',
    'interface_l4',
    'q',
    'page',
    'page_size',
    'perspective',
})

ALLOWED_DETAIL_PARAMS: frozenset[str] = frozenset({
    'lang',
    'perspective',
})

ALLOWED_SUPPLY_STATES: frozenset[str] = frozenset({
    'runnable',
    'preparing',
    'explicit_gap',
})


def _validate_single_query_params(request: HttpRequest, allowed: frozenset[str]) -> dict[str, str]:
    unknown = set(request.GET.keys()) - allowed
    if unknown:
        raise ValueError('INVALID_REQUEST')
    out: dict[str, str] = {}
    for key in request.GET.keys():
        values = request.GET.getlist(key)
        if len(values) > 1:
            raise ValueError('INVALID_REQUEST')
        out[key] = values[0].strip()
    return out


def _resolve_optional_member(request: HttpRequest) -> Membership | None:
    if not getattr(request, 'user', None) or not request.user.is_authenticated:
        return None
    header_account = request.headers.get('X-Billing-Account', '').strip()
    if header_account:
        try:
            acct_uuid = uuid.UUID(header_account)
        except ValueError:
            return None
        return (
            Membership.objects.select_related('account')
            .filter(user=request.user, account_id=acct_uuid, is_active=True)
            .first()
        )
    session_account = request.session.get('active_account_id')
    if session_account:
        member = (
            Membership.objects.select_related('account')
            .filter(user=request.user, account_id=session_account, is_active=True)
            .first()
        )
        if member is not None:
            return member
    return (
        Membership.objects.select_related('account')
        .filter(user=request.user, is_active=True)
        .order_by('id')
        .first()
    )


def _executor_configured(slug: str) -> bool:
    if slug == 'content-review':
        return bool(store_review.configured())
    if slug == store_runs.SENTIMENT_SLUG:
        return bool(store_sentiment.configured())
    if slug in store_v13_executors.V13_SLUGS:
        return bool(store_v13_executors.configured(slug))
    if slug in store_sdp01_adapter.MULTISLICE_BUNDLE_SLUGS:
        return store_sdp01_adapter.is_multislice_bundle_enabled() and store_sdp01_adapter.substrate_live_ready(slug)
    return False


def _load_workspace_context(request: HttpRequest, member: Membership | None) -> dict[str, Any]:
    account = member.account if member is not None else None
    workflows_by_slug = {row.slug: row for row in StoreWorkflow.objects.all()}

    latest_candidates: dict[str, CapabilityCandidateRecord] = {}
    for cand in CapabilityCandidateRecord.objects.all().order_by('-recorded_at', '-id'):
        latest_candidates.setdefault(cand.slug, cand)
    published_candidates: dict[str, CapabilityCandidateRecord] = {
        slug_key: cand
        for slug_key, cand in latest_candidates.items()
        if cand.admission_state == 'published'
    }

    candidate_refs = [c.candidate_ref for c in published_candidates.values()]
    evidence_by_ref: dict[str, list[dict[str, str]]] = {}
    if candidate_refs:
        for ev in CompetencyEvidenceRecord.objects.filter(
            candidate_ref__in=candidate_refs, verdict='passed'
        ).order_by('-recorded_at'):
            evidence_by_ref.setdefault(ev.candidate_ref, []).append({
                'evidence_kind': ev.evidence_kind,
                'verdict': ev.verdict,
                'public_summary_zh': ev.public_summary_zh,
                'public_summary_en': ev.public_summary_en,
            })

    signups_by_slug: dict[str, dict[str, Any]] = {}
    if getattr(request, 'user', None) and request.user.is_authenticated:
        for s in StoreDemandSignup.objects.filter(user=request.user):
            signups_by_slug[s.workflow_id] = {
                'notify': s.notify,
                'created_at': s.created_at.isoformat(),
            }

    beta_set: set[str] = set()
    mounted_slugs: set[str] = set()
    pending_mount_slugs: set[str] = set()
    authorized_connectors: set[str] = set()
    has_sage_pack_kb = False
    has_active_api_key = False
    funding_snapshot: dict[str, Any] | None = None

    if account is not None:
        beta_set = store_runs.beta_slugs(account)
        mounted_slugs.update(
            WorkflowRef.objects.filter(account=account, enabled=True).values_list('workflow_slug', flat=True)
        )
        for rcpt in StoreAccessReceipt.objects.filter(
            account=account,
            overall_state__in=('succeeded', 'partial_blocked', 'pending'),
        ).order_by('-created_at')[:20]:
            for item_rcpt in rcpt.item_receipts_json or []:
                if not isinstance(item_rcpt, dict):
                    continue
                r_slug = str(item_rcpt.get('slug') or '')
                r_state = str(item_rcpt.get('state') or '')
                if r_slug and r_state == 'succeeded':
                    mounted_slugs.add(r_slug)
                elif r_slug and r_state == 'pending' and r_slug not in mounted_slugs:
                    pending_mount_slugs.add(r_slug)

        authorized_connectors = set(
            ConnectorConnection.objects.filter(
                account=account,
                auth_state='authorized',
                permission_tier='read_only',
                revoked_at__isnull=True,
            ).values_list('connector_type', flat=True)
        )
        has_sage_pack_kb = KnowledgeBase.objects.filter(account=account, scope='sage_pack').exists()
        has_active_api_key = StoreApiKey.objects.filter(account=account, revoked_at__isnull=True).exists()
        funding_snapshot = store_runs.funding(account, 'web', member)

    return {
        'member': member,
        'account': account,
        'workflows_by_slug': workflows_by_slug,
        'published_candidates': published_candidates,
        'evidence_by_ref': evidence_by_ref,
        'signups_by_slug': signups_by_slug,
        'beta_set': beta_set,
        'mounted_slugs': mounted_slugs,
        'pending_mount_slugs': pending_mount_slugs,
        'authorized_connectors': authorized_connectors,
        'has_sage_pack_kb': has_sage_pack_kb,
        'has_active_api_key': has_active_api_key,
        'funding_snapshot': funding_snapshot,
    }


def _gate_passed(dimension: str, order: int) -> dict[str, Any]:
    return {
        'dimension': dimension,
        'order': order,
        'state': 'passed',
        'blocker_reason': None,
        'owner_role': None,
        'remediation_action': None,
    }


def _gate_na(dimension: str, order: int) -> dict[str, Any]:
    return {
        'dimension': dimension,
        'order': order,
        'state': 'not_applicable',
        'blocker_reason': None,
        'owner_role': None,
        'remediation_action': None,
    }


def _gate_unmet(
    dimension: str,
    order: int,
    state: str,
    *,
    blocker_reason: str,
    owner_role: str,
    action_code: str,
    label_zh: str,
    label_en: str,
    target_route: str,
) -> dict[str, Any]:
    return {
        'dimension': dimension,
        'order': order,
        'state': state,
        'blocker_reason': blocker_reason,
        'owner_role': owner_role,
        'remediation_action': {
            'action_code': action_code,
            'label_zh': label_zh,
            'label_en': label_en,
            'target_route': target_route,
        },
    }


def _is_slug_reusable_in_workspace(slug: str, ctx: dict[str, Any]) -> tuple[bool, str]:
    reg = REGISTRY_BY_SLUG.get(slug)
    if reg and reg.get('builtin_sage_pack'):
        return True, 'sage_pack_builtin'
    if slug == 'web-direct-upload-channel':
        return True, 'platform_builtin_channel'
    if slug == 'store-remote-mcp-gateway' and ctx['has_active_api_key']:
        return True, 'active_store_api_key'
    if slug in ctx['mounted_slugs']:
        return True, 'desktop_access_receipt'
    if reg and reg.get('required_connectors'):
        req_conns = set(reg['required_connectors'])
        if req_conns and req_conns.issubset(ctx['authorized_connectors']):
            return True, 'authorized_readonly_connector'
    return False, 'access_plan_required'


def _project_catalog_item(
    entry: dict[str, Any],
    *,
    lang: str,
    include_trace: bool,
    ctx: dict[str, Any],
) -> dict[str, Any]:
    slug = entry['slug']
    asset_kind = entry['asset_kind']
    runnable_slugs = store_runs.effective_runnable_slugs()
    is_en = lang == 'en'
    account = ctx['account']
    wf_row: StoreWorkflow | None = ctx['workflows_by_slug'].get(slug)

    # Dynamic version projection from published CapabilityCandidateRecord if present
    versions = dict(entry['versions'])
    published_cand: CapabilityCandidateRecord | None = ctx['published_candidates'].get(slug)
    if published_cand is not None:
        versions = {
            'capability_standard_version': published_cand.capability_standard_version,
            'solution_release_version': published_cand.solution_release_version,
            'engine_interface_version': published_cand.engine_interface_version,
        }

    # 1. Compute declared_supply_state & legacy_workflow_status
    legacy_workflow_status: str | None = None
    is_beta_account = False
    if entry['static_supply_state'] == 'explicit_gap' and published_cand is None:
        declared_supply_state = 'explicit_gap'
    elif asset_kind == 'workflow' and wf_row is not None:
        legacy_workflow_status = wf_row.status
        if slug not in runnable_slugs:
            # Pure registry workflows (storyboard, viral-remake) stay preparing unless bundle flag is on
            declared_supply_state = 'preparing'
        else:
            is_beta_account = slug in ctx['beta_set']
            if wf_row.status == 'listed' or is_beta_account:
                declared_supply_state = 'runnable'
            else:
                declared_supply_state = 'preparing'
    else:
        if published_cand is not None:
            declared_supply_state = 'runnable'
        else:
            declared_supply_state = entry['static_supply_state']

    # 2. Pricing & trial calculation
    if asset_kind == 'workflow' and slug in store_catalog.PRICES:
        unit_price, price_placeholder = store_catalog.PRICES[slug]
        desc = store_catalog.describe(slug, 'en' if is_en else 'zh')
        trial_supported = slug == 'content-review'
        trial_units = store_runs.TRIAL_UNITS if trial_supported else 0
        if account is not None and wf_row is not None and trial_supported and declared_supply_state == 'runnable':
            is_trial_avail = bool(store_runs.trial_available(account, wf_row))
        else:
            is_trial_avail = trial_supported and account is None and declared_supply_state == 'runnable'
        pricing = {
            'billing_mode': 'per_outcome_unit',
            'unit_label': desc['unit'],
            'unit_price_credits': unit_price,
            'price_placeholder': price_placeholder,
            'display_text': desc['price'],
            'counts_as': desc['counts_as'],
            'not_charged_rules': desc['not_charged'],
            'trial_units': trial_units,
            'trial_available': is_trial_avail,
            'appeal_policy': desc['appeal'],
        }
    else:
        unit_price = entry.get('unit_price_credits', 0)
        price_placeholder = False
        is_trial_avail = False
        pricing = {
            'billing_mode': entry.get('billing_mode', 'included_with_workspace'),
            'unit_label': entry['unit_label_en'] if is_en else entry['unit_label_zh'],
            'unit_price_credits': unit_price,
            'price_placeholder': False,
            'display_text': '0 credit' if unit_price == 0 else f'{unit_price} credits',
            'counts_as': entry['l4_en'] if is_en else entry['l4_zh'],
            'not_charged_rules': (
                'Declarative workspace assets do not incur per-run outcome deductions.'
                if is_en
                else '声明式工作区资产与知识包不单独产生按次结果扣费。'
            ),
            'trial_units': 0,
            'trial_available': False,
            'appeal_policy': store_catalog.APPEAL[1 if is_en else 0],
        }

    # 3. Quota & daily limit check for runtime_gate_state and Gate #4
    daily_limit_exhausted = False
    funding_sufficient = True
    if account is not None and asset_kind == 'workflow' and slug in runnable_slugs:
        if slug == 'content-review':
            used_acct = store_runs.daily_used(account, workflow=slug)
            used_site = store_runs.daily_used(workflow=slug)
            if (
                used_acct >= settings.STORE_REVIEW_DAILY_IMAGES
                or used_site >= settings.STORE_REVIEW_DAILY_SITE_IMAGES
            ):
                daily_limit_exhausted = True
        funding_info = ctx['funding_snapshot'] or {'available': '0'}
        avail_credits = Fraction(str(funding_info.get('available', '0')))
        if not is_beta_account and not is_trial_avail and avail_credits < Fraction(unit_price):
            funding_sufficient = False

    # 4. Orthogonal runtime_gate_state calculation (NEVER returns 'runnable'; never lies green)
    engine_configured = _executor_configured(slug) if (asset_kind == 'workflow' and slug in runnable_slugs) else False
    if (
        declared_supply_state == 'explicit_gap'
        or (asset_kind == 'workflow' and slug not in runnable_slugs)
        or asset_kind in ('knowledge_base', 'extension_package')
    ):
        runtime_gate_state = 'not_executable'
    elif asset_kind == 'workflow' and slug in runnable_slugs:
        if declared_supply_state != 'runnable' or not engine_configured:
            runtime_gate_state = 'degraded_sample_only'
        elif account is None or daily_limit_exhausted or not funding_sufficient:
            runtime_gate_state = 'blocked_prerequisite'
        else:
            runtime_gate_state = 'ready'
    else:
        if declared_supply_state == 'preparing':
            runtime_gate_state = 'degraded_sample_only'
        else:
            req_conns = set(entry.get('required_connectors') or ())
            if req_conns and not req_conns.issubset(ctx['authorized_connectors']):
                runtime_gate_state = 'blocked_prerequisite'
            else:
                runtime_gate_state = 'ready'

    # 5. Workspace reuse diff calculation
    reuse_items: list[dict[str, str]] = []
    reused_count = 0
    delta_count = 0
    seen_reuse_slugs: set[str] = set()
    for dep in entry['dependencies']['all']:
        d_slug = dep['slug']
        d_kind = dep['asset_kind']
        seen_reuse_slugs.add(d_slug)
        reused, source = _is_slug_reusable_in_workspace(d_slug, ctx)
        if reused:
            reused_count += 1
            reuse_items.append({
                'slug': d_slug,
                'asset_kind': d_kind,
                'status': 'reused_in_workspace',
                'source': source,
            })
        else:
            delta_count += 1
            reuse_items.append({
                'slug': d_slug,
                'asset_kind': d_kind,
                'status': 'delta_new_mount',
                'source': 'access_plan_required',
            })
    if slug not in seen_reuse_slugs:
        self_reused, self_source = _is_slug_reusable_in_workspace(slug, ctx)
        if self_reused:
            reused_count += 1
            reuse_items.append({
                'slug': slug,
                'asset_kind': asset_kind,
                'status': 'reused_in_workspace',
                'source': self_source,
            })
        else:
            delta_count += 1
            reuse_items.append({
                'slug': slug,
                'asset_kind': asset_kind,
                'status': 'delta_new_mount',
                'source': 'access_plan_required',
            })

    workspace_reuse = {
        'evaluated': account is not None,
        'reused_count': reused_count,
        'delta_count': delta_count,
        'items': reuse_items,
    }

    # 6. 7-dimension gates (mounted, authorized, scoped, quota_ready, engine_ready, compliance_ready, available)
    gates_7d: list[dict[str, Any]] = []

    # Gate 1: mounted
    is_mounted, _ = _is_slug_reusable_in_workspace(slug, ctx)
    if is_mounted:
        gates_7d.append(_gate_passed('mounted', 1))
    elif slug in ctx['pending_mount_slugs']:
        gates_7d.append(_gate_unmet(
            'mounted',
            1,
            'pending',
            blocker_reason='桌面端已认领接入计划，正在等待宿主挂载完成回执。',
            owner_role='workspace_admin',
            action_code='VERIFY_ACCESS_RECEIPT',
            label_zh='查看桌面端挂载回执进度',
            label_en='Check desktop mount receipt',
            target_route=f'/store/access/?slug={slug}',
        ))
    else:
        gates_7d.append(_gate_unmet(
            'mounted',
            1,
            'blocked',
            blocker_reason='当前工作区尚未收到桌面端挂载回执（支持先在网页查看合成样例）。',
            owner_role='workspace_admin',
            action_code='CREATE_ACCESS_PLAN',
            label_zh='生成桌面接入计划',
            label_en='Create desktop access plan',
            target_route=f'/store/access/?slug={slug}',
        ))

    # Gate 2: authorized
    req_connectors = set(entry.get('required_connectors') or ())
    if not req_connectors or req_connectors.issubset(ctx['authorized_connectors']):
        gates_7d.append(_gate_passed('authorized', 2))
    else:
        missing_conn = sorted(req_connectors - ctx['authorized_connectors'])[0]
        gates_7d.append(_gate_unmet(
            'authorized',
            2,
            'blocked',
            blocker_reason=f'缺少必需的只读数据源连接器授权（{missing_conn}）。',
            owner_role='workspace_admin',
            action_code='AUTHORIZE_READONLY_CONNECTOR',
            label_zh='配置只读数据源连接',
            label_en='Authorize read-only connector',
            target_route=f'/store/access/?slug={slug}#connectors',
        ))

    # Gate 3: scoped
    gates_7d.append(_gate_passed('scoped', 3))

    # Gate 4: quota_ready
    if unit_price == 0 and asset_kind != 'workflow':
        gates_7d.append(_gate_passed('quota_ready', 4))
    elif account is None:
        gates_7d.append(_gate_unmet(
            'quota_ready',
            4,
            'pending',
            blocker_reason='当前为未登录访客视角，登录后可核验账户可用 credits 与免费试用额度。',
            owner_role='billing_admin',
            action_code='SIGN_IN_TO_CHECK_QUOTA',
            label_zh='登录核验账户额度',
            label_en='Sign in to check credits & trial quota',
            target_route=f'/pages/auth.html?return=/store/detail/{slug}/',
        ))
    elif daily_limit_exhausted or not funding_sufficient:
        reason = (
            '今日审核配额已达上限，请次日再试或查看合成样例。'
            if daily_limit_exhausted
            else '当前计费账户可用 credits 不足且无剩余首单免费试用额度。'
        )
        gates_7d.append(_gate_unmet(
            'quota_ready',
            4,
            'blocked',
            blocker_reason=reason,
            owner_role='billing_admin',
            action_code='CHECK_QUOTA_AND_ENTITLEMENTS',
            label_zh='查看权益与配额状态',
            label_en='Check quota and entitlements',
            target_route='/store/entitlements/',
        ))
    else:
        gates_7d.append(_gate_passed('quota_ready', 4))

    # Gate 5: engine_ready
    if asset_kind != 'workflow':
        if declared_supply_state == 'explicit_gap':
            gates_7d.append(_gate_unmet(
                'engine_ready',
                5,
                'blocked',
                blocker_reason='该资产属于显式供给缺口占位，尚未接入线上运行引擎。',
                owner_role='platform_ops',
                action_code='SUBMIT_GAP_FEEDBACK',
                label_zh='提报能力缺口需求',
                label_en='Submit capability gap feedback',
                target_route=f'/store/gap/?q={slug}',
            ))
        else:
            gates_7d.append(_gate_na('engine_ready', 5))
    elif slug not in runnable_slugs:
        gates_7d.append(_gate_unmet(
            'engine_ready',
            5,
            'blocked',
            blocker_reason='该筹备期工作流尚未接入线上执行引擎，当前仅开放规格预览与需求登记。',
            owner_role='platform_ops',
            action_code='PREVIEW_SYNTHETIC_SAMPLE',
            label_zh='查看合成基准样例',
            label_en='Preview synthetic sample',
            target_route=f'/store/trial/?slug={slug}',
        ))
    elif not engine_configured:
        gates_7d.append(_gate_unmet(
            'engine_ready',
            5,
            'blocked',
            blocker_reason='底层执行引擎凭证或本地语料源尚未就绪，仅开放合成样例零扣费试跑。',
            owner_role='platform_ops',
            action_code='PREVIEW_SYNTHETIC_SAMPLE',
            label_zh='试跑合成基准样例',
            label_en='Run synthetic benchmark sample',
            target_route=f'/store/trial/?slug={slug}',
        ))
    else:
        gates_7d.append(_gate_passed('engine_ready', 5))

    # Gate 6: compliance_ready
    gates_7d.append(_gate_passed('compliance_ready', 6))

    # Gate 7: available
    prior_blocked = any(g['state'] == 'blocked' for g in gates_7d[:6])
    if not prior_blocked and declared_supply_state == 'runnable':
        gates_7d.append(_gate_passed('available', 7))
    elif declared_supply_state == 'explicit_gap':
        gates_7d.append(_gate_unmet(
            'available',
            7,
            'blocked',
            blocker_reason='该能力属于波 2 显式供给缺口，欢迎提交脱敏业务场景以加速排期。',
            owner_role='account_owner',
            action_code='REGISTER_DEMAND_OR_GAP',
            label_zh='提交结构化能力缺口',
            label_en='Submit structured gap feedback',
            target_route=f'/store/gap/?q={slug}',
        ))
    else:
        gates_7d.append(_gate_unmet(
            'available',
            7,
            'blocked',
            blocker_reason='该能力处于筹备期或存在前置挂载/引擎门禁未满足，暂不开放实时计费运行。',
            owner_role='account_owner',
            action_code='REGISTER_DEMAND_OR_TRIAL_SAMPLE',
            label_zh='查看合成样例或登记上架通知',
            label_en='Preview synthetic sample or register interest',
            target_route=f'/store/trial/?slug={slug}',
        ))

    item_dto: dict[str, Any] = {
        'slug': slug,
        'canonical_slug': slug,
        'aliases': list(entry['aliases']),
        'asset_kind': asset_kind,
        'asset_type': asset_kind,
        'biz_domain': entry['biz_domain_id'],
        'problem_family': entry['problem_family'],
        'interface_l4': entry['interface_l4'],
        'name': entry['name_en'] if is_en else entry['name_zh'],
        'name_zh': entry['name_zh'],
        'name_en': entry['name_en'],
        'summary': entry['summary_en'] if is_en else entry['summary_zh'],
        'capability_graph': {
            'l1_domain': entry['domain_en'] if is_en else entry['domain_zh'],
            'l1_domain_zh': entry['domain_zh'],
            'l1_domain_en': entry['domain_en'],
            'l2_value_stream': entry['l2_en'] if is_en else entry['l2_zh'],
            'l3_capability_group': entry['l3_en'] if is_en else entry['l3_zh'],
            'l4_atomic_unit': entry['l4_en'] if is_en else entry['l4_zh'],
        },
        'versions': versions,
        'pricing': pricing,
        'supported_operating_scope': {
            'channels': list(entry['channels']),
            'markets': entry['markets'],
            'max_permission_tier': 'read_only',
        },
        'dependencies': {
            'all': [dict(d) for d in entry['dependencies']['all']],
            'one': [dict(d) for d in entry['dependencies']['one']],
            'optional': [dict(d) for d in entry['dependencies']['optional']],
        },
        'workspace_reuse': workspace_reuse,
        'declared_supply_state': declared_supply_state,
        'legacy_workflow_status': legacy_workflow_status,
        'executor_wired': bool(asset_kind == 'workflow' and slug in runnable_slugs),
        'runtime_gate_state': runtime_gate_state,
        'gates_7d': gates_7d,
        'negative_boundaries': {
            'not_done': entry['not_done_en'] if is_en else entry['not_done_zh'],
            'not_charged_rules': pricing['not_charged_rules'],
            'appeal_policy': pricing['appeal_policy'],
        },
        'deliverable_anatomy': {
            'synthetic': True,
            'fixture_ref': entry['fixture_ref'],
            'benchmark_states': [dict(b) for b in entry['benchmarks']],
        },
        'demand_signup': ctx['signups_by_slug'].get(slug),
    }

    item_dto.update(project_skill_tier_metadata(entry, ctx['account']))
    if published_cand is not None:
        item_dto['competency_evidence'] = ctx['evidence_by_ref'].get(published_cand.candidate_ref, [])

    # Physical stripping boundary: _internal_trace_meta is ONLY read when include_trace is True
    # (authenticated active is_staff requesting architecture / internal_trace perspective).
    if include_trace:
        item_dto['trace_meta'] = dict(entry['_internal_trace_meta'])

    return item_dto


def _build_composition_previews(lang: str) -> dict[str, Any]:
    is_en = lang == 'en'
    spec_comp = load_specialist_composition()
    domains_out = []
    for d in spec_comp['domains']:
        domains_out.append({
            'domain_id': d['domain_id'],
            'biz_domain': d['biz_domain'],
            'label': d['label_en'] if is_en else d['label_zh'],
            'specialist_count': d['specialist_count'],
            'recommended_asset_slugs': list(d['recommended_asset_slugs']),
        })
    bundles_out = []
    for b in SOLUTION_BUNDLES:
        seat_projection = resolve_bundle_public_seat_labels(b)
        bundles_out.append({
            'bundle_slug': b['bundle_slug'],
            'title': b['title_en'] if is_en else b['title_zh'],
            'scenario_tag': b['scenario_tag_en'] if is_en else b['scenario_tag_zh'],
            'summary': b['summary_en'] if is_en else b['summary_zh'],
            'included_assets': list(b['included_assets']),
            'optional_preparing_assets': list(b['optional_preparing_assets']),
            'declared_supply_state': b['declared_supply_state'],
            **seat_projection,
        })
    return {
        'specialist_architecture': {
            'orchestrator_count': spec_comp['orchestrator_count'],
            'specialist_count': spec_comp['specialist_count'],
            'domain_count': spec_comp['domain_count'],
            'domains': domains_out,
        },
        'role_templates': {
            'orchestrators': list(spec_comp['orchestrators']),
            'specialists': list(spec_comp['specialists']),
        },
        'solution_bundles': bundles_out,
    }


def _parse_biz_domain_filter(raw_biz_domain: str | None, raw_domain: str | None) -> int | None:
    token = (raw_biz_domain if raw_biz_domain is not None else raw_domain)
    if not token:
        return None
    if token.isdigit() or (token.startswith('-') and token[1:].isdigit()):
        val = int(token)
        if not (1 <= val <= 10):
            raise ValueError('INVALID_REQUEST')
        return val
    mapped = BIZ_DOMAIN_ID_BY_LABEL.get(token.lower())
    if mapped is None:
        raise ValueError('INVALID_REQUEST')
    return mapped


def _parse_positive_int(raw: str | None, *, default: int, minimum: int, maximum: int) -> int:
    if raw is None or raw == '':
        return default
    if not raw.isdigit():
        raise ValueError('INVALID_REQUEST')
    val = int(raw)
    if not (minimum <= val <= maximum):
        raise ValueError('INVALID_REQUEST')
    return val


def catalog_list(request: HttpRequest) -> JsonResponse:
    """GET /api/store/v1/catalog"""
    if request.method != 'GET':
        resp = error(request, 'METHOD_NOT_ALLOWED', 405)
        resp['Allow'] = 'GET'
        return resp

    try:
        params = _validate_single_query_params(request, ALLOWED_LIST_PARAMS)
        lang = params.get('lang', 'zh')
        if lang not in ('zh', 'en'):
            raise ValueError('INVALID_REQUEST')

        effective_perspective, include_trace, denied_resp = resolve_catalog_perspective(
            request, params.get('perspective')
        )
        if denied_resp is not None:
            return denied_resp

        kind_filter = params.get('asset_type') or params.get('kind') or 'all'
        allowed_kinds = set(ASSET_KINDS) | {'bundle', 'role_template', 'all'}
        if kind_filter not in allowed_kinds:
            raise ValueError('INVALID_REQUEST')

        biz_domain_id = _parse_biz_domain_filter(params.get('biz_domain'), params.get('domain'))

        supply_filter = params.get('supply_state') or params.get('state') or ''
        if supply_filter and supply_filter not in ALLOWED_SUPPLY_STATES:
            raise ValueError('INVALID_REQUEST')

        problem_family = params.get('problem_family', '')
        if len(problem_family) > 64:
            raise ValueError('INVALID_REQUEST')

        platform_filter = (params.get('platform') or params.get('channel') or '').lower()
        if len(platform_filter) > 40:
            raise ValueError('INVALID_REQUEST')

        market_filter = params.get('market', '').upper()
        if market_filter and (len(market_filter) != 2 or not market_filter.isalpha()):
            raise ValueError('INVALID_REQUEST')

        interface_l4_filter = params.get('interface_l4', '')
        if len(interface_l4_filter) > 40:
            raise ValueError('INVALID_REQUEST')

        query_q = params.get('q', '')
        if len(query_q) > 80:
            raise ValueError('INVALID_REQUEST')

        page = _parse_positive_int(params.get('page'), default=1, minimum=1, maximum=1000)
        page_size = _parse_positive_int(params.get('page_size'), default=200, minimum=1, maximum=300)
    except ValueError:
        return error(request, 'INVALID_REQUEST', 422, '查询参数不合法。')

    member = _resolve_optional_member(request)
    ctx = _load_workspace_context(request, member)

    all_projected = [
        _project_catalog_item(entry, lang=lang, include_trace=include_trace, ctx=ctx)
        for entry in ASSET_REGISTRY
    ]

    by_kind_counts = {k: 0 for k in ASSET_KINDS}
    by_state_counts = {'runnable': 0, 'preparing': 0, 'explicit_gap': 0}
    for item in all_projected:
        by_kind_counts[item['asset_kind']] = by_kind_counts.get(item['asset_kind'], 0) + 1
        by_state_counts[item['declared_supply_state']] = (
            by_state_counts.get(item['declared_supply_state'], 0) + 1
        )

    filtered = all_projected
    if kind_filter != 'all':
        if kind_filter in ('bundle', 'role_template'):
            filtered = []
        else:
            filtered = [item for item in filtered if item['asset_kind'] == kind_filter]

    if biz_domain_id is not None:
        filtered = [item for item in filtered if item['biz_domain'] == biz_domain_id]

    if problem_family:
        pf_low = problem_family.lower()
        filtered = [item for item in filtered if item['problem_family'].lower() == pf_low]

    if platform_filter:
        filtered = [
            item
            for item in filtered
            if platform_filter in item['supported_operating_scope']['channels']
        ]

    if market_filter:
        filtered = [
            item
            for item in filtered
            if item['supported_operating_scope']['markets'] == '*'
            or market_filter in item['supported_operating_scope']['markets']
        ]

    if supply_filter:
        filtered = [item for item in filtered if item['declared_supply_state'] == supply_filter]

    if interface_l4_filter:
        il4_low = interface_l4_filter.lower()
        filtered = [item for item in filtered if item['interface_l4'].lower() == il4_low]

    if query_q:
        q_low = query_q.lower()
        filtered = [
            item
            for item in filtered
            if q_low in item['slug'].lower()
            or any(q_low in alias.lower() for alias in item['aliases'])
            or q_low in item['name_zh'].lower()
            or q_low in item['name_en'].lower()
            or q_low in item['summary'].lower()
            or q_low in item['problem_family'].lower()
            or q_low in item['capability_graph']['l1_domain_zh'].lower()
            or q_low in item['capability_graph']['l1_domain_en'].lower()
            or q_low in item['capability_graph']['l2_value_stream'].lower()
        ]

    total_filtered = len(filtered)
    total_pages = max(1, math.ceil(total_filtered / page_size)) if total_filtered else 0
    start_idx = (page - 1) * page_size
    paged_items = filtered[start_idx:start_idx + page_size]

    payload: dict[str, Any] = {
        'authenticated': bool(getattr(request, 'user', None) and request.user.is_authenticated),
        'account_id': str(ctx['account'].pk) if ctx['account'] is not None else None,
        'perspective': effective_perspective,
        'summary_counts': {
            'total': len(all_projected),
            'by_kind': by_kind_counts,
            'by_supply_state': by_state_counts,
        },
        'pagination': {
            'page': page,
            'page_size': page_size,
            'total_items': total_filtered,
            'total_pages': total_pages,
        },
        'composition_previews': _build_composition_previews(lang),
        'items': paged_items,
    }

    if include_trace:
        return staff_trace_json_response(payload)
    return seller_json_response(payload)


def catalog_detail(request: HttpRequest, slug: str) -> JsonResponse:
    """GET /api/store/v1/catalog/<slug>"""
    if request.method != 'GET':
        resp = error(request, 'METHOD_NOT_ALLOWED', 405)
        resp['Allow'] = 'GET'
        return resp

    try:
        params = _validate_single_query_params(request, ALLOWED_DETAIL_PARAMS)
        lang = params.get('lang', 'zh')
        if lang not in ('zh', 'en'):
            raise ValueError('INVALID_REQUEST')
        effective_perspective, include_trace, denied_resp = resolve_catalog_perspective(
            request, params.get('perspective')
        )
        if denied_resp is not None:
            return denied_resp
    except ValueError:
        return error(request, 'INVALID_REQUEST', 422, '查询参数不合法。')

    canonical = resolve_registry_slug(slug)
    if canonical is None:
        return error(request, 'ASSET_NOT_FOUND', 404, '未找到对应的能力资产。')

    member = _resolve_optional_member(request)
    ctx = _load_workspace_context(request, member)
    item = _project_catalog_item(
        REGISTRY_BY_SLUG[canonical],
        lang=lang,
        include_trace=include_trace,
        ctx=ctx,
    )

    payload: dict[str, Any] = {
        'authenticated': bool(getattr(request, 'user', None) and request.user.is_authenticated),
        'account_id': str(ctx['account'].pk) if ctx['account'] is not None else None,
        'perspective': effective_perspective,
        'requested_slug': slug,
        'canonical_slug': canonical,
        'item': item,
    }

    if include_trace:
        return staff_trace_json_response(payload)
    return seller_json_response(payload)
