import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import { safeHttpUrl } from "../lib/format";
import { sortDirection } from "../lib/url";

// ------------------------------------------------------------------ links

export function ExternalLink({ href, children, className }: { href: string | null | undefined; children: ReactNode; className?: string }) {
  const safe = safeHttpUrl(href);
  if (!safe) return <>{children}</>;
  return (
    <a href={safe} target="_blank" rel="noopener noreferrer" className={className}>
      {children}
      <svg width="10" height="10" viewBox="0 0 12 12" aria-hidden="true" style={{ marginLeft: 3, verticalAlign: "-1px" }}>
        <path d="M5 2H2v8h8V7M7 2h3v3M10 2L5.5 6.5" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
      </svg>
      <span className="visually-hidden"> (opens in a new tab)</span>
    </a>
  );
}

// ------------------------------------------------------------------ table helpers

export function SortHeader({
  label,
  sortKey,
  current,
  onSort,
  numeric,
  className,
}: {
  label: string;
  sortKey: string;
  current: string;
  onSort: (key: string) => void;
  numeric?: boolean;
  className?: string;
}) {
  const dir = sortDirection(current, sortKey);
  return (
    <th aria-sort={dir} className={`${numeric ? "num" : ""} ${className ?? ""}`.trim() || undefined}>
      <button type="button" className="sort-btn" data-dir={dir} onClick={() => onSort(sortKey)}>
        {label}
        <span className="arrow" aria-hidden="true">
          {dir === "descending" ? "▼" : dir === "ascending" ? "▲" : "↕"}
        </span>
      </button>
    </th>
  );
}

export function Pagination({
  page,
  pageSize,
  total,
  onPage,
  onPageSize,
}: {
  page: number;
  pageSize: number;
  total: number;
  onPage: (page: number) => void;
  onPageSize?: (size: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const to = Math.min(total, page * pageSize);
  return (
    <nav className="pagination" aria-label="Pagination">
      <span className="num">
        {from.toLocaleString()}–{to.toLocaleString()} of {total.toLocaleString()}
      </span>
      <span className="spacer" />
      {onPageSize && (
        <label className="row" style={{ gap: 6 }}>
          Rows
          <select className="select" value={pageSize} onChange={(e) => onPageSize(Number(e.target.value))}>
            {[25, 50, 100, 200].map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </label>
      )}
      <button type="button" className="btn btn--sm" onClick={() => onPage(page - 1)} disabled={page <= 1}>
        ‹ Prev
      </button>
      <span className="num">
        Page {page} / {pages}
      </span>
      <button type="button" className="btn btn--sm" onClick={() => onPage(page + 1)} disabled={page >= pages}>
        Next ›
      </button>
    </nav>
  );
}

// ------------------------------------------------------------------ popovers

function useDismiss(open: boolean, close: () => void) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onDown = (event: MouseEvent) => {
      if (ref.current && !ref.current.contains(event.target as Node)) close();
    };
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape") close();
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open, close]);
  return ref;
}

export interface Option {
  value: string;
  label: string;
  adornment?: ReactNode;
}

/** Multi-select filter button with a checkbox popover. */
export function MultiSelect({
  label,
  options,
  selected,
  onChange,
  align,
}: {
  label: string;
  options: Option[];
  selected: string[];
  onChange: (values: string[]) => void;
  align?: "right";
}) {
  const [open, setOpen] = useState(false);
  const ref = useDismiss(open, () => setOpen(false));
  const listId = useId();
  const summary =
    selected.length === 0
      ? null
      : selected.length === 1
        ? (options.find((o) => o.value === selected[0])?.label ?? selected[0])
        : `${selected.length} selected`;

  const toggle = (value: string) =>
    onChange(selected.includes(value) ? selected.filter((v) => v !== value) : [...selected, value]);

  return (
    <div className="popover-anchor" ref={ref}>
      <button
        type="button"
        className="btn filter-btn"
        aria-expanded={open}
        aria-controls={listId}
        aria-pressed={selected.length > 0}
        onClick={() => setOpen((v) => !v)}
      >
        <span>{label}</span>
        {summary && <span className="value">{summary}</span>}
        <span aria-hidden="true" style={{ fontSize: 9, opacity: 0.7 }}>
          ▾
        </span>
      </button>
      {open && (
        <div className={`popover${align === "right" ? " popover--right" : ""}`} id={listId} role="group" aria-label={label}>
          {options.map((option) => (
            <label key={option.value} className="option">
              <input type="checkbox" checked={selected.includes(option.value)} onChange={() => toggle(option.value)} />
              {option.adornment}
              <span>{option.label}</span>
            </label>
          ))}
          <div className="popover__footer">
            <button type="button" className="link-btn" onClick={() => onChange([])} style={{ fontSize: "var(--fs-xs)" }}>
              Clear
            </button>
            <button type="button" className="btn btn--sm" onClick={() => setOpen(false)}>
              Done
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

/** Small action menu (button + list of commands). */
export function Menu({
  label,
  items,
  align,
  buttonClass,
}: {
  label: ReactNode;
  items: Array<{ key: string; label: ReactNode; onSelect: () => void; disabled?: boolean; hint?: string }>;
  align?: "right";
  buttonClass?: string;
}) {
  const [open, setOpen] = useState(false);
  const ref = useDismiss(open, () => setOpen(false));
  const menuId = useId();
  return (
    <div className="popover-anchor" ref={ref}>
      <button
        type="button"
        className={buttonClass ?? "btn"}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={menuId}
        onClick={() => setOpen((v) => !v)}
      >
        {label}
        <span aria-hidden="true" style={{ fontSize: 9, opacity: 0.7 }}>
          ▾
        </span>
      </button>
      {open && (
        <div className={`popover${align === "right" ? " popover--right" : ""}`} role="menu" id={menuId}>
          {items.length === 0 && <div className="option muted">Nothing here yet</div>}
          {items.map((item) => (
            <button
              key={item.key}
              type="button"
              role="menuitem"
              className="option"
              disabled={item.disabled}
              title={item.hint}
              onClick={() => {
                setOpen(false);
                item.onSelect();
              }}
            >
              {item.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ tabs

export interface TabDef {
  key: string;
  label: string;
  count?: number;
}

export function Tabs({
  tabs,
  active,
  onChange,
  label,
  idPrefix,
}: {
  tabs: TabDef[];
  active: string;
  onChange: (key: string) => void;
  label: string;
  idPrefix: string;
}) {
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const index = tabs.findIndex((t) => t.key === active);
    let next = index;
    if (event.key === "ArrowRight") next = (index + 1) % tabs.length;
    else if (event.key === "ArrowLeft") next = (index - 1 + tabs.length) % tabs.length;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = tabs.length - 1;
    else return;
    event.preventDefault();
    const tab = tabs[next];
    if (tab) {
      onChange(tab.key);
      document.getElementById(`${idPrefix}-tab-${tab.key}`)?.focus();
    }
  };
  return (
    <div className="tabs" role="tablist" aria-label={label} onKeyDown={onKeyDown}>
      {tabs.map((tab) => (
        <button
          key={tab.key}
          id={`${idPrefix}-tab-${tab.key}`}
          type="button"
          role="tab"
          className="tab"
          aria-selected={tab.key === active}
          aria-controls={`${idPrefix}-panel-${tab.key}`}
          tabIndex={tab.key === active ? 0 : -1}
          onClick={() => onChange(tab.key)}
        >
          {tab.label}
          {tab.count !== undefined && <span className="n">{tab.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function TabPanel({ idPrefix, tabKey, active, children }: { idPrefix: string; tabKey: string; active: string; children: ReactNode }) {
  if (tabKey !== active) return null;
  return (
    <div role="tabpanel" id={`${idPrefix}-panel-${tabKey}`} aria-labelledby={`${idPrefix}-tab-${tabKey}`} tabIndex={0}>
      {children}
    </div>
  );
}

// ------------------------------------------------------------------ misc

export function SearchInput({
  value,
  onCommit,
  placeholder,
  label,
}: {
  value: string;
  onCommit: (value: string) => void;
  placeholder: string;
  label: string;
}) {
  const [draft, setDraft] = useState(value);
  useEffect(() => setDraft(value), [value]);
  useEffect(() => {
    if (draft === value) return;
    const handle = window.setTimeout(() => onCommit(draft.trim()), 350);
    return () => window.clearTimeout(handle);
  }, [draft, value, onCommit]);
  return (
    <div className="search">
      <svg width="13" height="13" viewBox="0 0 16 16" aria-hidden="true">
        <circle cx="7" cy="7" r="4.8" fill="none" stroke="currentColor" strokeWidth="1.6" />
        <path d="M10.6 10.6L14 14" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
      </svg>
      <input
        className="input"
        type="search"
        value={draft}
        placeholder={placeholder}
        aria-label={label}
        maxLength={200}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter") onCommit(draft.trim());
        }}
      />
      {draft && (
        <button
          type="button"
          className="search__clear"
          aria-label={`Clear ${label.toLowerCase()}`}
          onClick={() => {
            setDraft("");
            onCommit("");
          }}
        >
          <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true">
            <path d="m4 4 8 8M12 4l-8 8" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
          </svg>
        </button>
      )}
    </div>
  );
}

export function Field({
  label,
  hint,
  required,
  children,
  htmlFor,
}: {
  label: string;
  hint?: ReactNode;
  required?: boolean;
  children: ReactNode;
  htmlFor?: string;
}) {
  return (
    <div className="field">
      <label htmlFor={htmlFor} className={required ? "req" : undefined}>
        {label}
      </label>
      {children}
      {hint && <div className="field__hint">{hint}</div>}
    </div>
  );
}
