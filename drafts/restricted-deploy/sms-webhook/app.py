"""Logto custom-SMS webhook -> Tencent Cloud SMS.

Logto posts a verification request to this endpoint; we map Logto's request type to a
Tencent template and forward one SendSms call. Delivery outcomes are appended to
requests.jsonl as non-identifying receipts only: the phone number, the verification code
and the raw Logto body never reach the log (identity contract section 8, G3 gate 5).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import time
import urllib.request
from collections import OrderedDict
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REGION = os.environ.get("SMSREGION", "ap-guangzhou")
HOST = "sms.tencentcloudapi.com"
VERSION = "2021-01-11"
SDK_APP_ID = os.environ["SMS_SDKAPPID"]
SIGN = os.environ["SMS_SIGN_CONTENT"]
SECRET_ID = os.environ["TENCENTCLOUD_SECRET_ID"]
SECRET_KEY = os.environ["TENCENTCLOUD_SECRET_KEY"]
LOG = os.environ.get("WEBHOOK_LOG", "/app/requests.jsonl")

# Unsalted hashes of phone numbers are reversible by enumeration, so a recipient
# pseudonym is only emitted when the operator supplies a private salt.
PHONE_HASH_SALT = os.environ.get("SMS_PHONE_HASH_SALT", "")
# Logto's http-sms connector already sends an Authorization header; set both sides
# together or leave this empty, otherwise every real send starts failing with 401.
SHARED_SECRET = os.environ.get("WEBHOOK_SHARED_SECRET", "")

TEMPLATES = {
    "Register": os.environ["SMSTEMPLATEREGISTER"],
    "SignIn": os.environ["SMSTEMPLATESIGNIN"],
    "ForgotPassword": os.environ["SMSTEMPLATEFORGOT"],
}
GENERIC = os.environ["SMSTEMPLATEGENERIC"]

ALLOWED_ENTRY_KEYS = ("at", "type", "recipient", "body_keys", "template", "result")
_DIGIT_RUN = re.compile(r"\d{4,}")
_CONTROL_CHAR = re.compile(r"[\x00-\x08\x0a-\x1f\x7f]")
_FORMAT_SEP = re.compile(r"[ \t()\-]")
_MAINLAND_E164 = re.compile(r"\+861[3-9][0-9]{9}")
_MAINLAND_BARE_86 = re.compile(r"861[3-9][0-9]{9}")
_INTL_PLUS = re.compile(r"\+[1-9][0-9]+")
_INTL_IDD = re.compile(r"00[1-9][0-9]+")
NON_MAINLAND_SMS_MESSAGE = (
    "当前短信通道仅支持中国大陆 +86 手机号，海外用户请使用邮箱验证码注册或登录。"
)


def normalize_mainland_sms_phone(raw_phone: str) -> tuple[str | None, str | None]:
    """Validate and normalize a mainland China +86 mobile number; fail closed otherwise."""
    if not isinstance(raw_phone, str) or not raw_phone or _CONTROL_CHAR.search(raw_phone):
        return None, "InvalidPhoneNumber"
    cleaned = _FORMAT_SEP.sub("", raw_phone.strip())
    if not cleaned:
        return None, "InvalidPhoneNumber"
    if _MAINLAND_E164.fullmatch(cleaned):
        return cleaned, None
    if _MAINLAND_BARE_86.fullmatch(cleaned):
        return "+" + cleaned, None
    if cleaned.startswith("+86"):
        return None, "InvalidPhoneNumber"
    if _INTL_PLUS.fullmatch(cleaned) or _INTL_IDD.fullmatch(cleaned):
        return None, "UnsupportedCountryCode"
    return None, "InvalidPhoneNumber"


def _hmac(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode(), hashlib.sha256).digest()


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _digits(phone: str) -> str:
    digits = "".join(ch for ch in str(phone) if ch.isdigit())
    # Logto sends "+8613800001111" or "8613800001111"; strip mainland prefix for stable correlation.
    if len(digits) == 13 and digits.startswith("86"):
        digits = digits[2:]
    return digits


def recipient_ref(phone: str) -> str:
    """Correlatable recipient pseudonym, or a constant when no salt is configured."""
    if not PHONE_HASH_SALT:
        return "redacted"
    digest = hmac.new(PHONE_HASH_SALT.encode(), _digits(phone).encode(), hashlib.sha256).hexdigest()
    return "hmac:" + digest[:16]


def safe_text(value: object, limit: int = 160) -> str:
    """Free-form error text with any long digit run (codes, phone numbers) removed."""
    return _DIGIT_RUN.sub("<redacted>", str(value))[:limit]


def _keep(text: str, *secrets: str) -> str:
    """Keep an operator-facing id only when it does not carry the phone number or code."""
    haystack = _digits(text)
    for value in secrets:
        needle = _digits(value)
        if len(needle) >= 6 and needle in haystack:
            return "<redacted>"
    return text[:64]


def receipt(outcome: dict, phone: str = "", code: str = "") -> dict:
    """Keep the delivery verdict, drop the phone number Tencent echoes back."""
    status = (outcome.get("SendStatusSet") or [{}])[0]
    return {
        "code": str(status.get("Code") or "Unknown"),
        "message": safe_text(status.get("Message") or "", 64),
        "serial": _keep(str(status.get("SerialNo") or ""), phone, code),
        "fee": status.get("Fee"),
    }


def send_sms(phone: str, code: str, logto_type: str) -> dict:
    e164_phone, err_code = normalize_mainland_sms_phone(phone)
    if e164_phone is None:
        raise ValueError(f"Rejected SMS phone number: {err_code}")
    template = TEMPLATES.get(logto_type, GENERIC)
    payload = json.dumps({
        "PhoneNumberSet": [e164_phone],
        "SmsSdkAppId": SDK_APP_ID,
        "SignName": SIGN,
        "TemplateId": template,
        "TemplateParamSet": [code],
    })
    ts = int(time.time())
    date = datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d")
    headers = "content-type;host;x-tc-action"
    canonical_headers = (
        "content-type:application/json; charset=utf-8\n"
        f"host:{HOST}\n"
        "x-tc-action:sendsms\n"
    )
    canonical_request = f"POST\n/\n\n{canonical_headers}\n{headers}\n{_sha256(payload)}"
    scope = f"{date}/sms/tc3_request"
    string_to_sign = f"TC3-HMAC-SHA256\n{ts}\n{scope}\n{_sha256(canonical_request)}"
    key = _hmac(_hmac(_hmac(("TC3" + SECRET_KEY).encode(), date), "sms"), "tc3_request")
    signature = hmac.new(key, string_to_sign.encode(), hashlib.sha256).hexdigest()
    request = urllib.request.Request(
        f"https://{HOST}",
        data=payload.encode(),
        method="POST",
        headers={
            "content-type": "application/json; charset=utf-8",
            "host": HOST,
            "x-tc-action": "SendSms",
            "x-tc-region": REGION,
            "x-tc-timestamp": str(ts),
            "x-tc-version": VERSION,
            "authorization": (
                f"TC3-HMAC-SHA256 Credential={SECRET_ID}/{scope}, "
                f"SignedHeaders={headers}, Signature={signature}"
            ),
        },
    )
    with urllib.request.urlopen(request, timeout=8) as response:
        return json.loads(response.read().decode())["Response"]


def record(entry: dict) -> None:
    allowed = {key: entry[key] for key in ALLOWED_ENTRY_KEYS if key in entry}
    directory = os.path.dirname(LOG)
    if directory:
        os.makedirs(directory, exist_ok=True)
    descriptor = os.open(LOG, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(descriptor, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(allowed, ensure_ascii=False) + "\n")
    # os.open applies the umask; chmod guarantees an already-existing 0644 file is closed.
    os.chmod(LOG, 0o600)


MAX_BODY_BYTES = 65536
MAX_RECENT = 4096
SMS_WEBHOOK_REQUIRE_SECRET = os.environ.get("SMS_WEBHOOK_REQUIRE_SECRET", "1").strip().lower() not in ("0", "false", "no")
_RECENT: "OrderedDict[str, float]" = OrderedDict()
DEDUPE_SECONDS = 30


def _fresh(phone: str) -> bool:
    key = recipient_ref(phone) if PHONE_HASH_SALT else _digits(phone)
    now = time.time()
    # Drop expired entries by TTL and evict least-recently-used beyond MAX_RECENT.
    expired = [stale for stale, stamp in _RECENT.items() if now - stamp >= DEDUPE_SECONDS * 4]
    for stale in expired:
        _RECENT.pop(stale, None)
    last = _RECENT.get(key)
    if last is not None and now - last < DEDUPE_SECONDS:
        _RECENT.move_to_end(key)
        return False
    _RECENT[key] = now
    _RECENT.move_to_end(key)
    while len(_RECENT) > MAX_RECENT:
        _RECENT.popitem(last=False)
    return True


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802 - stdlib naming
        if not self._authorized():
            self._reply(401, {"ok": False, "code": "Unauthorized"})
            return
        try:
            length = int(self.headers.get("content-length") or 0)
        except (TypeError, ValueError):
            self._reply(400, {"ok": False, "code": "BadRequest"})
            return
        if length < 0:
            self._reply(400, {"ok": False, "code": "BadRequest"})
            return
        if length > MAX_BODY_BYTES:
            self._reply(413, {"ok": False, "code": "RequestEntityTooLarge"})
            return
        raw = self.rfile.read(length).decode("utf-8", "replace") if length else ""
        try:
            body = json.loads(raw) if raw else {}
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._reply(400, {"ok": False, "code": "BadRequest"})
            return
        if not isinstance(body, dict):
            self._reply(400, {"ok": False, "code": "BadRequest"})
            return
        raw_phone = body.get("to") if body.get("to") not in (None, "") else body.get("phone")
        phone = raw_phone if isinstance(raw_phone, str) else ""
        phone_present = raw_phone not in (None, "")
        payload_obj = body.get("payload") if isinstance(body.get("payload"), dict) else {}
        code = str(payload_obj.get("code") or body.get("code") or "")
        kind = str(body.get("type") or "")

        entry = {
            "at": datetime.now(timezone.utc).isoformat(),
            "type": kind,
            "recipient": recipient_ref(phone),
            "body_keys": sorted(str(key)[:32] for key in body)[:8],
        }
        if not phone_present or not code:
            # Not every Logto call carries a code; acknowledge so a probe can inspect it.
            entry["result"] = {"skipped": "missing phone or code"}
            record(entry)
            self._reply(200, {"ok": True, "skipped": True})
            return
        e164_phone, err_code = normalize_mainland_sms_phone(raw_phone)
        if e164_phone is None:
            entry["result"] = {"rejected": err_code}
            record(entry)
            self._reply(400, {
                "ok": False,
                "code": err_code,
                "message": NON_MAINLAND_SMS_MESSAGE,
            })
            return
        if not _fresh(e164_phone):
            entry["result"] = {"skipped": "dedupe-30s"}
            record(entry)
            self._reply(429, {"ok": False, "code": "RateLimited", "message": "验证码 30 秒内只能发送一次，请稍后重试"})
            return
        try:
            outcome = send_sms(e164_phone, code, kind)
        except Exception as error:  # noqa: BLE001 - surface every failure to Logto and the log
            entry["result"] = {"error": error.__class__.__name__, "detail": safe_text(error)}
            record(entry)
            self._reply(500, {"ok": False, "error": safe_text(error, 80)})
            return
        entry["template"] = TEMPLATES.get(kind, GENERIC)
        entry["result"] = receipt(outcome, e164_phone, code)
        record(entry)
        status = entry["result"]["code"]
        if status == "Ok":
            self._reply(200, {"ok": True, "code": status})
        elif status.startswith("LimitExceeded"):
            self._reply(429, {"ok": False, "code": status, "message": "发送过于频繁，请稍后重试"})
        else:
            self._reply(500, {"ok": False, "code": status})

    def _authorized(self) -> bool:
        supplied = self.headers.get("authorization") or self.headers.get("Authorization") or ""
        if SMS_WEBHOOK_REQUIRE_SECRET and not SHARED_SECRET:
            return False
        if not SHARED_SECRET:
            return True
        return hmac.compare_digest(str(supplied), SHARED_SECRET)

    def _reply(self, status: int, payload: dict) -> None:
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):  # noqa: A002 - stdlib signature; requests.jsonl is the record
        return


if __name__ == "__main__":
    if SMS_WEBHOOK_REQUIRE_SECRET and not SHARED_SECRET:
        raise SystemExit("WEBHOOK_SHARED_SECRET required")
    ThreadingHTTPServer(("0.0.0.0", 3210), Handler).serve_forever()
