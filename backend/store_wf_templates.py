"""Dual-sheet standard `.xlsx` template generator and public download endpoint for 48 workflow packs."""
from __future__ import annotations

from decimal import Decimal
from functools import lru_cache
import re
from typing import Any
import uuid

from django.http import HttpRequest, HttpResponse, JsonResponse

from .http import error
from .store_v2_workflow_packs import get_workflow_pack_spec, is_workflow_pack_slug
from .store_wf_samples import get_slot_typed_rows
from .store_wf_tabular import build_xlsx_workbook

XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
_SLOT_RE = re.compile(r'^[a-z][a-z0-9_]{1,63}$')
_GUIDE_HEADERS = [
    '列名 (Column Key)', '中文说明 (Chinese Label)', '英文说明 (English Label)',
    '必填 (Required)', '数据类型与格式 (Type & Format)', '示例值 1 (Example 1)',
    '示例值 2 (Example 2)', '填写说明 (Notes)',
]
_ACRONYMS = frozenset({
    'SKU', 'ID', 'VAT', 'FX', 'CLV', 'CAC', 'GMV', 'ROAS', 'AQL', 'OTIF', 'SLA',
    'HS', 'CBM', 'MOQ', 'ATP', 'ODR', 'LSR', 'VTR', 'AHR', 'IP', 'POA', 'RMA',
    'WACC', 'MSRP', 'GL', 'PSP', 'ERP', 'TAM', 'SAM', 'SOM', 'KA', 'AR', 'EBITDA',
    'CAPEX', 'OPEX', 'COGS', 'MDF', 'PR', 'AVS', 'CVV', 'BIN', 'QC', 'PO', 'CM',
    'CM1', 'TCO', 'BOM', 'EXW', 'USD', 'EUR', 'GBP', 'JPY', 'US', 'EU', 'UK',
    'AOV', 'CTR', 'CVR', 'FOB', 'FTA', 'MFN', 'RVC', 'GPM', 'PSI', 'KS', 'CRO', 'ICE', 'MDE', 'PRD', 'PDP',
    'EBIT', 'WC', 'FY', 'CCY', 'GRN', 'KB', 'TZ', 'DQ', 'OMS', 'WMS', 'KPI', 'SOD', 'TX',
})
_ZH_TOKENS: dict[str, str] = {
    'account': '账户', 'actual': '实际', 'ad': '广告', 'adj': '调整', 'age': '库龄', 'ahr': 'AHR健康分', 'aligned': '一致',
    'alloc': '分摊', 'allocated': '已分配', 'allocation': '分摊', 'allowance': '折让', 'allows': '允许', 'already': '已',
    'amort': '摊销', 'amount': '金额', 'anchor': '主推', 'annual': '年化', 'ar': '应收', 'asp': '客单价', 'asset': '素材',
    'assigned': '分配', 'at': '在', 'attached': '关联', 'attractiveness': '吸引力', 'authorized': '授权', 'available': '可用',
    'avs': 'AVS', 'band': '价格带', 'bank': '银行', 'base': '本位币', 'baseline': '基线', 'batch': '批次', 'battery': '含电',
    'behavior': '性态', 'benchmark': '基准', 'benefit': '权益', 'billed': '账单', 'bin': '发卡行', 'blacklist': '黑名单',
    'blended': '综合', 'blocked': '拦截', 'bom': 'BOM', 'book': '账面', 'budget': '预算', 'buyer': '买家', 'cac': '获客成本',
    'calendar': '日历', 'campaign': '营销活动', 'cannibalization': '蚕食', 'cap': '上限', 'capability': '能力', 'capacity': '容量',
    'capex': '开店资本投入', 'carrier': '尾程承运商', 'carton': '箱', 'case': '箱规', 'category': '类目', 'cb': '拒付',
    'cbm': '体积(CBM)', 'cert': '认证', 'change': '变动', 'channel': '渠道', 'charge': '费用', 'chargeback': '拒付',
    'clamped': '截断', 'clause': '条款', 'clearance': '清仓', 'closing': '期末', 'clv': '生命周期价值', 'cluster': '客群',
    'cm': '贡献毛利', 'cm1': '首单贡献毛利', 'co': '连带', 'code': '编码', 'cogs': '商品成本', 'cold': '冷启动', 'commission': '佣金',
    'competitor': '竞品', 'completion': '履约', 'compliance': '合规', 'component': '部件', 'conflict': '冲突', 'constraint': '约束',
    'contains': '是否含', 'contaminated': '污染', 'contract': '合同', 'control': '对照组', 'conversion': '换算', 'converters': '转化人数',
    'coop': '联合营销', 'core': '核心', 'cost': '成本', 'count': '数量', 'counted': '实盘', 'counterparty': '对手方', 'country': '国家',
    'coupon': '优惠券', 'cover': '覆盖', 'cpa': '获客单价', 'creator': '达人', 'credit': '信用/补偿', 'critical': '致命', 'ctrl': '对照组',
    'currency': '币种', 'current': '当期', 'customer': '客户', 'customs': '清关', 'cutoff': '截断阈值', 'cvv': 'CVV', 'damaged': '破损',
    'date': '日期', 'days': '天数', 'de': '起征', 'deactivation': '停用', 'decline': '误拒', 'deduction': '扣减', 'deduped': '去重后',
    'defect': '缺陷', 'defense': '应诉', 'delivery': '交付', 'demand': '需求', 'depreciation': '折价', 'destination': '目的',
    'dim': '材积', 'direct': '直接', 'discount': '折扣', 'disposal': '销毁处置', 'disposition': '处置', 'dispute': '纠纷',
    'divisor': '材积系数', 'drayage': '拖车', 'driver': '分摊动因', 'due': '到期', 'duty': '关税', 'ebitda': 'EBITDA', 'elasticity': '弹性',
    'engagement': '互动', 'escrow': '冻结保证金', 'escaped': '漏拦', 'estimated': '预估', 'event': '事件', 'excluded': '剔除',
    'execution': '执行', 'existing': '既有', 'expected': '预期', 'export': '出口', 'exported': '导出', 'exw': '出厂价', 'factor': '系数',
    'false': '误判', 'fee': '费用', 'fees': '费用', 'field': '字段', 'fit': '匹配度', 'fixed': '固定', 'flag': '标记', 'flat': '一口价',
    'floor': '底线', 'follower': '粉丝', 'foreign': '原币', 'fraud': '欺诈', 'freight': '运费', 'frozen': '冻结', 'fuel': '燃油',
    'fulfillment': '履约', 'gate': '门禁', 'gl': '总账', 'gmv': '成交额', 'grace': '宽限', 'grade': '等级', 'gross': '毛/含税',
    'group': '分组', 'halo': '光环拉动', 'handle': '达人账号', 'handling': '操作', 'has': '是否含', 'headroom': '余量', 'health': '健康度',
    'height': '高', 'historical': '历史', 'hold': '锁定', 'households': '家庭数', 'hs': '海关编码', 'hub': '枢纽', 'id': '编号',
    'import': '进口', 'in': '英寸/在', 'inbound': '入库', 'incident': '事故', 'incidents': '事故数', 'incoterm': '贸易术语',
    'incremental': '增量', 'injury': '伤情', 'inland': '内陆', 'inspected': '抽检', 'inspection': '质检', 'insurance': '保险',
    'insured': '投保', 'invalid': '无效', 'inventory': '库存', 'ip': '知识产权', 'is': '是否', 'iso9001': 'ISO9001', 'item': '物料',
    'items': '条目', 'jurisdiction': '管辖区', 'ka': 'KA大客户', 'kg': '千克', 'label': '标签', 'landed': '到岸', 'late': '延迟',
    'launch': '启动', 'lb': '磅', 'ledger': '账本', 'leg1': '一段提货', 'leg2': '二段出口', 'leg3': '三段干线', 'leg4': '四段进口',
    'leg5': '五段入仓', 'legal': '法务', 'length': '长', 'level': '等级', 'liability': '责任', 'lifecycle': '生命周期', 'lift': '提升',
    'limit': '上限', 'line': '行', 'linehaul': '干线', 'list': '标价', 'locked': '锁定', 'logistics': '物流', 'loss': '损失',
    'lost': '损失', 'lot': '批次', 'lower': '下限', 'lsr': '迟发率', 'major': '严重', 'mandatory': '强制', 'margin': '毛利率',
    'market': '市场', 'marketplace': '平台', 'master': '主档', 'matched': '匹配', 'max': '最大', 'mdf': '市场基金', 'mean': '均值',
    'measured': '实测', 'members': '会员数', 'metric': '公制', 'min': '最小', 'minimis': '免税额', 'minor': '轻微', 'mismatch': '不匹配',
    'missing': '缺件', 'mode': '模式', 'monthly': '月度', 'months': '月数', 'moq': '起订量', 'multi': '多仓', 'multiplier': '倍率',
    'name': '名称', 'net': '净', 'node': '节点', 'normalized': '归一化', 'observed': '观测', 'odr': 'ODR缺陷率', 'on': '在',
    'one': '一次性', 'opening': '期初', 'open': '未结', 'opex': '运营费用', 'optimized': '优化后', 'option': '方案', 'or': '或',
    'order': '订单', 'orders': '订单数', 'origin': '起运/原产', 'outbound': '出库', 'outlier': '离群', 'output': '销项', 'outreach': '触达',
    'pack': '装箱数', 'packing': '装箱单', 'pair': '配对', 'pallet': '托盘', 'parameter': '参数', 'parcel': '包裹', 'parcels': '包裹数',
    'past': '逾期', 'path': '路径', 'payback': '回本', 'payment': '支付/账期', 'pct': '百分比', 'penalty': '扣分', 'penetration': '渗透率',
    'per': '单', 'period': '周期', 'phase': '阶段', 'physical': '实体', 'pickup': '提货', 'placement': '入仓配置', 'platform': '平台',
    'po': '采购额', 'pocket': '口袋净', 'points': '扣分', 'policy': '政策', 'pool': '费用池', 'post': '期后/发帖', 'pre': '期前',
    'pred': '预测', 'price': '价格', 'primary': '主', 'prior': '上期', 'priority': '优先级', 'prob': '概率', 'proceeds': '回款',
    'produced': '生产', 'product': '商品', 'profit': '利润', 'projected': '预计', 'promo': '促销', 'proposed': '拟定', 'protection': '保护',
    'psp': '支付通道', 'qc': '质检', 'qty': '数量', 'quality': '质量', 'quote': '报价', 'quoted': '报价', 'rank': '排序', 'rate': '比率',
    'ratio': '比例', 'raw': '原始', 're': '拒收数', 'reach': '可达', 'ready': '就绪', 'real': '真实', 'reason': '原因', 'rebate': '返利',
    'receipt': '回单', 'received': '实收', 'recency': '最近购买', 'recent': '近期', 'record': '记录', 'records': '记录数', 'recovery': '回收',
    'redline': '红线', 'ref': '编号', 'referral': '平台佣金', 'refund': '退款', 'refunded': '已退', 'refurbishment': '翻新',
    'regime': '监管体系', 'region': '区域', 'regulatory': '监管', 'reimbursed': '已获赔', 'reimbursement': '赔付', 'remaining': '剩余',
    'remediation': '补偿', 'report': '上报', 'reported': '已报', 'request': '申请', 'requested': '申请', 'required': '必备', 'reserve': '准备金',
    'reserved': '预占', 'residential': '住宅派送', 'resource': '资源', 'retail': '零售', 'retention': '留存', 'return': '退货', 'returns': '退货',
    'rev': '营收', 'reversal': '冲回', 'reverse': '逆向', 'rework': '返工', 'right': '权利', 'risk': '风险', 'rma': '退货单', 'route': '路线',
    'ruling': '裁定', 'safety': '安全', 'sales': '销售额', 'salvage': '残值', 'sam': 'SAM', 'sample': '抽样/寄样', 'samples': '寄样',
    'score': '评分', 'scope': '范围', 'seller': '卖家', 'sent': '发出', 'service': '服务', 'settled': '实结', 'settlement': '结算',
    'severity': '严重度', 'share': '占比', 'ship': '履约', 'shipment': '发货单', 'shipments': '发运批', 'shipped': '已发',
    'shipping': '分区运费', 'should': '核算目标', 'signatory': '签字人', 'since': '距今', 'single': '单仓', 'size': '批量', 'sku': 'SKU',
    'sla': '时效SLA', 'slots': '库位', 'sold': '销量', 'som': 'SOM', 'source': '源', 'spec': '规格', 'spend': '支出', 'spike': '突增',
    'stack': '叠加', 'stage': '阶段', 'standard': '标准', 'start': '启动', 'statutory': '法定', 'std': '标准差', 'stock': '库存',
    'stockout': '断货', 'storage': '仓储', 'store': '店铺', 'stratum': '分层', 'subcat': '子类目', 'subsidy': '补贴', 'substantiation': '举证材料',
    'supplier': '供应商', 'supply': '供给', 'suppressed': '剔除', 'surcharge': '附加费', 'suspicious': '疑似异常', 't1': '期初', 't2': '期末',
    'tam': 'TAM', 'target': '目标', 'tariff': '关税', 'tax': '税', 'tco': '总拥有成本', 'term': '账期', 'thermal': '热失控',
    'threshold': '门槛', 'ticket': '工单', 'tier': '阶梯', 'tiered': '阶梯', 'time': '准时', 'tolerance': '容忍', 'tooling': '模具',
    'topic': '主题', 'total': '总', 'touch': '触达', 'tracking': '追踪', 'trade': '交易', 'transfer': '调拨', 'transit': '在途',
    'transport': '运输', 'treat': '实验组', 'treatment': '实验组', 'txn': '流水', 'type': '类型', 'unauthorized': '未授权', 'unit': '单件',
    'units': '件数', 'upper': '上限', 'user': '用户', 'users': '用户数', 'valid': '有效', 'value': '货值', 'variable': '变动', 'vat': '增值税',
    'velocity': '频次', 'verified': '已核验', 'violation': '违规', 'volume': '销量', 'vtr': '有效追踪率', 'wacc': '资金成本率',
    'warehouse': '仓库', 'wave': '波次', 'weekly': '周均', 'weeks': '周数', 'weight': '重量/权重', 'wholesale': '批发', 'width': '宽',
    'window': '窗口', 'withheld': '代扣', 'zh': '中文', 'zone': '分区', '24h': '24小时', '365d': '365天', '12m': '12个月',
    'ac': '接收数', 'cm': '厘米', 'full': '齐套', 'and': '与', 'for': '用于', 'of': '', 'to': '至', 'without': '无',
    '30d': '30天', 'active': '活跃', 'additional': '附加', 'alpha': '显著性α', 'aov': '客单价', 'arm': '实验组',
    'beta': '检验力β', 'boost': '投流', 'breach': '违规', 'buffer': '缓冲', 'burn': '消耗', 'checkpoint': '监测点',
    'claim': '卖点宣称', 'confidence': '置信度', 'contribution': '贡献', 'criteria': '验收标准', 'ctr': '点击率',
    'curr': '当前', 'cvr': '转化率', 'daily': '日均', 'day': '天', 'deal': '活动', 'decl': '报关单', 'demurrage': '滞港费',
    'duration': '工期', 'ease': '实施难度', 'entitled': '应发', 'evidence': '依据', 'experiment': '实验', 'expiry': '到期',
    'feature': '特征', 'fob': 'FOB货值', 'forecast': '预测', 'free': '免邮', 'fta': '自贸协定', 'gift': '赠品', 'hit': '命中',
    'host': '主播', 'hour': '小时', 'hourly': '每小时', 'hypothesis': '假设', 'impact': '影响', 'impressions': '曝光量',
    'intl': '国际', 'issued': '实发', 'member': '会员', 'mfn': '最惠国', 'milestone': '里程碑', 'minute': '分钟',
    'must': '必过项', 'non': '非', 'originating': '原产', 'paid': '付费', 'passed': '通过', 'perk': '权益', 'permit': '许可',
    'permits': '许可证', 'planned': '计划', 'pref': '优惠', 'prev': '上一步', 'readiness': '就绪度', 'recon': '对账',
    'regulation': '法规', 'rolling': '滚动', 'rule': '规则', 'rvc': '区域价值成分', 'sellable': '可售', 'sessions': '会话数',
    'slot': '坑位', 'step': '步骤', 'subscription': '订阅', 't0': '基线期', 'takedown': '下架', 'title': '标题',
    'trailing': '近时', 'var': '变动', 'viewers': '在线观众', 'views': '观看数', 'z': 'Z值',
    'actor': '经办人', 'alias': '别名', 'amt': '金额', 'approver': '审批人', 'attributed': '归因', 'audit': '审计', 'audited': '已抽检', 'avg': '平均',
    'beg': '期初', 'brand': '品牌', 'broken': '中断', 'cash': '现金', 'ccy': '原币', 'claims': '宣称数', 'compliant': '合规', 'coverage': '报道',
    'delta': '变动', 'dept': '部门', 'deviation': '偏差', 'dimension': '维度', 'domain': '域', 'downstream': '下游', 'dq': '数据质量', 'draft': '稿件',
    'drift': '漂移', 'ebit': '息税前利润', 'edge': '血缘边', 'end': '期末', 'entity': '主体', 'errors': '差错数', 'escalated': '升级', 'escalation': '升级',
    'exposure': '敞口', 'failed': '异常', 'fault': '责任', 'financial': '财务', 'first': '首', 'forward': '远期', 'fx': '外汇', 'fy': '全财年',
    'grn': '收货单', 'hedge': '套保', 'hits': '命中数', 'home': '本国', 'impacted': '受影响', 'invoice': '发票', 'kb': '知识库', 'leg': '程',
    'lever': '纠偏杠杆', 'lineage': '血缘', 'local': '当地', 'locale': '语种区域', 'marketing': '营销', 'media': '媒体', 'mentions': '提及数', 'metrics': '指标数',
    'neg': '负面', 'oms': 'OMS', 'outlet': '媒体机构', 'overdue': '超时', 'owner': '归属方', 'pass': '通过', 'payables': '应付', 'payer': '付款人',
    'potential': '潜在', 'pr': '公关', 'precision': '抽样精度', 'prevented': '拦截', 'process': '流程', 'prohibited': '违禁', 'queue': '队列', 'receivables': '应收',
    'recoverable': '可抵扣', 'remedy': '补偿', 'replies': '回复数', 'reprice': '调价', 'reputational': '声誉', 'retained': '留存', 'revenue': '收入', 'rows': '行数',
    'scenario': '情景', 'section': '章节', 'signoff': '签批', 'spot': '即期', 'spread': '点差', 'status': '状态', 'sum': '汇总', 'table': '表',
    'tested': '测试', 'tickets': '工单数', 'tier0': '核心零级', 'tier1': '一级', 'togo': '剩余期', 'tolerable': '可容忍', 'tone': '情感分', 'tx': '交易',
    'tz': '时区', 'upstream': '上游', 'wc': '营运资金', 'with': '含', 'within': '范围内', 'wms': 'WMS',
}


def _en_label(col: str) -> str:
    return ' '.join(p.upper() if p.upper() in _ACRONYMS else p.capitalize() for p in col.split('_') if p)


def _zh_label(col: str) -> str:
    parts = [_ZH_TOKENS.get(p, p.upper() if p.upper() in _ACRONYMS else p) for p in col.split('_') if p]
    return ''.join(p for p in parts if p) or col


def _type_hint(col: str, sample: Any) -> str:
    if isinstance(sample, bool):
        return '布尔 Boolean (True / False)'
    if isinstance(sample, int):
        return '整数 Integer (如 100)'
    if isinstance(sample, Decimal):
        if col.endswith('_base'):
            return '金额 Decimal (两位小数，不带货币符号)'
        if col.endswith(('_rate', '_ratio', '_factor')):
            return '比率 Decimal (如 0.15 表示 15%)'
        if col.endswith('_pct'):
            return '百分比 Decimal (如 12.50 表示 12.50%)'
        return '数值 Decimal (保留小数)'
    if col.endswith('_date'):
        return '日期 Date (YYYY-MM-DD)'
    if col.endswith(('_code', '_id', '_ref')):
        return '脱敏标识 Text (严禁真实 B0* ASIN)'
    return '文本 Text (UTF-8 脱敏业务值)'


@lru_cache(maxsize=320)
def build_slot_template_xlsx(slug: str, slot: str, lang: str = 'zh') -> bytes:
    """Build a dual-sheet `.xlsx` template workbook for `(slug, slot)`."""
    cols, typed_rows = get_slot_typed_rows(slug, slot)
    examples = typed_rows[:2]
    is_en = lang == 'en'
    s1_name = 'Data' if is_en else '数据填写'
    s2_name = 'Column_Guide' if is_en else '字段说明_Guide'
    note_text = (
        'Keep Sheet 1 Row 1 ASCII column keys intact; overwrite Rows 2-3 with desensitized data (no real ASINs, <=10MB).'
        if is_en else '禁止修改 Sheet 1 第 1 行英文列名；请覆盖第 2-3 行示例数据；严禁填入真实 ASIN 或隐私明文，单文件 ≤10MB。'
    )
    guide_rows = [
        [
            col, _zh_label(col), _en_label(col), '必填 (Yes)', _type_hint(col, examples[0][i]),
            examples[0][i], examples[1][i] if len(examples) > 1 else '', note_text if i == 0 else '',
        ]
        for i, col in enumerate(cols)
    ]
    return build_xlsx_workbook([(s1_name, list(cols), examples), (s2_name, list(_GUIDE_HEADERS), guide_rows)])


def _json_err(request: HttpRequest, code: str, status: int, message: str) -> JsonResponse:
    resp = JsonResponse({'error': {'code': code, 'message': message}, 'request_id': str(getattr(request, 'request_id', uuid.uuid4()))}, status=status)
    resp['Cache-Control'] = 'no-store'
    return resp


def workflow_template_download_view(request: HttpRequest, slug: str, slot: str) -> HttpResponse:
    """GET /api/store/v1/catalog/<slug>/templates/<slot>.xlsx?lang=zh|en"""
    if request.method != 'GET':
        resp = error(request, 'METHOD_NOT_ALLOWED', 405)
        resp['Allow'] = 'GET'
        return resp
    if set(request.GET.keys()) - {'lang'} or len(request.GET.getlist('lang')) > 1:
        return _json_err(request, 'INVALID_REQUEST', 422, '查询参数不合法。')
    lang = request.GET.get('lang', 'zh').strip()
    if lang not in ('zh', 'en'):
        return _json_err(request, 'INVALID_REQUEST', 422, 'lang 仅支持 zh 或 en。')
    if not is_workflow_pack_slug(slug) or (spec := get_workflow_pack_spec(slug)) is None:
        return _json_err(request, 'WORKFLOW_NOT_FOUND', 404, '未找到指定的工作流包。')
    valid_slots = {str(u['slot']) for u in (spec['workflow_ir']['stages']['input_gate'].get('tabular_uploads') or ()) if isinstance(u, dict) and u.get('slot')}
    if not _SLOT_RE.fullmatch(slot) or slot not in valid_slots:
        return _json_err(request, 'SLOT_NOT_FOUND', 404, '未找到指定的表格上传槽。')
    payload = build_slot_template_xlsx(slug, slot, lang)
    resp = HttpResponse(payload, content_type=XLSX_MIME)
    resp['Content-Disposition'] = f'attachment; filename="{slug}-{slot}-template.xlsx"'
    resp['Cache-Control'] = 'public, max-age=3600'
    resp['X-Content-Type-Options'] = 'nosniff'
    resp['Content-Security-Policy'] = "default-src 'none'"
    return resp
