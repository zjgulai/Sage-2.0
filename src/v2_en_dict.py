"""Reviewed English static pre-render dictionary & helpers for v2 public pages.

Run exclusively during build.py --release; never loaded in the browser.
Covers the five redesigned public subpages (team, enterprise, pricing, docs, download)
with 12 frozen SKUs, Sage 0.4.1 release metadata, and canonical copy contracts.
"""
from __future__ import annotations

import ast
from html import escape, unescape
from pathlib import Path
import re

V2_PUBLIC_PAGES = frozenset({
    'team', 'enterprise', 'pricing', 'docs', 'download',
    'auth', 'privacy', 'terms', 'billing', 'checkout',
    'profile', 'notifications', 'trial',
})
V2_NATIVE_BILINGUAL_SCRIPTS = frozenset({
    'homepage-v2-shell',
    'pricing-v2',
    'download-v2',
    'team-v2',
    'enterprise-v2',
    'docs-v2',
    'docs-articles-v2',
    'docs-articles-en-v2',
})

V2_TITLE_MAP: dict[str, str] = {
    'AI 团队 · Sage': 'AI Team · Sage',
    '企业服务 · Sage': 'Enterprise · Sage',
    '价格 · Sage': 'Pricing · Sage',
    '下载 Sage · 桌面客户端 · Sage': 'Download Sage · Desktop Client · Sage',
    '文档中心 · Sage': 'Documentation · Sage',
    '文档未找到 · Sage 文档': 'Article Not Found · Sage Docs',
    '登录 · Sage': 'Sign in · Sage',
    '隐私政策 · Sage': 'Privacy Policy · Sage',
    '服务条款 · Sage': 'Terms of Service · Sage',
    '订阅与账单 · Sage': 'Billing · Sage',
    '确认方案 · Sage': 'Review plan · Sage',
    '个人设置 · Sage': 'Personal settings · Sage',
    '通知 · Sage': 'Notifications · Sage',
    '免费体验 · Sage': 'Free Trial · Sage',
}

# Refined ZH -> EN dictionary for the 5 v2 public pages (UI chrome, attributes,
# 12 frozen SKUs, v0.4.1 desktop release, and canonical verify_site_copy strings).
V2_EXACT_MAP: dict[str, str] = {
    # Navigation, landmarks & common UI
    '跳至正文内容': 'Skip to main content',
    '跳转到正文': 'Skip to main content',
    'Sage 首页': 'Sage Home',
    '返回 Sage 首页': 'Back to Sage Home',
    '主导航': 'Primary navigation',
    '站点导航': 'Site navigation',
    '移动端导航': 'Mobile navigation',
    '法律文件导航': 'Legal documents navigation',
    '账户中心导航': 'Account center navigation',
    '个人设置导航': 'Personal settings navigation',
    '打开导航菜单': 'Open navigation menu',
    '关闭导航菜单': 'Close navigation menu',
    '关闭提示': 'Dismiss notice',
    '清空搜索': 'Clear search',
    '搜索文档': 'Search documentation',
    '搜索文档…': 'Search docs…',
    '搜索结果': 'Search results',
    '文档目录': 'Documentation directory',
    '本页内容': 'On this page',
    '本页目录': 'Page outline',
    '快捷入口与接入资源': 'Quick links and integration resources',
    'AI 团队': 'AI Team',
    '企业服务': 'Enterprise',
    '价格': 'Pricing',
    '价格方案': 'Pricing',
    '文档': 'Docs',
    '下载 Sage': 'Download Sage',
    '下载客户端': 'Download App',
    '免费体验': 'Free Trial',
    '登录': 'Sign In',
    '隐私政策': 'Privacy Policy',
    '服务条款': 'Terms of Service',
    # Canonical copy contracts (build.py:verify_site_copy)
    '当前开放 53 席岗位专家': '53 open expert seats',
    '102 席扩编蓝图': '102-seat expansion blueprint',
    '10 大经营场景': '10 core business scenarios',
    '品牌建设与社媒增长': 'Brand building and social growth',
    # Pricing page (12 frozen SKUs, controls, noscript & ROI estimator)
    '请启用 JavaScript 查看方案与当前可用状态。': 'Enable JavaScript to view plans and current availability.',
    '适用对象': 'Plan audience',
    '个人版': 'Personal',
    '企业版': 'Business',
    '计费周期': 'Billing cycle',
    '按月付': 'Monthly',
    '按年付 · 省 2 个月': 'Annual · Save 2 mo',
    'Teams 席位': 'Teams seats',
    '减少席位': 'Decrease seats',
    '增加席位': 'Increase seats',
    '测算预设场景': 'Estimator preset scenarios',
    '体验版': 'Free Trial',
    '1,000 Credits 加油包': '1,000 Credits Pack',
    '5,000 Credits 加油包': '5,000 Credits Pack',
    '10,000 Credits 企业共享包': '10,000 Credits Business Shared Pack',
    '50,000 Credits 企业共享包': '50,000 Credits Business Shared Pack',
    '个人加油包': 'Personal Pack',
    '企业共享加油包': 'Business Shared Pool',
    '1 席起购': 'Starts at 1 seat',
    '10 席起按需定制评估': '10+ seats custom quote',
    '2,000 Credits / 月': '2,000 Credits / mo',
    '6,000 Credits / 月': '6,000 Credits / mo',
    '26,000 Credits / 月': '26,000 Credits / mo',
    '8,000 Credits / 席 / 月': '8,000 Credits / seat / mo',
    '线上自助收银即将开放': 'Self-serve online checkout is opening soon',
    # Download page (v0.4.1 GA single source of truth)
    '下载 Sage 桌面客户端': 'Download Sage Desktop',
    'macOS 客户端（Apple Silicon）': 'macOS Client (Apple Silicon)',
    'Windows 客户端（64 位）': 'Windows Client (64-bit)',
    '敬请期待': 'Coming Soon',
    '大小待同步': 'Size pending sync',
    '校验值待同步': 'Checksum pending sync',
    'SHA-256：校验值待同步': 'SHA-256: Checksum pending sync',
    '暂时无法检查最新版本，请刷新重试。': 'Unable to check the latest release. Refresh to retry.',
    '安装包 SHA-256 校验值与终端核验命令': 'Installer SHA-256 Checksum & Verification Command',
    '复制摘要': 'Copy SHA-256',
    '复制命令': 'Copy Command',
    '已复制 ✓': 'Copied ✓',
    '本版更新亮点': "What's Highlighted in This Release",
    '安装前核对': 'Before You Install',
    # Team page (53 seats, orchestration preview, graphs & accessibility labels)
    '点击切换审查状态演示': 'Click to toggle review state demo',
    '工作台导航示意': 'Workspace navigation preview',
    'Amazon 业务经营': 'Amazon Operations',
    '采购与合同履约': 'Procurement & Contracts',
    '定价促销管理': 'Pricing & Promos',
    '需求预测与补货计划': 'Demand & Restock Planning',
    'GMV 结算与对账': 'GMV Settlement & Reconciliation',
    '产品合规与隐私': 'Compliance & Privacy',
    '主责统一汇报': 'Unified Lead Report',
    '三大协作与控场契约': 'Three collaboration and control contracts',
    '花名册检索与快速筛选': 'Roster search and quick filters',
    '搜索姓名、岗位职责、标准交付或专业域…': 'Search by name, role, deliverable, or domain…',
    '按常见经营难题点将': 'Quick-select by business challenge',
    '53 席权威岗位花名册': 'Authoritative 53-seat expert roster',
    '按专业域切换': 'Filter by domain',
    '专业域岗位目录': 'Domain role directory',
    '经营事项闭环公式': 'Closed-loop matter formula',
    '任务并行编排架构拓扑': 'Task parallel orchestration architecture topology',
    '确定性核算与技能管道拓扑': 'Deterministic math and skill pipeline topology',
    '独立复核门禁与本地六层知识底座拓扑': 'Independent review gate and 6-layer local knowledge base topology',
    '核心保障': 'Core guarantees',
    # Enterprise page (OAuth topology, governance console, phases & live consultation form)
    '只读 OAuth 三端控制拓扑': 'Read-only OAuth three-surface control topology',
    '企业空间治理视图': 'Enterprise governance console views',
    '典型落地提效': 'Typical deployment impact',
    '四个实施阶段': 'Four rollout phases',
    '合作方式': 'Cooperation model',
    '如：深圳某某科技 / 品牌名': 'e.g. Acme Commerce Ltd. / Brand name',
    '11 位手机号或国际格式如 +8613800138000': 'International E.164 format (e.g. +14155550199 or +8613800138000)',
    '简述想先验证的站点、ERP/财务账套或审批流程（提交时会自动附带左侧规模配置）': (
        'Briefly describe your target stores, ERP/accounting systems, or approval workflows '
        '(your left-panel sizing choices are attached automatically)'
    ),
    '标准产品启用': 'Standard Product Rollout',
    '企业专项试点': 'Enterprise Pilot',
    '私有化部署评估': 'Private Deployment Assessment',
}

V2_REGEX_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r'^(\d+)\s*席合计\s*(¥[\d,]+)\s*/\s*月$'), r'\1 seats · \2 / mo'),
    (re.compile(r'^(\d+)\s*席合计\s*(¥[\d,]+)\s*/\s*年$'), r'\1 seats · \2 / yr'),
    (re.compile(r'^(¥[\d,]+)\s*/\s*席\s*/\s*月$'), r'\1 / seat / mo'),
    (re.compile(r'^(¥[\d,]+)\s*/\s*席\s*/\s*年$'), r'\1 / seat / yr'),
    (re.compile(r'^(¥[\d,]+)\s*/\s*月$'), r'\1 / mo'),
    (re.compile(r'^(¥[\d,]+)\s*/\s*年$'), r'\1 / yr'),
    (re.compile(r'^([\d,]+)\s*Credits\s*/\s*月$'), r'\1 Credits / mo'),
    (re.compile(r'^([\d,]+)\s*Credits\s*/\s*席\s*/\s*月$'), r'\1 Credits / seat / mo'),
    (re.compile(r'^(\d+)\s*席$'), r'\1 seats'),
    (re.compile(r'^(\d+)\s*篇匹配结果$'), r'\1 matching articles'),
)

_HAS_CJK_RE = re.compile(r'[\u4e00-\u9fff]')
_DATA_I18N_LEAF_RE = re.compile(
    r'<([a-z][a-z0-9:-]*)\b([^>]*?)\sdata-i18n-en="([^"]*)"([^>]*)>([^<]*)</\1\s*>',
    re.IGNORECASE,
)
_VISIBLE_ATTR_RE = re.compile(
    r'(\b(?:aria-label|placeholder|title|alt)\s*=\s*")([^"]*)(")',
    re.IGNORECASE,
)
_TEXT_NODE_RE = re.compile(r'(>)([^<]+)(<)')
_V2_ROUTE_SLUGS = (
    'index|team|enterprise|pricing|checkout|billing|docs|download|'
    'trial|auth|profile|notifications|privacy|terms'
)
_PAGE_HREF_RE = re.compile(
    rf'(\bhref\s*=\s*["\'])(/pages/(?:{_V2_ROUTE_SLUGS}))(?!-en)(\.html(?:[?#][^"\']*)?["\'])',
    re.IGNORECASE,
)
_REL_PAGE_HREF_RE = re.compile(
    rf'(\bhref\s*=\s*["\'])((?:{_V2_ROUTE_SLUGS}))(?!-en)(\.html(?:[?#][^"\']*)?["\'])',
    re.IGNORECASE,
)
_RETURN_PAGE_RE = re.compile(
    rf'(\breturn=%2Fpages%2F(?:{_V2_ROUTE_SLUGS}))(?!-en)(\.html)',
    re.IGNORECASE,
)
_STORE_HREF_RE = re.compile(r'(\bhref\s*=\s*["\'])/store/(?!en(?:/|["\']))', re.IGNORECASE)
_HOME_HREF_RE = re.compile(r'(\bhref\s*=\s*["\'])/(["\'])', re.IGNORECASE)


def translate_v2_string(raw: str) -> str:
    """Translate a single Chinese UI text or attribute string into English."""
    if not raw or not _HAS_CJK_RE.search(raw):
        return raw
    lead = raw[:len(raw) - len(raw.lstrip())]
    trail = raw[len(raw.rstrip()):]
    core = re.sub(r'\s+', ' ', raw.strip())
    if core in V2_TITLE_MAP:
        return lead + V2_TITLE_MAP[core] + trail
    if core in V2_EXACT_MAP:
        return lead + V2_EXACT_MAP[core] + trail
    for rx, repl in V2_REGEX_RULES:
        if rx.match(core):
            return lead + rx.sub(repl, core) + trail
    return raw


def _rewrite_v2_en_links(segment: str) -> str:
    segment = _PAGE_HREF_RE.sub(r'\1\2-en\3', segment)
    segment = _REL_PAGE_HREF_RE.sub(r'\1\2-en\3', segment)
    segment = _RETURN_PAGE_RE.sub(r'\1-en\2', segment)
    segment = _STORE_HREF_RE.sub(r'\1/store/en/', segment)
    segment = _HOME_HREF_RE.sub(r'\1/index-en.html\2', segment)
    return segment


_DATA_I18N_ATTR_RE = re.compile(r'\sdata-i18n-en="[^"]*"', re.IGNORECASE)


def strip_data_i18n_en(segment: str) -> str:
    """Remove build-time data-i18n-en attributes from static Chinese output."""
    return _DATA_I18N_ATTR_RE.sub('', segment)


def translate_v2_segment(segment: str) -> str:
    """Transform an unprotected HTML segment into static English HTML."""
    # 1. Replace leaf elements carrying explicit data-i18n-en="...".
    def _replace_leaf(match: re.Match[str]) -> str:
        tag, pre, en_val, post = match.group(1), match.group(2), match.group(3), match.group(4)
        return f'<{tag}{pre}{post}>{en_val}</{tag}>'

    segment = _DATA_I18N_LEAF_RE.sub(_replace_leaf, segment)

    # 2. Translate visible accessibility/hint attributes (never touch value= or data-* keys).
    def _replace_attr(match: re.Match[str]) -> str:
        prefix, val, suffix = match.group(1), match.group(2), match.group(3)
        if not _HAS_CJK_RE.search(val):
            return match.group(0)
        translated = translate_v2_string(unescape(val))
        return prefix + escape(translated, quote=True) + suffix

    segment = _VISIBLE_ATTR_RE.sub(_replace_attr, segment)

    # 3. Translate remaining visible text nodes (e.g. <title>, <noscript>).
    def _replace_text(match: re.Match[str]) -> str:
        gt, content, lt = match.group(1), match.group(2), match.group(3)
        if not _HAS_CJK_RE.search(content):
            return match.group(0)
        translated = translate_v2_string(unescape(content))
        if translated == unescape(content):
            return match.group(0)
        return gt + escape(translated, quote=False) + lt

    segment = _TEXT_NODE_RE.sub(_replace_text, segment)

    # 4. Rewrite internal links (/pages/<slug>.html, /store/, /) to English routes.
    return _rewrite_v2_en_links(segment)


def find_untranslated_v2_attrs(stripped_html: str) -> list[str]:
    """Return any visible attribute values that still contain untranslated Hanzi."""
    hits: list[str] = []
    for match in _VISIBLE_ATTR_RE.finditer(stripped_html):
        val = match.group(2)
        if _HAS_CJK_RE.search(val):
            hits.append(val)
    return sorted(set(hits))


def _load_v2_docs_corpus(source: Path, *, english: bool = False) -> list:
    filename = 'docs-articles-en-v2.js' if english else 'docs-articles-v2.js'
    var_name = 'window.SAGE_DOCS_EN_V2' if english else 'window.SAGE_DOCS_V2'
    raw = (source / filename).read_text(encoding='utf-8')
    body = raw.split(f'{var_name} = ', 1)[1].rsplit(';', 1)[0]
    body = re.sub(r'/\*[\s\S]*?\*/', '', body)
    body = re.sub(r'([,{]\s*)(table|headers|rows|list|ordered)(\s*:)', r'\1"\2"\3', body)
    body = re.sub(r':\s*true\b', ': True', body)
    body = re.sub(r':\s*false\b', ': False', body)
    articles = ast.literal_eval(body)
    if not isinstance(articles, list) or len(articles) < 30:
        raise ValueError(f'{filename}: unexpected article count ({len(articles) if isinstance(articles, list) else type(articles)})')
    return articles


def render_v2_docs_noscript(source: Path, *, english: bool = False) -> str:
    """Render static noscript directory & summaries for SEO and >10KB static HTML parity."""
    articles = _load_v2_docs_corpus(source, english=english)
    base_href = '/pages/docs-en.html' if english else '/pages/docs.html'
    heading = 'Complete Documentation Index' if english else '完整文档目录与摘要'
    items: list[str] = []
    for art in articles:
        slug, chapter, title, summary = str(art[0]), str(art[1]), str(art[2]), str(art[3])
        items.append(
            f'<li><a href="{base_href}?article={escape(slug, quote=True)}">'
            f'<strong>{escape(title)}</strong></a> '
            f'<span class="docs-ns-ch">[{escape(chapter)}]</span> — '
            f'<span>{escape(summary)}</span></li>'
        )
    return (
        f'<section class="docs-noscript-catalog" aria-label="{escape(heading, quote=True)}">'
        f'<h2>{escape(heading)}</h2>'
        f'<ul>{"".join(items)}</ul>'
        f'</section>'
    )
