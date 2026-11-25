// Thin fetch wrapper. Every request carries the UI language (narrative text) and, for state-changing calls, the
// same-origin request header the API requires. Errors keep the API's code (string or {code, ...} detail).
import { activeLang } from "../i18n";

export type QueryValue = string | number | boolean | null | undefined | Array<string | number>;
export type QueryParams = Record<string, QueryValue>;

type HeaderProvider = () => Record<string, string>;

let headerProvider: HeaderProvider = () => ({});
let unauthorizedHandler: ((detail: string) => void) | null = null;

export function setHeaderProvider(provider: HeaderProvider): void {
  headerProvider = provider;
}

export function setUnauthorizedHandler(handler: ((detail: string) => void) | null): void {
  unauthorizedHandler = handler;
}

export type Json = string | number | boolean | null | Json[] | { [key: string]: Json };
export type JsonObject = { [key: string]: Json };

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;
  readonly body: JsonObject | null;

  constructor(status: number, detail: string, body: JsonObject | null) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
    this.body = body;
  }
}

/** Repeatable parameters (``application_id=a&application_id=b``) for arrays. */
export function toQueryString(params: QueryParams | undefined): string {
  if (!params) return "";
  const search = new URLSearchParams();
  for (const [key, raw] of Object.entries(params)) {
    if (raw === undefined || raw === null || raw === "") continue;
    if (Array.isArray(raw)) raw.forEach((v) => search.append(key, String(v)));
    else search.set(key, String(raw));
  }
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

function isObject(value: Json): value is JsonObject {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function issueText(issue: Json): string {
  if (!isObject(issue)) return "invalid";
  const loc = Array.isArray(issue.loc) ? issue.loc.filter((part) => part !== "body").join(".") : "";
  const msg = typeof issue.msg === "string" ? issue.msg : "invalid";
  return loc ? `${loc}: ${msg}` : msg;
}

export function describeDetail(body: Json, fallback: string): string {
  if (isObject(body) && "detail" in body) {
    const detail = body.detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) return detail.map(issueText).join("; ");
    if (isObject(detail) && typeof detail.code === "string") return detail.code;
  }
  return fallback;
}

/** Extra fields of a structured error detail (e.g. owners_full: application_name, owners). */
export function detailFields(error: ApiError): JsonObject {
  const detail = error.body?.detail;
  return detail !== undefined && detail !== null && isObject(detail) ? detail : {};
}

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  headers.set("Accept-Language", activeLang());
  headers.set("X-SSCC-Request", "1");
  for (const [name, value] of Object.entries(headerProvider())) headers.set(name, value);
  const response = await fetch(path, { ...init, headers, credentials: "same-origin" });
  if (!response.ok) {
    let body: Json = null;
    try {
      body = (await response.json()) as Json;
    } catch {
      body = null;
    }
    const detail = describeDetail(body, `${response.status} ${response.statusText || "Request failed"}`);
    // A wrong password (sign-in or "change password") is a 401 too, but the session is untouched.
    if (response.status === 401 && detail !== "invalid_credentials" && unauthorizedHandler) unauthorizedHandler(detail);
    throw new ApiError(response.status, detail, isObject(body) ? body : null);
  }
  return response;
}

export async function apiGet<T>(path: string, params?: QueryParams): Promise<T> {
  const response = await request(`${path}${toQueryString(params)}`, { method: "GET" });
  return (await response.json()) as T;
}

async function sendJson<T>(method: string, path: string, body?: object): Promise<T> {
  const response = await request(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const apiPost = <T>(path: string, body?: object) => sendJson<T>("POST", path, body);

/** Multipart upload (manual scan results, Spec 0016); the browser sets the boundary header. */
export async function apiPostForm<T>(path: string, form: FormData): Promise<T> {
  const response = await request(path, { method: "POST", body: form });
  return (await response.json()) as T;
}
export const apiPatch = <T>(path: string, body?: object) => sendJson<T>("PATCH", path, body);
export const apiPut = <T>(path: string, body?: object) => sendJson<T>("PUT", path, body);

function filenameFrom(disposition: string | null, fallback: string): string {
  if (!disposition) return fallback;
  const star = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
  if (star?.[1]) return decodeURIComponent(star[1]);
  const plain = /filename="?([^";]+)"?/i.exec(disposition);
  return plain?.[1] ?? fallback;
}

/** Download through fetch (so the session and headers are sent), then hand the blob to the browser. */
export async function apiDownload(path: string, params: QueryParams | undefined, fallbackName: string): Promise<string> {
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
