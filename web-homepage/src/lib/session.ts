export interface AuthSessionUser {
  id: string;
  display_name?: string | null;
  masked_identifier?: string | null;
  avatar_url?: string | null;
}

export interface AuthSessionState {
  authenticated: boolean;
  user: AuthSessionUser | null;
  csrf_token?: string;
}

export async function fetchAuthSession(
  signal?: AbortSignal,
): Promise<AuthSessionState | null> {
  try {
    const response = await fetch("/api/auth/session", {
      credentials: "same-origin",
      cache: "no-store",
      headers: { Accept: "application/json" },
      signal,
    });
    if (!response.ok) return null;
    const contentType = response.headers.get("content-type") ?? "";
    if (!contentType.includes("application/json")) return null;
    const data = (await response.json()) as Partial<AuthSessionState>;
    if (typeof data.authenticated !== "boolean") return null;
    if (data.authenticated && !data.user?.id) return null;
    return {
      authenticated: data.authenticated,
      user: data.authenticated ? (data.user ?? null) : null,
      csrf_token: typeof data.csrf_token === "string" ? data.csrf_token : undefined,
    };
  } catch {
    return null;
  }
}

export interface LogoutResult {
  logoutUrl: string | null;
}

export async function logoutAuthSession(csrfToken?: string): Promise<LogoutResult> {
  let token = csrfToken?.trim() ?? "";
  if (!token) {
    const latest = await fetchAuthSession();
    token = latest?.csrf_token?.trim() ?? "";
  }
  if (!token) {
    throw new Error("CSRF_UNAVAILABLE");
  }

  const response = await fetch("/api/auth/logout", {
    method: "POST",
    credentials: "same-origin",
    cache: "no-store",
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
      "X-CSRFToken": token,
    },
    body: "{}",
  });

  let payload: { ok?: unknown; logout_url?: unknown } | null = null;
  try {
    payload = (await response.json()) as { ok?: unknown; logout_url?: unknown };
  } catch {
    payload = null;
  }

  if (!response.ok || payload?.ok !== true) {
    throw new Error("LOGOUT_UNCONFIRMED");
  }

  let logoutUrl: string | null = null;
  if (typeof payload.logout_url === "string" && payload.logout_url.trim()) {
    try {
      const parsed = new URL(payload.logout_url);
      if (parsed.protocol === "https:") {
        logoutUrl = parsed.href;
      }
    } catch {
      logoutUrl = null;
    }
  }

  return { logoutUrl };
}
