// Permission catalogue helpers for the Admin console (Spec 0015, ADR 0033 / 0035): the four groups the tables show,
// which permissions a role can never take, and the effective value of a role default with a personal adjustment.
import type { Adjustments, ConfigurableRole, Permission } from "../../api/types";

export type PermGroup = "view" | "work" | "upload" | "manage";

export const VIEW_PERMISSIONS: Permission[] = ["view_overview", "view_findings", "view_scan_runs", "view_reports"];

export const PERM_GROUPS: Array<[PermGroup, Permission[]]> = [
  ["view", VIEW_PERMISSIONS],
  ["work", ["download_remediation_package", "set_priority", "set_application_sla"]],
  ["upload", ["upload_scan_results", "void_manual_upload"]],
  ["manage", ["replay", "decide_security_gate", "maintain_application", "maintain_owners", "manage_access"]],
];

/** ``locked``: Dashboard Admin only (manage_access); ``noOwner``: never granted to Application Owner. */
export function lockOf(permission: Permission, locked: Record<ConfigurableRole, Permission[]>): "locked" | "noOwner" | null {
  if (locked.admin.includes(permission)) return "locked";
  if (locked.application_owner.includes(permission)) return "noOwner";
  return null;
}

export function effective(defaults: Permission[], adjustments: Adjustments, role: ConfigurableRole, permission: Permission): boolean {
  const adjusted = adjustments[role]?.[permission];
  return adjusted ?? defaults.includes(permission);
}

/** Adjustments as a stable string, to tell whether a draft differs from what is saved. */
export function adjustmentKey(adjustments: Adjustments): string {
  const out: Record<string, string[]> = {};
  for (const role of ["admin", "application_owner"] as const) {
    const items = Object.entries(adjustments[role] ?? {})
      .map(([p, v]) => `${p}:${String(v)}`)
      .sort();
    if (items.length) out[role] = items;
  }
  return JSON.stringify(out);
}
