"""Public semantic 53-seat digital employee role taxonomy (3 MGT + 50 AGT, zero EXT-*).

Maps internal desktop wire SeatIds to seller-safe semantic `role_slug` descriptors.
Public projections NEVER expose internal `seat_id` codes (`MGT-*`/`AGT-*`/`EXT-*`).
"""
from __future__ import annotations

import re
from typing import Any

from .store_v2_wave2_bundles import resolve_desktop_wire_seat_id

_ROLE_SLUG_ALIASES: dict[str, str] = {
    'amazon-business-director': 'amazon-store-operator',
}
_FORBIDDEN_SEAT_PROBE_RE = re.compile(r'^(?:agt|mgt|ext|specialist-seat)(?:[-_0-9]|$)', re.IGNORECASE)
_PUBLIC_ROLE_SLUG_RE = re.compile(r'^[a-z0-9][a-z0-9-]{1,62}$')

# Compact 53-seat table: (seat_id, role_slug, persona_name, role_title_zh, role_title_en,
# role_group, domain_zh, domain_en, plane_label_zh, plane_label_en, deliverable_summary_zh, deliverable_summary_en)
_SEAT_ROLE_ROWS: tuple[tuple[str, str, str, str, str, str, str, str, str, str, str, str], ...] = (
    ('MGT-001', 'chief-executive-officer', '天時', '首席执行官', 'Chief Executive Officer', 'executive_governance', '经营与组织', 'Operations & Organization', '高层治理', 'Executive Governance', '全局目标取舍、优先级排序与资源再分配决策包', 'Portfolio trade-offs, priorities, and resource reallocation brief'),
    ('MGT-002', 'chief-growth-officer', '地利', '首席增长官', 'Chief Growth Officer', 'executive_governance', '经营与组织', 'Operations & Organization', '高层治理', 'Executive Governance', '需求侧多角色增量组合与异常分派决策包', 'Demand-side growth portfolio and anomaly escalation brief'),
    ('MGT-003', 'chief-governance-officer', '人和', '首席治理官', 'Chief Governance Officer', 'executive_governance', '经营与组织', 'Operations & Organization', '高层治理', 'Executive Governance', '财务合规与平台治理边界审计包', 'Finance compliance and governance boundary audit pack'),
    ('AGT-001', 'strategy-resource-planner', '衡远', '经营目标与资源统筹师', 'Strategy & Resource Planner', 'specialist_role', '经营与组织', 'Operations & Organization', '经营统筹', 'Management Operations', '年度与季度经营目标拆解及资源配置方案', 'Annual and quarterly target decomposition and resource plan'),
    ('AGT-002', 'scenario-operations-orchestrator', '枢衡', '场景协同与异常调度师', 'Scenario Operations Orchestrator', 'specialist_role', '经营与组织', 'Operations & Organization', '经营统筹', 'Management Operations', '多场景协作规则、异常状态分析与升级建议', 'Cross-scenario coordination rules and exception triage analysis'),
    ('AGT-003', 'business-analytics-advisor', '明镜', '经营分析与决策参谋', 'Business Analytics Advisor', 'specialist_role', '经营与组织', 'Operations & Organization', '经营统筹', 'Management Operations', '带数据来源的经营复盘与董事会决策摘要', 'Source-backed operating reviews and executive brief'),
    ('AGT-004', 'org-capability-planner', '知人', '组织能力与人效规划师', 'Org Capability & Staffing Planner', 'specialist_role', '经营与组织', 'Operations & Organization', '经营统筹', 'Management Operations', '团队能力缺口矩阵与人岗负荷调整建议', 'Team capability matrix and staffing rebalance proposal'),
    ('AGT-005', 'internal-control-auditor', '守衡', '内控审计与独立复核官', 'Internal Control & Independent Auditor', 'specialist_role', '经营与组织', 'Operations & Organization', '独立风控', 'Independent Control', '独立证据复核结论与问题整改闭环清单', 'Independent evidence review verdict and remediation list'),
    ('AGT-006', 'voc-demand-researcher', '听澜', '消费者需求与口碑研究员', 'Customer Needs & VOC Researcher', 'specialist_role', '产品与创新', 'Product & Innovation', '一线业务', 'Business Execution', '买家需求证据卡、口碑置信度与痛点地图', 'Customer need evidence cards, proxy confidence, and pain map'),
    ('AGT-007', 'market-competition-analyst', '望野', '市场竞争与机会研究员', 'Market Competition & Opportunity Analyst', 'specialist_role', '产品与创新', 'Product & Innovation', '一线业务', 'Business Execution', '细分机会证据包、竞品弱点与反证清单', 'Niche opportunity brief, rival gaps, and counter-evidence'),
    ('AGT-008', 'product-portfolio-incubator', '拓新', '产品组合与新品孵化师', 'Product Portfolio & Incubation Lead', 'specialist_role', '产品与创新', 'Product & Innovation', '一线业务', 'Business Execution', '产品线价格带梯队与新品继续停止建议', 'Assortment tier architecture and launch go/stop recommendation'),
    ('AGT-009', 'product-definition-lead', '定形', '产品定义与商业立项师', 'Product Definition & Scoping Lead', 'specialist_role', '产品与创新', 'Product & Innovation', '一线业务', 'Business Execution', '差异化规格定义卡与换代衔接立项包', 'Differentiation spec card and generation transition brief'),
    ('AGT-010', 'industrial-design-ux-lead', '映物', '工业设计与开箱体验师', 'Industrial Design & Unboxing UX Lead', 'specialist_role', '产品与创新', 'Product & Innovation', '一线业务', 'Business Execution', '包装减容方案、跌落验证与防差评体验计划', 'Right-sized packaging, drop-test, and unboxing UX plan'),
    ('AGT-011', 'hardware-structure-engineer', '砺器', '硬件结构与材料工程师', 'Hardware Structure & Materials Engineer', 'specialist_role', '产品与创新', 'Product & Innovation', '一线业务', 'Business Execution', '开模手板风险审查、物料替代与退货缺陷归因', 'Tooling risk review, BOM substitution, and defect attribution'),
    ('AGT-012', 'software-engineering-change-lead', '灵枢', '质量变更与改进闭环师', 'Quality Change & Engineering Lead', 'specialist_role', '产品与创新', 'Product & Innovation', '一线业务', 'Business Execution', '重大客诉八步法闭环与工程变更拦截评估', 'Major complaint closure loop and engineering change gate'),
    ('AGT-013', 'product-validation-qa-lead', '求证', '产品验证与出货品控师', 'Product Validation & Shipment QA Lead', 'specialist_role', '产品与创新', 'Product & Innovation', '一线业务', 'Business Execution', '冷启动市场验证、产前样签封与出货抽检方案', 'Cold-start validation, golden sample signoff, and AQL plan'),
    ('AGT-014', 'oem-supplier-developer', '择源', '源头供应商开发与协同师', 'OEM Supplier Development Lead', 'specialist_role', '供应与履约', 'Supply & Fulfillment', '一线业务', 'Business Execution', '供应商综合比价、起订量谈判与风险档案', 'Supplier quote comparison, MOQ terms, and risk profile'),
    ('AGT-015', 'procurement-contract-manager', '契约', '采购履约与产能风控师', 'Procurement & Contract Risk Manager', 'specialist_role', '供应与履约', 'Supply & Fulfillment', '一线业务', 'Business Execution', '海外仓附加费审计、交期预警与备选切单建议', 'Warehouse surcharge audit, capacity alert, and backup shift'),
    ('AGT-016', 'demand-forecast-replenisher', '知量', '需求预测与补货计划师', 'Demand Forecast & Replenishment Planner', 'specialist_role', '供应与履约', 'Supply & Fulfillment', '一线业务', 'Business Execution', '多站点安全库存预警与空运补货损益权衡', 'Multi-site safety stock alerts and air-expedite trade-off'),
    ('AGT-017', 'inventory-lifecycle-controller', '衡仓', '库存周转与生命周期师', 'Inventory Lifecycle Controller', 'specialist_role', '供应与履约', 'Supply & Fulfillment', '一线业务', 'Business Execution', '库龄清仓计划、仓储绩效抢救与防超卖管控', 'Aged stock clearance, capacity rescue, and oversell guard'),
    ('AGT-018', 'production-capacity-scheduler', '质守', '旺季锁仓与质控协同师', 'Peak Capacity & Quality Coordinator', 'specialist_role', '供应与履约', 'Supply & Fulfillment', '一线业务', 'Business Execution', '旺季产能倒推排程与不可售库存核销清单', 'Peak countdown lock plan and unsellable stock write-off'),
    ('AGT-019', 'crossborder-freight-specialist', '通途', '跨境干线与关务物流师', 'Cross-Border Freight & Customs Specialist', 'specialist_role', '供应与履约', 'Supply & Fulfillment', '一线业务', 'Business Execution', '头程海空运比选、退货损耗与港口拥堵备选线', 'First-mile mode comparison, loss audit, and port rerouting'),
    ('AGT-020', 'warehouse-reverse-logistics-lead', '行舟', '海外仓履约与逆向处置师', 'Fulfillment & Reverse Logistics Lead', 'specialist_role', '供应与履约', 'Supply & Fulfillment', '一线业务', 'Business Execution', '整柜拼柜核算、多仓调拨与退货翻新损益表', 'Container consolidation, rebalancing, and refurbishment P&L'),
    ('AGT-021', 'amazon-store-operator', '北辰', '亚马逊店铺经营主理人', 'Amazon Storefront Operations Lead', 'specialist_role', '渠道经营', 'Channel Operations', '一线业务', 'Business Execution', '详情转化压测、双向导流与购物车丢失抢救包', 'Listing stress-test, two-way funnel, and Buy Box recovery'),
    ('AGT-022', 'amazon-search-seo-specialist', '觅位', '亚马逊搜索与语义优化师', 'Amazon Search & AI Intent Specialist', 'specialist_role', '渠道经营', 'Channel Operations', '一线业务', 'Business Execution', '自然位长尾词覆盖与平台导购意图适配体检', 'Organic long-tail audit and shopping-assistant intent fit'),
    ('AGT-023', 'dtc-storefront-growth-lead', '自航', '独立站经营与转化主理人', 'DTC Storefront & Conversion Lead', 'specialist_role', '渠道经营', 'Channel Operations', '一线业务', 'Business Execution', '独立站漏斗复盘、结账弃单诊断与信任组件压测', 'Storefront funnel, checkout drop-off, and trust widget audit'),
    ('AGT-024', 'emerging-channels-expander', '拓域', '多平台与新兴渠道拓展师', 'Emerging Marketplace Expansion Lead', 'specialist_role', '渠道经营', 'Channel Operations', '一线业务', 'Business Execution', '沃尔玛官仓、半托管核价与内容商城协同方案', 'New marketplace cold-start, price guard, and mall sync plan'),
    ('AGT-025', 'retail-b2b-channel-manager', '联商', '线下商超与分销拓展师', 'Retail & B2B Distribution Manager', 'specialist_role', '渠道经营', 'Channel Operations', '一线业务', 'Business Execution', '商超提案报价单、分销返利价盘与防串货规则', 'Retail pitch linesheet, rebate MAP policy, and SKU fencing'),
    ('AGT-026', 'pricing-promo-strategist', '衡价', '定价促销与套装组合师', 'Pricing & Promotion Strategist', 'specialist_role', '渠道经营', 'Channel Operations', '一线业务', 'Business Execution', '动静底价护栏、叠券熔断与大促参考价策划包', 'Floor/ceiling price guards, coupon lock, and promo anchoring'),
    ('AGT-027', 'account-health-defender', '守店', '店铺账号健康与申诉专员', 'Account Health & Appeal Specialist', 'specialist_role', '渠道经营', 'Channel Operations', '一线业务', 'Business Execution', '违规申诉行动计划、跟卖驱逐与多站点防关联自检', 'Reinstatement plan verification, hijacker & review defense'),
    ('AGT-028', 'market-localization-editor', '译境', '多语种本土化与市场适配师', 'Multi-Locale Adaptation Editor', 'specialist_role', '渠道经营', 'Channel Operations', '一线业务', 'Business Execution', '英德法日母语级详情重构与文化表达校准清单', 'Native-level four-locale listing rewrite and culture check'),
    ('AGT-029', 'brand-strategy-pr-lead', '立言', '品牌战略与海外公关主理人', 'Brand Strategy & Overseas PR Lead', 'specialist_role', '品牌与增长', 'Brand & Growth', '一线业务', 'Business Execution', '跨平台内容矩阵日历与海外媒体分层建联策划', 'Monthly content calendar and tiered overseas media outreach'),
    ('AGT-030', 'content-compliance-director', '叙事', '内容创意与口播风控策划师', 'Content Creative & Script Risk Planner', 'specialist_role', '品牌与增长', 'Brand & Growth', '一线业务', 'Business Execution', '直播节奏复盘、禁用极限词核验与高敏类目审查', 'Livestream pacing review and restricted-claim compliance check'),
    ('AGT-031', 'visual-video-producer', '绘影', '视觉主图与短视频制作策划', 'Visual & Short-Video Production Lead', 'specialist_role', '品牌与增长', 'Brand & Growth', '一线业务', 'Business Execution', '首图点击层级简报、爆款分镜拆解与钩子衰减评分', 'Hero-image brief, storyboard teardown, and hook fatigue score'),
    ('AGT-032', 'performance-media-buyer', '点火', '效果广告投放与调优师', 'Performance Paid Media Buyer', 'specialist_role', '品牌与增长', 'Brand & Growth', '一线业务', 'Business Execution', '跨平台账户结构审计、否定词清洗与止损放量卡', 'Cross-platform ad audit, negative terms, and scaling card'),
    ('AGT-033', 'creator-affiliate-manager', '结伴', '达人建联与联盟合作师', 'Creator & Affiliate Partnerships Manager', 'specialist_role', '品牌与增长', 'Brand & Growth', '一线业务', 'Business Execution', '达人分层筛选、带货潜力评估与合作归因卡', 'Creator vetting scorecard and affiliate attribution brief'),
    ('AGT-034', 'crm-retention-architect', '续缘', '会员留存与生命周期运营师', 'CRM & Lifecycle Retention Architect', 'specialist_role', '品牌与增长', 'Brand & Growth', '一线业务', 'Business Execution', '欢迎弃购邮件流、会员价值分层与订阅周期校准', 'Lifecycle email flows, VIP tiering, and reorder cadence'),
    ('AGT-035', 'growth-incrementality-scientist', '试真', '增长实验与增量评估师', 'Growth Experiments & Incrementality Lead', 'specialist_role', '品牌与增长', 'Brand & Growth', '一线业务', 'Business Execution', '跨渠道增量校准、对照实验停测门禁与留白核查', 'Incrementality audit, test stop-gates, and holdout checks'),
    ('AGT-036', 'presales-guidance-specialist', '安心', '售前导购与连带搭售专员', 'Presales Guidance & Bundling Specialist', 'specialist_role', '服务与体验', 'Service & Experience', '一线业务', 'Business Execution', '高频选型问答卡与包邮满减连带搭售门槛测算', 'Buying-guide FAQ card and cross-sell bundle threshold plan'),
    ('AGT-037', 'aftersales-recovery-specialist', '解忧', '售后挽回与质保防滥用专员', 'Aftersales Recovery & Warranty Specialist', 'specialist_role', '服务与体验', 'Service & Experience', '一线业务', 'Business Execution', '一星差评合规挽回、延保售后卡与理赔防滥用筛查', 'One-star recovery, warranty insert, and claim abuse screen'),
    ('AGT-038', 'cx-crisis-advocacy-lead', '回声', '客户体验与舆情应对主理人', 'Customer Experience & Crisis Comms Lead', 'specialist_role', '服务与体验', 'Service & Experience', '一线业务', 'Business Execution', '满意度裂变推荐闭环与突发舆情分级响应预案', 'Advocacy referral loop and tiered crisis comms playbook'),
    ('AGT-039', 'community-engagement-moderator', '同行', '社区互动与口碑降温专员', 'Community Engagement & Moderation Lead', 'specialist_role', '服务与体验', 'Service & Experience', '一线业务', 'Business Execution', '社媒评论区种草互动与负面情绪降温应对卡', 'Social comment engagement and de-escalation reply card'),
    ('AGT-040', 'gmv-settlement-reconciler', '清账', '账单结算与隐性扣费对账师', 'Settlement & Fee Reconciliation Analyst', 'specialist_role', '财务与合规', 'Finance & Compliance', '一线业务', 'Business Execution', '平台账单差异核对与广告退货隐性扣费追踪单', 'Settlement variance audit and hidden-fee reconciliation sheet'),
    ('AGT-041', 'financial-runway-controller', '守金', '经营财务与现金流护航师', 'Financial Runway & Cashflow Controller', 'specialist_role', '财务与合规', 'Finance & Compliance', '经营统筹', 'Management Operations', '现金周转压缩、多币种缓冲与单品保本毛利核检', 'Cash cycle plan, FX buffer, and breakeven margin audit'),
    ('AGT-042', 'tax-customs-compliance-advisor', '合账', '税务关务与跨境实体顾问', 'Tax, Customs & Cross-Border Advisor', 'specialist_role', '财务与合规', 'Finance & Compliance', '独立风控', 'Independent Control', '欧美隐私条款、目的国税务与海关准入风险清单', 'Privacy, tax, and customs market-access readiness checklist'),
    ('AGT-043', 'legal-ip-protection-counsel', '律衡', '知识产权与维权风控顾问', 'IP Protection & Brand Rights Counsel', 'specialist_role', '财务与合规', 'Finance & Compliance', '独立风控', 'Independent Control', '外观商标专利预扫、恶意抢注监测与反通知备料', 'IP infringement prescan, squat watch, and counter-notice kit'),
    ('AGT-044', 'product-regulatory-compliance-lead', '安界', '产品认证与法规准入主理人', 'Product Regulatory & Privacy Lead', 'specialist_role', '财务与合规', 'Finance & Compliance', '独立风控', 'Independent Control', '欧代环保责任、认证标签文档与突发关税应急卡', 'EU safety/recycling checks, cert dossiers, and tariff alert'),
    ('AGT-045', 'business-metrics-data-steward', '同尺', '业务口径与主数据治理师', 'Metrics Taxonomy & Master Data Steward', 'specialist_role', '数据与智能化运行', 'Data & AI Operations', '数据与平台', 'Data & Platform', '北极星指标树、跨平台商品编码与去噪经营报表', 'North-star metric tree, SKU master gov, and clean report'),
    ('AGT-046', 'data-quality-attribution-engineer', '清源', '预测纠偏与全链路归因师', 'Forecast Quality & Attribution Analyst', 'specialist_role', '数据与智能化运行', 'Data & AI Operations', '数据与平台', 'Data & Platform', '销量预测系统偏差纠偏与退货净额全链路归因', 'Forecast bias correction and full-funnel attribution audit'),
    ('AGT-047', 'brand-registry-dispute-analyst', '接桥', '品牌防伪与拒付抗辩专员', 'Brand Registry & Chargeback Specialist', 'specialist_role', '数据与智能化运行', 'Data & AI Operations', '数据与平台', 'Data & Platform', '一物一码防伪溯源规划与信用卡拒付抗辩证据包', 'Anti-counterfeit rollout and chargeback evidence packet'),
    ('AGT-048', 'knowledge-workflow-governor', '积知', '知识标准与作业流程治理师', 'Knowledge & SOP Governance Lead', 'specialist_role', '数据与智能化运行', 'Data & AI Operations', '数据与平台', 'Data & Platform', '知识半衰期巡检、规则版本回退与技能盲测留档', 'Half-life audit, version diff rollback, and eval snapshot'),
    ('AGT-049', 'operational-resilience-analyst', '稳行', '平台韧性与异常交易风控师', 'Operational Resilience & Order Risk Lead', 'specialist_role', '数据与智能化运行', 'Data & AI Operations', '数据与平台', 'Data & Platform', '羊毛党异常刷单筛查与单一来源断供连续性预案', 'Promo abuse screening and single-source continuity plan'),
    ('AGT-050', 'security-fraud-integrity-auditor', '门卫', '信息安全与舞弊拦截审计师', 'Security, Fraud & Integrity Auditor', 'specialist_role', '数据与智能化运行', 'Data & AI Operations', '独立风控', 'Independent Control', '高风险欺诈单发货前拦截与采购舞弊线索审计', 'Pre-shipment fraud hold and procurement integrity audit'),
)

_SEAT_ID_TO_ROLE_SLUG: dict[str, str] = {row[0]: row[1] for row in _SEAT_ROLE_ROWS}
_ROLE_SLUG_TO_SEAT_ID: dict[str, str] = {row[1]: row[0] for row in _SEAT_ROLE_ROWS}


def validate_public_seat_role_param(raw: str) -> str:
    """Validate public `seat_role` query parameter and block internal seat ID probing."""
    if not isinstance(raw, str):
        raise ValueError('INVALID_REQUEST')
    token = raw.strip()
    if not token:
        return ''
    if _FORBIDDEN_SEAT_PROBE_RE.match(token) or not _PUBLIC_ROLE_SLUG_RE.fullmatch(token):
        raise ValueError('INVALID_REQUEST')
    return _ROLE_SLUG_ALIASES.get(token, token)


def list_public_seat_roles(lang: str = 'zh') -> list[dict[str, Any]]:
    """Return seller-safe 53-role descriptors (strictly zero `seat_id` exposure)."""
    _ = lang
    return [
        {
            'role_slug': role_slug,
            'persona_name': persona_name,
            'role_title_zh': title_zh,
            'role_title_en': title_en,
            'role_group': role_group,
            'domain_zh': domain_zh,
            'domain_en': domain_en,
            'plane_label_zh': plane_zh,
            'plane_label_en': plane_en,
            'deliverable_summary_zh': summary_zh,
            'deliverable_summary_en': summary_en,
        }
        for (
            _, role_slug, persona_name, title_zh, title_en, role_group,
            domain_zh, domain_en, plane_zh, plane_en, summary_zh, summary_en,
        ) in _SEAT_ROLE_ROWS
    ]


def get_role_slug_for_seat_id(seat_id: str | None) -> str | None:
    if not isinstance(seat_id, str) or not seat_id:
        return None
    return _SEAT_ID_TO_ROLE_SLUG.get(seat_id)


def get_role_slug_for_skill_slug(slug: str) -> str | None:
    return get_role_slug_for_seat_id(resolve_desktop_wire_seat_id(slug))


def resolve_seat_id_for_role_slug(role_slug: str) -> str | None:
    if not isinstance(role_slug, str) or not role_slug.strip():
        return None
    canonical = _ROLE_SLUG_ALIASES.get(role_slug.strip(), role_slug.strip())
    return _ROLE_SLUG_TO_SEAT_ID.get(canonical)


def get_seat_id_to_role_slug_map() -> dict[str, str]:
    return dict(_SEAT_ID_TO_ROLE_SLUG)
