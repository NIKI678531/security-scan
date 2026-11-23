// Password helpers (ADR 0029 D3 / D8, Spec 0013). The server is the authority on every rule; the client only
// mirrors the rules it can check without secrets (length, account name) so the form can answer at once.
import type { I18nValue } from "../i18n";

export const ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"; // no 0 O o 1 l I
export const GENERATED_LENGTH = 16;
/** Server default for ``SSCC_PASSWORD_MIN_LENGTH`` until ``/api/auth/config`` has loaded. */
export const DEFAULT_MIN_LENGTH = 12;
export const MAX_LENGTH = 128;
const ACCOUNT_PART_MIN = 4;

/** Rule codes returned by the API in ``{detail: "password_policy", rule}``. */
export type PasswordRule = "too_short" | "too_long" | "contains_account" | "same_as_current" | "common";

export const PASSWORD_RULES: readonly PasswordRule[] = ["too_short", "too_long", "contains_account", "same_as_current", "common"];

export function isPasswordRule(value: unknown): value is PasswordRule {
  return typeof value === "string" && (PASSWORD_RULES as readonly string[]).includes(value);
}

/** Uniform random characters from the unambiguous alphabet (rejection sampling, no modulo bias); never shorter
 * than the configured minimum. */
export function generatePassword(minLength = 0): string {
  const length = Math.max(GENERATED_LENGTH, minLength);
  const limit = 256 - (256 % ALPHABET.length);
  let out = "";
  while (out.length < length) {
    const bytes = new Uint8Array(length * 2);
    crypto.getRandomValues(bytes);
    for (const b of bytes) {
      if (b < limit && out.length < length) out += ALPHABET[b % ALPHABET.length];
    }
  }
  return out;
}

function accountParts(email: string): string[] {
  const local = (email.split("@")[0] ?? "").toLowerCase();
  return [local, ...local.split(/[._-]+/).filter((p) => p.length >= ACCOUNT_PART_MIN)].filter(Boolean);
}

/** The first rule the client can see broken, or null. ``same_as_current`` / ``common`` are server-only. */
export function clientRule(password: string, email: string, minLength: number): PasswordRule | null {
  if (password.length < minLength) return "too_short";
  if (password.length > MAX_LENGTH) return "too_long";
  const lowered = password.toLowerCase();
  if (email && accountParts(email).some((part) => lowered.includes(part))) return "contains_account";
  return null;
}

/** Text for a rule code (client check or the API's ``{detail: "password_policy", rule}``). */
export function ruleText(t: I18nValue["t"], rule: PasswordRule, minLength: number): string {
  return t(`pw.rule.${rule}`, { n: minLength });
}
