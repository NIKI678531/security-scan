import type { ReactNode } from "react";

import { ApiError } from "../api/client";

export function FullPageMessage({ title, detail, busy }: { title: string; detail?: string; busy?: boolean }) {
  return (
    <div className="full-page" role={busy ? "status" : "alert"} aria-live="polite">
      <div className="full-page__card stack">
        <div className="row" style={{ justifyContent: "center" }}>
          <span className="brand__mark" style={{ background: "var(--chrome)", color: "var(--chrome-ink)" }}>
            SSCC
          </span>
        </div>
        <div className="row" style={{ justifyContent: "center", gap: 10 }}>
          {busy && <span className="spinner" aria-hidden="true" />}
          <h1 style={{ fontSize: "var(--fs-lg)" }}>{title}</h1>
        </div>
        {detail && <p className="muted">{detail}</p>}
      </div>
    </div>
  );
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="empty" role="status">
      <svg width="28" height="28" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor">
        <rect x="3.5" y="5" width="17" height="14" rx="2" strokeWidth="1.4" />
        <path d="M3.5 9.5h17M8 13.5h8" strokeWidth="1.4" strokeLinecap="round" />
      </svg>
      <div className="empty__title">{title}</div>
      {children && <div>{children}</div>}
    </div>
  );
}

function errorCopy(error: unknown): { title: string; detail: string } {
  if (error instanceof ApiError) {
    switch (error.status) {
      case 401:
        return { title: "Your session has expired", detail: "Sign in again to continue." };
      case 403:
        return { title: "You do not have access", detail: error.detail || "This item is outside your scope." };
      case 404:
        return { title: "Not found", detail: "It may have been moved, or it is outside your scope." };
      default:
        return { title: "Something went wrong", detail: error.detail };
    }
  }
  return { title: "Something went wrong", detail: error instanceof Error ? error.message : "Unknown error" };
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { title, detail } = errorCopy(error);
  return (
    <div className="error-box" role="alert">
      <div className="error-box__title">{title}</div>
      <div>{detail}</div>
      {onRetry && (
        <button type="button" className="btn btn--sm" onClick={onRetry} style={{ marginTop: 6 }}>
          Try again
        </button>
      )}
    </div>
  );
}

export function InlineError({ error }: { error: unknown }) {
  if (!error) return null;
  const message =
    error instanceof ApiError
      ? error.isConflict
        ? "This finding changed since you opened it. The latest version has been loaded — review and try again."
        : error.detail
      : error instanceof Error
        ? error.message
        : String(error);
  return (
    <div className="alert alert--bad" role="alert">
      <span className="alert__icon" aria-hidden="true">
        !
      </span>
      <div>{message}</div>
    </div>
  );
}

export function TableSkeleton({ rows = 8, cols = 6 }: { rows?: number; cols?: number }) {
  return (
    <div role="status" aria-label="Loading" style={{ padding: "10px 12px" }}>
      {Array.from({ length: rows }, (_, r) => (
        <div key={r} style={{ display: "grid", gridTemplateColumns: `repeat(${cols}, 1fr)`, gap: 14, padding: "9px 0" }}>
          {Array.from({ length: cols }, (_, c) => (
            <span key={c} className="skeleton" style={{ width: `${55 + ((r * 7 + c * 13) % 40)}%` }} />
          ))}
        </div>
      ))}
    </div>
  );
}

export function BlockSkeleton({ height = 160 }: { height?: number }) {
  return (
    <div role="status" aria-label="Loading" style={{ padding: 12 }}>
      <span className="skeleton" style={{ height, borderRadius: 6 }} />
    </div>
  );
}
