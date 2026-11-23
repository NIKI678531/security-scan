// CSOP company accounts (ADR 0026 D2): shared by the sign-in card and the Auth Gateway.
import type { MessageKey } from "../i18n";

/** Message for the API's account error codes (``domain_not_allowed`` · ``account_required`` · ``invalid_format``). */
export function accountErrorKey(detail: string): MessageKey {
  return detail === "domain_not_allowed" ? "auth.e.domain" : detail === "account_required" ? "auth.e.account" : "auth.e.format";
}
