import { useEffect, useState, type ReactNode } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";

import { useMe } from "../api/hooks";
import { useAuth } from "../auth/context";
import { useAccess } from "../lib/access";
import { ROLE_LABEL } from "../lib/vocab";

type NavIconName = "overview" | "runs" | "findings" | "applications" | "reports" | "system";

const NAV: Array<{ to: string; label: string; end?: boolean; icon: NavIconName; adminOnly?: boolean }> = [
  { to: "/", label: "Overview", end: true, icon: "overview" },
  { to: "/scan-runs", label: "Scan Runs", icon: "runs" },
  { to: "/findings", label: "Findings", icon: "findings" },
  { to: "/applications", label: "Applications", icon: "applications" },
  { to: "/reports", label: "Reports & Audit", icon: "reports" },
  { to: "/system", label: "System", icon: "system", adminOnly: true },
];

function NavIcon({ name }: { name: NavIconName }) {
  const paths: Record<NavIconName, ReactNode> = {
    overview: (
      <>
        <rect x="3" y="3" width="7" height="7" rx="1" />
        <rect x="14" y="3" width="7" height="7" rx="1" />
        <rect x="3" y="14" width="7" height="7" rx="1" />
        <rect x="14" y="14" width="7" height="7" rx="1" />
      </>
    ),
    runs: (
      <>
        <path d="M12 3a9 9 0 1 0 9 9" />
        <path d="M12 7v5l3 2" />
        <path d="M17 3h4v4" />
        <path d="m21 3-4 4" />
      </>
    ),
    findings: (
      <>
        <path d="M12 3 3.8 6.5v5.2c0 4.4 3.5 7.7 8.2 9.3 4.7-1.6 8.2-4.9 8.2-9.3V6.5L12 3Z" />
        <path d="M12 8v5" />
        <path d="M12 17h.01" />
      </>
    ),
    applications: (
      <>
        <rect x="3" y="5" width="18" height="16" rx="2" />
        <path d="M8 5V3h8v2" />
        <path d="M3 11h18" />
        <path d="M9 15h6" />
      </>
    ),
    reports: (
      <>
        <path d="M5 3h10l4 4v14H5Z" />
        <path d="M15 3v5h5" />
        <path d="M9 13h6" />
        <path d="M9 17h6" />
      </>
    ),
    system: (
      <>
        <circle cx="12" cy="12" r="3" />
        <path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1" />
      </>
    ),
  };

  return (
    <svg className="nav-icon" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
      {paths[name]}
    </svg>
  );
}

function roleSummary(globalRole: string, appRoles: Record<string, string[]>): string {
  if (globalRole && globalRole !== "none") return ROLE_LABEL[globalRole] ?? globalRole;
  const roles = new Set(Object.values(appRoles).flat());
  if (roles.has("app_owner")) return "Application Owner";
  if (roles.has("assignee")) return "Assignee";
  if (roles.has("auditor")) return "Auditor (scoped)";
  return "No role assigned";
}

function BrandMark() {
  return (
    <span className="brand__mark" aria-hidden="true">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        <path d="M12 3 4.5 6.2v5.2c0 4.1 3 7.4 7.5 9.1 4.5-1.7 7.5-5 7.5-9.1V6.2L12 3Z" />
        <path d="m9.2 12 1.8 1.8 3.9-4.1" />
      </svg>
    </span>
  );
}

function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("");
}

function TopBar({ navOpen, onToggleNav }: { navOpen: boolean; onToggleNav: () => void }) {
  const { config, persona, setPersona, signOut } = useAuth();
  const me = useMe();
  const env = config.environment.toLowerCase();

  return (
    <header className="topbar">
      <button
        type="button"
        className="mobile-menu"
        aria-label={navOpen ? "Close navigation" : "Open navigation"}
        aria-controls="workspace-navigation"
        aria-expanded={navOpen}
        onClick={onToggleNav}
      >
        <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
          <path d="M4 7h16M4 12h16M4 17h16" />
        </svg>
      </button>
      <Link to="/" className="brand" aria-label="Security Scan Control Center — Overview">
        <BrandMark />
        <span className="brand__copy">
          <span className="brand__name">Security Scan Control Center</span>
        </span>
      </Link>
      <div className="topbar__context">
        {env !== "production" && (
          <span className={`env-badge env-badge--${env}`} title={`Environment: ${config.environment}`}>
            <span className="env-badge__dot" aria-hidden="true" />
            {config.environment}
          </span>
        )}
      </div>
      <div className="topbar__right">
        {me.data && (
          <div className="user-chip">
            <span className="user-chip__avatar" aria-hidden="true">{initials(me.data.name)}</span>
            <span className="user-chip__copy">
              <span className="user-chip__name">{me.data.name}</span>
              <span className="user-chip__role">{roleSummary(me.data.global_role, me.data.app_roles)}</span>
            </span>
          </div>
        )}
        {config.auth_mode === "dev" ? (
          <label className="persona-control">
            <span className="visually-hidden">Dev persona</span>
            <select
              className="persona-select"
              value={persona ?? ""}
              onChange={(event) => setPersona(event.target.value)}
              title="Dev-only persona switcher (not available in UAT/Production)"
            >
              {config.dev_personas.map((item) => (
                <option key={item.key} value={item.key}>{item.name} — {item.description}</option>
              ))}
            </select>
          </label>
        ) : config.auth_mode === "entra" ? (
          <button type="button" className="btn btn--sm" onClick={signOut}>Sign out</button>
        ) : null}
      </div>
    </header>
  );
}

function SideNavigation({ open, onNavigate, onClose }: { open: boolean; onNavigate: () => void; onClose: () => void }) {
  const { isAdmin } = useAccess();
  return (
    <>
    <aside id="workspace-navigation" className={`sidebar${open ? " open" : ""}`} aria-label="Workspace navigation">
      <div className="sidebar__label">Workspace</div>
      <nav className="topnav" aria-label="Primary">
        {NAV.filter((item) => !item.adminOnly || isAdmin).map((item) => (
          <NavLink key={item.to} to={item.to} end={item.end} title={item.label} onClick={onNavigate} className={({ isActive }) => (isActive ? "active" : undefined)}>
            <NavIcon name={item.icon} />
            <span className="nav-title">{item.label}</span>
          </NavLink>
        ))}
      </nav>
    </aside>
    <button type="button" className={`nav-scrim${open ? " visible" : ""}`} aria-label="Close navigation" onClick={onClose} />
    </>
  );
}

export function Layout() {
  const [navOpen, setNavOpen] = useState(false);
  const location = useLocation();

  useEffect(() => setNavOpen(false), [location.pathname]);
  useEffect(() => {
    if (!navOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setNavOpen(false);
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [navOpen]);

  return (
    <div className="app-shell">
      <a href="#main" className="skip-link">Skip to content</a>
      <TopBar navOpen={navOpen} onToggleNav={() => setNavOpen((value) => !value)} />
      <SideNavigation open={navOpen} onNavigate={() => setNavOpen(false)} onClose={() => setNavOpen(false)} />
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
  eyebrow,
}: {
  title: ReactNode;
  crumbs?: Crumb[];
  subtitle?: ReactNode;
  actions?: ReactNode;
  badges?: ReactNode;
  eyebrow?: ReactNode;
}) {
  return (
    <header className="page-header">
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
        <div className="page-header__copy">
          {eyebrow && <div className="page-eyebrow">{eyebrow}</div>}
          <div className="row-wrap">
            <h1 className="page-title">{title}</h1>
            {badges}
          </div>
          {subtitle && <div className="page-sub">{subtitle}</div>}
        </div>
        {actions && <div className="page-actions">{actions}</div>}
      </div>
    </header>
  );
}
