import type { ReactNode } from "react";
import { Link, NavLink, Outlet } from "react-router-dom";

import { useMe } from "../api/hooks";
import { useAuth } from "../auth/context";
import { ROLE_LABEL } from "../lib/vocab";

const NAV = [
  { to: "/", label: "Overview", end: true },
  { to: "/scan-runs", label: "Scan Runs" },
  { to: "/findings", label: "Findings" },
  { to: "/applications", label: "Applications" },
  { to: "/reports", label: "Reports & Audit" },
];

function roleSummary(globalRole: string, appRoles: Record<string, string[]>): string {
  if (globalRole && globalRole !== "none") return ROLE_LABEL[globalRole] ?? globalRole;
  const roles = new Set(Object.values(appRoles).flat());
  if (roles.has("app_owner")) return "Application Owner";
  if (roles.has("assignee")) return "Assignee";
  if (roles.has("auditor")) return "Auditor (scoped)";
  return "No role assigned";
}

function TopBar() {
  const { config, persona, setPersona, signOut } = useAuth();
  const me = useMe();
  const env = config.environment.toLowerCase();

  return (
    <header className="topbar">
      <Link to="/" className="brand" aria-label="Security Scan Control Center — Overview">
        <span className="brand__mark" aria-hidden="true">
          SSCC
        </span>
        <span className="brand__name">Security Scan Control Center</span>
      </Link>
      <nav className="topnav" aria-label="Primary">
        {NAV.map((item) => (
          <NavLink key={item.to} to={item.to} end={item.end} className={({ isActive }) => (isActive ? "active" : undefined)}>
            {item.label}
          </NavLink>
        ))}
      </nav>
      <div className="topbar__right">
        {env !== "production" && (
          <span className={`env-badge env-badge--${env}`} title={`Environment: ${config.environment}`}>
            {config.environment}
          </span>
        )}
        {me.data && (
          <div className="user-chip">
            <span className="user-chip__name">{me.data.name}</span>
            <span className="user-chip__role">{roleSummary(me.data.global_role, me.data.app_roles)}</span>
          </div>
        )}
        {config.auth_mode === "dev" ? (
          <label>
            <span className="visually-hidden">Dev persona</span>
            <select
              className="persona-select"
              value={persona ?? ""}
              onChange={(e) => setPersona(e.target.value)}
              title="Dev-only persona switcher (not available in UAT/Production)"
            >
              {config.dev_personas.map((p) => (
                <option key={p.key} value={p.key}>
                  {p.name} — {p.description}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <button type="button" className="btn btn--sm btn--chrome" onClick={signOut}>
            Sign out
          </button>
        )}
      </div>
    </header>
  );
}

export function Layout() {
  return (
    <div className="app-shell">
      <a href="#main" className="skip-link">
        Skip to content
      </a>
      <TopBar />
      <main id="main" className="main" tabIndex={-1}>
        <Outlet />
      </main>
    </div>
  );
}

export interface Crumb {
  label: string;
  to?: string;
}

export function PageHeader({
  title,
  crumbs,
  subtitle,
  actions,
  badges,
}: {
  title: ReactNode;
  crumbs?: Crumb[];
  subtitle?: ReactNode;
  actions?: ReactNode;
  badges?: ReactNode;
}) {
  return (
    <div className="page-header">
      {crumbs && crumbs.length > 0 && (
        <nav className="crumbs" aria-label="Breadcrumb">
          <ol>
            {crumbs.map((crumb, index) => (
              <li key={`${crumb.label}-${index}`}>
                {crumb.to && index < crumbs.length - 1 ? (
                  <Link to={crumb.to}>{crumb.label}</Link>
                ) : (
                  <span aria-current={index === crumbs.length - 1 ? "page" : undefined}>{crumb.label}</span>
                )}
              </li>
            ))}
          </ol>
        </nav>
      )}
      <div className="page-header__row">
        <div className="stack-sm" style={{ flex: 1, minWidth: 0 }}>
          <div className="row-wrap">
            <h1 className="page-title">{title}</h1>
            {badges}
          </div>
          {subtitle && <div className="page-sub">{subtitle}</div>}
        </div>
        {actions && <div className="row-wrap">{actions}</div>}
      </div>
    </div>
  );
}
