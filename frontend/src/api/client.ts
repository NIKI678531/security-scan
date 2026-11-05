// Thin fetch wrapper. Secured modes may add a dev persona header or Entra bearer token.

export type QueryValue = string | number | boolean | null | undefined | Array<string | number>;
export type QueryParams = Record<string, QueryValue>;

type HeaderProvider = () => Promise<Record<string, string>>;

let headerProvider: HeaderProvider = async () => ({});
let unauthorizedHandler: (() => void) | null = null;

export function setAuthHeaderProvider(provider: HeaderProvider): void {
  headerProvider = provider;
}

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }

  get isConflict(): boolean {
    return this.status === 409;
  }
}

export function toQueryString(params: QueryParams | undefined): string {
  if (!params) return "";
  const search = new URLSearchParams();
  for (const [key, raw] of Object.entries(params)) {
    if (raw === undefined || raw === null || raw === "") continue;
    if (Array.isArray(raw)) {
      if (raw.length === 0) continue;
      search.set(key, raw.join(","));
    } else {
      search.set(key, String(raw));
    }
  }
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

interface ValidationIssue {
  loc?: Array<string | number>;
  msg?: string;
}

export function describeDetail(body: unknown, fallback: string): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail
        .map((issue: ValidationIssue) => {
          const field = (issue.loc ?? []).filter((part) => part !== "body").join(".");
          return field ? `${field}: ${issue.msg ?? "invalid"}` : (issue.msg ?? "invalid");
        })
        .join("; ");
    }
  }
  return fallback;
}

async function request(path: string, init: RequestInit = {}, auth = true): Promise<Response> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (auth) {
    const extra = await headerProvider();
    for (const [name, value] of Object.entries(extra)) headers.set(name, value);
  }
  const response = await fetch(path, { ...init, headers, credentials: "same-origin" });
  if (!response.ok) {
    let body: unknown = null;
    try {
      body = await response.json();
    } catch {
      body = null;
    }
    const fallback = `${response.status} ${response.statusText || "Request failed"}`;
    if (response.status === 401 && unauthorizedHandler) unauthorizedHandler();
    throw new ApiError(response.status, describeDetail(body, fallback));
  }
  return response;
}

export async function apiGet<T>(path: string, params?: QueryParams, auth = true): Promise<T> {
  const response = await request(`${path}${toQueryString(params)}`, { method: "GET" }, auth);
  return (await response.json()) as T;
}

async function sendJson<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await request(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const apiPost = <T>(path: string, body?: unknown) => sendJson<T>("POST", path, body);
export const apiPatch = <T>(path: string, body?: unknown) => sendJson<T>("PATCH", path, body);
export const apiPut = <T>(path: string, body?: unknown) => sendJson<T>("PUT", path, body);
export const apiDelete = <T = void>(path: string) => sendJson<T>("DELETE", path);

function filenameFrom(disposition: string | null, fallback: string): string {
  if (!disposition) return fallback;
  const star = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
  if (star?.[1]) return decodeURIComponent(star[1]);
  const plain = /filename="?([^";]+)"?/i.exec(disposition);
  return plain?.[1] ?? fallback;
}

/** Download an export through fetch (so the auth header is sent), then hand the blob to the browser. */
export async function apiDownload(path: string, params: QueryParams, fallbackName: string): Promise<string> {
  const response = await request(`${path}${toQueryString(params)}`, { method: "GET" });
  const blob = await response.blob();
  const name = filenameFrom(response.headers.get("Content-Disposition"), fallbackName);
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = name;
  anchor.rel = "noopener";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
  return name;
}
