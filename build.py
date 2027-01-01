#!/usr/bin/env python3
"""Build the standalone WorldPilot HTML using only Python's standard library."""
from pathlib import Path
import base64
import json
import os
import re
import shutil
import subprocess
import sys
from hashlib import sha256
from html import escape
sys.path.insert(0, str(Path(__file__).resolve().parent / 'src'))
from localize_en import english_homepage, build_localized_pages, language_dropdown

ROOT = Path(__file__).resolve().parent
_HOMEPAGE_PREPARED = False
BLOCKS = {
    "{{WORLD_PILOT_STYLES}}": "src/styles.css",
    "{{WORLD_PILOT_BUSINESS_DATA}}": "src/data/sage-catalog.js",
    "{{WORLD_PILOT_APP}}": "src/app.js",
}
ASSETS = {
    "favicon.svg": "image/svg+xml",
    "brand/sage-logo-website.svg": "image/svg+xml",
    "brand/sage-logo-product.svg": "image/svg+xml",
}
SITE_URL = 'https://sagegogo.com/'
# Indexed launch pages; pricing, download and account routes stay out of search results.
INDEXED_PAGES = ('index', 'team', 'enterprise', 'docs', 'privacy', 'terms')
LEGAL_ENTITY = '深圳市众妙之门科技有限公司'
ICP_LICENSE = '粤ICP备2026173751号'

def legal_line(prefix='', english=False):
    suffix = '-en' if english else ''
    privacy, terms = ('Privacy Policy', 'Terms of Service') if english else ('隐私政策', '服务条款')
    return (f'<p class="sage-legal"><a href="{prefix}privacy{suffix}.html">{privacy}</a><a href="{prefix}terms{suffix}.html">{terms}</a>'
            f'<span lang="zh-CN">© 2026 {LEGAL_ENTITY}</span>'
            f'<a href="https://beian.miit.gov.cn/" target="_blank" rel="noopener noreferrer" lang="zh-CN">{ICP_LICENSE}</a></p>')
SHARE_IMAGE = SITE_URL + 'assets/og/sage-share.jpg'

def read_text(relative_path):
    return (ROOT / relative_path).read_bytes().decode("utf-8")

DESKTOP_RELEASE = json.loads(read_text('src/desktop-release.json'))

DEPRECATED_STORE_SCRIPTS = frozenset({
    'store.js', 'store-device.js', 'store-run.js', 'store-confirm.js',
    'store-en.js', 'store-device-en.js', 'store-run-en.js', 'store-confirm-en.js',
})

def parse_catalog(relative_path):
    source = read_text(relative_path)
    if 'window.SAGE_CATALOG' not in source:
        raise ValueError(f'Expected window.SAGE_CATALOG in {relative_path}')
    return json.loads(source.split('=', 1)[1].strip().rstrip(';'))

CATALOG = parse_catalog('src/data/sage-catalog.js')

def catalog_facts(catalog=None):
    """Single factual source for staffing and scenario counts."""
    catalog = catalog or CATALOG
    staffing = catalog.get('staffing') or {}
    expected = {
        'managementRoles': 3,
        'specialistRoles': 50,
        'openExpertSeats': 53,
        'expansionBlueprintSeats': 102,
        'businessScenarios': 10,
        'specialistDomains': 8,
    }
    for key, value in expected.items():
        if staffing.get(key) != value:
            raise ValueError(f'sage-catalog staffing.{key} must be {value}, got {staffing.get(key)!r}')
    if len(catalog.get('people') or []) != expected['specialistRoles']:
        raise ValueError(f"Expected {expected['specialistRoles']} specialist roles in sage-catalog")
    if len(catalog.get('scenes') or []) != expected['businessScenarios']:
        raise ValueError(f"Expected {expected['businessScenarios']} scenes in sage-catalog")
    if len(catalog.get('domains') or []) != expected['specialistDomains']:
        raise ValueError(f"Expected {expected['specialistDomains']} domains in sage-catalog")
    return {
        'management_roles': staffing['managementRoles'],
        'specialist_roles': staffing['specialistRoles'],
        'open_seats': staffing['openExpertSeats'],
        'blueprint_seats': staffing['expansionBlueprintSeats'],
        'business_scenarios': staffing['businessScenarios'],
        'specialist_domains': staffing['specialistDomains'],
    }

FACTS = catalog_facts()

def page_metadata(html, name, english=False):
    """Prepare canonical, indexing and share metadata for the launch site."""
    descriptions = {
        'index': (f'Sage 是面向出海品牌的 AI 团队：当前开放 {FACTS["open_seats"]} 席岗位专家 / {FACTS["blueprint_seats"]} 席扩编蓝图，覆盖 {FACTS["business_scenarios"]} 大经营场景，分头研究、交叉复核，交付有出处的经营结论，执行经你批准。', f'Sage is the AI team for global commerce brands: {FACTS["open_seats"]} open expert seats and a {FACTS["blueprint_seats"]}-seat expansion blueprint across {FACTS["business_scenarios"]} core business scenarios, research, cross-check and deliver sourced business conclusions, and nothing runs without your approval.'),
        'team': (f'认识 Sage 的 {FACTS["open_seats"]} 席岗位专家（{FACTS["blueprint_seats"]} 席扩编蓝图）：{FACTS["specialist_domains"]} 个专业域的岗位职责、协作方法与复核机制。', f'Meet the {FACTS["open_seats"]} open expert seats at Sage and its {FACTS["blueprint_seats"]}-seat expansion blueprint: roles across {FACTS["specialist_domains"]} domains, how they collaborate and how their work is reviewed.'),
        'enterprise': ('了解 Sage 标准产品与专项实施的合作方式、阶段成果及验收安排。', 'Explore Sage product procurement, enterprise implementation, deliverables and acceptance stages.'),
        'docs': ('阅读 Sage 产品规则、场景说明、账户及订阅帮助文档。', 'Read Sage product rules, workflow guides, account documentation and subscription help.'),
        'pricing': ('查看 Sage 个人与企业订阅方案、Sage Credits 与计费规则。', 'Review Sage personal and business plans, Sage Credits and billing rules.'),
        'download': (f"下载 Sage 桌面客户端（macOS，Apple Silicon），版本 {DESKTOP_RELEASE['version']}，已通过 Apple 公证（Developer ID: {DESKTOP_RELEASE['developer_id']}）。", f"Download the Sage desktop client for macOS (Apple Silicon), version {DESKTOP_RELEASE['version']}, notarized by Apple (Developer ID: {DESKTOP_RELEASE['developer_id']})."),
        'trial': ('免费体验 Sage 的 VOC 机会洞察与 Shopify 店铺诊断。', 'Try Sage VOC opportunity insights and Shopify store diagnostics for free.'),
        'auth': ('使用 Sage 账号登录，或按页面提示注册新账号。', 'Sign in with your Sage account, or register a new one as prompted on the page.'),
        'notifications': ('查看 Sage 付款、订阅、退款、安全与成员变动通知。仅展示你有权查看的记录。', 'View Sage payment, subscription, refund, security and membership updates. Only authorized records are shown.'),
        'profile': ('管理 Sage 个人设置。账户资料仅在验证身份后展示。', 'Manage Sage personal settings. Account data requires identity verification.'),
        'billing': ('管理 Sage 账户、订阅与账单。账户资料仅在验证身份后展示。', 'Manage Sage accounts, subscriptions and billing. Account data requires identity verification.'),
        'checkout': ('确认购买前，核对 Sage 订阅方案、价格与订单信息。', 'Check your Sage plan, price and order details before you confirm a purchase.'),
        'product': ('Sage 产品方案预览。具体开放能力以产品内说明为准。', 'Sage product design preview. Available capabilities follow product disclosures.'),
        'privacy': ('Sage 隐私政策：我们收集哪些个人信息、如何使用与保护，以及你如何行使个人信息权利。', 'Sage Privacy Policy: what personal information we collect, how we use and protect it, and how to exercise your rights.'),
        'terms': ('Sage 服务条款：账户、使用规范、AI 生成内容、付费服务与责任等使用 Sage 的约定。', 'Sage Terms of Service: accounts, acceptable use, AI-generated content, paid services and liability.'),
        'store': ('Sage Store：按结果付费的出海工作流。首批工作流筹备中，可登记需求，上架时通知你。', 'Sage Store: pay-per-outcome workflows for global commerce. The first workflows are in preparation; register interest and get notified at launch.'),
        'store-content-review': ('工业级内容审核：按设计规范和合规规则逐张审核商品图，交付逐项结论的审核报告。筹备中，可登记需求。', 'Industrial-grade content review: per-image checks against design and compliance rules with itemized reports. In preparation; register your interest.'),
        'store-storyboard': ('商品分镜：只给商品资料和卖点，交付故事板、参考画面、产品六视图和 15 秒视频。筹备中，可登记需求。', 'Product storyboard: from product details and selling points to a storyboard, reference frames, six views and a 15s video. In preparation; register your interest.'),
        'store-data-collect': ('外部数据采集：按来源和条件采集电商与社媒公开数据，交付带出处的结构化数据集。筹备中，可登记需求。', 'External data collection: public e-commerce and social data delivered as a sourced, structured dataset. In preparation; register your interest.'),
        'store-ad-diagnosis': ('广告诊断：读取 Meta、TikTok 广告报表，找出问题并给出调整建议。筹备中，可登记需求。', 'Ad diagnosis: reads Meta and TikTok ad reports, finds issues and suggests adjustments. In preparation; register your interest.'),
        'store-device': ('授权 AI 工具使用 Sage Store：核对设备码，选择账户并设置这把 Key 的范围和预算。', 'Authorize an AI tool to use Sage Store: check the device code, choose an account and set the key’s scope and budgets.'),
        'store-run': ('在网页运行工业级内容审核：上传图片、确认报价、逐张审核并验收交付。', 'Run industrial-grade content review on the web: upload images, confirm the quote, review each image and accept the delivery.'),
        'store-confirm': ('确认 AI 工具发起的一笔超出单次上限的 Sage Store 费用。', 'Confirm a Sage Store charge started by an AI tool that is over the key’s per-run limit.'),
        'store-viral-remake': ('爆款复刻：按参考视频结构复刻一条自己商品的投放视频，画面全部重做。筹备中，可登记需求。', 'Viral video remake: an ad video for your product that follows the reference structure with every frame remade. In preparation; register your interest.'),
        'store-user-sentiment-analysis': ('用户情绪分析：按主题编码 Amazon 商品公开评论，交付情绪报告、评论明细与主题编码表。', 'User sentiment analysis: topic-coded Amazon reviews delivered as a sentiment report, source review CSV, and topic table.'),
        'store-voc-opportunity-insight': ('VOC 机会点洞察：聚合品类或竞品评论证据，输出未满足需求与可验证产品改良方向。', 'VOC opportunity insight: prioritized unmet needs, pain points, and evidence-backed product improvements.'),
        'store-voc-nps-estimation': ('VOC NPS 测算：基于公开评价计算代理 NPS 置信区间与推荐/贬损归因。', 'VOC NPS estimation: public-review proxy NPS confidence intervals with promoter and detractor attribution.'),
        'store-industrial-content-audit': ('工业级内容审核：按设计规范和合规规则逐张审核商品图，交付逐项结论的审核报告。筹备中，可登记需求。', 'Industrial-grade content review: per-image checks against design and compliance rules with itemized reports. In preparation; register your interest.'),
        'store-product-storyboard': ('商品分镜：只给商品资料和卖点，交付故事板、参考画面、产品六视图和 15 秒视频。筹备中，可登记需求。', 'Product storyboard: from product details and selling points to a storyboard, reference frames, six views and a 15s video. In preparation; register your interest.'),
        'store-external-data-collection': ('外部数据采集：按来源和条件采集电商与社媒公开数据，交付带出处的结构化数据集。筹备中，可登记需求。', 'External data collection: public e-commerce and social data delivered as a sourced, structured dataset. In preparation; register your interest.'),
        'store-viral-video-replication': ('爆款复刻：按参考视频结构复刻一条自己商品的投放视频，画面全部重做。筹备中，可登记需求。', 'Viral video remake: an ad video for your product that follows the reference structure with every frame remade. In preparation; register your interest.'),
    }
    description = descriptions[name][int(english)]
    title = re.search(r'<title(?:\s[^>]*)?>(.*?)</title>', html, re.S)[1]
    chinese_url, english_url = page_urls(name)
    url = english_url if english else chinese_url
    public = name in {'index', 'team', 'enterprise', 'docs', 'pricing', 'download', 'privacy', 'terms'}
    robots = 'index,follow' if name in INDEXED_PAGES else f'noindex,{"follow" if public else "nofollow"}'
    tags = [f'<meta name="description" content="{escape(description, quote=True)}">',
            f'<meta name="robots" content="{robots}">',
            f'<link rel="canonical" href="{url}">']
    if name != 'product':
        tags += [f'<link rel="alternate" hreflang="zh-CN" href="{chinese_url}">',
                 f'<link rel="alternate" hreflang="en" href="{english_url}">',
                 f'<link rel="alternate" hreflang="x-default" href="{chinese_url}">']
    if public:
        image = SHARE_IMAGE
        alt = 'Sage: your AI team for global commerce' if english else 'Sage：你的出海 AI 团队'
        for property_name, value in [('og:type','website'), ('og:site_name','Sage'), ('og:title',title), ('og:description',description), ('og:url',url), ('og:locale','en_US' if english else 'zh_CN'), ('og:image',image), ('og:image:alt',alt)]:
            tags.append(f'<meta property="{property_name}" content="{escape(value, quote=True)}">')
        for property_name, value in [('twitter:card','summary_large_image'), ('twitter:title',title), ('twitter:description',description), ('twitter:image',image), ('twitter:image:alt',alt)]:
            tags.append(f'<meta name="{property_name}" content="{escape(value, quote=True)}">')
    html = re.sub(r'[ \t]*<meta name="(?:description|robots)" content="[^"]*">\n?', '', html)
    return html.replace('</head>', '\n' + '\n'.join(tags) + '\n</head>', 1)

def page_urls(name):
    """Public Chinese and English URLs; the Chinese homepage is the site root."""
    if name == 'index':
        return SITE_URL, SITE_URL + 'index-en.html'
    return SITE_URL + f'pages/{name}.html', SITE_URL + f'pages/{name}-en.html'

def add_legal_line(html, prefix='', english=False):
    """Show legal links, the operator and ICP filing in every static footer, after localization."""
    if 'class="sage-legal"' in html or '</footer>' not in html:
        return html
    return html.replace('</footer>', legal_line(prefix, english) + '</footer>', 1)

def asset_version(relative_path):
    return sha256((ROOT / relative_path).read_bytes()).hexdigest()[:12]

def version_homepage_assets(html):
    """Load portraits, the globe texture and the App demo as cacheable versioned files."""
    def versioned(match):
        path = match[1]
        data = (ROOT / path).read_bytes()
        if path.endswith('.webp') and (data[:4] != b'RIFF' or data[8:12] != b'WEBP'):
            raise ValueError(f"Invalid WebP asset: {path}")
        return f'{path}?v={asset_version(path)}'
    return re.sub(r'(assets/(?:(?:people/[\w-]+|app/[\w-]+|earth-texture)\.webp|video/[\w-]+\.(?:mp4|jpg)))(?!\?v=)', versioned, html)

def team_domains():
    """Render the homepage domain overview from the approved employee catalog."""
    catalog = parse_catalog('src/data/sage-catalog.js')
    facts = catalog_facts(catalog)
    domains = {}
    for person in catalog['people']:
        domains.setdefault(person['domain'], []).append(person)
    cards = []
    for domain, people in domains.items():
        faces = ''.join(f'<img src="{escape(p["avatar"])}" width="44" height="44" alt="{escape(p["name"])}" loading="lazy" decoding="async">' for p in people[:5])
        more = f'<span class="team-domain-more">+{len(people) - 5}</span>' if len(people) > 5 else ''
        roles = ' · '.join(p['role'] for p in people[:2])
        cards.append(f'<li><a href="pages/team.html#organization"><span class="team-domain-faces">{faces}{more}</span>'
                     f'<strong>{escape(domain)}</strong><span class="team-domain-count">{len(people)} 个专业岗位</span>'
                     f'<span class="team-domain-roles">{escape(roles)}</span></a></li>')
    if sum(len(people) for people in domains.values()) != facts['specialist_roles'] or len(domains) != facts['specialist_domains']:
        raise ValueError(f"Expected {facts['specialist_roles']} specialist roles across {facts['specialist_domains']} domains")
    return (f'<ul class="team-domains">{"".join(cards)}</ul>'
            '<a class="team-domains-link" href="pages/team.html#organization">查看全部岗位与职责 <span aria-hidden="true">→</span></a>')

def write_search_files(directory):
    urls = [url for name in INDEXED_PAGES for url in page_urls(name)]
    (directory / 'robots.txt').write_text('User-agent: *\nAllow: /\nDisallow: /api/\nDisallow: /sales/\n'
                                          f'Sitemap: {SITE_URL}sitemap.xml\n', encoding='utf-8')
    entries = ''.join(f'<url><loc>{url}</loc></url>' for url in urls)
    (directory / 'sitemap.xml').write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{entries}</urlset>\n', encoding='utf-8')

def _strip_seo_metadata(html):
    """Remove prior SEO/social meta tags before writing canonical page_metadata()."""
    html = re.sub(r'[ \t]*<meta\b[^>]*\bname="(?:description|robots|twitter:[^"]+)"[^>]*>\n?', '', html, flags=re.I)
    html = re.sub(r'[ \t]*<meta\b[^>]*\bproperty="og:[^"]+"[^>]*>\n?', '', html, flags=re.I)
    html = re.sub(r'[ \t]*<link\b[^>]*\brel="(?:canonical|alternate)"[^>]*>\n?', '', html, flags=re.I)
    return html


def unify_page_shells():
    """Keep the retained English content, but rebuild its shared navigation styles."""
    fragment = read_text('src/language-switch.html')
    version = sha256(read_text('src/pages/content-pages.css').encode()).hexdigest()[:12]
    shell_version = sha256(read_text('src/pages/site-shell.js').encode()).hexdigest()[:12]
    for path in (ROOT / 'pages').glob('*.html'):
        html = path.read_text(encoding='utf-8')
        english = path.stem.endswith('-en')
        name = path.stem.removesuffix('-en')
        if name == 'product':
            continue  # Retired route: src/pages/product.html is a bare redirect to the homepage.
        if 'data-sage-v2-page=' in html:
            html = _strip_seo_metadata(html)
            html = re.sub(
                r'((?:src|href)=")([\w-]+\.(?:css|js))(?:\?v=[a-f0-9]+)?(")',
                lambda m: m[1] + m[2] + '?v=' + sha256((path.parent / m[2]).read_bytes()).hexdigest()[:12] + m[3]
                if (path.parent / m[2]).is_file() else m[0],
                html,
            )
            html = re.sub(
                r'((?:src|href|poster)=")(/(?:icons|assets)/[\w/.-]+\.(?:webp|png|jpe?g|svg|mp4))(?:\?v=[a-f0-9]+)?(")',
                lambda m: m[1] + m[2] + '?v=' + sha256((ROOT / m[2].lstrip('/')).read_bytes()).hexdigest()[:12] + m[3]
                if (ROOT / m[2].lstrip('/')).is_file() else m[0],
                html,
            )
            html = re.sub(
                r'((?:src|href|poster)=")((?:\.\./)?(?:icons|assets)/[\w/.-]+\.(?:webp|png|jpe?g|svg|mp4))(?:\?v=[a-f0-9]+)?(")',
                lambda m: m[1] + m[2] + '?v=' + sha256((path.parent / m[2]).read_bytes()).hexdigest()[:12] + m[3]
                if (path.parent / m[2]).is_file() else m[0],
                html,
            )
            html = page_metadata(html, name, english)
            if LEGAL_ENTITY not in html or ICP_LICENSE not in html:
                raise ValueError(f'{path.name}: v2 page missing required legal entity or ICP license')
            path.write_text(html, encoding='utf-8')
            continue
        if 'content-pages.css' not in html:
            html = html.replace('</head>', f'<link rel="stylesheet" href="content-pages.css?v={version}"></head>')
        else:
            html = re.sub(r'href="content-pages\.css(?:\?v=[a-f0-9]+)?"', f'href="content-pages.css?v={version}"', html)
        if not re.search(r'src="site-shell(?:-en)?\.js', html):
            html = html.replace('</head>', f'<script src="site-shell.js?v={shell_version}" defer></script></head>')
        # Replace the old embedded switch, rather than accumulating scripts across builds.
        html = re.sub(r'<style>\s*\.sage-language\{.*?</style>', '', html, flags=re.S)
        html = re.sub(r'<script>\s*\(\(\)=>\{\s*(?:function initialize\(\)\{\s*let|const) root=document\.querySelector\(\'\.sage-language\'\).*?</script>', '', html, flags=re.S)
        if name != 'product':
            html = html.replace('</body>', fragment.replace('${name}', name) + '</body>')
        else:
            html = re.sub(r'<a class="page-language"[^>]*>.*?</a>', '', html)
        # Version every local stylesheet/script, including runtime account pages.
        # Rebuilds must not show new HTML with cached, unversioned old UI code.
        html = re.sub(r'((?:src|href)=")([\w-]+\.(?:css|js))(?:\?v=[a-f0-9]+)?(")',
                      lambda m: m[1] + m[2] + '?v=' + sha256((path.parent / m[2]).read_bytes()).hexdigest()[:12] + m[3]
                      if (path.parent / m[2]).is_file() else m[0], html)
        # Content-hash local images too, so the gateway can cache every versioned file for a year.
        html = re.sub(r'((?:src|poster)=")((?:\.\./)?(?:icons|assets)/[\w/.-]+\.(?:webp|png|jpe?g|svg|mp4))(?:\?v=[a-f0-9]+)?(")',
                      lambda m: m[1] + m[2] + '?v=' + sha256((path.parent / m[2]).read_bytes()).hexdigest()[:12] + m[3]
                      if (path.parent / m[2]).is_file() else m[0], html)
        path.write_text(add_legal_line(page_metadata(html, name, english), english=english), encoding='utf-8')

def remove_deprecated_store_scripts(directory):
    """Drop zero-reference legacy store scripts from a build/staging directory."""
    removed = []
    for name in sorted(DEPRECATED_STORE_SCRIPTS):
        path = directory / name
        if path.exists():
            path.unlink()
            removed.append(name)
    return removed


def _catalog_core(data):
    return {
        'staffing': data.get('staffing'),
        'domains': data.get('domains'),
        'planes': data.get('planes'),
        'people': [(p['id'], p['name'], p['role'], p['plane'], p['output'], p['domain']) for p in data['people']],
        'scenes': [
            (
                s['id'], s['title'], s['owner'],
                tuple((t['label'], t['lead'], tuple(t['contributors']), tuple(t['assurance'])) for t in s['team']),
            )
            for s in data['scenes']
        ],
    }


def verify_catalog_contracts():
    """Keep both catalog sources semantic, consistent and single-sourced."""
    catalog = parse_catalog('src/data/sage-catalog.js')
    page_catalog = parse_catalog('src/pages/catalog-data.js')
    facts = catalog_facts(catalog)
    catalog_facts(page_catalog)
    if catalog.get('staffing') != page_catalog.get('staffing'):
        raise ValueError('sage-catalog.js and catalog-data.js staffing metadata diverged')
    if _catalog_core(catalog) != _catalog_core(page_catalog):
        raise ValueError('sage-catalog.js and catalog-data.js contents diverged')
    for label, data in (
        ('src/data/sage-catalog.js', catalog),
        ('src/pages/catalog-data.js', page_catalog),
    ):
        people = data['people']
        scenes = data['scenes']
        ids = [p['id'] for p in people]
        scene_ids = [s['id'] for s in scenes]
        if len(ids) != facts['specialist_roles'] or len(set(ids)) != len(ids):
            raise ValueError(f'{label}: expected {facts["specialist_roles"]} unique specialist roles')
        if len(scene_ids) != facts['business_scenarios'] or len(set(scene_ids)) != len(scene_ids):
            raise ValueError(f'{label}: expected {facts["business_scenarios"]} unique scenes')
        if len(data['domains']) != facts['specialist_domains']:
            raise ValueError(f'{label}: expected {facts["specialist_domains"]} domains')
        for slug in ids + scene_ids:
            if not re.fullmatch(r'[a-z][a-z0-9-]+', slug):
                raise ValueError(f'{label}: catalog id {slug!r} is not a semantic slug')
            if re.match(r'(?:agt|bvs|mgt|ext)(?:-|$)', slug) or slug in {'shopify-ops', 'brand-growth'}:
                raise ValueError(f'{label}: internal catalog id {slug!r} must stay desensitized')
        idset = set(ids)
        for scene in scenes:
            if scene.get('owner') not in idset:
                raise ValueError(f'{label}: scene {scene["id"]} has unknown owner {scene.get("owner")!r}')
            for stage in scene['team']:
                stage_ids = [stage.get('lead'), *stage.get('contributors', []), *stage.get('assurance', [])]
                if any(role not in idset for role in stage_ids):
                    raise ValueError(f'{label}: scene {scene["id"]} stage {stage.get("label")!r} references an unknown role')
        raw = read_text(label)
        scrubbed = re.sub(r'"avatar"\s*:\s*"[^"]*"', '', raw)
        leaked = re.findall(r'\b(?:AGT|BVS|MGT|EXT)-\d+\b|\b(?:SHOPIFY-OPS|BRAND-GROWTH)\b', scrubbed)
        if leaked:
            raise ValueError(f'{label}: visible catalog data leaks internal ids: {sorted(set(leaked))[:5]}')
        source_text = data.get('source', '')
        if '九场景' in source_text or 'nine-scenarios' in source_text:
            raise ValueError(f'{label}: catalog source name carries the stale nine-scenario label')


def verify_no_deprecated_store_scripts(directory):
    if not directory.is_dir():
        return
    found = sorted(
        path.relative_to(directory).as_posix()
        for path in directory.rglob('*')
        if path.is_file() and path.name in DEPRECATED_STORE_SCRIPTS
    )
    if found:
        raise ValueError(f'Deprecated store scripts leaked into {directory}: {found}')


def verify_site_copy(base, include_readme=True):
    """Enforce the 53-open-seat / 102-blueprint / 10-scenario copy contract."""
    facts = catalog_facts()
    zh_seats = f'当前开放 {facts["open_seats"]} 席岗位专家'
    zh_blueprint = f'{facts["blueprint_seats"]} 席扩编蓝图'
    zh_scenes = f'{facts["business_scenarios"]} 大经营场景'
    en_seats = f'{facts["open_seats"]} open expert seats'
    en_blueprint = f'{facts["blueprint_seats"]}-seat expansion blueprint'
    en_scenes = f'{facts["business_scenarios"]} core business scenarios'
    required = {
        'index.html': (zh_seats, zh_blueprint, zh_scenes),
        'index-en.html': (en_seats, en_blueprint, en_scenes),
        'pages/team.html': (zh_seats, zh_blueprint),
        'pages/team-en.html': (en_seats, en_blueprint),
        'pages/docs.html': (zh_seats, zh_blueprint, zh_scenes, '品牌建设与社媒增长'),
        'pages/docs-en.html': (en_seats, en_blueprint, en_scenes, 'Brand building and social growth'),
    }
    for relative_path, needles in required.items():
        path = base / relative_path
        if not path.is_file():
            raise ValueError(f'Missing built page for copy contract: {path}')
        text = path.read_text(encoding='utf-8')
        for needle in needles:
            if needle not in text:
                raise ValueError(f'{path}: missing canonical copy {needle!r}')
    forbidden = (
        '八个核心经营场景', '八条核心价值流', '九个经营场景', 'Original eight value streams', '八条价值流原文',
        'eight core business scenarios', 'eight core business value streams', 'nine business workflows',
        'Nine business workflows', 'Ten business scenarios', 'Ten business flows',
        'fifty-three digital employees', 'Fifty-three digital roles', 'fifty independent specialist roles',
        '五十个独立专业岗位', '五十三个数字员工', '五十三个岗位', '53 位专业数字员工',
        '完整 102 位员工', '原始 50 人', '新增 50 人',
    )
    scan_files = [
        'index.html', 'index-en.html', 'pages/team.html', 'pages/team-en.html',
        'pages/docs.html', 'pages/docs-en.html', 'pages/docs-page.js', 'pages/docs-articles-en.js',
        'pages/catalog-data.js', 'pages/catalog-data-en.js',
    ]
    if include_readme:
        scan_files.append('digital-employees/README.md')
    for relative_path in scan_files:
        path = base / relative_path
        if not path.is_file():
            # The slim Docker build context intentionally omits the avatar
            # collection docs; every other copy contract file must exist.
            if relative_path == 'digital-employees/README.md':
                continue
            raise ValueError(f'Missing file for copy audit: {path}')
        text = path.read_text(encoding='utf-8')
        for phrase in forbidden:
            if phrase in text:
                raise ValueError(f'{path}: forbidden conflicting copy {phrase!r}')
    if include_readme:
        readme_path = base / 'digital-employees/README.md'
        if readme_path.is_file():
            readme = readme_path.read_text(encoding='utf-8')
            for needle in (zh_seats, zh_blueprint, '105 行', '52 条扩展预留'):
                if needle not in readme:
                    raise ValueError(f'digital-employees/README.md: missing canonical wording {needle!r}')


def verify_site_contracts():
    verify_catalog_contracts()
    for relative_path in ('pages/catalog-data.js', 'pages/catalog-data-en.js'):
        data = parse_catalog(relative_path)
        catalog_facts(data)
        raw = read_text(relative_path)
        scrubbed = re.sub(r'"avatar"\s*:\s*"[^"]*"', '', raw)
        leaked = re.findall(r'\b(?:AGT|BVS|MGT|EXT)-\d+\b|\b(?:SHOPIFY-OPS|BRAND-GROWTH)\b', scrubbed)
        if leaked:
            raise ValueError(f'{relative_path}: internal ids leaked in built catalog: {sorted(set(leaked))[:5]}')
    verify_no_deprecated_store_scripts(ROOT / 'src' / 'pages')
    verify_no_deprecated_store_scripts(ROOT / 'pages')
    verify_site_copy(ROOT)


def verify_release_contracts(output):
    verify_site_copy(output, include_readme=False)
    verify_no_deprecated_store_scripts(output / 'pages')
    for entry in ('index.html', 'index-en.html', 'robots.txt', 'sitemap.xml'):
        if not (output / entry).is_file():
            raise ValueError(f'Missing release artifact: {output / entry}')


def build():
    verify_catalog_contracts()
    html = read_text("src/index.template.html")
    for token, relative_path in BLOCKS.items():
        if html.count(token) != 1:
            raise ValueError(f"Expected exactly one {token} in the template")
        content = read_text(relative_path)
        if relative_path == 'src/app.js':
            content = read_text('src/pages/site-shell.js') + '\n' + content
        html = html.replace(token, content)
    if html.count('{{SAGE_TEAM_DOMAINS}}') != 1:
        raise ValueError('Expected exactly one {{SAGE_TEAM_DOMAINS}} in the template')
    html = version_homepage_assets(html.replace('{{SAGE_TEAM_DOMAINS}}', team_domains()))
    html = html.replace("</style>", read_text("src/sage-content.css") + "</style>")
    for filename, mime_type in ASSETS.items():
        token = "{{WORLD_PILOT_ASSET:" + filename + "}}"
        expected = 2 if filename == "brand/sage-logo-product.svg" else 1
        if html.count(token) != expected:
            raise ValueError(f"Expected {expected} asset references: {filename}")
        encoded = base64.b64encode((ROOT / "assets" / filename).read_bytes()).decode("ascii")
        html = html.replace(token, f"data:{mime_type};base64,{encoded}")
    if "{{WORLD_PILOT_" in html:
        raise ValueError("An unresolved build placeholder remains")
    shutil.copytree(ROOT / "src/pages", ROOT / "pages", dirs_exist_ok=True)
    remove_deprecated_store_scripts(ROOT / "pages")
    build_localized_pages(ROOT)
    unify_page_shells()
    draft = "--visual-draft" in sys.argv
    # Approved visual direction is shared by the website and its review preview.
    html = html.replace("</style>", read_text("src/visual-draft.css") + read_text('src/pages/content-pages.css') + "</style>")
    if draft:
        html = html.replace("<title>Sage · 你的出海 AI 团队</title>", "<title>Sage · 商务科技配色视觉稿</title>")
    destination = ROOT / ("visual-draft.html" if draft else "index.html")
    destination.write_bytes(add_legal_line(page_metadata(language_dropdown(html, 'index'), 'index'), 'pages/').encode("utf-8"))
    if not draft:
        (ROOT / 'index-en.html').write_text(add_legal_line(page_metadata(language_dropdown(english_homepage(html), 'index', True), 'index', True), 'pages/', True), encoding='utf-8')
        sync_homepage_static_tree()
        write_search_files(ROOT)
        verify_site_contracts()
    if '--release' in sys.argv:
        output = ROOT / 'dist'
        output.mkdir(exist_ok=True)
        for entry in ('index.html', 'index-en.html'):
            shutil.copy2(ROOT / entry, output / entry)
        shutil.copytree(ROOT / 'pages', output / 'pages', dirs_exist_ok=True)
        remove_deprecated_store_scripts(output / 'pages')
        shutil.copytree(ROOT / 'assets/people', output / 'assets/people', dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('*.json'))
        shutil.copy2(ROOT / 'assets/favicon.svg', output / 'assets/favicon.svg')
        shutil.copy2(ROOT / 'assets/earth-texture.webp', output / 'assets/earth-texture.webp')
        shutil.copytree(ROOT / 'assets/og', output / 'assets/og', dirs_exist_ok=True)
        for media in ('assets/video', 'assets/app'):
            shutil.rmtree(output / media, ignore_errors=True)
            shutil.copytree(ROOT / media, output / media)
        for entry in ('robots.txt', 'sitemap.xml'):
            shutil.copy2(ROOT / entry, output / entry)
        shutil.copytree(ROOT / 'assets/brand', output / 'assets/brand', dirs_exist_ok=True)
        shutil.copytree(ROOT / 'install', output / 'install', dirs_exist_ok=True)
        sync_web_store_export(output)
        sync_homepage_static_tree(output)
        verify_release_contracts(output)
    print(f"Built {destination.name} ({destination.stat().st_size:,} bytes)")


STORE_ROBOTS_RE = re.compile(
    r'<meta\b[^>]*\bname=["\']robots["\'][^>]*\bcontent=["\'][^"\']*noindex\s*,\s*nofollow[^"\']*["\']'
    r'|<meta\b[^>]*\bcontent=["\'][^"\']*noindex\s*,\s*nofollow[^"\']*["\'][^>]*\bname=["\']robots["\']',
    re.I,
)
STORE_TEXT_SUFFIXES = {'.html', '.js', '.css', '.txt', '.json', '.svg'}
STORE_PUBLIC_FORBIDDEN_TOKENS = (
    'store-official',
    '/internal/store-official',
    '/api/store/internal',
    'BlueprintInspector',
)
HOMEPAGE_MAX_HTML_BYTES = 600 * 1024
HOMEPAGE_FORBIDDEN_TOKENS = (
    'lillian-maker.github.io',
    'sage-homepage',
    'next/font/google',
    '众' + '智之门',
    'app-crowdtest',
    *STORE_PUBLIC_FORBIDDEN_TOKENS,
)


def ensure_export_legal_footer(directory):
    """Ensure static fallback pages (such as default 404) carry the required legal/ICP footer."""
    for html_file in sorted(directory.rglob('*.html')):
        html = html_file.read_text(encoding='utf-8')
        if LEGAL_ENTITY in html and ICP_LICENSE in html:
            continue
        footer_block = f'<footer>{legal_line("/pages/")}</footer>'
        if '</body>' in html:
            html = html.replace('</body>', footer_block + '</body>', 1)
        else:
            html = html + footer_block
        html_file.write_text(html, encoding='utf-8')


def verify_store_static_tree(output):
    """Enforce SEO isolation, ICP legal footer, and public/internal separation on release artifacts."""
    store_dir = output / 'store'
    internal_dir = output / 'internal' / 'store-official'
    store_htmls = sorted(store_dir.rglob('*.html')) if store_dir.is_dir() else []
    if len(store_htmls) < 52:
        raise ValueError(f'Expected at least 52 exported /store/ HTML files, got {len(store_htmls)}')
    internal_htmls = sorted(internal_dir.rglob('*.html')) if internal_dir.is_dir() else []
    if not internal_htmls:
        raise ValueError('Expected exported /internal/store-official/ HTML files in release output')
    for html_file in store_htmls + internal_htmls:
        rel = html_file.relative_to(output)
        html = html_file.read_text(encoding='utf-8')
        if not STORE_ROBOTS_RE.search(html):
            raise ValueError(f'Missing noindex, nofollow robots meta tag in {rel}')
        if LEGAL_ENTITY not in html or ICP_LICENSE not in html:
            raise ValueError(f'Missing required legal entity or ICP license in {rel}')
    for asset in sorted(store_dir.rglob('*')):
        if not asset.is_file() or asset.suffix.lower() not in STORE_TEXT_SUFFIXES:
            continue
        content = asset.read_text(encoding='utf-8')
        for token in STORE_PUBLIC_FORBIDDEN_TOKENS:
            if token in content:
                raise ValueError(f'Forbidden internal surface token {token!r} leaked into {asset.relative_to(output)}')
    sitemap_path = output / 'sitemap.xml'
    if not sitemap_path.is_file():
        raise ValueError('Missing release sitemap.xml')
    sitemap = sitemap_path.read_text(encoding='utf-8').lower()
    if 'store' in sitemap or 'internal' in sitemap:
        raise ValueError('sitemap.xml must never contain /store or /internal URLs')


def web_store_export_stale(web_store_dir, out_dir):
    """Rebuild the prebuilt store export when tracked store sources changed."""
    index = out_dir / 'index.html'
    if not index.is_file():
        return True
    if not (web_store_dir / 'node_modules').is_dir():
        return False
    built_at = index.stat().st_mtime
    sources = [
        web_store_dir / name
        for name in ('src', 'src-internal', 'scripts', 'package.json')
    ] + [
        web_store_dir / name
        for name in ('next.config.ts', 'tailwind.config.ts', 'postcss.config.mjs')
        if (web_store_dir / name).is_file()
    ]
    for source in sources:
        if not source.exists():
            continue
        files = source.rglob('*') if source.is_dir() else (source,)
        for path in files:
            if path.is_file() and path.stat().st_mtime > built_at:
                return True
    return False


def sync_web_store_export(output):
    """Bridge web-store static exports into dist/store/ and dist/internal/store-official/."""
    web_store_dir = ROOT / 'web-store'
    out_public = web_store_dir / 'out'
    out_internal = web_store_dir / 'out-internal'
    package_json = web_store_dir / 'package.json'
    scripts = (
        json.loads(package_json.read_text(encoding='utf-8')).get('scripts') or {}
        if package_json.is_file()
        else {}
    )
    if web_store_export_stale(web_store_dir, out_public):
        if not package_json.is_file():
            raise FileNotFoundError(f'Missing prebuilt web-store export and package.json: {out_public}')
        subprocess.run(['npm', '--prefix', str(web_store_dir), 'run', 'build'], check=True)
    if 'build:internal' in scripts and web_store_export_stale(web_store_dir, out_internal):
        subprocess.run(['npm', '--prefix', str(web_store_dir), 'run', 'build:internal'], check=True)
    store_dest = output / 'store'
    shutil.rmtree(store_dest, ignore_errors=True)
    shutil.copytree(out_public, store_dest)
    if (out_internal / 'index.html').is_file():
        internal_dest = output / 'internal' / 'store-official'
        shutil.rmtree(internal_dest, ignore_errors=True)
        internal_dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(out_internal, internal_dest)
        ensure_export_legal_footer(internal_dest)
    ensure_export_legal_footer(store_dest)
    verify_store_static_tree(output)


def web_homepage_export_stale(web_homepage_dir, out_dir):
    """Rebuild the prebuilt homepage export when tracked homepage sources changed."""
    zh_index = out_dir / 'index.html'
    en_index = out_dir / 'index-en.html'
    next_static = out_dir / '_next' / 'static'
    if not (zh_index.is_file() and en_index.is_file() and next_static.is_dir()):
        return True
    built_at = min(zh_index.stat().st_mtime, en_index.stat().st_mtime)
    sources = [
        web_homepage_dir / name
        for name in ('src', 'package.json', 'package-lock.json', 'next.config.ts', 'postcss.config.mjs', 'tsconfig.json')
    ]
    for source in sources:
        if not source.exists():
            continue
        files = source.rglob('*') if source.is_dir() else (source,)
        for path in files:
            if path.is_file() and path.stat().st_mtime > built_at:
                return True
    return False


def ensure_web_homepage_export(web_homepage_dir, out_dir, release_mode=False):
    """Ensure web-homepage static export is installed, typechecked, and up to date."""
    global _HOMEPAGE_PREPARED
    if _HOMEPAGE_PREPARED:
        return
    package_json = web_homepage_dir / 'package.json'
    stale = web_homepage_export_stale(web_homepage_dir, out_dir)
    if not package_json.is_file():
        if stale:
            raise FileNotFoundError(f'Missing prebuilt web-homepage export and package.json: {out_dir}')
        _HOMEPAGE_PREPARED = True
        return
    ci_or_strict = (
        os.environ.get('CI', '').lower() == 'true'
        or os.environ.get('REQUIRE_NO_SKIP') == '1'
        or os.environ.get('SAGE_REQUIRE_CONTRACTS') == '1'
    )
    has_next_bin = (web_homepage_dir / 'node_modules' / '.bin' / 'next').exists()
    if not has_next_bin and (stale or release_mode or ci_or_strict):
        subprocess.run(['npm', '--prefix', str(web_homepage_dir), 'ci'], check=True)
        has_next_bin = True
    if has_next_bin and (stale or ci_or_strict):
        subprocess.run(['npm', '--prefix', str(web_homepage_dir), 'run', 'typecheck'], check=True)
    if stale:
        if not has_next_bin:
            subprocess.run(['npm', '--prefix', str(web_homepage_dir), 'ci'], check=True)
            subprocess.run(['npm', '--prefix', str(web_homepage_dir), 'run', 'typecheck'], check=True)
            has_next_bin = True
        subprocess.run(['npm', '--prefix', str(web_homepage_dir), 'run', 'build'], check=True)
    _HOMEPAGE_PREPARED = True


def verify_homepage_static_export(out_dir):
    """Enforce size, legal/ICP footer, and cleanliness contracts on web-homepage static export."""
    zh_html = out_dir / 'index.html'
    en_html = out_dir / 'index-en.html'
    next_static = out_dir / '_next' / 'static'
    for required_file in (zh_html, en_html):
        if not required_file.is_file():
            raise ValueError(f'Missing web-homepage static export file: {required_file}')
    if not next_static.is_dir():
        raise ValueError(f'Missing web-homepage static asset directory: {next_static}')
    for html_file in (zh_html, en_html):
        size = html_file.stat().st_size
        if size >= HOMEPAGE_MAX_HTML_BYTES:
            raise ValueError(
                f'{html_file.relative_to(out_dir)} exceeds {HOMEPAGE_MAX_HTML_BYTES} bytes ({size} bytes)'
            )
        content = html_file.read_text(encoding='utf-8')
        if LEGAL_ENTITY not in content or ICP_LICENSE not in content:
            raise ValueError(f'Missing required legal entity or ICP license in {html_file.relative_to(out_dir)}')
        for token in HOMEPAGE_FORBIDDEN_TOKENS:
            if token in content:
                raise ValueError(f'Forbidden token {token!r} leaked into {html_file.relative_to(out_dir)}')
    for asset in sorted((out_dir / '_next').rglob('*')):
        if not asset.is_file() or asset.suffix.lower() not in STORE_TEXT_SUFFIXES:
            continue
        content = asset.read_text(encoding='utf-8', errors='replace')
        for token in HOMEPAGE_FORBIDDEN_TOKENS:
            if token in content:
                raise ValueError(f'Forbidden token {token!r} leaked into {asset.relative_to(out_dir)}')


def sync_homepage_static_tree(output=None):
    """Bridge web-homepage static export into root index*.html and release dist/."""
    web_homepage_dir = ROOT / 'web-homepage'
    out_dir = web_homepage_dir / 'out'
    ensure_web_homepage_export(web_homepage_dir, out_dir, release_mode=(output is not None))
    verify_homepage_static_export(out_dir)
    for entry in ('index.html', 'index-en.html'):
        shutil.copy2(out_dir / entry, ROOT / entry)
    if output is not None:
        for entry in ('index.html', 'index-en.html'):
            shutil.copy2(out_dir / entry, output / entry)
        for txt_file in sorted(out_dir.glob('*.txt')):
            if txt_file.is_file() and txt_file.name != 'robots.txt':
                shutil.copy2(txt_file, output / txt_file.name)
        next_dest = output / '_next'
        shutil.rmtree(next_dest, ignore_errors=True)
        shutil.copytree(out_dir / '_next', next_dest)

if __name__ == "__main__":
    build()
