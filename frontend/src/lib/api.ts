export const API_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

const TOKEN_KEY = "dc_access_token";
const REFRESH_TOKEN_KEY = "dc_refresh_token";
const MERCHANT_KEY = "dc_active_merchant_id";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(REFRESH_TOKEN_KEY);
}

export function setToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
  }
  window.dispatchEvent(new Event("dc-auth-change"));
}

export function setSessionTokens(accessToken: string, refreshToken?: string | null): void {
  if (typeof window === "undefined") return;
  localStorage.setItem(TOKEN_KEY, accessToken);
  if (refreshToken) {
    localStorage.setItem(REFRESH_TOKEN_KEY, refreshToken);
  }
  window.dispatchEvent(new Event("dc-auth-change"));
}

export function clearSession(): void {
  if (typeof window === "undefined") return;
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(REFRESH_TOKEN_KEY);
  localStorage.removeItem(MERCHANT_KEY);
  window.dispatchEvent(new Event("dc-auth-change"));
}

export function getActiveMerchantId(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(MERCHANT_KEY);
}

export function setActiveMerchantId(id: string | null): void {
  if (typeof window === "undefined") return;
  if (id) {
    localStorage.setItem(MERCHANT_KEY, id);
  } else {
    localStorage.removeItem(MERCHANT_KEY);
  }
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

// Bloqueo single-flight para evitar múltiples llamadas simultáneas a /auth/refresh
let inflightRefresh: Promise<string | null> | null = null;

async function refreshAccessToken(): Promise<string | null> {
  if (inflightRefresh) return inflightRefresh;
  const rt = getRefreshToken();
  if (!rt) return null;

  inflightRefresh = (async () => {
    try {
      const res = await fetch(`${API_URL}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: rt }),
      });
      if (!res.ok) {
        clearSession();
        return null;
      }
      const data = (await res.json()) as { access_token?: string; refresh_token?: string };
      if (!data.access_token) {
        clearSession();
        return null;
      }
      setSessionTokens(data.access_token, data.refresh_token || rt);
      return data.access_token;
    } catch {
      return null;
    } finally {
      inflightRefresh = null;
    }
  })();

  return inflightRefresh;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit & { merchantId?: string | null; auth?: boolean } = {}
): Promise<T> {
  const { merchantId, auth = true, headers, ...rest } = options;

  const buildHeaders = (tokenOverride?: string | null): Record<string, string> => {
    const reqHeaders: Record<string, string> = {
      "Content-Type": "application/json",
      ...(headers as Record<string, string>),
    };
    if (auth) {
      const token = tokenOverride !== undefined ? tokenOverride : getToken();
      if (token) {
        reqHeaders["Authorization"] = `Bearer ${token}`;
      }
    }
    const mId = merchantId !== undefined ? merchantId : getActiveMerchantId();
    if (mId) {
      reqHeaders["X-Merchant-ID"] = mId;
    }
    return reqHeaders;
  };

  let res = await fetch(`${API_URL}${path}`, {
    ...rest,
    headers: buildHeaders(),
  });

  // Si expiró el access_token, intentamos renovarlo automáticamente una vez
  if (res.status === 401 && auth && !path.startsWith("/auth/refresh")) {
    const newAccessToken = await refreshAccessToken();
    if (newAccessToken) {
      res = await fetch(`${API_URL}${path}`, {
        ...rest,
        headers: buildHeaders(newAccessToken),
      });
    }
  }

  if (res.status === 204) {
    return undefined as T;
  }

  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const msg =
      (data && (typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail))) ||
      `Error HTTP ${res.status}`;
    throw new ApiError(msg, res.status);
  }

  return data as T;
}

export function formatARS(amount: string | number | null | undefined): string {
  if (amount === null || amount === undefined) return "Consultar";
  const num = typeof amount === "string" ? parseFloat(amount) : amount;
  if (Number.isNaN(num)) return "Consultar";
  return new Intl.NumberFormat("es-AR", {
    style: "currency",
    currency: "ARS",
    maximumFractionDigits: 0,
  }).format(num);
}
