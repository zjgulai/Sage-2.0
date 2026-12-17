"""Native six-dimension operating scope model and deterministic validator.

Defines the immutable tuple:
    brand x market x channel x product x period x campaign

Pure Python standard-library module with zero external runtime dependencies.
"""

from dataclasses import dataclass
from datetime import date
import hashlib
import json
import re
from typing import Any, Literal

SCHEMA_VERSION: Literal['1.0'] = '1.0'

DIMENSION_NAMES: tuple[str, ...] = (
    'brand',
    'market',
    'channel',
    'product',
    'period',
    'campaign',
)

REQUIRED_TOP_LEVEL_KEYS: frozenset[str] = frozenset(
    ('schema_version', *DIMENSION_NAMES)
)

ALLOWED_CHANNELS: tuple[str, ...] = (
    'amazon',
    'shopify',
    'tiktok_shop',
    'meta_ads',
    'tiktok_ads',
    'google_ads',
    'youtube',
    'instagram',
    'reddit',
)
_ALLOWED_CHANNEL_SET: frozenset[str] = frozenset(ALLOWED_CHANNELS)

PERIOD_MODES: tuple[str, ...] = ('unbounded', 'rolling_days', 'date_range')
_ALLOWED_PERIOD_KEYS: frozenset[str] = frozenset(
    ('mode', 'days', 'start_date', 'end_date')
)

# Official ISO-3166-1 alpha-2 country and territory codes.
ISO_3166_ALPHA2_MARKETS: frozenset[str] = frozenset({
    'AD', 'AE', 'AF', 'AG', 'AI', 'AL', 'AM', 'AO', 'AQ', 'AR', 'AS', 'AT',
    'AU', 'AW', 'AX', 'AZ', 'BA', 'BB', 'BD', 'BE', 'BF', 'BG', 'BH', 'BI',
    'BJ', 'BL', 'BM', 'BN', 'BO', 'BQ', 'BR', 'BS', 'BT', 'BV', 'BW', 'BY',
    'BZ', 'CA', 'CC', 'CD', 'CF', 'CG', 'CH', 'CI', 'CK', 'CL', 'CM', 'CN',
    'CO', 'CR', 'CU', 'CV', 'CW', 'CX', 'CY', 'CZ', 'DE', 'DJ', 'DK', 'DM',
    'DO', 'DZ', 'EC', 'EE', 'EG', 'EH', 'ER', 'ES', 'ET', 'FI', 'FJ', 'FK',
    'FM', 'FO', 'FR', 'GA', 'GB', 'GD', 'GE', 'GF', 'GG', 'GH', 'GI', 'GL',
    'GM', 'GN', 'GP', 'GQ', 'GR', 'GS', 'GT', 'GU', 'GW', 'GY', 'HK', 'HM',
    'HN', 'HR', 'HT', 'HU', 'ID', 'IE', 'IL', 'IM', 'IN', 'IO', 'IQ', 'IR',
    'IS', 'IT', 'JE', 'JM', 'JO', 'JP', 'KE', 'KG', 'KH', 'KI', 'KM', 'KN',
    'KP', 'KR', 'KW', 'KY', 'KZ', 'LA', 'LB', 'LC', 'LI', 'LK', 'LR', 'LS',
    'LT', 'LU', 'LV', 'LY', 'MA', 'MC', 'MD', 'ME', 'MF', 'MG', 'MH', 'MK',
    'ML', 'MM', 'MN', 'MO', 'MP', 'MQ', 'MR', 'MS', 'MT', 'MU', 'MV', 'MW',
    'MX', 'MY', 'MZ', 'NA', 'NC', 'NE', 'NF', 'NG', 'NI', 'NL', 'NO', 'NP',
    'NR', 'NU', 'NZ', 'OM', 'PA', 'PE', 'PF', 'PG', 'PH', 'PK', 'PL', 'PM',
    'PN', 'PR', 'PS', 'PT', 'PW', 'PY', 'QA', 'RE', 'RO', 'RS', 'RU', 'RW',
    'SA', 'SB', 'SC', 'SD', 'SE', 'SG', 'SH', 'SI', 'SJ', 'SK', 'SL', 'SM',
    'SN', 'SO', 'SR', 'SS', 'ST', 'SV', 'SX', 'SY', 'SZ', 'TC', 'TD', 'TF',
    'TG', 'TH', 'TJ', 'TK', 'TL', 'TM', 'TN', 'TO', 'TR', 'TT', 'TV', 'TW',
    'TZ', 'UA', 'UG', 'UM', 'US', 'UY', 'UZ', 'VA', 'VC', 'VE', 'VG', 'VI',
    'VN', 'VU', 'WF', 'WS', 'YE', 'YT', 'ZA', 'ZM', 'ZW',
})

MAX_BRAND_COUNT = 50
MAX_MARKET_COUNT = 60
MAX_CHANNEL_COUNT = len(ALLOWED_CHANNELS)
MAX_PRODUCT_COUNT = 200
MAX_CAMPAIGN_COUNT = 100
MAX_ROLLING_DAYS = 366
MAX_DATE_SPAN_DAYS = 732

_BRAND_RE = re.compile(r'^[a-z0-9][a-z0-9_-]{1,63}$')
_MARKET_RE = re.compile(r'^[A-Z]{2}$')
_PRODUCT_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_./:-]{1,119}$')
_CAMPAIGN_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.:-]{1,79}$')
_ISO_DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
_REAL_ASIN_RE = re.compile(r'\bB0[A-Z0-9]{8}\b', re.IGNORECASE)
_SENSITIVE_TOKEN_RE = re.compile(
    r'(?i)(?:'
    r'(?:^|[^a-z0-9])sk-[a-z0-9_-]{6,}'
    r'|\bakia[0-9a-z]{12,}\b'
    r'|\bghp_[a-z0-9]{10,}\b'
    r'|\bbearer\s+[a-z0-9._-]+'
    r')'
)


class OperatingScopeValidationError(ValueError):
    """Structured validation failure mapped to HTTP 422 INVALID_OPERATING_SCOPE."""

    http_status: int = 422
    error_code: str = 'INVALID_OPERATING_SCOPE'

    def __init__(self, field: str, reason_code: str, message: str) -> None:
        super().__init__(f'{field}: [{reason_code}] {message}')
        self.field = field
        self.reason_code = reason_code
        self.message = message

    def to_dict(self) -> dict[str, str]:
        return {
            'error': self.error_code,
            'field': self.field,
            'reason_code': self.reason_code,
            'message': self.message,
        }


@dataclass(frozen=True, slots=True)
class ScopePeriod:
    mode: Literal['unbounded', 'rolling_days', 'date_range']
    days: int | None = None
    start_date: str | None = None
    end_date: str | None = None


@dataclass(frozen=True, slots=True)
class OperatingScope:
    schema_version: Literal['1.0']
    brand: Literal['*'] | tuple[str, ...]
    market: Literal['*'] | tuple[str, ...]
    channel: Literal['*'] | tuple[str, ...]
    product: Literal['*'] | tuple[str, ...]
    period: ScopePeriod
    campaign: Literal['*', 'none'] | tuple[str, ...]


def _check_no_sensitive_token(field: str, token: str) -> None:
    if _SENSITIVE_TOKEN_RE.search(token):
        raise OperatingScopeValidationError(
            field,
            'SENSITIVE_TOKEN_DETECTED',
            f'Dimension {field} contains a secret-like credential pattern.',
        )


def _validate_brand(value: Any) -> Literal['*'] | tuple[str, ...]:
    if value == '*':
        return '*'
    if not isinstance(value, list):
        raise OperatingScopeValidationError(
            'brand',
            'INVALID_TYPE',
            'brand must be "*" or a non-empty list of lowercase brand identifiers.',
        )
    if not (1 <= len(value) <= MAX_BRAND_COUNT):
        raise OperatingScopeValidationError(
            'brand',
            'CARDINALITY_OUT_OF_RANGE',
            f'brand list must contain between 1 and {MAX_BRAND_COUNT} items.',
        )
    seen: set[str] = set()
    items: list[str] = []
    for item in value:
        if not isinstance(item, str) or not _BRAND_RE.fullmatch(item):
            raise OperatingScopeValidationError(
                'brand',
                'INVALID_BRAND_TOKEN',
                'Each brand identifier must match ^[a-z0-9][a-z0-9_-]{1,63}$.',
            )
        _check_no_sensitive_token('brand', item)
        if item in seen:
            raise OperatingScopeValidationError(
                'brand',
                'DUPLICATE_ITEMS',
                f'Duplicate brand identifier "{item}" is not allowed.',
            )
        seen.add(item)
        items.append(item)
    items.sort()
    return tuple(items)


def _validate_market(value: Any) -> Literal['*'] | tuple[str, ...]:
    if value == '*':
        return '*'
    if not isinstance(value, list):
        raise OperatingScopeValidationError(
            'market',
            'INVALID_TYPE',
            'market must be "*" or a non-empty list of ISO-3166-1 alpha-2 codes.',
        )
    if not (1 <= len(value) <= MAX_MARKET_COUNT):
        raise OperatingScopeValidationError(
            'market',
            'CARDINALITY_OUT_OF_RANGE',
            f'market list must contain between 1 and {MAX_MARKET_COUNT} items.',
        )
    seen: set[str] = set()
    items: list[str] = []
    for item in value:
        if (
            not isinstance(item, str)
            or not _MARKET_RE.fullmatch(item)
            or item not in ISO_3166_ALPHA2_MARKETS
        ):
            raise OperatingScopeValidationError(
                'market',
                'INVALID_MARKET_CODE',
                'Each market must be a valid uppercase ISO-3166-1 alpha-2 code.',
            )
        if item in seen:
            raise OperatingScopeValidationError(
                'market',
                'DUPLICATE_ITEMS',
                f'Duplicate market code "{item}" is not allowed.',
            )
        seen.add(item)
        items.append(item)
    items.sort()
    return tuple(items)


def _validate_channel(value: Any) -> Literal['*'] | tuple[str, ...]:
    if value == '*':
        return '*'
    if not isinstance(value, list):
        raise OperatingScopeValidationError(
            'channel',
            'INVALID_TYPE',
            'channel must be "*" or a non-empty list of supported channel names.',
        )
    if not (1 <= len(value) <= MAX_CHANNEL_COUNT):
        raise OperatingScopeValidationError(
            'channel',
            'CARDINALITY_OUT_OF_RANGE',
            f'channel list must contain between 1 and {MAX_CHANNEL_COUNT} items.',
        )
    seen: set[str] = set()
    items: list[str] = []
    for item in value:
        if not isinstance(item, str) or item not in _ALLOWED_CHANNEL_SET:
            raise OperatingScopeValidationError(
                'channel',
                'UNSUPPORTED_CHANNEL',
                'Each channel must belong to ALLOWED_CHANNELS.',
            )
        if item in seen:
            raise OperatingScopeValidationError(
                'channel',
                'DUPLICATE_ITEMS',
                f'Duplicate channel "{item}" is not allowed.',
            )
        seen.add(item)
        items.append(item)
    items.sort()
    return tuple(items)


def _validate_product(
    value: Any, *, forbid_real_asin: bool
) -> Literal['*'] | tuple[str, ...]:
    if value == '*':
        return '*'
    if not isinstance(value, list):
        raise OperatingScopeValidationError(
            'product',
            'INVALID_TYPE',
            'product must be "*" or a non-empty list of product references.',
        )
    if not (1 <= len(value) <= MAX_PRODUCT_COUNT):
        raise OperatingScopeValidationError(
            'product',
            'CARDINALITY_OUT_OF_RANGE',
            f'product list must contain between 1 and {MAX_PRODUCT_COUNT} items.',
        )
    seen: set[str] = set()
    items: list[str] = []
    for raw_item in value:
        if not isinstance(raw_item, str):
            raise OperatingScopeValidationError(
                'product',
                'INVALID_PRODUCT_TOKEN',
                'Each product reference must be a string.',
            )
        item = raw_item.strip()
        if not _PRODUCT_RE.fullmatch(item) or '..' in item:
            raise OperatingScopeValidationError(
                'product',
                'INVALID_PRODUCT_TOKEN',
                'Each product reference must match ^[A-Za-z0-9][A-Za-z0-9_./:-]{1,119}$ without "..".',
            )
        _check_no_sensitive_token('product', item)
        if forbid_real_asin and _REAL_ASIN_RE.search(item):
            raise OperatingScopeValidationError(
                'product',
                'REAL_ASIN_FORBIDDEN',
                'Real marketplace B0-prefixed ASIN values are forbidden in sanitized or synthetic scope.',
            )
        if item in seen:
            raise OperatingScopeValidationError(
                'product',
                'DUPLICATE_ITEMS',
                f'Duplicate product reference "{item}" is not allowed.',
            )
        seen.add(item)
        items.append(item)
    items.sort()
    return tuple(items)


def _parse_iso_date(raw_value: Any, sub_field: str) -> date:
    if not isinstance(raw_value, str) or not _ISO_DATE_RE.fullmatch(raw_value):
        raise OperatingScopeValidationError(
            'period',
            'INVALID_PERIOD_DATE',
            f'{sub_field} must be an ISO calendar date string formatted as YYYY-MM-DD.',
        )
    try:
        return date.fromisoformat(raw_value)
    except ValueError as exc:
        raise OperatingScopeValidationError(
            'period',
            'INVALID_PERIOD_DATE',
            f'{sub_field} is not a valid calendar date.',
        ) from exc


def _validate_period(value: Any) -> ScopePeriod:
    if not isinstance(value, dict):
        raise OperatingScopeValidationError(
            'period',
            'INVALID_TYPE',
            'period must be an object specifying mode and mode-specific fields.',
        )
    extra_keys = set(value.keys()) - _ALLOWED_PERIOD_KEYS
    if extra_keys:
        raise OperatingScopeValidationError(
            'period',
            'UNKNOWN_PERIOD_KEY',
            f'Unsupported period field(s): {", ".join(sorted(extra_keys))}.',
        )
    mode = value.get('mode')
    if not isinstance(mode, str) or mode not in PERIOD_MODES:
        raise OperatingScopeValidationError(
            'period',
            'INVALID_PERIOD_MODE',
            'period.mode must be one of "unbounded", "rolling_days", or "date_range".',
        )
    if mode == 'unbounded':
        if set(value.keys()) != {'mode'}:
            raise OperatingScopeValidationError(
                'period',
                'FORBIDDEN_PERIOD_PARAMETERS',
                'unbounded period must not specify days, start_date, or end_date.',
            )
        return ScopePeriod(mode='unbounded')

    if mode == 'rolling_days':
        if set(value.keys()) != {'mode', 'days'}:
            raise OperatingScopeValidationError(
                'period',
                'INVALID_ROLLING_DAYS_PARAMETERS',
                'rolling_days period requires only mode and days.',
            )
        days = value.get('days')
        if isinstance(days, bool) or not isinstance(days, int) or not (1 <= days <= MAX_ROLLING_DAYS):
            raise OperatingScopeValidationError(
                'period',
                'ROLLING_DAYS_OUT_OF_RANGE',
                f'period.days must be an integer between 1 and {MAX_ROLLING_DAYS}.',
            )
        return ScopePeriod(mode='rolling_days', days=days)

    # mode == 'date_range'
    if set(value.keys()) != {'mode', 'start_date', 'end_date'}:
        raise OperatingScopeValidationError(
            'period',
            'INVALID_DATE_RANGE_PARAMETERS',
            'date_range period requires only mode, start_date, and end_date.',
        )
    start_str = value['start_date']
    end_str = value['end_date']
    start_dt = _parse_iso_date(start_str, 'start_date')
    end_dt = _parse_iso_date(end_str, 'end_date')
    if start_dt > end_dt:
        raise OperatingScopeValidationError(
            'period',
            'INVERTED_DATE_RANGE',
            'period.start_date must be less than or equal to period.end_date.',
        )
    if (end_dt - start_dt).days > MAX_DATE_SPAN_DAYS:
        raise OperatingScopeValidationError(
            'period',
            'DATE_RANGE_SPAN_EXCEEDED',
            f'period date span must not exceed {MAX_DATE_SPAN_DAYS} days.',
        )
    return ScopePeriod(mode='date_range', start_date=start_str, end_date=end_str)


def _validate_campaign(value: Any) -> Literal['*', 'none'] | tuple[str, ...]:
    if value == '*':
        return '*'
    if value == 'none':
        return 'none'
    if not isinstance(value, list):
        raise OperatingScopeValidationError(
            'campaign',
            'INVALID_TYPE',
            'campaign must be "*", "none", or a non-empty list of campaign identifiers.',
        )
    if not (1 <= len(value) <= MAX_CAMPAIGN_COUNT):
        raise OperatingScopeValidationError(
            'campaign',
            'CARDINALITY_OUT_OF_RANGE',
            f'campaign list must contain between 1 and {MAX_CAMPAIGN_COUNT} items.',
        )
    seen: set[str] = set()
    items: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise OperatingScopeValidationError(
                'campaign',
                'INVALID_CAMPAIGN_TOKEN',
                'Each campaign identifier must be a string.',
            )
        if item in ('*', 'none'):
            raise OperatingScopeValidationError(
                'campaign',
                'RESERVED_CAMPAIGN_SENTINEL_IN_LIST',
                'Wildcard "*" and "none" cannot be mixed inside a campaign list.',
            )
        if not _CAMPAIGN_RE.fullmatch(item):
            raise OperatingScopeValidationError(
                'campaign',
                'INVALID_CAMPAIGN_TOKEN',
                'Each campaign identifier must match ^[A-Za-z0-9][A-Za-z0-9_.:-]{1,79}$.',
            )
        _check_no_sensitive_token('campaign', item)
        if item in seen:
            raise OperatingScopeValidationError(
                'campaign',
                'DUPLICATE_ITEMS',
                f'Duplicate campaign identifier "{item}" is not allowed.',
            )
        seen.add(item)
        items.append(item)
    items.sort()
    return tuple(items)


def validate_operating_scope(
    raw: dict[str, Any], *, forbid_real_asin: bool = False
) -> OperatingScope:
    """Validate and normalize a raw 6-dimension operating scope dictionary."""
    if not isinstance(raw, dict):
        raise OperatingScopeValidationError(
            'root',
            'INVALID_CONTAINER_TYPE',
            'Operating scope payload must be a JSON object.',
        )
    raw_keys = set(raw.keys())
    if raw_keys != REQUIRED_TOP_LEVEL_KEYS:
        unknown = sorted(raw_keys - REQUIRED_TOP_LEVEL_KEYS)
        missing = sorted(REQUIRED_TOP_LEVEL_KEYS - raw_keys)
        target_field = unknown[0] if unknown else missing[0]
        detail_parts: list[str] = []
        if missing:
            detail_parts.append(f'missing: {", ".join(missing)}')
        if unknown:
            detail_parts.append(f'unknown: {", ".join(unknown)}')
        raise OperatingScopeValidationError(
            target_field,
            'UNKNOWN_OR_MISSING_DIMENSION',
            f'Operating scope keys mismatch ({"; ".join(detail_parts)}).',
        )

    schema_version = raw.get('schema_version')
    if not isinstance(schema_version, str) or schema_version != SCHEMA_VERSION:
        raise OperatingScopeValidationError(
            'schema_version',
            'UNSUPPORTED_SCHEMA_VERSION',
            f'schema_version must equal "{SCHEMA_VERSION}".',
        )

    return OperatingScope(
        schema_version='1.0',
        brand=_validate_brand(raw['brand']),
        market=_validate_market(raw['market']),
        channel=_validate_channel(raw['channel']),
        product=_validate_product(raw['product'], forbid_real_asin=forbid_real_asin),
        period=_validate_period(raw['period']),
        campaign=_validate_campaign(raw['campaign']),
    )


def _serialize_set_dim(
    value: Literal['*', 'none'] | tuple[str, ...]
) -> str | list[str]:
    if isinstance(value, tuple):
        return list(value)
    return value


def serialize_operating_scope(scope: OperatingScope) -> dict[str, Any]:
    """Convert an OperatingScope back into a canonical JSON-serializable dict."""
    period_dict: dict[str, Any] = {'mode': scope.period.mode}
    if scope.period.days is not None:
        period_dict['days'] = scope.period.days
    if scope.period.start_date is not None:
        period_dict['start_date'] = scope.period.start_date
    if scope.period.end_date is not None:
        period_dict['end_date'] = scope.period.end_date

    return {
        'schema_version': scope.schema_version,
        'brand': _serialize_set_dim(scope.brand),
        'market': _serialize_set_dim(scope.market),
        'channel': _serialize_set_dim(scope.channel),
        'product': _serialize_set_dim(scope.product),
        'period': period_dict,
        'campaign': _serialize_set_dim(scope.campaign),
    }


def canonical_scope_json(scope: OperatingScope) -> str:
    """Produce deterministic compact JSON for hashing and signature verification."""
    return json.dumps(
        serialize_operating_scope(scope),
        sort_keys=True,
        separators=(',', ':'),
        ensure_ascii=False,
    )


def canonical_scope_hash(scope: OperatingScope) -> str:
    """Compute 64-char lowercase hexadecimal SHA-256 digest of a validated scope."""
    return hashlib.sha256(canonical_scope_json(scope).encode('utf-8')).hexdigest()


def _set_dim_is_subscope(
    requested: Literal['*'] | tuple[str, ...],
    granted: Literal['*'] | tuple[str, ...],
) -> bool:
    if granted == '*':
        return True
    if requested == '*':
        return False
    return set(requested).issubset(set(granted))


def _campaign_is_subscope(
    requested: Literal['*', 'none'] | tuple[str, ...],
    granted: Literal['*', 'none'] | tuple[str, ...],
) -> bool:
    if granted == '*':
        return True
    if requested == '*':
        return False
    if requested == 'none':
        return granted == 'none'
    if granted == 'none':
        return False
    return set(requested).issubset(set(granted))


def _period_is_subscope(requested: ScopePeriod, granted: ScopePeriod) -> bool:
    if granted.mode == 'unbounded':
        return True
    if requested.mode == 'unbounded':
        return False
    if requested.mode == 'rolling_days' and granted.mode == 'rolling_days':
        assert requested.days is not None and granted.days is not None
        return requested.days <= granted.days
    if requested.mode == 'date_range' and granted.mode == 'date_range':
        assert (
            requested.start_date is not None
            and requested.end_date is not None
            and granted.start_date is not None
            and granted.end_date is not None
        )
        return (
            granted.start_date <= requested.start_date
            and requested.end_date <= granted.end_date
        )
    return False


def _dimension_is_subscope(
    dimension: str,
    requested: OperatingScope,
    granted: OperatingScope,
) -> bool:
    if dimension in ('brand', 'market', 'channel', 'product'):
        return _set_dim_is_subscope(
            getattr(requested, dimension),
            getattr(granted, dimension),
        )
    if dimension == 'campaign':
        return _campaign_is_subscope(requested.campaign, granted.campaign)
    if dimension == 'period':
        return _period_is_subscope(requested.period, granted.period)
    raise KeyError(f'Unknown dimension: {dimension}')


def is_subscope(requested: OperatingScope, granted: OperatingScope) -> bool:
    """Return True iff every dimension of requested is contained within granted."""
    return all(
        _dimension_is_subscope(dim, requested, granted)
        for dim in DIMENSION_NAMES
    )


def diff_operating_scope(
    previous: OperatingScope,
    target: OperatingScope,
) -> dict[str, Any]:
    """Compare target scope against previous scope to detect privilege expansion."""
    expanded: list[str] = []
    narrowed: list[str] = []
    for dim in DIMENSION_NAMES:
        if getattr(previous, dim) == getattr(target, dim):
            continue
        if not _dimension_is_subscope(dim, target, previous):
            expanded.append(dim)
        if not _dimension_is_subscope(dim, previous, target):
            narrowed.append(dim)
    return {
        'expanded_dimensions': expanded,
        'narrowed_dimensions': narrowed,
        'is_expansion': bool(expanded),
    }
