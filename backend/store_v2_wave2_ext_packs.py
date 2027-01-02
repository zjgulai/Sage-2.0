"""Clean-Room Wave-2 preparing assets: extension packs, read-only connector, and admission invariants."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from .store_v2_serializers import D04_05_SELLER_SANITIZATION_RULES, scan_seller_payload_leaks, strip_internal_fields

WAVE2_FIVE_PREPARING_SLUGS: tuple[str, ...] = (
    'creative-compliance-workbench',
    'voc-evidence-workbench',
    'category-rubric-maternity-baby',
    'multi-market-locale-glossary',
    'public-review-collector-service',
)
# Internal wire seat mapping for the 2 Wave-2 preparing workbenches (never exposed to seller UI).
WAVE2_WORKBENCH_SEATS: dict[str, str] = {
    'creative-compliance-workbench': 'AGT-030',
    'voc-evidence-workbench': 'AGT-006',
}

_FORBIDDEN_TOP_LEVEL_KEYS: tuple[str, ...] = ('files', 'manifest', 'contributes')
_HEX64_RE = re.compile(r'^[0-9a-f]{64}$')
_HOME_PREFIX = '/' + 'Users/'
_REG_CITATION = '目标市场公开产品安全法规与平台通用类目审核准则'

_MATERNITY_BABY_RUBRIC_MD = (
    '# 婴幼儿喂养与护理用品多市场安全宣称审核清单\n\n'
    f'依据{_REG_CITATION}编制，只读挂载于 `sage_pack` 作用域，供卖家上架前图文与宣称自检。\n\n'
    '- **适用月龄与警示标识**：主图、详情页与包装正面须明确标注适用月龄或体重范围；涉及小零件、吞咽或缠绕风险的用品须完整展示合规警示语，禁止裁切遮挡。\n'
    '- **食品接触材质边界**：宣称食品级材质、不含双酚类物质或耐高温消毒时须以真实第三方检测报告为据并写明适用温度，严禁绝对无害、零风险、医用无菌等绝对化宣称。\n'
    '- **安全使用场景画面**：喂养与护理实拍须呈现规范看护状态，禁止遮挡口鼻、无人看护或违背安全睡眠规范的构图，不得暗示替代专业儿科护理。\n'
    '- **医疗功效拦截与缺图弃权**：严禁宣称预防、缓解或治愈胀气、过敏或感染等医疗功效；缺失包装背标特写、适用月龄说明或分辨率不足时必须输出无法判断并中止放行。\n'
)

_MULTI_MARKET_GLOSSARY_MD = (
    '# 美、欧、英、日多市场禁用宣称与本地化安全词表\n\n'
    f'依据{_REG_CITATION}整理，提供北美、欧盟、英国及日本站点只读宣称审校与安全替代表达。\n\n'
    '- **计量单位与电气参数**：美国站点须兼顾英制与公制标注（oz/ml、in/cm）并核对 `120V / 60Hz` 与插头规格；欧盟与英国使用公制并核对 `230V / 50Hz`；日本站点核对 `100V 50/60Hz` 与日文法定铭牌要素。\n'
    '- **区域法定标识隔离**：美、欧、英、日产品安全、能效与包装回收标识各自独立，严禁跨市场套用，未获正式检测或登记凭证前禁止展示认证徽标或宣称官方认证。\n'
    '- **高危宣称与安全替代**：将“全网最佳/绝对安全”改为可核验材质与实测条件描述；将“100%零污染/完全降解”改为具体可回收材质与分拣提示；将“抗菌灭菌/预防疾病”改为温和清洁、日常护理等非医疗表达。\n'
    '- **负向边界与缺依据弃权**：缺失目标站点、原始包装文本或适用语种说明时必须返回无法判断；本扩展包仅输出只读合规提示，不自动改写卖家线上页面或广告。\n'
)

WAVE2_EXTENSION_PACK_SPECS: dict[str, dict[str, Any]] = {
    'category-rubric-maternity-baby': {
        'name': '母婴喂养品类审核规则扩展包', 'default_version': '1.0.0',
        'source_tier': 'verified_industry_rubric', 'effective_from': '2026-12-19T00:00:00Z',
        'half_life_days': 180, 'expires_at': '2027-06-17T00:00:00Z',
        'expert': {'id': 'maternity-rubric-steward', 'name': '安界', 'role': '母婴喂养品类合规审核规则维护'},
        'sop': [
            f'依据{_REG_CITATION}，只读挂载于 sage_pack 作用域，无需重启宿主。',
            '仅作上架前图文与宣称自检，缺失包装背标或资质实拍时返回无法判断，禁止臆测放行。',
        ],
        'files': (('rubrics/maternity-baby-safety-claims.md', _MATERNITY_BABY_RUBRIC_MD),),
    },
    'multi-market-locale-glossary': {
        'name': '美德日多站点禁用宣称词表扩展包', 'default_version': '1.0.0',
        'source_tier': 'verified_industry_rubric', 'effective_from': '2026-12-19T00:00:00Z',
        'half_life_days': 180, 'expires_at': '2027-06-17T00:00:00Z',
        'expert': {'id': 'locale-glossary-steward', 'name': '译衡', 'role': '多市场禁用宣称词表与本地化审校'},
        'sop': [
            f'依据{_REG_CITATION}，提供美、欧、英、日站点只读词表与安全替代表达。',
            '仅输出只读合规提示与本地化建议，不自动改写卖家线上商品标题、五点或广告文案。',
        ],
        'files': (('glossaries/multi-market-restricted-claims.md', _MULTI_MARKET_GLOSSARY_MD),),
    },
}

WAVE2_CONNECTOR_PACK_SPECS: dict[str, dict[str, Any]] = {
    'public-review-collector-service': {
        'name': '公开电商评论只读采集服务', 'default_version': '1.1.0',
        'source_tier': 'public_storefront_readonly', 'effective_from': '2026-12-19T00:00:00Z',
        'half_life_days': 90, 'expires_at': '2027-03-19T00:00:00Z',
        'expert': {'id': 'public-review-collector-steward', 'name': '采真', 'role': '公开电商评论只读采集与去重维护'},
        'sop': [
            f'依据{_REG_CITATION}，仅采集无需登录态的公开商品评价切片。',
            '严禁抓取买家个人隐私与受限后台数据，所有请求经由受控只读桥接端点限流执行。',
        ],
        'channels': ['amazon', 'tiktok_shop', 'reddit', 'youtube'],
        'output_slice_kinds': ['ReviewSlice'], 'rate_limit_rpm': 60,
        'summary_zh': '严格遵守公开只读边界的评论抓取与去重标准化工具服务，拒绝任何需登录态或含买家隐私的采集请求。',
    },
}


def is_wave2_ext_pack_slug(slug: str) -> bool:
    return (slug or '').strip().lower() in WAVE2_EXTENSION_PACK_SPECS


def is_wave2_ext_connector_slug(slug: str) -> bool:
    return (slug or '').strip().lower() in WAVE2_CONNECTOR_PACK_SPECS


def _governance_doc(slug: str, eff_ver: str, spec: dict[str, Any]) -> str:
    from .store_v2_wave2_bundles import canonical_json_str

    return canonical_json_str({
        'pack_slug': slug, 'pinned_version': eff_ver,
        'ownershipScope': 'sage_pack', 'requiresHostRestart': False,
        'source_tier': spec['source_tier'], 'effective_from': spec['effective_from'],
        'half_life_days': spec['half_life_days'], 'expires_at': spec['expires_at'],
        'stale_degradation': 'stale_requires_reverification',
        'evidence_cap': 'M2_SYNTHETIC_VALIDATED', 'permission_ceiling': 'read_only',
    })


def build_wave2_extension_bundle_payload(slug: str, pinned_version: str) -> dict[str, Any] | None:
    """Build signed `.sagepack` envelope for Wave-2 extension_package slugs (zero top-level files/manifest/contributes)."""
    spec = WAVE2_EXTENSION_PACK_SPECS.get(slug)
    if spec is None:
        return None
    from .store_v2_wave2_bundles import FIXED_BUNDLE_EXPORTED_AT, build_signed_sagepack_bundle

    eff_ver = (pinned_version or '').strip() or spec['default_version']
    files = [('metadata/pack-governance.json', _governance_doc(slug, eff_ver, spec)), *spec['files']]
    sagepack_result = build_signed_sagepack_bundle(
        exported_at=FIXED_BUNDLE_EXPORTED_AT, expert=spec['expert'], sop=spec['sop'],
        toolsets=['extension_readonly_rubric'], approval_scopes=['read_only', 'sage_pack'],
        files=files, bundle_id=slug, artifact_kind='extension_package',
    )
    return {
        'slug': slug, 'asset_kind': 'extension_package', 'pinned_version': eff_ver,
        'name': spec['name'], 'packageName': slug, 'requiresHostRestart': False,
        'ownershipScope': 'sage_pack', 'sagepackBundle': sagepack_result['sagepackBundle'],
    }


def build_wave2_ext_connector_bundle_payload(slug: str, pinned_version: str) -> dict[str, Any] | None:
    """Build signed `.sagepack` envelope for `public-review-collector-service` (controlled_bridge, no command key)."""
    spec = WAVE2_CONNECTOR_PACK_SPECS.get(slug)
    if spec is None:
        return None
    from .store_v2_wave2_bundles import FIXED_BUNDLE_EXPORTED_AT, build_signed_sagepack_bundle, canonical_json_str

    eff_ver = (pinned_version or '').strip() or spec['default_version']
    connector_doc = canonical_json_str({
        'descriptor_schema': 'sage.connector_descriptor.v1', 'slug': slug,
        'pinned_version': eff_ver, 'asset_kind': 'tool_service', 'sanbao_bucket': '扩展',
        'engine_interface_version': 'svc-collector-v1', 'permission_tier': 'read_only',
        'automation_slot': False, 'knowledge_evidence_tier': spec['source_tier'],
        'half_life_days': spec['half_life_days'],
        'transport': {
            'mode': 'controlled_bridge', 'bridge_endpoint': '/api/sage-bridge/v1/resolve',
            'bridge_required_scope': 'store.connector.read', 'auth_mode': 'store_scoped_service_token',
        },
        'channels': list(spec['channels']), 'output_slice_kinds': list(spec['output_slice_kinds']),
        'rate_limit_rpm': spec['rate_limit_rpm'],
        'seller_display': {'title_zh': spec['name'], 'summary_zh': spec['summary_zh']},
    })
    files = [('metadata/pack-governance.json', _governance_doc(slug, eff_ver, spec)), ('connector-descriptor.json', connector_doc)]
    sagepack_result = build_signed_sagepack_bundle(
        exported_at=FIXED_BUNDLE_EXPORTED_AT, expert=spec['expert'], sop=spec['sop'],
        toolsets=['connector_readonly_fetch'], approval_scopes=['read_only', 'sage_pack'],
        files=files, bundle_id=slug, artifact_kind='tool_service',
    )
    return {
        'slug': slug, 'asset_kind': 'tool_service', 'pinned_version': eff_ver,
        'name': spec['name'], 'ownershipScope': 'sage_pack', 'sagepackBundle': sagepack_result['sagepackBundle'],
    }


def _scan_d04_05_strict(value: Any, label: str) -> list[tuple[str, str]]:
    leaks = scan_seller_payload_leaks(value)
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    leaks.extend((rid, label) for rid, rx in D04_05_SELLER_SANITIZATION_RULES if rx.search(text))
    if _HOME_PREFIX in text:
        leaks.append(('RULE-HOST-HOME-PATH', label))
    return leaks


def verify_wave2_preparing_asset_invariants(
    slug: str, reg_entry: dict[str, Any] | None, *, solution_version: str | None = None,
) -> dict[str, Any] | None:
    """Verify admission invariants for the 5 Wave-2 preparing slugs; returns None for other slugs."""
    canonical = (slug or '').strip().lower()
    if canonical not in WAVE2_FIVE_PREPARING_SLUGS:
        return None
    if not isinstance(reg_entry, dict):
        raise ValueError(f'wave2 asset {canonical!r} missing from asset registry')
    if reg_entry.get('permission_tier', 'read_only') != 'read_only' or reg_entry.get('automation_slot', False) is not False:
        raise ValueError(f'wave2 asset {canonical!r} violates read_only/automation_slot=False')
    if (reg_leaks := scan_seller_payload_leaks(strip_internal_fields(reg_entry))):
        raise ValueError(f'wave2 asset {canonical!r} registry failed D04-05 scan ({reg_leaks[0][0]})')

    from .store_v2_wave2_bundles import (
        build_artifact_delivery_descriptor, build_wave2_component_artifact,
        canonical_json_bytes, resolve_desktop_wire_seat_id, verify_sagepack_bundle,
    )

    eff_ver = (solution_version or '').strip() or reg_entry['versions']['solution_release_version']
    if canonical in WAVE2_WORKBENCH_SEATS:
        expected_desc = {'delivery_mode': 'claim_check_workbench', 'signature_alg': 'none_remote_ref', 'requires_host_restart': False}
        actual_desc = build_artifact_delivery_descriptor(canonical, 'workbench', eff_ver, is_admitted=True)
        if (
            reg_entry.get('asset_kind') != 'workbench'
            or resolve_desktop_wire_seat_id(canonical) != WAVE2_WORKBENCH_SEATS[canonical]
            or build_wave2_component_artifact(canonical, 'workbench', eff_ver) is not None
            or actual_desc != expected_desc or 'artifact_sha256' in actual_desc
        ):
            raise ValueError(f'wave2 workbench {canonical!r} failed claim-check/seat invariants')
        return {'slug': canonical, 'asset_kind': 'workbench', 'key_id': 'claim_check_workbench', 'verified_files': []}

    kind = 'extension_package' if canonical in WAVE2_EXTENSION_PACK_SPECS else 'tool_service'
    if reg_entry.get('asset_kind') != kind:
        raise ValueError(f'wave2 pack {canonical!r} asset_kind mismatch')
    bundle = build_wave2_component_artifact(canonical, kind, eff_ver)
    delivery = build_artifact_delivery_descriptor(canonical, kind, eff_ver, is_admitted=True)
    if not isinstance(bundle, dict) or not isinstance(bundle.get('sagepackBundle'), dict):
        raise ValueError(f'wave2 pack {canonical!r} failed to build signed .sagepack bundle')
    if any(k in bundle for k in _FORBIDDEN_TOP_LEVEL_KEYS) or bundle.get('ownershipScope') != 'sage_pack':
        raise ValueError(f'wave2 pack {canonical!r} envelope violates pure sage_pack contract')
    expected_sha = hashlib.sha256(canonical_json_bytes(bundle['sagepackBundle'])).hexdigest()
    art_sha = delivery.get('artifact_sha256')
    if (
        delivery.get('signature_alg') != 'ed25519' or delivery.get('requires_host_restart') is not False
        or not isinstance(art_sha, str) or not _HEX64_RE.fullmatch(art_sha) or art_sha != expected_sha
    ):
        raise ValueError(f'wave2 pack {canonical!r} delivery descriptor/sha256 mismatch')

    verified = verify_sagepack_bundle(bundle['sagepackBundle'])
    if not verified.get('ok') or not verified.get('signatureValid'):
        raise ValueError(f"wave2 pack {canonical!r} Ed25519 verify failed ({verified.get('code')})")
    files_by_path = {f['path']: f['content'] for f in verified.get('files', ())}
    gov_doc = json.loads(files_by_path.get('metadata/pack-governance.json') or '{}')
    if gov_doc.get('requiresHostRestart') is not False or gov_doc.get('ownershipScope') != 'sage_pack' or gov_doc.get('permission_ceiling') != 'read_only':
        raise ValueError(f'wave2 pack {canonical!r} governance metadata violates read_only/sage_pack/no-restart')

    if kind == 'tool_service':
        conn_doc = json.loads(files_by_path.get('connector-descriptor.json') or '{}')
        transport = conn_doc.get('transport')
        if (
            conn_doc.get('descriptor_schema') != 'sage.connector_descriptor.v1' or conn_doc.get('slug') != canonical
            or conn_doc.get('permission_tier') != 'read_only' or conn_doc.get('automation_slot') is not False
            or 'command' in conn_doc or not isinstance(transport, dict)
            or transport.get('mode') != 'controlled_bridge' or 'command' in transport
        ):
            raise ValueError(f'wave2 connector {canonical!r} connector-descriptor.json failed invariants')

    outer_meta = {**{k: v for k, v in bundle.items() if k != 'sagepackBundle'}, 'manifest': bundle['sagepackBundle'].get('manifest')}
    if (leaks := _scan_d04_05_strict(outer_meta, 'outer_bundle')):
        raise ValueError(f'wave2 pack {canonical!r} outer bundle failed D04-05 scan ({leaks[0][0]})')
    for rel_path, content in files_by_path.items():
        if (file_leaks := _scan_d04_05_strict(content, rel_path)):
            raise ValueError(f'wave2 pack {canonical!r} {rel_path} failed D04-05 scan ({file_leaks[0][0]})')

    return {'slug': canonical, 'asset_kind': kind, 'key_id': verified.get('keyId'), 'artifact_sha256': art_sha, 'verified_files': sorted(files_by_path.keys())}
