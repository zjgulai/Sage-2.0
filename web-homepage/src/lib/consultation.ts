export interface ConsultationPayload {
  company: string;
  phone: string;
  email: string;
  question: string;
}

const E164_PHONE_RE = /^\+[1-9][0-9]{7,14}$/;
const CN_MOBILE_RE = /^1[3-9]\d{9}$/;
const CN_PREFIXED_MOBILE_RE = /^861[3-9]\d{9}$/;

export function normalizeConsultationPhone(raw: string): string | null {
  const cleaned = raw.trim().replace(/[\s()\u3000-]+/g, "");
  if (!cleaned) return null;

  let candidate = cleaned;
  if (CN_MOBILE_RE.test(cleaned)) {
    candidate = `+86${cleaned}`;
  } else if (CN_PREFIXED_MOBILE_RE.test(cleaned)) {
    candidate = `+${cleaned}`;
  }

  return E164_PHONE_RE.test(candidate) ? candidate : null;
}

export function createConsultationIdempotencyKey(): string {
  const ts = Date.now();
  let hex = "";
  if (typeof crypto !== "undefined" && typeof crypto.getRandomValues === "function") {
    const bytes = new Uint8Array(8);
    crypto.getRandomValues(bytes);
    hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  } else {
    hex = Array.from({ length: 16 }, () => Math.floor(Math.random() * 16).toString(16)).join("");
  }
  return `consult_${ts}_${hex}`;
}
