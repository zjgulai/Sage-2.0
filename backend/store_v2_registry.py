"""Declarative 6-class capability asset registry and composition previews (SPEC-01 §3.2).

Combines:
  1. Six foundational asset classes:
     workflow, workbench, skill, knowledge_base, extension_package, tool_service
  2. Wave-2 composition previews:
     - 3+50 specialist role templates loaded from src/data/sage-catalog.js (zero internal IDs)
     - 3 scenario solution bundles (growth, new product launch, new market entry)

All internal trace fields stay strictly isolated under `_internal_trace_meta` and are
never projected into seller responses.
"""

from __future__ import annotations

from functools import lru_cache
import json
import re
from pathlib import Path
from typing import Any

from django.conf import settings

from . import store_catalog
from .sdp01_supply_packs import SDP01_SUPPLY_PACK_ENTRIES
from .store_v2_skill_packs import load_skill_pack_entries
from .store_v2_workflow_packs import load_workflow_pack_entries
from .store import WORKFLOW_CATALOG, WORKFLOW_SLUG_ALIASES

ASSET_KINDS: tuple[str, ...] = (
    'workflow', 'workbench', 'skill', 'knowledge_base', 'extension_package', 'tool_service',
)

BIZ_DOMAIN_CATALOG: tuple[dict[str, Any], ...] = (
    {'id': 1, 'zh': '经营与组织', 'en': 'Operations & Organization'},
    {'id': 2, 'zh': '产品与创新', 'en': 'Product & Innovation'},
    {'id': 3, 'zh': '供应与履约', 'en': 'Supply & Fulfillment'},
    {'id': 4, 'zh': '渠道经营', 'en': 'Channel Operations'},
    {'id': 5, 'zh': '品牌与增长', 'en': 'Brand & Growth'},
    {'id': 6, 'zh': '服务与体验', 'en': 'Service & Experience'},
    {'id': 7, 'zh': '财务与合规', 'en': 'Finance & Compliance'},
    {'id': 8, 'zh': '数据与AI运行', 'en': 'Data & AI Operations'},
    {'id': 9, 'zh': '跨站点生态协同', 'en': 'Cross-Marketplace Synergy'},
    {'id': 10, 'zh': '平台治理与安全', 'en': 'Platform Governance & Security'},
)

BIZ_DOMAIN_BY_ID: dict[int, dict[str, Any]] = {d['id']: d for d in BIZ_DOMAIN_CATALOG}
BIZ_DOMAIN_ID_BY_LABEL: dict[str, int] = {
    '数据与 ai 运行': 8,
    **{d['zh'].lower(): d['id'] for d in BIZ_DOMAIN_CATALOG},
    **{d['en'].lower(): d['id'] for d in BIZ_DOMAIN_CATALOG},
}

DOMAIN_RECOMMENDED_ASSETS: dict[str, tuple[str, ...]] = {
    '经营与组织': ('ad-diagnosis', 'data-collect', 'store-remote-mcp-gateway'),
    '产品与创新': ('voc-opportunity-insight', 'content-review', 'creative-compliance-workbench'),
    '供应与履约': ('data-collect', 'eu-packaging-epr-compliance-pack', 'customs-hs-tariff-extension'),
    '渠道经营': ('data-collect', 'multi-market-locale-glossary', 'cross-site-pricing-retrospective'),
    '品牌与增长': ('ad-diagnosis', 'storyboard', 'viral-remake', 'ad-diagnosis-methodology-pack'),
    '服务与体验': ('user-sentiment-analysis', 'voc-nps-estimation', 'review-topic-clustering'),
    '财务与合规': ('content-review', 'platform-general-compliance-pack', 'multi-channel-margin-workbench'),
    '数据与AI运行': ('data-collect', 'public-review-collector-service', 'store-remote-mcp-gateway'),
}


def _trace(
    st: str,
    dom: str,
    scn: str,
    bvs: str,
    ssl: str,
    kb: str,
    wp_st: str,
    soul_caps: tuple[str, ...] = (),
) -> dict[str, Any]:
    return {
        'store_ticket_code': st,
        'domain_code': dom,
        'scenario_code': scn,
        'value_slice_code': bvs,
        'store_slice_code': ssl,
        'capability_slice_code': ssl,
        'kb_tier_code': kb,
        'store_workpackage_code': wp_st,
        'work_package_code': wp_st,
        'soul_capability_ids': list(soul_caps),
    }


def _dep(kind: str, slug: str, *, min_version: str = '', label: str = '') -> dict[str, str]:
    item = {'asset_kind': kind, 'slug': slug}
    if min_version:
        item['min_version'] = min_version
    if label:
        item['label'] = label
    return item


def _default_benchmark_states(fixture_ref: str, clause_prefix: str) -> tuple[dict[str, str], ...]:
    return (
        {
            'verdict_state': 'non_compliant_with_clause',
            'badge_label_zh': '不符合 · 引用条款',
            'badge_label_en': 'Non-compliant · Clause cited',
            'clause_code': f'{clause_prefix}-01',
            'clause_title': '边界阈值与合规证据核查项',
            'evidence_excerpt': f'合成基准样本 {fixture_ref} 检出显著偏离阈值，已附原始定位证据与复核建议。',
            'billing_effect': '计入有效交付结果单元',
        },
        {
            'verdict_state': 'compliant',
            'badge_label_zh': '符合',
            'badge_label_en': 'Compliant',
            'clause_code': f'{clause_prefix}-02',
            'clause_title': '基础结构完整性与禁用宣称核查',
            'evidence_excerpt': f'合成基准样本 {fixture_ref} 核心字段与声明用语均满足平台公开规则要求。',
            'billing_effect': '计入有效交付结果单元（报告汇总为“未发现问题”）',
        },
        {
            'verdict_state': 'cannot_judge_missing_input',
            'badge_label_zh': '无法判断 · 缺输入未计费',
            'badge_label_en': 'Undetermined · Missing input (not charged)',
            'clause_code': f'{clause_prefix}-03',
            'clause_title': '高分辨率背标或完整时间窗前置输入核查',
            'evidence_excerpt': f'合成样本 {fixture_ref} 缺少必需补充切面或有效样本低于最低门槛，诚实标注无法判断，绝不臆测。',
            'billing_effect': '整单无有效可判定结果时自动标“未计费”并释放预占 credits',
        },
    )


_CONTENT_REVIEW_BENCHMARKS: tuple[dict[str, str], ...] = (
    {
        'verdict_state': 'non_compliant_with_clause',
        'badge_label_zh': '不符合 · 引用条款',
        'badge_label_en': 'Non-compliant · Clause cited',
        'clause_code': 'GEN-SAFE-DIST-04',
        'clause_title': '主视觉主体距画布边缘安全留白不低于 6%',
        'evidence_excerpt': '合成样本图顶部标题距上边缘仅 2.1%（17px/800px），易在移动端缩略裁切时遮挡。',
        'billing_effect': '计入有效审核结果单元',
    },
    {
        'verdict_state': 'compliant',
        'badge_label_zh': '符合',
        'badge_label_en': 'Compliant',
        'clause_code': 'GEN-CLAIM-ABS-01',
        'clause_title': '绝对化与医疗暗示禁用词核查',
        'evidence_excerpt': '画面文本共检出 4 处功能描述，均未命中绝对化或医疗功效禁止词表。',
        'billing_effect': '计入有效审核结果单元（报告正文汇总为“未发现问题”）',
    },
    {
        'verdict_state': 'cannot_judge_missing_input',
        'badge_label_zh': '无法判断 · 缺输入未计费',
        'badge_label_en': 'Undetermined · Missing input (not charged)',
        'clause_code': 'GEN-CERT-MARK-02',
        'clause_title': '包装背标认证标识清晰度核查',
        'evidence_excerpt': '上传样本仅含正面主图且局部像素低于 48px，缺少背标特写输入，诚实标注无法判断，绝不臆测。',
        'billing_effect': '若整图无任何可判定规则，自动标“不合格 · 未计费”并释放预占 credits',
    },
)

_WORKFLOW_NAMES_MAP = {slug: (zh, en) for slug, zh, en in WORKFLOW_CATALOG}
_REVERSE_ALIASES: dict[str, list[str]] = {}
for _alias, _canonical in WORKFLOW_SLUG_ALIASES.items():
    _REVERSE_ALIASES.setdefault(_canonical, []).append(_alias)


def _wf_entry(
    slug: str, *, biz_domain_id: int, problem_family: str, interface_l4: str,
    graph: tuple[tuple[str, str], tuple[str, str], tuple[str, str]],
    versions: tuple[str, str, str], channels: tuple[str, ...],
    deps_all: tuple[dict[str, str], ...] = (), deps_one: tuple[dict[str, str], ...] = (),
    deps_opt: tuple[dict[str, str], ...] = (), fixture_ref: str = 'SYN0000101',
    clause_prefix: str = 'GEN-RULE', benchmarks: tuple[dict[str, str], ...] | None = None,
    trace_meta: dict[str, str],
) -> dict[str, Any]:
    zh_desc, en_desc = store_catalog.describe(slug, 'zh'), store_catalog.describe(slug, 'en')
    name_zh, name_en = _WORKFLOW_NAMES_MAP[slug]
    dom = BIZ_DOMAIN_BY_ID[biz_domain_id]
    (l2_zh, l2_en), (l3_zh, l3_en), (l4_zh, l4_en) = graph
    return {
        'slug': slug, 'aliases': tuple(_REVERSE_ALIASES.get(slug, ())), 'asset_kind': 'workflow',
        'biz_domain_id': biz_domain_id, 'domain_zh': dom['zh'], 'domain_en': dom['en'],
        'problem_family': problem_family, 'interface_l4': interface_l4,
        'name_zh': name_zh, 'name_en': name_en,
        'summary_zh': zh_desc['summary'], 'summary_en': en_desc['summary'],
        'l2_zh': l2_zh, 'l2_en': l2_en, 'l3_zh': l3_zh, 'l3_en': l3_en, 'l4_zh': l4_zh, 'l4_en': l4_en,
        'versions': {
            'capability_standard_version': versions[0],
            'solution_release_version': versions[1],
            'engine_interface_version': versions[2],
        },
        'channels': channels, 'markets': '*', 'required_connectors': (),
        'dependencies': {'all': list(deps_all), 'one': list(deps_one), 'optional': list(deps_opt)},
        'static_supply_state': 'preparing', 'builtin_sage_pack': False, 'fixture_ref': fixture_ref,
        'benchmarks': list(benchmarks or _default_benchmark_states(fixture_ref, clause_prefix)),
        'not_done_zh': zh_desc['not_done'], 'not_done_en': en_desc['not_done'],
        '_internal_trace_meta': trace_meta,
    }


def _declarative_entry(
    slug: str, *, asset_kind: str, biz_domain_id: int, problem_family: str, interface_l4: str,
    names: tuple[str, str], summaries: tuple[str, str],
    graph: tuple[tuple[str, str], tuple[str, str], tuple[str, str]],
    versions: tuple[str, str, str], channels: tuple[str, ...], static_supply_state: str,
    builtin_sage_pack: bool = False, required_connectors: tuple[str, ...] = (),
    deps_all: tuple[dict[str, str], ...] = (), fixture_ref: str = 'SYN0000101',
    clause_prefix: str = 'SYN-CAP', trace_meta: dict[str, str],
) -> dict[str, Any]:
    dom = BIZ_DOMAIN_BY_ID[biz_domain_id]
    (l2_zh, l2_en), (l3_zh, l3_en), (l4_zh, l4_en) = graph
    return {
        'slug': slug, 'aliases': (), 'asset_kind': asset_kind,
        'biz_domain_id': biz_domain_id, 'domain_zh': dom['zh'], 'domain_en': dom['en'],
        'problem_family': problem_family, 'interface_l4': interface_l4,
        'name_zh': names[0], 'name_en': names[1],
        'summary_zh': summaries[0], 'summary_en': summaries[1],
        'l2_zh': l2_zh, 'l2_en': l2_en, 'l3_zh': l3_zh, 'l3_en': l3_en, 'l4_zh': l4_zh, 'l4_en': l4_en,
        'versions': {
            'capability_standard_version': versions[0],
            'solution_release_version': versions[1],
            'engine_interface_version': versions[2],
        },
        'channels': channels, 'markets': '*', 'required_connectors': required_connectors,
        'dependencies': {'all': list(deps_all), 'one': [], 'optional': []},
        'static_supply_state': static_supply_state,
        'billing_mode': 'included_with_workspace', 'unit_price_credits': 0,
        'unit_label_zh': '随工作区声明式挂载（不单独按次扣费）',
        'unit_label_en': 'Included with declarative workspace mount',
        'builtin_sage_pack': builtin_sage_pack, 'fixture_ref': fixture_ref,
        'benchmarks': list(_default_benchmark_states(fixture_ref, clause_prefix)),
        'not_done_zh': '仅提供只读规则、评测或工具桥接，不自动改写卖家线上店铺配置与出价。',
        'not_done_en': 'Read-only rules, evaluation, or tool bridge; never mutates live storefront listings or bids.',
        '_internal_trace_meta': trace_meta,
    }


ASSET_REGISTRY: tuple[dict[str, Any], ...] = (
    # 1. Workflows (8 DB StoreWorkflows + 1 explicit_gap workflow)
    _wf_entry(
        'content-review', biz_domain_id=2, problem_family='visual_compliance', interface_l4='web_and_mcp',
        graph=(
            ('商品图文上新与合规风控', 'Product Visual Launch & Compliance Risk Control'),
            ('多模态视觉与宣称规则核验', 'Multimodal Visual & Claim Rule Verification'),
            ('单张商品图/场景图多维规则逐项审查', 'Per-image multi-clause compliance review'),
        ),
        versions=('1.2.0', '1.3.0', 'mcp-review-v1'),
        channels=('amazon', 'shopify', 'tiktok_shop'),
        deps_all=(
            _dep('knowledge_base', 'platform-general-compliance-pack', min_version='1.0.0'),
            _dep('workbench', 'creative-compliance-workbench', min_version='1.0.0'),
        ),
        deps_one=(
            _dep('tool_service', 'web-direct-upload-channel', label='网页直接上传图片（≤20MB）'),
            _dep('tool_service', 'store-remote-mcp-gateway', label='外部 AI 工具远程 MCP 调用'),
        ),
        deps_opt=(_dep('extension_package', 'category-rubric-maternity-baby', min_version='1.0.0'),),
        benchmarks=_CONTENT_REVIEW_BENCHMARKS,
        trace_meta=_trace('ST-001', 'D02-PRODUCT', 'SCN-001', 'BVS-02', 'SSL-01', 'K2', 'WP-ST-001', ('D04-09',)),
    ),
    _wf_entry(
        'storyboard', biz_domain_id=5, problem_family='video_creative', interface_l4='web_and_mcp',
        graph=(
            ('社媒短视频创意与素材企划', 'Short-Video Creative & Asset Planning'),
            ('商品卖点分镜与视觉构图编排', 'Selling-Point Storyboarding & Visual Framing'),
            ('15 秒短视频故事板与六视图生成', '15s storyboard PDF, six views, and MP4 kit'),
        ),
        versions=('1.0.0', '1.1.0', 'mcp-v1'),
        channels=('tiktok_shop', 'instagram', 'youtube'),
        deps_all=(_dep('knowledge_base', 'platform-general-compliance-pack', min_version='1.0.0'),),
        deps_one=(_dep('tool_service', 'web-direct-upload-channel', label='网页上传商品主图与卖点说明'),
                  _dep('tool_service', 'store-remote-mcp-gateway', label='远程 MCP 受控调用')),
        deps_opt=(_dep('extension_package', 'multi-market-locale-glossary', min_version='1.0.0'),),
        clause_prefix='VID-STORY',
        trace_meta=_trace('ST-002', 'D05-GROWTH', 'SCN-004', 'BVS-04', 'SSL-02', 'K3', 'WP-ST-002', ('D04-09',)),
    ),
    _wf_entry(
        'data-collect', biz_domain_id=4, problem_family='public_data_collection', interface_l4='web_and_mcp',
        graph=(
            ('公开市场情报与结构化取证', 'Public Market Intelligence & Structured Evidence'),
            ('跨平台公开页面去重采集与溯源', 'Cross-Platform Public Page Deduplicated Collection'),
            ('带时间戳与原文出处的数据集构建', 'Source-attributed public dataset extraction'),
        ),
        versions=('1.2.0', '1.3.0', 'mcp-data-collect-v1'),
        channels=('amazon', 'tiktok_shop', 'instagram', 'reddit', 'youtube'),
        deps_all=(_dep('tool_service', 'public-review-collector-service', min_version='1.0.0'),),
        deps_one=(
            _dep('tool_service', 'store-remote-mcp-gateway', label='远程 MCP 受控调用'),
            _dep('tool_service', 'web-direct-upload-channel', label='网页端条件任务发起'),
        ),
        fixture_ref='SYN0000103', clause_prefix='PUB-DATA',
        trace_meta=_trace('ST-003', 'D04-CHANNEL', 'SCN-002', 'BVS-01', 'SSL-03', 'K1', 'WP-ST-003', ('D06-11',)),
    ),
    _wf_entry(
        'ad-diagnosis', biz_domain_id=5, problem_family='ad_attribution', interface_l4='web_and_mcp',
        graph=(
            ('效果广告监控与投放效率复盘', 'Performance Ad Monitoring & Attribution Review'),
            ('ROAS/CPA 异动诊断与只读调优清单', 'ROAS/CPA Anomaly Diagnosis & Read-Only Action Sheet'),
            ('单广告账户周期报表归因诊断', 'Single-account period ad report attribution diagnosis'),
        ),
        versions=('1.2.0', '1.3.0', 'mcp-ad-diagnosis-v1'),
        channels=('meta_ads', 'tiktok_ads', 'google_ads'),
        deps_all=(_dep('knowledge_base', 'ad-diagnosis-methodology-pack', min_version='1.0.0'),),
        deps_one=(
            _dep('tool_service', 'web-direct-upload-channel', label='上传导出广告报表 CSV/JSON'),
            _dep('tool_service', 'store-remote-mcp-gateway', label='远程 MCP 传入结构化报表行'),
        ),
        fixture_ref='SYN0000102', clause_prefix='AD-DIAG',
        trace_meta=_trace('ST-004', 'D05-GROWTH', 'SCN-005', 'BVS-01', 'SSL-04', 'K2', 'WP-ST-004', ('D04-12',)),
    ),
    _wf_entry(
        'viral-remake', biz_domain_id=5, problem_family='video_creative', interface_l4='web_and_mcp',
        graph=(
            ('社媒短视频创意与素材企划', 'Short-Video Creative & Asset Planning'),
            ('高互动视频节奏拆解与原创重制', 'High-Engagement Video Pacing Teardown & Remake'),
            ('按参考结构全画面原创重制 9:16 视频', 'Original 9:16 video remake from structural teardown'),
        ),
        versions=('1.0.0', '1.0.0', 'mcp-v1'),
        channels=('tiktok_shop', 'instagram', 'youtube'),
        deps_all=(_dep('knowledge_base', 'platform-general-compliance-pack', min_version='1.0.0'),),
        deps_one=(_dep('tool_service', 'web-direct-upload-channel', label='网页提交自有商品图片与参考结构'),
                  _dep('tool_service', 'store-remote-mcp-gateway', label='远程 MCP 受控调用')),
        deps_opt=(_dep('extension_package', 'multi-market-locale-glossary', min_version='1.0.0'),),
        clause_prefix='VID-REMAKE',
        trace_meta=_trace('ST-005', 'D05-GROWTH', 'SCN-004', 'BVS-04', 'SSL-05', 'K3', 'WP-ST-005', ('D04-09',)),
    ),
    _wf_entry(
        'user-sentiment-analysis', biz_domain_id=6, problem_family='review_sentiment', interface_l4='web_and_mcp',
        graph=(
            ('消费者口碑监测与退货动因洞察', 'Customer Sentiment Monitoring & Return Driver Insight'),
            ('公开评论主题编码与情绪分层', 'Public Review Topic Coding & Sentiment Stratification'),
            ('单商品 90 天公开评论三件套交付', 'Single-product 90-day review sentiment & coding bundle'),
        ),
        versions=('1.2.0', '1.3.0', 'mcp-sentiment-v1'),
        channels=('amazon', 'shopify', 'tiktok_shop'),
        deps_all=(
            _dep('skill', 'review-topic-clustering', min_version='1.0.0'),
            _dep('tool_service', 'public-review-collector-service', min_version='1.0.0'),
        ),
        deps_one=(
            _dep('tool_service', 'web-direct-upload-channel', label='网页输入公开商品标识'),
            _dep('tool_service', 'store-remote-mcp-gateway', label='远程 MCP 工具调用'),
        ),
        deps_opt=(_dep('workbench', 'voc-evidence-workbench', min_version='1.0.0'),),
        clause_prefix='VOC-SENT',
        trace_meta=_trace('ST-006', 'D06-SERVICE', 'SCN-003', 'BVS-02', 'SSL-06', 'K2', 'WP-ST-006', ('D02-01',)),
    ),
    _wf_entry(
        'voc-opportunity-insight', biz_domain_id=2, problem_family='opportunity_discovery', interface_l4='web_and_mcp',
        graph=(
            ('新品机会发现与老品迭代立项', 'New Product Opportunity & Iteration Discovery'),
            ('未满足需求聚类与痛点证据链构建', 'Unmet Need Clustering & Pain-Point Evidence Chain'),
            ('品类/单品改良路线图与原话证据表', 'Opportunity roadmap Markdown + verbatim evidence CSV'),
        ),
        versions=('1.2.0', '1.3.0', 'mcp-voc-insight-v1'),
        channels=('amazon', 'reddit', 'youtube'),
        deps_all=(
            _dep('skill', 'review-topic-clustering', min_version='1.0.0'),
            _dep('workbench', 'voc-evidence-workbench', min_version='1.0.0'),
        ),
        deps_one=(
            _dep('tool_service', 'web-direct-upload-channel', label='网页指定合成或公开商品引用'),
            _dep('tool_service', 'store-remote-mcp-gateway', label='远程 MCP 寻源调用'),
        ),
        deps_opt=(_dep('extension_package', 'multi-market-locale-glossary', min_version='1.0.0'),),
        clause_prefix='VOC-OPP',
        trace_meta=_trace('ST-007', 'D02-PRODUCT', 'SCN-003', 'BVS-02', 'SSL-07', 'K2', 'WP-ST-007', ('D04-06',)),
    ),
    _wf_entry(
        'voc-nps-estimation', biz_domain_id=6, problem_family='satisfaction_baseline', interface_l4='web_and_mcp',
        graph=(
            ('老品口碑基线监测与满意度追踪', 'Satisfaction Baseline & Reputation Shift Tracking'),
            ('公开星级与评价代理净推荐值估算', 'Public Rating Proxy Net Promoter Band Estimation'),
            ('代理 NPS 置信区间与推荐/贬损归因交付', 'Proxy NPS confidence interval & promoter/detractor drivers'),
        ),
        versions=('1.2.0', '1.3.0', 'mcp-v1'),
        channels=('amazon', 'shopify', 'tiktok_shop'),
        deps_all=(_dep('skill', 'proxy-nps-confidence', min_version='1.0.0'),),
        deps_one=(
            _dep('tool_service', 'web-direct-upload-channel', label='网页发起周期测算'),
            _dep('tool_service', 'store-remote-mcp-gateway', label='远程 MCP 调用'),
        ),
        fixture_ref='SYN0000103', clause_prefix='VOC-NPS',
        trace_meta=_trace('ST-008', 'D06-SERVICE', 'SCN-006', 'BVS-03', 'SSL-08', 'K2', 'WP-ST-008', ('D04-06',)),
    ),
    _declarative_entry(
        'cross-site-pricing-retrospective', asset_kind='workflow', biz_domain_id=4,
        problem_family='pricing_retrospective', interface_l4='gap_placeholder',
        names=('跨站点价格带与促销弹性只读复盘', 'Cross-Marketplace Price Band & Promo Elasticity Review'),
        summaries=(
            '显式能力缺口占位：对比多站点历史公开价格带与大促折扣弹性，不自动执行线上改价。',
            'Explicit supply gap placeholder: compares public cross-site price bands and promo elasticity in read-only mode.',
        ),
        graph=(
            ('多站点定价与促销组合复盘', 'Multi-Marketplace Pricing & Promotion Review'),
            ('价格弹性只读评估', 'Read-Only Price Elasticity Evaluation'),
            ('跨站点促销前后利润率复盘报告', 'Pre/post-promotion margin retrospective report'),
        ),
        versions=('0.9.0', '0.9.0', 'gap-spec-v1'), channels=('amazon', 'shopify'),
        static_supply_state='explicit_gap', clause_prefix='GAP-PRICE',
        trace_meta=_trace('ST-009', 'D04-CHANNEL', 'SCN-007', 'BVS-01', 'SSL-09', 'K4', 'WP-ST-009', ('D04-05', 'D09-01')),
    ),

    # 2. Workbenches (workbench)
    _declarative_entry(
        'creative-compliance-workbench', asset_kind='workbench', biz_domain_id=2,
        problem_family='visual_compliance', interface_l4='desktop_mount',
        names=('商品视觉合规审核工作台', 'Product Visual Compliance Review Workbench'),
        summaries=(
            '面向视觉设计师与合规专员的桌面协同工作台，聚合逐图安全距离标尺、条款批注与整改对比视图。',
            'Collaborative workbench combining visual safety rulers, clause callouts, and before/after remediation views.',
        ),
        graph=(
            ('商品图文上新与合规风控', 'Product Visual Launch & Compliance Risk Control'),
            ('图文问题定位与人工复核工作台', 'Visual Issue Localization & Human Review Workbench'),
            ('安全留白标尺与违规批注画布', 'Safety margin ruler and clause annotation canvas'),
        ),
        versions=('1.1.0', '1.0.0', 'desktop-wb-v1'), channels=('amazon', 'shopify', 'tiktok_shop'),
        static_supply_state='preparing',
        deps_all=(
            _dep('knowledge_base', 'platform-general-compliance-pack', min_version='1.0.0'),
            _dep('skill', 'safety-distance-measure', min_version='1.0.0'),
        ),
        clause_prefix='WB-COMP',
        trace_meta=_trace('ST-010', 'D02-PRODUCT', 'SCN-001', 'BVS-02', 'SSL-10', 'K2', 'WP-ST-010', ('D04-06', 'D10-03')),
    ),
    _declarative_entry(
        'voc-evidence-workbench', asset_kind='workbench', biz_domain_id=2,
        problem_family='opportunity_discovery', interface_l4='desktop_mount',
        names=('评论证据编码与机会立项工作台', 'VOC Evidence Coding & Opportunity Workbench'),
        summaries=(
            '支持产品经理对公开差评原句、场景痛点与反证样本进行结构化编码和改良优先级对照。',
            'Structured coding workbench for product managers to inspect review quotes, counter-evidence, and priority matrices.',
        ),
        graph=(
            ('新品机会发现与老品迭代立项', 'New Product Opportunity & Iteration Discovery'),
            ('多源评论证据池与反证核查台', 'Multi-Source Review Evidence & Counter-Proof Desk'),
            ('主题簇原话溯源与立项卡片视图', 'Topic-cluster quote traceability & thesis card view'),
        ),
        versions=('1.1.0', '1.0.0', 'desktop-wb-v1'), channels=('amazon', 'reddit', 'youtube'),
        static_supply_state='preparing',
        deps_all=(_dep('skill', 'review-topic-clustering', min_version='1.0.0'),),
        clause_prefix='WB-VOC',
        trace_meta=_trace('ST-011', 'D02-PRODUCT', 'SCN-003', 'BVS-02', 'SSL-11', 'K2', 'WP-ST-011', ('D04-02', 'D10-03')),
    ),
    _declarative_entry(
        'multi-channel-margin-workbench', asset_kind='workbench', biz_domain_id=7,
        problem_family='financial_reconciliation', interface_l4='gap_placeholder',
        names=('多渠道毛利与结算差异对账工作台', 'Multi-Channel Margin & Settlement Variance Workbench'),
        summaries=(
            '波 2 显式缺口：聚合导出结算单、仓储履约费与退货损耗，定位单 SKU 净毛利侵蚀根因。',
            'Wave-2 explicit gap: reconciles exported settlement sheets, fulfillment fees, and return write-offs per SKU.',
        ),
        graph=(
            ('跨境结算对账与经营毛利治理', 'Cross-Border Settlement & Margin Governance'),
            ('渠道费用拆解与异常差异定位', 'Channel Fee Breakdown & Variance Localization'),
            ('只读结算差异核对台', 'Read-only settlement variance reconciliation desk'),
        ),
        versions=('0.9.0', '0.9.0', 'gap-wb-v1'), channels=('amazon', 'shopify', 'tiktok_shop'),
        static_supply_state='explicit_gap', fixture_ref='SYN0000102', clause_prefix='WB-FIN',
        trace_meta=_trace('ST-012', 'D07-FINANCE', 'SCN-008', 'BVS-05', 'SSL-12', 'K5', 'WP-ST-012', ('D09-01', 'D09-04')),
    ),

    # 3. Atomic Skills (skill)
    _declarative_entry(
        'safety-distance-measure', asset_kind='skill', biz_domain_id=2,
        problem_family='visual_compliance', interface_l4='desktop_mount',
        names=('画面安全距离测算技能', 'Visual Safety Margin Measurement Skill'),
        summaries=(
            '自动检测商品主图核心主体、文字遮罩与画布四周的安全像素占比，输出精确百分比坐标。',
            'Measures pixel and percentage safety margins between product foreground, text overlays, and canvas edges.',
        ),
        graph=(
            ('商品图文上新与合规风控', 'Product Visual Launch & Compliance Risk Control'),
            ('几何版面与裁切风险原子检测', 'Geometric Layout & Crop Risk Atomic Detection'),
            ('画布四边安全留白比例计算', 'Four-edge safety margin ratio calculation'),
        ),
        versions=('1.2.0', '1.0.0', 'skill-cv-v1'), channels=('amazon', 'shopify', 'tiktok_shop'),
        static_supply_state='preparing', clause_prefix='SKL-DIST',
        trace_meta=_trace('ST-013', 'D02-PRODUCT', 'SCN-001', 'BVS-02', 'SSL-13', 'K1', 'WP-ST-013', ('D04-06',)),
    ),
    _declarative_entry(
        'review-topic-clustering', asset_kind='skill', biz_domain_id=6,
        problem_family='review_sentiment', interface_l4='desktop_mount',
        names=('公开评论主题聚类技能', 'Public Review Topic Clustering Skill'),
        summaries=(
            '将多语种公开商品评论按使用场景、结构故障、尺码偏差与包装体验聚类，并强制绑定原话出处。',
            'Clusters multilingual public reviews into usage scenarios, defects, sizing, and packaging themes with verbatim citations.',
        ),
        graph=(
            ('消费者口碑监测与退货动因洞察', 'Customer Sentiment Monitoring & Return Driver Insight'),
            ('多语种评价语义聚类原子能力', 'Multilingual Review Semantic Clustering Skill'),
            ('带原句引文的主题编码器', 'Quote-grounded topic coder'),
        ),
        versions=('1.2.0', '1.0.0', 'skill-cv-v1'),
        channels=('amazon', 'shopify', 'tiktok_shop', 'reddit', 'youtube'),
        static_supply_state='preparing', clause_prefix='SKL-TOPIC',
        trace_meta=_trace('ST-014', 'D06-SERVICE', 'SCN-003', 'BVS-02', 'SSL-14', 'K2', 'WP-ST-014', ('D04-02',)),
    ),
    _declarative_entry(
        'proxy-nps-confidence', asset_kind='skill', biz_domain_id=6,
        problem_family='satisfaction_baseline', interface_l4='gap_placeholder',
        names=('代理 NPS 置信区间测算技能', 'Proxy NPS Confidence Interval Skill'),
        summaries=(
            '基于公开星级分布与评论情感极性估算代理推荐值上下界，自动拦截低样本量防止伪精确误导。',
            'Computes proxy recommendation confidence bounds from public star distributions while rejecting under-sampled inputs.',
        ),
        graph=(
            ('老品口碑基线监测与满意度追踪', 'Satisfaction Baseline & Reputation Shift Tracking'),
            ('小样本置信度修正与区间估计', 'Small-Sample Confidence Adjustment & Interval Estimation'),
            ('代理 NPS 区间计算器', 'Proxy NPS confidence interval calculator'),
        ),
        versions=('1.0.0', '1.0.0', 'gap-skill-v1'), channels=('amazon', 'shopify', 'tiktok_shop'),
        static_supply_state='explicit_gap', fixture_ref='SYN0000103', clause_prefix='SKL-NPS',
        trace_meta=_trace('ST-015', 'D06-SERVICE', 'SCN-006', 'BVS-03', 'SSL-15', 'K2', 'WP-ST-015', ('D04-02',)),
    ),

    # 4. Official Knowledge Packs (knowledge_base · scope='sage_pack')
    _declarative_entry(
        'platform-general-compliance-pack', asset_kind='knowledge_base', biz_domain_id=7,
        problem_family='visual_compliance', interface_l4='readonly_pack',
        names=('平台通用图文合规规则包', 'General Marketplace Visual & Claim Compliance Pack'),
        summaries=(
            '内置官方规则知识包（sage_pack）：覆盖主流跨境电商站点主图留白、禁用极限词与基础标示规范。',
            'Official built-in knowledge pack (sage_pack) covering hero-image margins, prohibited superlatives, and labeling rules.',
        ),
        graph=(
            ('跨境商品宣传与平台规则治理', 'Cross-Border Product Claim & Marketplace Rule Governance'),
            ('官方标准合规条款基线库', 'Official Standard Compliance Clause Baseline'),
            ('只读检索条款知识包（sage_pack）', 'Read-only retrievable rule pack (sage_pack)'),
        ),
        versions=('1.2.0', '1.2.0', 'sage-pack-v1'), channels=('amazon', 'shopify', 'tiktok_shop'),
        static_supply_state='runnable', builtin_sage_pack=True, clause_prefix='KB-COMP',
        trace_meta=_trace('ST-016', 'D07-FINANCE', 'SCN-001', 'BVS-02', 'SSL-16', 'K0', 'WP-ST-016', ('D06-01', 'D06-02')),
    ),
    _declarative_entry(
        'ad-diagnosis-methodology-pack', asset_kind='knowledge_base', biz_domain_id=5,
        problem_family='ad_attribution', interface_l4='readonly_pack',
        names=('出海广告归因诊断方法包', 'Cross-Border Ad Attribution Diagnosis Methodology Pack'),
        summaries=(
            '内置官方方法论知识包（sage_pack）：定义频次疲劳、点击率衰减、落地页承接断层与预算稀释的判定准则。',
            'Official methodology pack defining diagnostic criteria for creative fatigue, CTR decay, funnel drop-off, and budget dilution.',
        ),
        graph=(
            ('效果广告监控与投放效率复盘', 'Performance Ad Monitoring & Attribution Review'),
            ('广告异常归因标准判据库', 'Standard Diagnostic Rubric for Ad Anomalies'),
            ('只读广告诊断方法包（sage_pack）', 'Read-only ad diagnostic methodology pack (sage_pack)'),
        ),
        versions=('1.1.0', '1.1.0', 'sage-pack-v1'), channels=('meta_ads', 'tiktok_ads', 'google_ads'),
        static_supply_state='runnable', builtin_sage_pack=True, fixture_ref='SYN0000102', clause_prefix='KB-AD',
        trace_meta=_trace('ST-017', 'D05-GROWTH', 'SCN-005', 'BVS-01', 'SSL-17', 'K0', 'WP-ST-017', ('D06-01', 'D04-04')),
    ),
    _declarative_entry(
        'eu-packaging-epr-compliance-pack', asset_kind='knowledge_base', biz_domain_id=3,
        problem_family='supply_compliance', interface_l4='gap_placeholder',
        names=('欧洲包装法与环保回收标识核查知识包', 'EU Packaging & EPR Labeling Reference Pack'),
        summaries=(
            '波 2 显式缺口：整理欧洲站点包装回收标识、多语种环保警示语及常见退仓合规风险清单。',
            'Wave-2 explicit gap: compiles EU packaging recycling marks, multilingual warnings, and inbound compliance checklists.',
        ),
        graph=(
            ('跨境包装合规与关务准入参考', 'Cross-Border Packaging & Customs Reference'),
            ('区域法规标识核对知识包', 'Regional Labeling Checklist Knowledge Pack'),
            ('欧洲站点包装标识只读参考库', 'Read-only EU packaging mark reference pack'),
        ),
        versions=('0.8.0', '0.8.0', 'gap-pack-v1'), channels=('amazon', 'shopify'),
        static_supply_state='explicit_gap', clause_prefix='KB-EPR',
        trace_meta=_trace('ST-018', 'D03-SUPPLY', 'SCN-009', 'BVS-06', 'SSL-18', 'K1', 'WP-ST-018', ('D06-02', 'D02-05')),
    ),

    # 5. Extension Packages (extension_package)
    _declarative_entry(
        'category-rubric-maternity-baby', asset_kind='extension_package', biz_domain_id=2,
        problem_family='visual_compliance', interface_l4='readonly_pack',
        names=('母婴喂养品类审核规则扩展包', 'Maternity & Baby Feeding Category Rubric Extension'),
        summaries=(
            '针对婴幼儿喂养与护理用品、婴幼儿与喂养类目叠加年龄适用提示、接触材质措辞边界与安全使用场景细则。',
            'Adds age-appropriateness notices, food-contact wording boundaries, and safe-use imagery rules for maternity and baby goods.',
        ),
        graph=(
            ('商品图文上新与合规风控', 'Product Visual Launch & Compliance Risk Control'),
            ('垂直高敏类目细化审查规则', 'Vertical Sensitive-Category Review Rubric'),
            ('母婴喂养类目扩展规则包', 'Maternity & baby category rule extension'),
        ),
        versions=('1.0.0', '1.0.0', 'ext-rubric-v1'), channels=('amazon', 'shopify', 'tiktok_shop'),
        static_supply_state='preparing',
        deps_all=(_dep('knowledge_base', 'platform-general-compliance-pack', min_version='1.0.0'),),
        clause_prefix='EXT-BABY',
        trace_meta=_trace('ST-019', 'D02-PRODUCT', 'SCN-001', 'BVS-02', 'SSL-19', 'K3', 'WP-ST-019', ('D04-07', 'D06-02')),
    ),
    _declarative_entry(
        'multi-market-locale-glossary', asset_kind='extension_package', biz_domain_id=4,
        problem_family='locale_adaptation', interface_l4='readonly_pack',
        names=('美德日多站点禁用宣称词表扩展包', 'US/DE/JP Multi-Market Restricted Claims Glossary Extension'),
        summaries=(
            '覆盖北美、德国与日本站点常见高危绝对化宣称、环保夸大用语及本地化替代建议词表。',
            'Covers restricted superlatives, unsubstantiated eco-claims, and safe localized phrasing alternatives across US, DE, and JP.',
        ),
        graph=(
            ('多市场本地化与站点规则适配', 'Multi-Market Localization & Marketplace Adaptation'),
            ('多语种禁用宣称与安全替代表达', 'Multilingual Restricted Claims & Safe Phrasing'),
            ('美德日三语种宣称词表扩展', 'US/DE/JP restricted claim glossary extension'),
        ),
        versions=('1.0.0', '1.0.0', 'ext-rubric-v1'),
        channels=('amazon', 'shopify', 'tiktok_shop', 'youtube'),
        static_supply_state='preparing', fixture_ref='SYN0000103', clause_prefix='EXT-LOC',
        trace_meta=_trace('ST-020', 'D04-CHANNEL', 'SCN-010', 'BVS-03', 'SSL-20', 'K3', 'WP-ST-020', ('D04-07', 'D02-04')),
    ),
    _declarative_entry(
        'customs-hs-tariff-extension', asset_kind='extension_package', biz_domain_id=3,
        problem_family='supply_compliance', interface_l4='gap_placeholder',
        names=('跨境关务商品归类参考扩展包', 'Cross-Border Customs Tariff Classification Reference Extension'),
        summaries=(
            '波 2 显式缺口：提供常见家居小家电与纺织品类的公开海关归类要素核对清单，不替代报关行法定申报。',
            'Wave-2 explicit gap: public tariff classification attribute checklist for home goods and textiles (not legal customs brokerage).',
        ),
        graph=(
            ('跨境物流与关务履约辅助', 'Cross-Border Logistics & Customs Assistance'),
            ('申报要素完整性自检扩展', 'Declaration Attribute Self-Check Extension'),
            ('公开商品归类要素核对包', 'Public tariff attribute checklist extension'),
        ),
        versions=('0.8.0', '0.8.0', 'gap-ext-v1'), channels=('amazon', 'shopify'),
        static_supply_state='explicit_gap', fixture_ref='SYN0000103', clause_prefix='EXT-CUSTOMS',
        trace_meta=_trace('ST-021', 'D03-SUPPLY', 'SCN-009', 'BVS-06', 'SSL-21', 'K4', 'WP-ST-021', ('D02-05', 'D06-02')),
    ),

    # 6. Controlled Tool Services (tool_service)
    _declarative_entry(
        'public-review-collector-service', asset_kind='tool_service', biz_domain_id=8,
        problem_family='public_data_collection', interface_l4='desktop_mount',
        names=('公开电商评论只读采集服务', 'Public E-Commerce Review Read-Only Collector Service'),
        summaries=(
            '严格遵守公开只读边界的评论抓取与去重标准化工具服务，拒绝任何需登录态或含买家隐私的采集请求。',
            'Read-only public review collection and deduplication service; strictly rejects behind-login or PII targets.',
        ),
        graph=(
            ('受控外部数据接入与质量清洗', 'Controlled Public Data Ingestion & Hygiene'),
            ('公开页面只读采集连接服务', 'Public Storefront Read-Only Collector Service'),
            ('公开评论只读拉取与去重接口', 'Public review read-only fetch & dedup interface'),
        ),
        versions=('1.1.0', '1.1.0', 'svc-collector-v1'),
        channels=('amazon', 'tiktok_shop', 'reddit', 'youtube'),
        static_supply_state='preparing', required_connectors=('amazon_public_reviews',),
        clause_prefix='SVC-COLLECT',
        trace_meta=_trace('ST-022', 'D08-PLATFORM', 'SCN-002', 'BVS-01', 'SSL-22', 'K1', 'WP-ST-022', ('D07-02', 'D08-03')),
    ),
    _declarative_entry(
        'store-remote-mcp-gateway', asset_kind='tool_service', biz_domain_id=8,
        problem_family='mcp_integration', interface_l4='mcp_tool',
        names=('Sage Store 远程 MCP 受控接入服务', 'Sage Store Remote MCP Controlled Gateway Service'),
        summaries=(
            '通过 RFC 8628 设备码或受限 API Key 向外部 AI 客户端开放寻源、报价、运行与验收 11 项受控工具。',
            'Exposes 11 controlled Store discovery, quoting, execution, and acceptance MCP tools via device flow or scoped API keys.',
        ),
        graph=(
            ('外部 AI 客户端与桌面端桥接', 'External AI Client & Desktop Host Bridge'),
            ('受预算与单次上限保护的 MCP 网关', 'Budget-Capped Remote MCP Gateway'),
            ('Streamable HTTP /mcp/v1 11 工具接入点', 'Streamable HTTP /mcp/v1 11-tool endpoint'),
        ),
        versions=('1.3.0', '1.3.0', 'mcp-v1'),
        channels=('amazon', 'shopify', 'tiktok_shop', 'meta_ads', 'tiktok_ads', 'google_ads', 'youtube', 'instagram', 'reddit'),
        static_supply_state='runnable', clause_prefix='SVC-MCP',
        trace_meta=_trace('ST-023', 'D08-PLATFORM', 'SCN-011', 'BVS-01', 'SSL-23', 'K0', 'WP-ST-023', ('D08-02', 'D10-06')),
    ),
    _declarative_entry(
        'web-direct-upload-channel', asset_kind='tool_service', biz_domain_id=8,
        problem_family='input_channel', interface_l4='web_and_mcp',
        names=('网页受控文件直传与签名下载服务', 'Controlled Web Upload & Signed Deliverable Channel'),
        summaries=(
            '支持 ≤20MB 商品图片与 ≤5MB 申诉材料受控上传、魔数嗅探校验、24h 签名输入拉取与 30 天留存清理。',
            'Supports <=20MB image and <=5MB appeal uploads with magic-byte sniffing, signed fetch links, and 30-day retention cleanup.',
        ),
        graph=(
            ('受控输入与交付物安全存储', 'Controlled Input & Deliverable Safe Storage'),
            ('魔数校验与时效签名传输通道', 'Magic-Byte Verified & Time-Signed Transfer Channel'),
            ('同源受控上传与签名下载服务', 'Same-origin upload and signed download service'),
        ),
        versions=('1.2.0', '1.2.0', 'svc-collector-v1'),
        channels=('amazon', 'shopify', 'tiktok_shop', 'meta_ads', 'tiktok_ads'),
        static_supply_state='runnable', clause_prefix='SVC-UPLOAD',
        trace_meta=_trace('ST-024', 'D08-PLATFORM', 'SCN-001', 'BVS-02', 'SSL-24', 'K0', 'WP-ST-024', ('D07-02', 'D08-05')),
    ),
    _declarative_entry(
        'cross-carrier-tracking-readonly-service', asset_kind='tool_service', biz_domain_id=3,
        problem_family='logistics_tracking', interface_l4='gap_placeholder',
        names=('跨境多承运商轨迹异常只读巡检服务', 'Multi-Carrier Shipment Milestone Read-Only Watch Service'),
        summaries=(
            '波 2 显式缺口：针对已公开运单节点核查妥投延误与签收异常窗口，不触碰买家收件详细地址隐私。',
            'Wave-2 explicit gap: monitors public carrier milestone delays without accessing buyer street-level address PII.',
        ),
        graph=(
            ('跨境物流与履约时效监控', 'Cross-Border Logistics & Delivery SLA Monitoring'),
            ('公开物流节点延迟识别服务', 'Public Milestone Delay Detection Service'),
            ('脱敏运单状态只读查询接口', 'Sanitized tracking milestone read-only service'),
        ),
        versions=('0.8.0', '0.8.0', 'gap-svc-v1'), channels=('amazon', 'shopify', 'tiktok_shop'),
        static_supply_state='explicit_gap', fixture_ref='SYN0000102', clause_prefix='SVC-TRACK',
        trace_meta=_trace('ST-025', 'D03-SUPPLY', 'SCN-012', 'BVS-06', 'SSL-25', 'K4', 'WP-ST-025', ('D02-06', 'D07-02')),
    ),
    # 7. SDP-01 clean-room supply packs (5 tool_service connectors + 2 knowledge_base baselines)
    *SDP01_SUPPLY_PACK_ENTRIES,
    *load_skill_pack_entries(),
    *load_workflow_pack_entries(),
)

REGISTRY_BY_SLUG: dict[str, dict[str, Any]] = {item['slug']: item for item in ASSET_REGISTRY}

SOLUTION_BUNDLES: tuple[dict[str, Any], ...] = (
    {
        'bundle_slug': 'bundle-growth-acceleration',
        'aliases': ('existing-gmv-growth-pack',),
        'title_zh': '增长提效与投放诊断整包',
        'title_en': 'Growth Acceleration & Ad Attribution Bundle',
        'scenario_tag_zh': '存量增长提效',
        'scenario_tag_en': 'Growth Efficiency',
        'summary_zh': '聚合广告投放归因诊断、公开市场数据采集与出海广告归因方法包，快速识别花费异动与增量空间。',
        'summary_en': 'Combines ad attribution diagnosis, public market data collection, and the ad methodology pack to pinpoint spend anomalies.',
        'included_assets': ['ad-diagnosis', 'data-collect', 'ad-diagnosis-methodology-pack'],
        'optional_preparing_assets': ['viral-remake'],
        'declared_supply_state': 'runnable',
        '_internal_bundle_id': 'BUNDLE-COLD-01',
        '_internal_contract_slug': 'existing-gmv-growth-pack',
        '_internal_value_streams': ['BVS-01', 'BVS-03'],
        '_internal_required_seat_ids': ['AGT-021', 'AGT-023', 'AGT-026', 'AGT-016', 'AGT-005'],
        '_internal_optional_seat_ids': ['AGT-032', 'AGT-041', 'AGT-045'],
        '_internal_readonly_oversight_seat_ids': ['MGT-001', 'MGT-002'],
    },
    {
        'bundle_slug': 'bundle-new-product-launch',
        'aliases': ('new-product-commercial-validation-pack',),
        'title_zh': '新品上市合规与洞察整包',
        'title_en': 'New Product Launch Insight & Compliance Bundle',
        'scenario_tag_zh': '新品冷启动',
        'scenario_tag_en': 'New Product Launch',
        'summary_zh': '串联品类机会洞察、商品主图合规预审与平台通用规则包，在立项与上新前前置拦截违规风险。',
        'summary_en': 'Chains VOC opportunity insight, visual compliance review, and the general compliance pack to de-risk new launches.',
        'included_assets': ['voc-opportunity-insight', 'content-review', 'platform-general-compliance-pack'],
        'optional_preparing_assets': ['storyboard'],
        'declared_supply_state': 'runnable',
        '_internal_bundle_id': 'BUNDLE-COLD-02',
        '_internal_contract_slug': 'new-product-commercial-validation-pack',
        '_internal_value_streams': ['BVS-02'],
        '_internal_required_seat_ids': ['AGT-006', 'AGT-007', 'AGT-008', 'AGT-009', 'AGT-005'],
        '_internal_optional_seat_ids': ['AGT-041', 'AGT-044'],
        '_internal_readonly_oversight_seat_ids': [],
    },
    {
        'bundle_slug': 'bundle-new-market-entry',
        'aliases': ('new-market-compliant-entry-pack',),
        'title_zh': '新市场开拓口碑与本地化整包',
        'title_en': 'New Market Entry Sentiment & Localization Bundle',
        'scenario_tag_zh': '新站点开拓',
        'scenario_tag_en': 'New Market Entry',
        'summary_zh': '聚合用户情绪分析、代理净推荐值基线测算与美德日多站点禁用宣称词表，降低跨文化进入摩擦。',
        'summary_en': 'Pairs customer sentiment analysis, proxy NPS baseline estimation, and the US/DE/JP restricted claims glossary.',
        'included_assets': ['user-sentiment-analysis', 'voc-nps-estimation'],
        'optional_preparing_assets': ['multi-market-locale-glossary'],
        'declared_supply_state': 'preparing',
        '_internal_bundle_id': 'BUNDLE-COLD-03',
        '_internal_contract_slug': 'new-market-compliant-entry-pack',
        '_internal_value_streams': ['BVS-04'],
        '_internal_required_seat_ids': ['AGT-024', 'AGT-028', 'AGT-019', 'AGT-027', 'AGT-044', 'AGT-005'],
        '_internal_optional_seat_ids': ['AGT-007', 'AGT-042', 'AGT-043', 'AGT-040'],
        '_internal_readonly_oversight_seat_ids': ['MGT-003'],
    },
)

SOLUTION_BUNDLE_BY_SLUG: dict[str, dict[str, Any]] = {
    alias: bundle
    for bundle in SOLUTION_BUNDLES
    for alias in (bundle['bundle_slug'], *bundle.get('aliases', ()))
}

ORCHESTRATOR_TEMPLATES: tuple[dict[str, Any], ...] = (
    {
        'template_slug': 'orchestrator-goal-and-resource', 'role_kind': 'orchestrator',
        'name_zh': '经营目标统筹协调席位', 'name_en': 'Executive Goal & Resource Orchestrator',
        'domain_zh': '经营与组织', 'domain_en': 'Operations & Organization',
        'recommended_asset_slugs': ['ad-diagnosis', 'voc-opportunity-insight', 'store-remote-mcp-gateway'],
    },
    {
        'template_slug': 'orchestrator-scenario-dispatch', 'role_kind': 'orchestrator',
        'name_zh': '跨场景编排与异常协调席位', 'name_en': 'Cross-Scenario Dispatch & Exception Orchestrator',
        'domain_zh': '经营与组织', 'domain_en': 'Operations & Organization',
        'recommended_asset_slugs': ['content-review', 'data-collect', 'platform-general-compliance-pack'],
    },
    {
        'template_slug': 'orchestrator-decision-evidence', 'role_kind': 'orchestrator',
        'name_zh': '经营证据复核与决策支持席位', 'name_en': 'Decision Evidence & Assurance Orchestrator',
        'domain_zh': '经营与组织', 'domain_en': 'Operations & Organization',
        'recommended_asset_slugs': ['user-sentiment-analysis', 'voc-nps-estimation', 'ad-diagnosis-methodology-pack'],
    },
)


def _normalize_domain_zh(raw_domain: str) -> str:
    return '数据与AI运行' if raw_domain.strip() == '数据与 AI 运行' else raw_domain.strip()


@lru_cache(maxsize=1)
def load_specialist_composition() -> dict[str, Any]:
    """Parse 50 specialists across 8 business domains from src/data/sage-catalog.js (zero internal IDs)."""
    catalog_path = Path(settings.BASE_DIR) / 'src' / 'data' / 'sage-catalog.js'
    people: list[dict[str, Any]] = []
    if catalog_path.is_file():
        raw_text = catalog_path.read_text(encoding='utf-8')
        brace_idx, end_idx = raw_text.find('{'), raw_text.rfind('}')
        if brace_idx != -1 and end_idx > brace_idx:
            people = list(json.loads(raw_text[brace_idx:end_idx + 1]).get('people') or [])

    domain_counts: dict[str, int] = {d['zh']: 0 for d in BIZ_DOMAIN_CATALOG[:8]}
    specialist_templates: list[dict[str, Any]] = []
    for idx, person in enumerate(people, start=1):
        domain_zh = _normalize_domain_zh(str(person.get('domain') or '经营与组织'))
        dom_info = BIZ_DOMAIN_BY_ID[BIZ_DOMAIN_ID_BY_LABEL.get(domain_zh.lower(), 1)]
        domain_counts[dom_info['zh']] = domain_counts.get(dom_info['zh'], 0) + 1
        persona_name = str(person.get('name') or '业务专家')
        role_title_zh = str(person.get('role') or f"{dom_info['zh']}专家职责")
        raw_person_id = str(person.get('id') or '')
        avatar_match = re.search(r'(AGT-\d{3})\.webp$', str(person.get('avatar') or ''))
        internal_seat_id = (
            raw_person_id
            if re.fullmatch(r'AGT-\d{3}', raw_person_id)
            else (avatar_match.group(1) if avatar_match else f'AGT-{idx:03d}')
        )
        specialist_templates.append({
            'template_slug': f'{role_title_zh} · {persona_name}',
            'role_kind': 'specialist',
            'persona_name': persona_name,
            'role_title_zh': role_title_zh,
            'deliverable_focus_zh': str(person.get('output') or ''),
            'domain_zh': dom_info['zh'],
            'domain_en': dom_info['en'],
            'recommended_asset_slugs': list(DOMAIN_RECOMMENDED_ASSETS.get(dom_info['zh'], ('content-review',))),
            '_internal_seat_id': internal_seat_id,
            '_internal_store_seat_ref': f'specialist-seat-{idx:02d}',
        })

    if not specialist_templates:
        seat_no = 1
        for dom_meta, count in zip(BIZ_DOMAIN_CATALOG[:8], (5, 8, 7, 8, 7, 4, 5, 6)):
            domain_counts[dom_meta['zh']] = count
            rec_slugs = list(DOMAIN_RECOMMENDED_ASSETS.get(dom_meta['zh'], ('content-review',)))
            for local_idx in range(1, count + 1):
                persona_name = f"{dom_meta['zh']}顾问"
                role_title_zh = f"{dom_meta['zh']}专业职责模板"
                specialist_templates.append({
                    'template_slug': f'{role_title_zh} · {persona_name}-{local_idx}',
                    'role_kind': 'specialist',
                    'persona_name': persona_name,
                    'role_title_zh': role_title_zh,
                    'deliverable_focus_zh': '结构化分析与只读建议交付包',
                    'domain_zh': dom_meta['zh'],
                    'domain_en': dom_meta['en'],
                    'recommended_asset_slugs': rec_slugs,
                    '_internal_seat_id': f'AGT-{seat_no:03d}',
                    '_internal_store_seat_ref': f'specialist-seat-{seat_no:02d}',
                })
                seat_no += 1

    domains_summary = [
        {
            'domain_id': dom_meta['zh'],
            'biz_domain': dom_meta['id'],
            'label_zh': dom_meta['zh'],
            'label_en': dom_meta['en'],
            'specialist_count': domain_counts.get(dom_meta['zh'], 0),
            'recommended_asset_slugs': list(DOMAIN_RECOMMENDED_ASSETS.get(dom_meta['zh'], ())),
        }
        for dom_meta in BIZ_DOMAIN_CATALOG[:8]
    ]
    return {
        'orchestrator_count': len(ORCHESTRATOR_TEMPLATES),
        'specialist_count': len(specialist_templates),
        'total_role_templates': len(ORCHESTRATOR_TEMPLATES) + len(specialist_templates),
        'domain_count': 8,
        'domains': domains_summary,
        'orchestrators': list(ORCHESTRATOR_TEMPLATES),
        'specialists': specialist_templates,
    }


def resolve_bundle_public_seat_labels(bundle: dict[str, Any]) -> dict[str, Any]:
    """Project pure business role+persona labels for `[5, 5, 6]` bundle seats (zero AGT-/MGT- leak)."""
    comp = load_specialist_composition()
    label_by_seat = {
        row['_internal_seat_id']: row['template_slug']
        for row in comp['specialists']
        if '_internal_seat_id' in row
    }
    req_ids = list(bundle.get('_internal_required_seat_ids') or ())
    opt_ids = list(bundle.get('_internal_optional_seat_ids') or ())
    return {
        'required_seat_count': len(req_ids),
        'optional_seat_count': len(opt_ids),
        'required_specialist_roles': [label_by_seat.get(sid, '跨域专业协同岗位') for sid in req_ids],
        'optional_specialist_roles': [label_by_seat.get(sid, '扩展专业协同岗位') for sid in opt_ids],
    }


def resolve_registry_slug(raw_slug: str) -> str | None:
    if not isinstance(raw_slug, str):
        return None
    normalized = raw_slug.strip().lower()
    if not normalized:
        return None
    canonical = WORKFLOW_SLUG_ALIASES.get(normalized, normalized)
    return canonical if canonical in REGISTRY_BY_SLUG else None
