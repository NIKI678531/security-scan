// Permission × Application checks mirrored from /api/me (Spec 0015). The server decides; these only hide controls.
import type { Me, Permission, Role } from "../api/types";

/** Holds ``permission`` on ``appId`` - or, without an Application, on at least one. */
export function can(me: Me, permission: Permission, appId?: string): boolean {
  const scope = me.permissions[permission];
  if (!scope) return false;
  if (appId === undefined) return scope.all || scope.application_ids.length > 0;
  return scope.all || scope.application_ids.includes(appId);
}

export function holds(me: Me, role: Role): boolean {
  return me.roles.some((r) => r.role === role);
}

/** The highest role held (shown under the signed-in name). */
export function primaryRole(me: Me): Role | null {
  const order: Role[] = ["dashboard_admin", "admin", "application_owner"];
  return order.find((r) => holds(me, r)) ?? null;
}
