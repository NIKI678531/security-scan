import { Fragment, useState } from "react";
import { Link } from "react-router-dom";

import { apiDownload } from "../api/client";
import { useApplications, useAuditEvents, useExceptions, useReports } from "../api/hooks";
import type { ExceptionOut } from "../api/types";
import { Pagination, TabPanel, Tabs } from "../components/Controls";
import { PageHeader } from "../components/Layout";
import { EmptyState, ErrorState, TableSkeleton } from "../components/States";
import { useToast } from "../components/toastContext";
import { fmtDate, fmtDateTime } from "../lib/format";
import { useUrlFilters } from "../lib/url";
import { EXCEPTION_LABEL, humanize } from "../lib/vocab";
import { DecisionDialog } from "./finding/DecisionDialog";

const TABS = ["reports", "approvals", "audit"] as const;

export default function ReportsPage() {
  const f = useUrlFilters();
  const tab = (TABS as readonly string[]).includes(f.get("tab")) ? f.get("tab") : "reports";
  const pending = useExceptions({ status: "pending" });

  return (
    <div className="page">
      <PageHeader
        title="Reports & Audit"
        subtitle="Management reporting, exception approvals and the append-only audit trail."
        badges={<span className="watermark-note" title="Every export is watermarked and audited">Internal Confidential</span>}
      />
      <section className="card">
        <Tabs
          idPrefix="reports"
          label="Reports and audit sections"
          active={tab}
          onChange={(key) => f.replaceAll(`tab=${key}`)}
          tabs={[
            { key: "reports", label: "Reports" },
            { key: "approvals", label: "Approvals", count: pending.data?.length },
            { key: "audit", label: "Audit log" },
          ]}
        />
        <TabPanel idPrefix="reports" tabKey="reports" active={tab}>
          <ReportsTab />
        </TabPanel>
        <TabPanel idPrefix="reports" tabKey="approvals" active={tab}>
          <ApprovalsTab />
        </TabPanel>
        <TabPanel idPrefix="reports" tabKey="audit" active={tab}>
          <AuditTab />
        </TabPanel>
      </section>
    </div>
  );
}

function ReportsTab() {
  const reports = useReports();
  const apps = useApplications();
  const toast = useToast();
  const [appId, setAppId] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [busy, setBusy] = useState<string | null>(null);

  const download = async (key: string, format: string) => {
    const id = `${key}.${format}`;
    setBusy(id);
    try {
      const name = await apiDownload(
        `/api/reports/${encodeURIComponent(key)}`,
        { format, application_id: appId || undefined, date_from: from || undefined, date_to: to || undefined },
        `sscc-${key}.${format}`,
      );
      toast(`Downloaded ${name}`);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Export failed", "bad");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="card__body stack">
      <div className="toolbar" style={{ border: 0, padding: 0 }} role="group" aria-label="Report scope">
        <select className="select" aria-label="Application" value={appId} onChange={(e) => setAppId(e.target.value)}>
          <option value="">All applications in my scope</option>
          {(apps.data ?? []).map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
        <label className="row" style={{ gap: 6 }}>
          <span className="muted" style={{ fontSize: "var(--fs-xs)" }}>
            From
          </span>
          <input type="date" className="input" value={from} max={to || undefined} onChange={(e) => setFrom(e.target.value)} />
        </label>
        <label className="row" style={{ gap: 6 }}>
          <span className="muted" style={{ fontSize: "var(--fs-xs)" }}>
            To
          </span>
          <input type="date" className="input" value={to} min={from || undefined} onChange={(e) => setTo(e.target.value)} />
        </label>
        <span className="spacer" />
        <span className="muted" style={{ fontSize: "var(--fs-xs)" }}>
          Exports include generator, time (HKT), filters and data coverage. Sensitive code is excluded. Every export is audited.
        </span>
      </div>
      {reports.isPending ? (
        <TableSkeleton rows={3} cols={3} />
      ) : reports.isError ? (
        <ErrorState error={reports.error} onRetry={() => void reports.refetch()} />
      ) : reports.data.length === 0 ? (
        <EmptyState title="No reports available to your role" />
      ) : (
        <div className="grid grid-3">
          {reports.data.map((r) => (
            <article key={r.key} className="report-card">
              <div className="report-card__title">{r.title}</div>
              <p className="muted" style={{ fontSize: "var(--fs-sm)", flex: 1 }}>
                {r.description}
              </p>
              <div className="row">
                {r.formats.map((format) => (
                  <button
                    key={format}
                    type="button"
                    className="btn btn--sm"
                    disabled={busy !== null}
                    onClick={() => void download(r.key, format)}
                    aria-label={`Download ${r.title} as ${format.toUpperCase()}`}
                  >
                    {busy === `${r.key}.${format}` ? <span className="spinner" style={{ width: 11, height: 11 }} aria-hidden="true" /> : "↓"}{" "}
                    {format.toUpperCase()}
                  </button>
                ))}
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}

function ApprovalsTab() {
  const apps = useApplications();
  const [appId, setAppId] = useState("");
  const exceptions = useExceptions({ status: "pending", application_id: appId || undefined });
  const [deciding, setDeciding] = useState<ExceptionOut | null>(null);

  return (
    <div>
      <div className="row" style={{ padding: "8px 12px", borderBottom: "1px solid var(--hairline)" }}>
        <select className="select" aria-label="Application" value={appId} onChange={(e) => setAppId(e.target.value)}>
          <option value="">All applications</option>
          {(apps.data ?? []).map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
        <span className="muted" style={{ fontSize: "var(--fs-xs)" }}>
          False positive: Security/IT approval. Risk accepted: Application Owner and Security/IT. Each decision is a separate, confirmed form.
        </span>
      </div>
      {exceptions.isPending ? (
        <TableSkeleton rows={4} cols={6} />
      ) : exceptions.isError ? (
        <ErrorState error={exceptions.error} onRetry={() => void exceptions.refetch()} />
      ) : exceptions.data.length === 0 ? (
        <EmptyState title="No pending approvals" />
      ) : (
        <div className="table-wrap">
          <table className="dt">
            <thead>
              <tr>
                <th>Finding</th>
                <th>Request</th>
                <th>Reason</th>
                <th>Approvals</th>
                <th>Requested</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {exceptions.data.map((x) => (
                <tr key={x.id}>
                  <td style={{ maxWidth: 300 }}>
                    <Link to={`/findings/${x.finding_id}`} className="cell-title" title={x.finding_title}>
                      {x.finding_title}
                    </Link>
                    <span className="sub">
                      <span className="fkey">{x.finding_key}</span> · {x.application_id}
                    </span>
                  </td>
                  <td className="nowrap">
                    {EXCEPTION_LABEL[x.type] ?? x.type}
                    {x.expires_at && <span className="sub">Until {fmtDate(x.expires_at)}</span>}
                    {x.duplicate_of_key && <span className="sub">Of {x.duplicate_of_key}</span>}
                  </td>
                  <td style={{ maxWidth: 360 }}>
                    <span className="pre-wrap" style={{ fontSize: "var(--fs-xs)" }}>
                      {x.reason}
                    </span>
                  </td>
                  <td className="nowrap" style={{ fontSize: "var(--fs-xs)" }}>
                    <div>Security/IT: {x.security_approved_by ?? <span className="muted">pending</span>}</div>
                    {x.type === "risk_accepted" && <div>Owner: {x.owner_approved_by ?? <span className="muted">pending</span>}</div>}
                  </td>
                  <td className="nowrap">
                    {x.requested_by}
                    <span className="sub num">{fmtDateTime(x.created_at)}</span>
                  </td>
                  <td>
                    {x.can_decide ? (
                      <button type="button" className="btn btn--sm btn--primary" onClick={() => setDeciding(x)}>
                        Decide…
                      </button>
                    ) : (
                      <span className="muted" style={{ fontSize: "var(--fs-xs)" }}>
                        Awaiting others
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {deciding && <DecisionDialog exception={deciding} onClose={() => setDeciding(null)} />}
    </div>
  );
}

function AuditTab() {
  const f = useUrlFilters();
  const apps = useApplications();
  const page = f.getNumber("page", 1);
  const pageSize = f.getNumber("page_size", 50);
  const params = {
    application_id: f.get("application_id") || undefined,
    actor: f.get("actor") || undefined,
    action: f.get("action") || undefined,
    target_type: f.get("target_type") || undefined,
    target_id: f.get("target_id") || undefined,
    date_from: f.get("date_from") || undefined,
    date_to: f.get("date_to") || undefined,
    page,
    page_size: pageSize,
  };
  const events = useAuditEvents(params);
  const [expanded, setExpanded] = useState<number | null>(null);

  const textFilter = (key: string, label: string, width = 140) => (
    <input
      key={`${key}-${f.get(key)}`}
      className="input"
      style={{ width }}
      aria-label={label}
      placeholder={label}
      defaultValue={f.get(key)}
      maxLength={100}
      onBlur={(e) => f.update({ [key]: e.target.value.trim() || null })}
      onKeyDown={(e) => {
        if (e.key === "Enter") f.update({ [key]: (e.target as HTMLInputElement).value.trim() || null });
      }}
    />
  );

  return (
    <div>
      <div className="toolbar" style={{ border: 0, borderBottom: "1px solid var(--hairline)", borderRadius: 0 }} role="search" aria-label="Filter audit events">
        <select className="select" aria-label="Application" value={f.get("application_id")} onChange={(e) => f.update({ application_id: e.target.value || null })}>
          <option value="">All applications</option>
          {(apps.data ?? []).map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
        {textFilter("actor", "Actor")}
        {textFilter("action", "Action, e.g. finding.close")}
        <select className="select" aria-label="Target type" value={f.get("target_type")} onChange={(e) => f.update({ target_type: e.target.value || null })}>
          <option value="">Any target</option>
          {["finding", "exception", "scan_run", "application", "export", "saved_view", "holiday"].map((t) => (
            <option key={t} value={t}>
              {humanize(t)}
            </option>
          ))}
        </select>
        {textFilter("target_id", "Target ID", 110)}
        <input type="date" className="input input--sm" aria-label="From" value={f.get("date_from")} onChange={(e) => f.update({ date_from: e.target.value || null })} />
        <span className="muted">–</span>
        <input type="date" className="input input--sm" aria-label="To" value={f.get("date_to")} onChange={(e) => f.update({ date_to: e.target.value || null })} />
        <span className="spacer" />
        <button type="button" className="btn btn--sm btn--ghost" onClick={() => f.replaceAll("tab=audit")}>
          Clear
        </button>
      </div>
      {events.isPending ? (
        <TableSkeleton cols={6} />
      ) : events.isError ? (
        <ErrorState error={events.error} onRetry={() => void events.refetch()} />
      ) : events.data.items.length === 0 ? (
        <EmptyState title="No audit events match" />
      ) : (
        <>
          <div className={`table-wrap${events.isFetching ? " is-fetching" : ""}`}>
            <table className="dt">
              <thead>
                <tr>
                  <th>When (HKT)</th>
                  <th>Actor</th>
                  <th>Action</th>
                  <th>Target</th>
                  <th className="col-opt">Application</th>
                  <th className="col-opt-lg">Request ID</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {events.data.items.map((e) => {
                  const open = expanded === e.id;
                  return (
                    <Fragment key={e.id}>
                      <tr>
                        <td className="tabular nowrap">{fmtDateTime(e.created_at)}</td>
                        <td className="nowrap">{e.actor_name}</td>
                        <td>
                          <code>{e.action}</code>
                        </td>
                        <td className="nowrap">
                          {e.target_type === "finding" && e.target_id ? (
                            <Link to={`/findings/${e.target_id}`}>F-{e.target_id.padStart(6, "0")}</Link>
                          ) : e.target_type === "scan_run" && e.target_id ? (
                            <Link to={`/scan-runs/${e.target_id}`}>Run {e.target_id}</Link>
                          ) : (
                            <>
                              {humanize(e.target_type)} <span className="mono">{e.target_id ?? ""}</span>
                            </>
                          )}
                        </td>
                        <td className="col-opt">{e.application_id ?? <span className="muted">—</span>}</td>
                        <td className="col-opt-lg mono" style={{ fontSize: "var(--fs-2xs)" }}>
                          {e.request_id ?? "—"}
                        </td>
                        <td>
                          <button
                            type="button"
                            className="btn btn--sm btn--ghost"
                            aria-expanded={open}
                            onClick={() => setExpanded(open ? null : e.id)}
                            aria-label={`${open ? "Hide" : "Show"} details of event ${e.id}`}
                          >
                            {open ? "Hide" : "Details"}
                          </button>
                        </td>
                      </tr>
                      {open && (
                        <tr className="row-subtable">
                          <td colSpan={7}>
                            <div className="card__body">
                              <pre className="code-block">{JSON.stringify(e.details, null, 2)}</pre>
                            </div>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
          <Pagination
            page={page}
            pageSize={pageSize}
            total={events.data.total}
            onPage={(p) => f.update({ page: p })}
            onPageSize={(size) => f.update({ page_size: size })}
          />
        </>
      )}
    </div>
  );
}
