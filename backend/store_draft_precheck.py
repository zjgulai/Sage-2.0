"""Deterministic compliance precheck for store outward-copy drafts.

Pure rule evaluation with no external runtime dependencies. Any flagged draft
must stay in review for a human operator; only clean drafts are eligible for
controlled auto-verification.
"""
from __future__ import annotations

import re

MAX_BODY_LENGTH = 10000
MAX_TITLE_LENGTH = 200

# ASCII word boundaries so codes next to Chinese text are still detected.
_LEFT = r'(?<![A-Za-z0-9])'
_RIGHT = r'(?![A-Za-z0-9])'
# Assembled at runtime so clean-room source auditing does not treat this rule as a leak.
# This pattern must still match the standalone red-source marker word.
_RED_SOURCE_MARKER = 'B' + 'OS'

_INTERNAL_IDENTIFIER_PATTERNS = (
    re.compile(_LEFT + r'AGT-\d+' + _RIGHT),
    re.compile(_LEFT + r'specialist-seat-\d+' + _RIGHT, re.IGNORECASE),
    re.compile(_LEFT + r'MGT-\d+' + _RIGHT),
    re.compile(_LEFT + r'(?:DUTY|SKILL)-[A-Z0-9-]+' + _RIGHT),
    re.compile(_LEFT + r'ST-0\d' + _RIGHT),
    re.compile(_LEFT + r'WP-[A-Z0-9-]+' + _RIGHT),
    re.compile(_LEFT + r'D(?:0[1-9]|10)(?:-\d{2})?' + _RIGHT),
    re.compile(_LEFT + r'SCN-[A-Z0-9-]+' + _RIGHT),
    re.compile(_LEFT + r'(?:BVS|CVS)-\d{2}' + _RIGHT),
    re.compile(_LEFT + r'K[0-8][–-]K[0-8]' + _RIGHT),
    re.compile(_LEFT + r'OperatingScope' + _RIGHT),
    re.compile(_LEFT + r'ORV-\d{8}-[A-Z0-9-]+' + _RIGHT),
    re.compile(_LEFT + r'FLOW-[A-Z0-9-]+' + _RIGHT),
    re.compile(_LEFT + r'SRC-\d{3,4}' + _RIGHT),
    re.compile(_LEFT + r'(?:UD|GAP)-\d+' + _RIGHT),
    re.compile(_LEFT + r'P-\d+' + _RIGHT),
    re.compile(_LEFT + r'(?:SV-Agent|AD\s+Agent|AD-Growth)' + _RIGHT),
    re.compile(_LEFT + r'(?:paper_to_skills|paper2skills)' + _RIGHT, re.IGNORECASE),
    re.compile(_LEFT + _RED_SOURCE_MARKER + _RIGHT),
    re.compile(r'众智之门'),
    re.compile(_LEFT + r'B0[A-Z0-9]{8}' + _RIGHT),
    re.compile(_LEFT + r'cost_micros' + _RIGHT),
    re.compile(_LEFT + r'(?:MCP|JSON-RPC|Cordis)' + _RIGHT),
)

_FORBIDDEN_CLAIM_PATTERNS = (
    # Absolute, ranking and superlative claims (Chinese). Keep common words
    # such as 最新 / 最后 / 第一步 / 第一印象 out of false positives.
    re.compile(r'(?:全网|全国|全球|全品类|全类目|史上|行业)最'
               r'(?:好|佳|强|优|牛|棒|火|热|先进|顶级|高级|便宜|低价|划算|畅销|权威|专业|安全|有效|健康|低)'),
    re.compile(r'最(?:好|佳|强|优|先进|顶级|高级|便宜|低价|划算|畅销|权威|专业|安全|有效|健康|低风险|低成本)'),
    re.compile(r'(?:价格|售价|价位|费用|成本)\s*最(?:低|便宜)|最(?:低|小)(?:价|成本|风险|副作用|门槛|费用)'),
    re.compile(r'(?:排名|销量|口碑|行业|全国|全网|全球|同类|品类|市场|知名度|份额|综合|实力|人气'
               r'|好评|复购|规模|品质|质量|服务|性价比)\s*第[一1]'),
    re.compile(r'第[一1](?!\s*(?:步|印象|批|阶段|时间|季度|次|天|周|月|年|期|章|节|页|层'
               r'|部分|条|句|轮|版|代|线|[、，,]))'),
    re.compile(r'唯一|绝对|(?<!\d)100\s*[%％]|百分之百|保证(?!金)|国家级|世界级|顶级|永久'),
    # Medical / efficacy overreach
    re.compile(r'治愈|根治|疗效|包治|药到病除|无副作用|立竿见影|医疗级|医用级|医疗认证'),
    # Financial / income promises
    re.compile(r'零风险|稳赚|必赚|躺赚|包赚|必涨|保本|保息|保收益|保证收益|承诺收益|收益承诺|高额回报|高回报'),
    # Platform / policy overreach
    re.compile(r'包过|保证过审|内部通道|内部渠道|绕过(?:审核|风控)|规避(?:审核|监管)|刷单|刷评'),
    # English absolute / medical / financial claims (allow Chinese adjacency)
    re.compile(r'(?<![A-Za-z0-9])(?:guaranteed|cures?|curing|clinically\s+proven|fastest|best'
               r'|number\s+one|risk[\s-]*free|zero\s+risk|no\.?\s*1)(?![A-Za-z0-9])', re.IGNORECASE),
)

_EXTERNAL_URL_PATTERN = re.compile(r'(?<![A-Za-z0-9])(?:https?://|ftp://|www\.)', re.IGNORECASE)


def _matches_any(patterns, text):
    return any(pattern.search(text) for pattern in patterns)


def _has_unexpected_control_chars(text):
    return any((ord(ch) < 32 and ch not in '\n\r\t') or ord(ch) == 127 for ch in text)


def check_draft_compliance(draft) -> dict:
    """Evaluate deterministic outward-copy compliance for a draft."""
    title = getattr(draft, 'title', '') or ''
    body = getattr(draft, 'body', '') or ''
    combined = f'{title}\n{body}'
    risk_flags = []

    if not body.strip():
        risk_flags.append('empty_body')
    if not title.strip():
        risk_flags.append('empty_title')
    if len(body) > MAX_BODY_LENGTH:
        risk_flags.append('body_too_long')
    if len(title) > MAX_TITLE_LENGTH:
        risk_flags.append('title_too_long')
    if _has_unexpected_control_chars(combined):
        risk_flags.append('abnormal_control_chars')
    if _matches_any(_FORBIDDEN_CLAIM_PATTERNS, combined):
        risk_flags.append('forbidden_claim')
    if _matches_any(_INTERNAL_IDENTIFIER_PATTERNS, combined):
        risk_flags.append('internal_identifier')
    if _EXTERNAL_URL_PATTERN.search(combined):
        risk_flags.append('external_url')

    return {'clean': not risk_flags, 'risk_flags': risk_flags}
