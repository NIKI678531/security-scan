import { useMe } from "../api/hooks";
import type { MeOut } from "../api/types";

/** UI-only hints for hiding controls. The API enforces every permission server-side. */
export function accessFor(me: MeOut | undefined) {
  const isAdmin = me?.global_role === "security_admin";
  const isAuditor = me?.global_role === "auditor";
  return {
    isAdmin,
    isAuditor,
    hasCapability: (cap: string) => Boolean(me?.capabilities.includes(cap)),
  };
}

export function useAccess() {
  const me = useMe();
  return { me: me.data, ...accessFor(me.data) };
}
