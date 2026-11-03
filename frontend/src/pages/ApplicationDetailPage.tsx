import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { useApplication, useUpdateApplication } from "../api/hooks";
import type { ApplicationDetailOut, ApplicationUpdate } from "../api/types";
import { DqBadge, FreshnessBadge } from "../components/Badges";
import { StatTile } from "../components/charts/Bars";
import { ChartCard } from "../components/charts/ChartCard";
import { HeatMatrix } from "../components/charts/HeatMatrix";
import { TrendChart, TrendTable, type Series } from "../components/charts/TrendChart";
import { FormDialog } from "../components/Dialog";
import { PageHeader } from "../components/Layout";
import { BlockSkeleton, EmptyState, ErrorState } from "../components/States";
import { useToast } from "../components/toastContext";
import { useAccess } from "../lib/access";
import { fmtDateTime, fmtInt, fmtPct, fmtRelative } from "../lib/format";
import { findingsLink, runsLink } from "../lib/links";
import { envTypeLabel, humanize } from "../lib/vocab";

export default function ApplicationDetailPage() {
  const { id = "" } = useParams();
  const app = useApplication(id);
  const [editing, setEditing] = useState(false);

  if (app.isPending)
    return (
      <div className="page">
        <BlockSkeleton height={320} />
      </div>
    );
  if (app.isError)
    return (
      <div className="page">
        <PageHeader title="Application" crumbs={[{ label: "Applications", to: "/applications" }, { label: id }]} />
        <div className="card">
          <ErrorState error={app.error} onRetry={() => void app.refetch()} />
        </div>
      </div>
    );

  const a = app.data;
  const scope = { application_id: a.id };
  const periods = a.trend.map((t) => t.period_start);
  const series: Series[] = [
    { key: "new", label: "New", color: "var(--series-1)", values: a.trend.map((t) => t.new) },
    { key: "closed", label: "Closed", color: "var(--series-2)", values: a.trend.map((t) => t.closed) },
    { key: "reopened", label: "Reopened", color: "var(--series-3)", values: a.trend.map((t) => t.reopened) },
  ];

  return (
    <div className="page">
      <PageHeader
        crumbs={[{ label: "Applications", to: "/applications" }, { label: a.name }]}
        title={a.name}
        badges={
          <>
            <span className="tag mono">{a.id}</span>
            <span className={`chip chip--${a.status === "active" ? "good" : a.status === "retired" ? "muted" : "warn"}`}>{humanize(a.status)}</span>
            <FreshnessBadge value={a.freshness} />
          </>
        }
        subtitle={a.description ?? undefined}
        actions={
          <>
            <Link className="btn" to={findingsLink({ ...scope, open_only: true })}>
              Open findings
            </Link>
            <Link className="btn" to={runsLink(scope)}>
              Scan runs
            </Link>
            {a.can_edit && (
              <button type="button" className="btn btn--primary" onClick={() => setEditing(true)}>
                Edit…
              </button>
            )}
          </>
        }
      />

      {a.tracking_mode === "dry_run" && (
        <div className="alert alert--info dryrun-banner">
          <span className="alert__icon" aria-hidden="true">
            i
          </span>
          <div>
            <div className="alert__title">Dry run</div>
            This application is being onboarded. Results are imported for validation but are not counted in official KPIs until
            Security/IT switches tracking to official.
          </div>
        </div>
      )}

      <section className="stats" aria-label="Key indicators">
        <StatTile label="Open critical" glyph="◆" tone={a.open_critical ? "critical" : undefined} value={fmtInt(a.open_critical)} to={findingsLink({ ...scope, priority: "critical", open_only: true })} />
        <StatTile label="Open high" glyph="▲" tone={a.open_high ? "high" : undefined} value={fmtInt(a.open_high)} to={findingsLink({ ...scope, priority: "high", open_only: true })} />
        <StatTile label="Backlog" value={fmtInt(a.backlog)} context="All open findings" to={findingsLink({ ...scope, open_only: true })} />
        <StatTile label="Overdue" glyph="!" tone={a.overdue ? "bad" : undefined} value={fmtInt(a.overdue)} to={findingsLink({ ...scope, sla_state: "overdue", open_only: true })} />
        <StatTile label="SLA met rate" value={fmtPct(a.sla_met_rate)} />
        <StatTile label="Last 30 days" value={`+${fmtInt(a.new_30d)} / −${fmtInt(a.closed_30d)}`} context="New / closed" />
      </section>

      <div className="grid grid-wide-narrow">
        <ChartCard title="Risk trend" hint="Weekly new, closed and reopened · HKT" table={<TrendTable periods={periods} series={series} />}>
          <TrendChart periods={periods} series={series} ariaLabel={`${a.name}: weekly new, closed and reopened findings`} />
        </ChartCard>
        <ChartCard title="Priority × status">
          <HeatMatrix
            cells={a.matrix}
            linkFor={(priority, status) => findingsLink({ ...scope, priority, status, open_only: false })}
          />
        </ChartCard>
      </div>

      <section className="card" aria-label="Required workflow coverage">
        <div className="card__header">
          <h2 className="card__title">Workflow coverage</h2>
          <span className="card__hint">Required workflows must import successfully within their expected cadence</span>
        </div>
        {a.workflows.length === 0 ? (
          <EmptyState title="No workflows registered" />
        ) : (
          <div className="table-wrap table-wrap--auto">
            <table className="dt">
              <thead>
                <tr>
                  <th>Workflow</th>
                  <th className="col-opt">Repository</th>
                  <th>Required</th>
                  <th className="num col-opt">Cadence</th>
                  <th>Last run</th>
                  <th>Last import</th>
                  <th>Data quality</th>
                  <th>Freshness</th>
                </tr>
              </thead>
              <tbody>
                {a.workflows.map((w) => (
                  <tr key={w.workflow_id}>
                    <td>
                      <Link to={runsLink({ workflow_id: w.workflow_id })} className="cell-title">
                        {w.name}
                      </Link>
                      {w.environment && <span className="sub">Environment: {w.environment}</span>}
                    </td>
                    <td className="col-opt muted">{w.repository}</td>
                    <td>{w.required ? "Required" : <span className="muted">Optional</span>}</td>
                    <td className="num col-opt">{w.expected_cadence_hours ? `${w.expected_cadence_hours} h` : "—"}</td>
                    <td className="tabular nowrap" title={`${fmtDateTime(w.last_run_at)} HKT`}>
                      {w.last_run_at ? fmtRelative(w.last_run_at) : "never"}
                      {w.last_run_conclusion && <span className="sub">{humanize(w.last_run_conclusion)}</span>}
                    </td>
                    <td className="tabular nowrap" title={`${fmtDateTime(w.last_import_at)} HKT`}>
                      {w.last_import_at ? fmtRelative(w.last_import_at) : "never"}
                    </td>
                    <td>{w.last_dq_status ? <DqBadge value={w.last_dq_status} /> : <span className="muted">—</span>}</td>
                    <td>
                      <FreshnessBadge value={w.freshness} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <div className="grid grid-3">
        <section className="card" aria-label="People">
          <div className="card__header">
            <h2 className="card__title">People</h2>
          </div>
          <div className="card__body stack">
            <dl className="kv">
              <dt>Business owner</dt>
              <dd>
                <Person name={a.business_owner} email={a.business_owner_email} />
              </dd>
              <dt>Technical owner</dt>
              <dd>
                <Person name={a.technical_owner} email={a.technical_owner_email} />
              </dd>
              <dt>Escalation</dt>
              <dd>
                <Person name={a.escalation_contact} email={a.escalation_contact_email} />
              </dd>
            </dl>
            <div>
              <h3 className="section-title">Current assignees</h3>
              {a.assignees.length === 0 ? (
                <p className="muted">None</p>
              ) : (
                <ul style={{ margin: 0, paddingLeft: 16 }}>
                  {a.assignees.map((p) => (
                    <li key={p.oid}>
                      <Link to={findingsLink({ ...scope, assignee: p.oid, open_only: true })}>{p.name}</Link>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </section>
        <section className="card" aria-label="Configuration">
          <div className="card__header">
            <h2 className="card__title">Repositories & environments</h2>
          </div>
          <div className="card__body stack">
            <div>
              <h3 className="section-title">Repositories</h3>
              {a.repositories.length === 0 ? (
                <p className="muted">None</p>
              ) : (
                <ul style={{ margin: 0, paddingLeft: 16 }}>
                  {a.repositories.map((r) => (
                    <li key={r.id}>
                      <span className="mono">{r.full_name}</span> <span className="muted">· default {r.default_branch}</span>
                      {!r.active && <span className="tag" style={{ marginLeft: 4 }}>INACTIVE</span>}
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div>
              <h3 className="section-title">Environments</h3>
              {a.environments.length === 0 ? (
                <p className="muted">None</p>
              ) : (
                <ul style={{ margin: 0, paddingLeft: 16 }}>
                  {a.environments.map((e) => (
                    <li key={e.id}>
                      {e.name} <span className="muted">· {envTypeLabel(e.type)}</span>
                      {!e.active && <span className="tag" style={{ marginLeft: 4 }}>INACTIVE</span>}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </section>
        <section className="card" aria-label="Notifications and SLA">
          <div className="card__header">
            <h2 className="card__title">Notifications & policy</h2>
          </div>
          <div className="card__body">
            <dl className="kv">
              <dt>SLA tier</dt>
              <dd>{humanize(a.sla_tier)}</dd>
              <dt>Tracking</dt>
              <dd>{a.tracking_mode === "official" ? "Official" : "Dry run"}</dd>
              <dt>Teams channel</dt>
              <dd>{a.teams_channel_configured ? "Configured" : <span className="muted">Not configured</span>}</dd>
              <dt>Email</dt>
              <dd>{a.notify_emails.length ? a.notify_emails.join(", ") : <span className="muted">None</span>}</dd>
              <dt>Owner group</dt>
              <dd className="mono" style={{ fontSize: "var(--fs-xs)" }}>
                {a.owner_group_id ?? "—"}
              </dd>
              <dt>Member group</dt>
              <dd className="mono" style={{ fontSize: "var(--fs-xs)" }}>
                {a.member_group_id ?? "—"}
              </dd>
              <dt>Onboarded</dt>
              <dd className="num">{fmtDateTime(a.onboarded_at)}</dd>
            </dl>
          </div>
        </section>
      </div>

      <section className="card" aria-label="Recent activity">
        <div className="card__header">
          <h2 className="card__title">Recent activity</h2>
          <span className="spacer" />
          <Link className="btn btn--sm btn--ghost" to={`/reports?tab=audit&application_id=${encodeURIComponent(a.id)}`}>
            Full audit log
          </Link>
        </div>
        {a.recent_activity.length === 0 ? (
          <EmptyState title="No recent activity" />
        ) : (
          <div className="table-wrap table-wrap--auto">
            <table className="dt dt--compact">
              <thead>
                <tr>
                  <th>When (HKT)</th>
                  <th>Actor</th>
                  <th>Action</th>
                  <th>Target</th>
                </tr>
              </thead>
              <tbody>
                {a.recent_activity.map((e) => (
                  <tr key={e.id}>
                    <td className="tabular nowrap">{fmtDateTime(e.created_at)}</td>
                    <td className="nowrap">{e.actor_name}</td>
                    <td>
                      <code>{e.action}</code>
                    </td>
                    <td className="nowrap">
                      {e.target_type === "finding" && e.target_id ? (
                        <Link to={`/findings/${e.target_id}`}>{`F-${e.target_id.padStart(6, "0")}`}</Link>
                      ) : (
                        `${humanize(e.target_type)} ${e.target_id ?? ""}`
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {editing && <EditDialog app={a} onClose={() => setEditing(false)} />}
    </div>
  );
}

function Person({ name, email }: { name: string | null; email: string | null }) {
  if (!name) return <span className="muted">Not set</span>;
  return (
    <>
      {name}
      {email && <span className="sub muted" style={{ display: "block", fontSize: "var(--fs-xs)" }}>{email}</span>}
    </>
  );
}

type EditForm = Required<Omit<ApplicationUpdate, "row_version" | "notify_emails">> & { notify_emails: string };

function EditDialog({ app, onClose }: { app: ApplicationDetailOut; onClose: () => void }) {
  const update = useUpdateApplication(app.id);
  const toast = useToast();
  const { isAdmin } = useAccess();
  const [form, setForm] = useState<EditForm>({
    name: app.name,
    description: app.description ?? "",
    business_owner: app.business_owner ?? "",
    business_owner_email: app.business_owner_email ?? "",
    technical_owner: app.technical_owner ?? "",
    technical_owner_email: app.technical_owner_email ?? "",
    escalation_contact: app.escalation_contact ?? "",
    escalation_contact_email: app.escalation_contact_email ?? "",
    notify_emails: app.notify_emails.join(", "),
    status: app.status as EditForm["status"],
    tracking_mode: app.tracking_mode as EditForm["tracking_mode"],
    sla_tier: app.sla_tier,
    owner_group_id: app.owner_group_id ?? "",
    member_group_id: app.member_group_id ?? "",
  });
  const set = (key: keyof EditForm) => (e: { target: { value: string } }) => setForm((prev) => ({ ...prev, [key]: e.target.value }));

  const submit = () => {
    const emails = form.notify_emails
      .split(/[,;\s]+/)
      .map((s) => s.trim())
      .filter(Boolean);
    const body: ApplicationUpdate = {
      row_version: app.row_version,
      name: (form.name ?? "").trim(),
      description: form.description || null,
      business_owner: form.business_owner || null,
      business_owner_email: form.business_owner_email || null,
      technical_owner: form.technical_owner || null,
      technical_owner_email: form.technical_owner_email || null,
      escalation_contact: form.escalation_contact || null,
      escalation_contact_email: form.escalation_contact_email || null,
      notify_emails: emails,
    };
    if (isAdmin) {
      body.status = form.status;
      body.tracking_mode = form.tracking_mode;
      body.sla_tier = form.sla_tier;
      body.owner_group_id = form.owner_group_id || null;
      body.member_group_id = form.member_group_id || null;
    }
    update.mutate(body, {
      onSuccess: () => {
        toast("Application updated");
        onClose();
      },
    });
  };

  const text = (key: keyof EditForm, label: string, type = "text") => (
    <div className="field">
      <label htmlFor={`app-${key}`}>{label}</label>
      <input id={`app-${key}`} className="input" type={type} value={form[key] ?? ""} maxLength={320} onChange={set(key)} />
    </div>
  );

  return (
    <FormDialog
      open
      wide
      title={`Edit ${app.name}`}
      description="Owners maintain contact details. Status, tracking, SLA tier and Entra groups are Security Admin only. Changes are audited."
      onClose={() => {
        update.reset();
        onClose();
      }}
      onSubmit={submit}
      submitLabel="Save changes"
      submitDisabled={!(form.name ?? "").trim()}
      busy={update.isPending}
      error={update.error}
    >
      <div className="grid grid-2">
        {text("name", "Name")}
        {text("description", "Description")}
        {text("business_owner", "Business owner")}
        {text("business_owner_email", "Business owner email", "email")}
        {text("technical_owner", "Technical owner")}
        {text("technical_owner_email", "Technical owner email", "email")}
        {text("escalation_contact", "Escalation contact")}
        {text("escalation_contact_email", "Escalation email", "email")}
      </div>
      <div className="field">
        <label htmlFor="app-notify">Notification emails</label>
        <input id="app-notify" className="input" value={form.notify_emails} onChange={set("notify_emails")} />
        <div className="field__hint">Comma separated, up to 20.</div>
      </div>
      {isAdmin && (
        <>
          <div className="section-title">Security Admin</div>
          <div className="grid grid-2">
            <div className="field">
              <label htmlFor="app-status">Status</label>
              <select id="app-status" className="select" value={form.status ?? ""} onChange={set("status")}>
                <option value="onboarding">Onboarding</option>
                <option value="active">Active</option>
                <option value="retired">Retired</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="app-tracking">Tracking</label>
              <select id="app-tracking" className="select" value={form.tracking_mode ?? ""} onChange={set("tracking_mode")}>
                <option value="dry_run">Dry run (not counted)</option>
                <option value="official">Official</option>
              </select>
            </div>
            {text("sla_tier", "SLA tier")}
            <span />
            {text("owner_group_id", "Owner Entra group ID")}
            {text("member_group_id", "Member Entra group ID")}
          </div>
        </>
      )}
    </FormDialog>
  );
}
