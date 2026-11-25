// Application shell (prototype .shell): sidebar with brand, navigation from the view permissions (Spec 0015),
// language switch, Admin console link (Dashboard Admin / Admin only), signed-in user; topbar + drawer below 1024px.
import { useEffect, useState } from "react";
import { Link, Outlet, useLocation } from "react-router-dom";

import type { PageKey } from "../api/types";
import csopLogo from "../assets/csop-logo.png";
import csopMark from "../assets/csop-mark.png";
import { useAuth, useMeRequired } from "../auth/context";
import { useI18n, type Lang } from "../i18n";
import { pageHref } from "../lib/filters";
import { roleKey } from "../lib/labels";
import { primaryRole } from "../lib/permissions";
import { Icon } from "./Icon";
import { ChangePasswordModal } from "./ChangePasswordModal";
import { TipLayer } from "./Overlays";
import { Avatar } from "./ui";

const COLLAPSE_KEY = "sscc-sidebar-collapsed";

function readCollapsed(): boolean {
  try {
    return window.localStorage.getItem(COLLAPSE_KEY) === "1";
  } catch {
    return false;
  }
}

export function LangSeg() {
  const { t, lang, setLang } = useI18n();
  const options: Array<{ value: Lang; label: string }> = [
    { value: "zh-CN", label: "中文" },
    { value: "en", label: "EN" },
  ];
  return (
    <div className="seg seg--lang" role="group" aria-label={t("ctx.lang")}>
      {options.map((o) => (
        <button key={o.value} className="seg__btn" type="button" lang={o.value} aria-pressed={lang === o.value} onClick={() => setLang(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

function currentPage(pathname: string): PageKey | "gateway" | null {
  if (pathname === "/") return "overview";
  if (pathname.startsWith("/findings") || pathname.startsWith("/applications")) return "findings";
  if (pathname.startsWith("/reports")) return "reports";
  if (pathname.startsWith("/gateway")) return "gateway";
  return null;
}

export function Shell() {
  const { t } = useI18n();
  const me = useMeRequired();
  const { config, signOut } = useAuth();
  const [changingPassword, setChangingPassword] = useState(false);
  const location = useLocation();
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const [menu, setMenu] = useState(false);
  const [wide, setWide] = useState(() => window.innerWidth > 1024);

  useEffect(() => {
    const onResize = () => setWide(window.innerWidth > 1024);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);
  useEffect(() => setMenu(false), [location.pathname]);
  useEffect(() => {
    const page = currentPage(location.pathname);
    document.title = `SSCC — ${page === "gateway" ? t("gw.title") : page ? t(`page.${page}`) : t("nf.title")}`;
  }, [location.pathname, t]);

  const isCollapsed = collapsed && wide;
  const active = currentPage(location.pathname);
  const role = primaryRole(me);
  const toggleCollapse = () => {
    const next = !collapsed;
    setCollapsed(next);
    try {
      window.localStorage.setItem(COLLAPSE_KEY, next ? "1" : "0");
    } catch {
      // storage unavailable
    }
  };
  const home = me.home ?? "overview";

  // ADR 0028: the CSOP lockup heads the sidebar with the workspace name under it; the collapsed rail keeps only the emblem.
  const brand = (
    <Link className="brand" to={pageHref(home)} aria-label={t("brand.sub")}>
      <img className="brand__logo" src={csopLogo} alt="" width={600} height={119} />
      <img className="brand__emblem" src={csopMark} alt="" width={120} height={120} />
      <span className="brand__name">{t("brand.sub")}</span>
    </Link>
  );
  const collapseLabel = t(isCollapsed ? "sidebar.expand" : "sidebar.collapse");

  return (
    <>
      <a className="skip-link" href="#main">
        {t("skip")}
      </a>
      <div className={`shell${isCollapsed ? " is-collapsed" : ""}`}>
        <header className="topbar">
          <button className="icon-btn" type="button" aria-controls="sidebar" aria-expanded={menu} aria-label={t(menu ? "menu.close" : "menu.open")} onClick={() => setMenu((m) => !m)}>
            <Icon name="menu" />
          </button>
          {brand}
          <span className="topbar__spacer" />
        </header>
        <aside className={`sidebar${menu ? " is-open" : ""}`} id="sidebar" aria-label="SSCC">
          <div className="sidebar__brandrow">
            {brand}
            <button className="sidebar-collapse" type="button" aria-controls="sidebar" aria-expanded={!isCollapsed} aria-label={collapseLabel} data-tip={collapseLabel} onClick={toggleCollapse}>
              <Icon name="chevron" />
            </button>
          </div>
          <nav className="nav" aria-label={t("menu.open")}>
            {me.pages.map((p) => (
              <Link key={p} className="nav__item" to={pageHref(p)} aria-label={t(`nav.${p}`)} data-tip={isCollapsed ? t(`nav.${p}`) : undefined} aria-current={active === p ? "page" : undefined}>
                <Icon name={p} />
                <span>{t(`nav.${p}`)}</span>
              </Link>
            ))}
          </nav>
          <div className="sidebar__foot">
            <section className="context">
              <div className="context__row">
                <span className="context__label">{t("ctx.lang")}</span>
                <LangSeg />
              </div>
            </section>
            {me.admin_console.length ? (
              <Link className="gateway-link" to="/gateway" aria-label={t("gateway.open")} data-tip={isCollapsed ? t("gateway.open") : undefined} aria-current={active === "gateway" ? "page" : undefined}>
                <Icon name="lock" />
                <span>{t("gateway.open")}</span>
              </Link>
            ) : null}
            <div className="whoami">
              <Avatar name={me.name} />
              <span className="whoami__text">
                <strong>{me.name}</strong>
                <span>{me.email ?? (role ? t(`role.${roleKey(role)}`) : "")}</span>
              </span>
              {config?.mode === "password" ? (
                <button className="icon-btn" type="button" aria-label={t("pw.change")} data-tip={t("pw.change")} onClick={() => setChangingPassword(true)}>
                  <Icon name="key" />
                </button>
              ) : null}
              <button className="icon-btn" type="button" aria-label={t("auth.logout")} data-tip={t("auth.logout")} onClick={() => void signOut()}>
                <Icon name="logout" />
              </button>
            </div>
          </div>
        </aside>
        <button className={`scrim${menu ? " is-on" : ""}`} type="button" tabIndex={-1} aria-hidden="true" aria-label={t("menu.close")} onClick={() => setMenu(false)} />
        <main className="main" id="main" tabIndex={-1}>
          <Outlet />
        </main>
      </div>
      <TipLayer />
      {changingPassword && me.email ? <ChangePasswordModal email={me.email} onClose={() => setChangingPassword(false)} /> : null}
    </>
  );
}
