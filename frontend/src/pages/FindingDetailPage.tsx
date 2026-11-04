import { Fragment, useMemo, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";

import { ApiError } from "../api/client";
import { useFinding, useFindingAction, type FindingAction } from "../api/hooks";
import type { ExceptionOut, FindingDetailOut } from "../api/types";
import { PriorityBadge, PriorityCell, SlaChip, StatusChip, TypeTag } from "../components/Badges";
import { ExternalLink, TabPanel, Tabs } from "../components/Controls";
import { PageHeader } from "../components/Layout";
import { BlockSkeleton, EmptyState, ErrorState } from "../components/States";
import { useToast } from "../components/toastContext";
import { fmtDate, fmtDateTime, fmtRelative, shortSha } from "../lib/format";
import { EVIDENCE_LABEL, EXCEPTION_LABEL, humanize, isPriority, PRIORITY_META, statusMeta } from "../lib/vocab";
import { DecisionDialog } from "./finding/DecisionDialog";
import {
  AssignDialog,
  CloseDialog,
  EvidenceDialog,
  ExceptionDialog,
  MergeDialog,
  PriorityDialog,
  RetestDialog,
  SplitDialog,
  TransitionDialog,
} from "./finding/Dialogs";

type DialogState =
  | { kind: "assign" }
  | { kind: "priority" }
  | { kind: "evidence" }
  | { kind: "retest" }
  | { kind: "close" }
  | { kind: "merge" }
  | { kind: "split" }
  | { kind: "transition"; to: string }
  | { kind: "exception"; type: string }
  | { kind: "decide"; exception: ExceptionOut };

const EXCEPTION_STATUSES = ["false_positive", "risk_accepted", "duplicate", "invalidated"];

export default function FindingDetailPage() {
  const { id } = useParams();
  const findingId = Number(id);
  const finding = useFinding(findingId);
  const action = useFindingAction(findingId);
  const toast = useToast();
  const [dialog, setDialog] = useState<DialogState | null>(null);
  const [tab, setTab] = useState("overview");
  const [conflict, setConflict] = useState(false);
  const [splitIds, setSplitIds] = useState<number[]>([]);

  const submit = (name: string, body: Record<string, unknown>, success: string) => {
    action.mutate(
      { action: name as FindingAction, body },
      {
        onSuccess: () => {
          toast(success);
          setConflict(false);
          setDialog(null);
          if (name === "split") setSplitIds([]);
        },
        onError: (err) => {
          if (err instanceof ApiError && err.isConflict) {
            setConflict(true);
            void finding.refetch();
          }
        },
      },
    );
  };

  const openDialog = (next: DialogState) => {
    action.reset();
    setDialog(next);
  };

  if (finding.isPending)
    return (
      <div className="page">
        <BlockSkeleton height={340} />
      </div>
    );
  if (finding.isError)
    return (
      <div className="page">
        <PageHeader title="Finding" crumbs={[{ label: "Findings", to: "/findings" }, { label: `F-${String(id).padStart(6, "0")}` }]} />
        <div className="card">
          <ErrorState error={finding.error} onRetry={() => void finding.refetch()} />
        </div>
      </div>
    );

  const f = finding.data;
  const common = { finding: f, busy: action.isPending, error: action.error, onClose: () => setDialog(null), submit };

  return (
    <div className="page">
      <PageHeader
        crumbs={[
          { label: "Findings", to: "/findings" },
          { label: f.application_name, to: `/findings?application_id=${encodeURIComponent(f.application_id)}&open_only=false` },
          { label: f.key },
        ]}
        title={
          <span className="row" style={{ gap: 10 }}>
            <span className="fkey" style={{ fontSize: "var(--fs-md)" }}>
              {f.key}
            </span>
          </span>
        }
        badges={
          <>
            <StatusChip value={f.status} />
            <TypeTag value={f.finding_type} />
            {f.reopen_count > 0 && <span className="chip chip--reopened">Reopened ×{f.reopen_count}</span>}
          </>
        }
      />

      {conflict && (
        <div className="alert alert--warn" role="alert">
          <span className="alert__icon" aria-hidden="true">
            !
          </span>
          <div>
            <div className="alert__title">This finding changed since you opened it</div>
            The latest version is now shown. Review the changes, then repeat your action.
          </div>
          <span className="spacer" />
          <button type="button" className="btn btn--sm" onClick={() => setConflict(false)}>
            Dismiss
          </button>
        </div>
      )}

      <div className="grid grid-main-side">
        <div className="stack">
          <section className="card" aria-label="Finding summary">
            <div className="finding-head">
              <h2 className="finding-head__title">{f.title}</h2>
              <div className="row-wrap" style={{ gap: 14 }}>
                <PriorityCell business={f.business_priority} scanner={f.scanner_severity} />
                <span className="muted">
                  {f.scanner}
                  {f.rule_id ? (
                    <>
                      {" "}
                      · <code>{f.rule_id}</code>
                    </>
                  ) : null}
                </span>
                {f.location && (
                  <span className="mono truncate" style={{ maxWidth: "100%", fontSize: "var(--fs-xs)" }} title={f.location}>
                    {f.location}
                  </span>
                )}
              </div>
              <div className="muted" style={{ fontSize: "var(--fs-xs)" }}>
                First seen {fmtDateTime(f.first_seen_at)} HKT · last seen {fmtRelative(f.last_seen_at)} · {f.observation_count} observation(s)
              </div>
            </div>
            <Tabs
              idPrefix="finding"
              label="Finding sections"
              active={tab}
              onChange={setTab}
              tabs={[
                { key: "overview", label: "Overview" },
                { key: "observations", label: "Observations", count: f.observations.length },
                { key: "timeline", label: "Timeline" },
                { key: "evidence", label: "Evidence", count: f.evidence.length },
                { key: "exceptions", label: "Exceptions", count: f.exceptions.length },
                { key: "links", label: "Links", count: f.links.length },
              ]}
            />
            <TabPanel idPrefix="finding" tabKey="overview" active={tab}>
              <OverviewTab f={f} />
            </TabPanel>
            <TabPanel idPrefix="finding" tabKey="observations" active={tab}>
              <ObservationsTab
                f={f}
                selected={splitIds}
                onSelect={setSplitIds}
                onSplit={() => openDialog({ kind: "split" })}
              />
            </TabPanel>
            <TabPanel idPrefix="finding" tabKey="timeline" active={tab}>
              <TimelineTab f={f} />
            </TabPanel>
            <TabPanel idPrefix="finding" tabKey="evidence" active={tab}>
              <EvidenceTab f={f} onAdd={f.permissions.submit_evidence ? () => openDialog({ kind: "evidence" }) : undefined} />
            </TabPanel>
            <TabPanel idPrefix="finding" tabKey="exceptions" active={tab}>
              <ExceptionsTab f={f} onDecide={(exception) => setDialog({ kind: "decide", exception })} />
            </TabPanel>
            <TabPanel idPrefix="finding" tabKey="links" active={tab}>
              <LinksTab f={f} />
            </TabPanel>
          </section>
        </div>

        <aside className="stack" aria-label="Finding actions and SLA">
          <ActionPanel f={f} open={openDialog} />
          <SlaCard f={f} />
          <PeopleCard f={f} />
        </aside>
      </div>

      {dialog?.kind === "assign" && <AssignDialog {...common} />}
      {dialog?.kind === "priority" && <PriorityDialog {...common} />}
      {dialog?.kind === "evidence" && <EvidenceDialog {...common} />}
      {dialog?.kind === "retest" && <RetestDialog {...common} />}
      {dialog?.kind === "close" && <CloseDialog {...common} />}
      {dialog?.kind === "merge" && <MergeDialog {...common} />}
      {dialog?.kind === "split" && <SplitDialog {...common} observationIds={splitIds} />}
      {dialog?.kind === "transition" && <TransitionDialog {...common} to={dialog.to} />}
      {dialog?.kind === "exception" && <ExceptionDialog {...common} type={dialog.type} />}
      {dialog?.kind === "decide" && <DecisionDialog exception={dialog.exception} onClose={() => setDialog(null)} />}
    </div>
  );
}

// ------------------------------------------------------------------ side panel

function ActionPanel({ f, open }: { f: FindingDetailOut; open: (d: DialogState) => void }) {
  const p = f.permissions;
  const transitions = f.allowed_transitions.filter((t) => t !== "closed" && t !== "ready_for_retest" && !EXCEPTION_STATUSES.includes(t));
  const canClose = p.close && f.allowed_transitions.includes("closed");
  const canRetest = p.request_retest && f.allowed_transitions.includes("ready_for_retest");
  const anything =
    p.assign || p.set_priority || p.submit_evidence || canRetest || canClose || transitions.length > 0 || p.request_exception || p.invalidate || p.merge_split;

  return (
    <section className="card side-card" aria-label="Actions">
      <div className="card__header">
        <h2 className="card__title">Actions</h2>
      </div>
      <div className="card__body">
        {!anything && <p className="muted">Read-only — you have no actions on this finding.</p>}
        <div className="action-list">
          {p.assign && (
            <button type="button" className="btn btn--block" onClick={() => open({ kind: "assign" })}>
              Assign…
            </button>
          )}
          {p.set_priority && (
            <button type="button" className="btn btn--block" onClick={() => open({ kind: "priority" })}>
              Set business priority…
            </button>
          )}
          {transitions.map((t) => (
            <button key={t} type="button" className="btn btn--block" onClick={() => open({ kind: "transition", to: t })}>
              Move to {statusMeta(t).label}…
            </button>
          ))}
          {p.submit_evidence && (
            <button type="button" className="btn btn--block" onClick={() => open({ kind: "evidence" })}>
              Add evidence…
            </button>
          )}
          {canRetest && (
            <button type="button" className="btn btn--block btn--primary" onClick={() => open({ kind: "retest" })}>
              Request retest…
            </button>
          )}
        </div>

        {p.close && (
          <div className="stack-sm">
            <button
              type="button"
              className={`btn btn--block${canClose && f.close_blockers.length === 0 ? " btn--primary" : ""}`}
              disabled={!canClose}
              onClick={() => open({ kind: "close" })}
              title={canClose ? undefined : "Closing is only possible from Ready for retest"}
            >
              Close finding…
            </button>
            {f.close_blockers.length > 0 && (
              <ul className="blockers" aria-label="Closure blockers">
                {f.close_blockers.map((b) => (
                  <li key={b}>{b}</li>
                ))}
              </ul>
            )}
          </div>
        )}

        {(p.request_exception || p.invalidate) && (
          <div className="stack-sm">
            <div className="section-title" style={{ marginTop: 4 }}>
              Exceptions
            </div>
            {p.request_exception && (
              <>
                <button type="button" className="btn btn--block" onClick={() => open({ kind: "exception", type: "false_positive" })}>
                  Request false positive…
                </button>
                <button type="button" className="btn btn--block" onClick={() => open({ kind: "exception", type: "risk_accepted" })}>
                  Request risk acceptance…
                </button>
                <button type="button" className="btn btn--block" onClick={() => open({ kind: "exception", type: "duplicate" })}>
                  Mark as duplicate…
                </button>
              </>
            )}
            {p.invalidate && (
              <button type="button" className="btn btn--block" onClick={() => open({ kind: "exception", type: "invalidated" })}>
                Invalidate (data error)…
              </button>
            )}
          </div>
        )}

        {p.merge_split && (
          <div className="stack-sm">
            <div className="section-title" style={{ marginTop: 4 }}>
              Deduplication
            </div>
            <button type="button" className="btn btn--block" onClick={() => open({ kind: "merge" })}>
              Merge into another finding…
            </button>
            <p className="muted" style={{ fontSize: "var(--fs-xs)" }}>
              To split, select observations in the Observations tab.
            </p>
          </div>
        )}
      </div>
    </section>
  );
}

function SlaCard({ f }: { f: FindingDetailOut }) {
  return (
    <section className="card side-card" aria-label="SLA">
      <div className="card__header">
        <h2 className="card__title">SLA</h2>
        <span className="spacer" />
        <SlaChip state={f.sla_state} dueAt={f.fix_due_at} overdueDays={f.overdue_days} />
      </div>
      <div className="card__body">
        <dl className="kv">
          <dt>Acknowledge by</dt>
          <dd className="num">{fmtDateTime(f.ack_due_at)}</dd>
          <dt>Fix by</dt>
          <dd className="num">{fmtDateTime(f.fix_due_at)}</dd>
          {f.overdue_days ? (
            <>
              <dt>Overdue</dt>
              <dd className="num mismatch">{f.overdue_days} day(s)</dd>
            </>
          ) : null}
          {f.risk_accepted_until && (
            <>
              <dt>Risk accepted until</dt>
              <dd className="num">{fmtDate(f.risk_accepted_until)}</dd>
            </>
          )}
        </dl>
        <p className="muted" style={{ fontSize: "var(--fs-xs)" }}>
          HKT. Acknowledgement counts Hong Kong working days. Lowering priority never extends a due date.
        </p>
      </div>
    </section>
  );
}

function PeopleCard({ f }: { f: FindingDetailOut }) {
  return (
    <section className="card side-card" aria-label="People">
      <div className="card__header">
        <h2 className="card__title">People</h2>
      </div>
      <div className="card__body">
        <dl className="kv">
          <dt>Application</dt>
          <dd>
            <Link to={`/applications/${encodeURIComponent(f.application_id)}`}>{f.application_name}</Link>
          </dd>
          <dt>Assignee</dt>
          <dd>{f.assignee_name ?? <span className="muted">Unassigned</span>}</dd>
          <dt>Triaged</dt>
          <dd>{f.triaged_by ? `${f.triaged_by} · ${fmtDate(f.triaged_at)}` : <span className="muted">Not yet</span>}</dd>
          {f.ready_for_retest_by && (
            <>
              <dt>Retest requested</dt>
              <dd>
                {f.ready_for_retest_by} · {fmtDateTime(f.ready_for_retest_at)}
              </dd>
            </>
          )}
          {f.closed_by && (
            <>
              <dt>Closed</dt>
              <dd>
                {f.closed_by} · {fmtDateTime(f.closed_at)}
              </dd>
            </>
          )}
        </dl>
      </div>
    </section>
  );
}

// ------------------------------------------------------------------ tabs

function OverviewTab({ f }: { f: FindingDetailOut }) {
  return (
    <div className="card__body stack">
      <div>
        <h3 className="section-title">Description</h3>
        {f.description ? <p className="prose">{f.description}</p> : <p className="muted">No description provided by the scanner.</p>}
      </div>
      {f.recommendation && (
        <div>
          <h3 className="section-title">Recommendation</h3>
          <p className="prose">{f.recommendation}</p>
        </div>
      )}
      <div>
        <h3 className="section-title">Details</h3>
        <dl className="kv kv--cols">
          <Detail label="Location" mono>
            {f.location}
          </Detail>
          <Detail label="Component" mono>
            {f.component}
          </Detail>
          <Detail label="Repository">{f.repository}</Detail>
          <Detail label="Environment">{f.environment}</Detail>
          <Detail label="CWE">{f.cwe}</Detail>
          <Detail label="Category">{f.category}</Detail>
          <Detail label="Rule" mono>
            {f.rule_id}
          </Detail>
          <Detail label="Scanner severity">
            <PriorityBadge value={f.scanner_severity} />
          </Detail>
          <Detail label="Business priority">{f.business_priority ? <PriorityBadge value={f.business_priority} /> : "Not triaged"}</Detail>
          <Detail label="Confirmed by Security/IT">{f.confirmed_at ? fmtDateTime(f.confirmed_at) : null}</Detail>
          <Detail label="Duplicate of">{f.duplicate_of_key}</Detail>
          <Detail label="Close reason">{f.close_reason}</Detail>
          <Detail label={`Fingerprint (${f.fingerprint_version})`} mono>
            <span title={f.fingerprint}>{f.fingerprint.slice(0, 20)}…</span>
          </Detail>
        </dl>
      </div>
    </div>
  );
}

function Detail({ label, children, mono }: { label: string; children: ReactNode; mono?: boolean }) {
  const empty = children === null || children === undefined || children === "";
  return (
    <div>
      <dt>{label}</dt>
      <dd className={mono && !empty ? "mono" : undefined} style={mono ? { fontSize: "var(--fs-xs)" } : undefined}>
        {empty ? <span className="muted">—</span> : children}
      </dd>
    </div>
  );
}

function ObservationsTab({
  f,
  selected,
  onSelect,
  onSplit,
}: {
  f: FindingDetailOut;
  selected: number[];
  onSelect: (ids: number[]) => void;
  onSplit: () => void;
}) {
  const [expanded, setExpanded] = useState<number | null>(null);
  const canSplit = f.permissions.merge_split;
  if (f.observations.length === 0) return <EmptyState title="No observations" />;
  return (
    <div>
      {canSplit && (
        <div className="row" style={{ padding: "8px 12px", borderBottom: "1px solid var(--hairline)" }}>
          <span className="muted" style={{ fontSize: "var(--fs-xs)" }}>
            {selected.length ? `${selected.length} selected` : "Select observations to split them into a new finding."}
          </span>
          <span className="spacer" />
          <button type="button" className="btn btn--sm" disabled={selected.length === 0 || selected.length === f.observations.length} onClick={onSplit}>
            Split selected…
          </button>
        </div>
      )}
      <div className="table-wrap table-wrap--auto">
        <table className="dt">
          <thead>
            <tr>
              {canSplit && <th className="col-check"><span className="visually-hidden">Select</span></th>}
              <th>Observed (HKT)</th>
              <th>Run</th>
              <th className="col-opt">Branch · commit</th>
              <th>Raw severity</th>
              <th>Normalised</th>
              <th className="col-opt-lg">Parser</th>
              <th>Location</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {f.observations.map((o) => {
              const loc = o.file_path
                ? `${o.file_path}${o.start_line ? `:${o.start_line}` : ""}`
                : o.package_name
                  ? `${o.package_name}@${o.package_version ?? "?"}`
                  : o.endpoint
                    ? `${o.http_method ?? ""} ${o.endpoint}${o.parameter ? ` [${o.parameter}]` : ""}`
                    : "—";
              const isOpen = expanded === o.id;
              return (
                <Fragment key={o.id}>
                  <tr className={selected.includes(o.id) ? "is-selected" : undefined}>
                    {canSplit && (
                      <td className="col-check">
                        <input
                          type="checkbox"
                          aria-label={`Select observation ${o.id}`}
                          checked={selected.includes(o.id)}
                          onChange={() => onSelect(selected.includes(o.id) ? selected.filter((x) => x !== o.id) : [...selected, o.id])}
                        />
                      </td>
                    )}
                    <td className="tabular nowrap">{fmtDateTime(o.observed_at)}</td>
                    <td className="nowrap">
                      <Link to={`/scan-runs/${o.scan_run_id}`}>{o.workflow_name}</Link>
                      <span className="sub">
                        <ExternalLink href={o.run_url}>run {o.github_run_id}</ExternalLink>
                        {o.is_preliminary && (
                          <span className="tag" style={{ marginLeft: 5 }} title="Non-default branch: preliminary, not counted in official metrics">
                            PRELIM
                          </span>
                        )}
                      </span>
                    </td>
                    <td className="col-opt nowrap">
                      <span className="mono">{o.head_branch ?? "—"}</span>
                      <span className="sub mono">{shortSha(o.head_sha)}</span>
                    </td>
                    <td className="nowrap">
                      <code>{o.raw_severity ?? "—"}</code>
                      <span className="sub" title="Where the severity was read from">
                        {o.severity_source}
                      </span>
                    </td>
                    <td>{isPriority(o.normalized_severity) ? <PriorityBadge value={o.normalized_severity} /> : humanize(o.normalized_severity)}</td>
                    <td className="col-opt-lg nowrap">
                      {o.parser_name} <span className="muted">v{o.parser_version}</span>
                      <span className="sub">
                        {o.scanner} {o.tool_version ?? ""}
                      </span>
                    </td>
                    <td style={{ maxWidth: 280 }}>
                      <span className="mono truncate" style={{ display: "block", fontSize: "var(--fs-xs)" }} title={loc}>
                        {loc}
                      </span>
                      {o.corrections.length > 0 && <span className="sub">Corrections: {o.corrections.join(", ")}</span>}
                      {o.evidence.suppressed_in_source === true && (
                        <span className="tag" title="Suppressed in source (e.g. nosemgrep) - still tracked until Security/IT approves a False Positive">
                          Suppressed in source
                        </span>
                      )}
                    </td>
                    <td>
                      <button
                        type="button"
                        className="btn btn--sm btn--ghost"
                        aria-expanded={isOpen}
                        aria-label={`${isOpen ? "Hide" : "Show"} details of observation ${o.id}`}
                        onClick={() => setExpanded(isOpen ? null : o.id)}
                      >
                        {isOpen ? "Hide" : "Details"}
                      </button>
                    </td>
                  </tr>
                  {isOpen && (
                    <tr className="row-subtable">
                      <td colSpan={canSplit ? 9 : 8}>
                        <div className="card__body stack-sm">
                          {o.message && <p className="prose">{o.message}</p>}
                          <div className="muted" style={{ fontSize: "var(--fs-xs)" }}>
                            Source record <code>{o.source_record_key}</code>
                            {o.fixed_version ? ` · fixed in ${o.fixed_version}` : ""}
                          </div>
                          {Object.keys(o.evidence).length > 0 && (
                            <pre className="code-block" aria-label="Controlled evidence (masked)">
                              {JSON.stringify(o.evidence, null, 2)}
                            </pre>
                          )}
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
    </div>
  );
}

interface TimelineEntry {
  at: string;
  glyph: string;
  title: ReactNode;
  actor: string;
  detail?: string | null;
}

function TimelineTab({ f }: { f: FindingDetailOut }) {
  const entries = useMemo<TimelineEntry[]>(() => {
    const out: TimelineEntry[] = [];
    for (const h of f.history)
      out.push({
        at: h.created_at,
        glyph: statusMeta(h.to_status).glyph,
        title: h.from_status ? (
          <>
            {statusMeta(h.from_status).label} → <strong>{statusMeta(h.to_status).label}</strong>
          </>
        ) : (
          <>
            Created as <strong>{statusMeta(h.to_status).label}</strong>
          </>
        ),
        actor: h.actor,
        detail: h.reason,
      });
    for (const p of f.priority_changes)
      out.push({
        at: p.created_at,
        glyph: "⇅",
        title: (
          <>
            Priority {p.from_priority ? (isPriority(p.from_priority) ? PRIORITY_META[p.from_priority].label : p.from_priority) : "unset"} →{" "}
            <strong>{isPriority(p.to_priority) ? PRIORITY_META[p.to_priority].label : p.to_priority}</strong>
          </>
        ),
        actor: p.actor,
        detail: p.reason,
      });
    for (const a of f.assignments)
      out.push({
        at: a.started_at,
        glyph: "→",
        title: (
          <>
            Assigned to <strong>{a.assignee_name}</strong>
            {a.ended_at ? <span className="muted"> (until {fmtDate(a.ended_at)})</span> : null}
          </>
        ),
        actor: a.assigned_by,
      });
    for (const e of f.evidence)
      out.push({
        at: e.created_at,
        glyph: "✎",
        title: (
          <>
            Evidence: <strong>{EVIDENCE_LABEL[e.type] ?? humanize(e.type)}</strong>
            {e.result ? ` (${e.result})` : ""}
          </>
        ),
        actor: e.submitted_by,
        detail: e.description,
      });
    for (const x of f.exceptions) {
      out.push({
        at: x.created_at,
        glyph: "⚑",
        title: (
          <>
            Requested <strong>{EXCEPTION_LABEL[x.type] ?? x.type}</strong>
          </>
        ),
        actor: x.requested_by,
        detail: x.reason,
      });
      for (const d of x.decisions)
        out.push({
          at: d.created_at,
          glyph: d.decision === "approve" ? "✓" : "✕",
          title: (
            <>
              {d.decision === "approve" ? "Approved" : "Rejected"} {EXCEPTION_LABEL[x.type] ?? x.type}{" "}
              <span className="muted">({ROLE(d.approver_role)})</span>
            </>
          ),
          actor: d.approver,
          detail: d.comment,
        });
    }
    return out.sort((a, b) => b.at.localeCompare(a.at));
  }, [f]);

  if (entries.length === 0) return <EmptyState title="No activity yet" />;
  return (
    <ol className="timeline" aria-label="Finding timeline, newest first">
      {entries.map((e, i) => (
        <li key={`${e.at}-${i}`}>
          <span className="timeline__when">{fmtDateTime(e.at)}</span>
          <span className="timeline__node" aria-hidden="true">
            {e.glyph}
          </span>
          <div className="timeline__what">
            <div>
              {e.title} <span className="muted">· {e.actor}</span>
            </div>
            {e.detail && <div className="timeline__reason">{e.detail}</div>}
          </div>
        </li>
      ))}
    </ol>
  );
}

function ROLE(role: string): string {
  return role === "security_admin" ? "Security/IT" : role === "app_owner" ? "Application Owner" : humanize(role);
}

function EvidenceTab({ f, onAdd }: { f: FindingDetailOut; onAdd?: () => void }) {
  return (
    <div>
      {onAdd && (
        <div className="row" style={{ padding: "8px 12px", borderBottom: "1px solid var(--hairline)" }}>
          <span className="muted" style={{ fontSize: "var(--fs-xs)" }}>
            Evidence is append-only. Restricted items are excluded from exports.
          </span>
          <span className="spacer" />
          <button type="button" className="btn btn--sm" onClick={onAdd}>
            Add evidence…
          </button>
        </div>
      )}
      {f.evidence.length === 0 ? (
        <EmptyState title="No evidence yet">Fix evidence is required before retest and closure.</EmptyState>
      ) : (
        <div className="table-wrap table-wrap--auto">
          <table className="dt">
            <thead>
              <tr>
                <th>Type</th>
                <th>Link / description</th>
                <th>Result</th>
                <th className="col-opt">Visibility</th>
                <th>Submitted</th>
              </tr>
            </thead>
            <tbody>
              {f.evidence.map((e) => (
                <tr key={e.id}>
                  <td className="nowrap">{EVIDENCE_LABEL[e.type] ?? humanize(e.type)}</td>
                  <td style={{ maxWidth: 420 }}>
                    {e.uri && (
                      <span className="truncate" style={{ display: "block" }}>
                        <ExternalLink href={e.uri}>{e.uri}</ExternalLink>
                      </span>
                    )}
                    {e.description && <span className="sub pre-wrap">{e.description}</span>}
                    {e.sha256 && <span className="sub mono">sha256 {e.sha256.slice(0, 16)}…</span>}
                  </td>
                  <td>
                    {e.result ? <span className={`chip chip--${e.result === "passed" ? "good" : "bad"}`}>{humanize(e.result)}</span> : <span className="muted">—</span>}
                  </td>
                  <td className="col-opt">{humanize(e.visibility)}</td>
                  <td className="nowrap">
                    {e.submitted_by}
                    <span className="sub num">{fmtDateTime(e.created_at)}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function ExceptionsTab({ f, onDecide }: { f: FindingDetailOut; onDecide: (x: ExceptionOut) => void }) {
  if (f.exceptions.length === 0) return <EmptyState title="No exception requests" />;
  return (
    <div className="table-wrap table-wrap--auto">
      <table className="dt">
        <thead>
          <tr>
            <th>Type</th>
            <th>Status</th>
            <th>Reason</th>
            <th>Approvals</th>
            <th>Requested</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {f.exceptions.map((x) => (
            <tr key={x.id}>
              <td className="nowrap">
                {EXCEPTION_LABEL[x.type] ?? x.type}
                {x.expires_at && <span className="sub">Expires {fmtDate(x.expires_at)}</span>}
                {x.duplicate_of_key && <span className="sub">Of {x.duplicate_of_key}</span>}
              </td>
              <td>
                <span className={`chip chip--${x.status === "approved" ? "good" : x.status === "rejected" ? "bad" : x.status === "pending" ? "warn" : "muted"}`}>
                  {humanize(x.status)}
                </span>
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
                {x.can_decide && x.status === "pending" && (
                  <button type="button" className="btn btn--sm btn--primary" onClick={() => onDecide(x)}>
                    Decide…
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function LinksTab({ f }: { f: FindingDetailOut }) {
  if (f.links.length === 0 && !f.duplicate_of_key)
    return <EmptyState title="No linked findings">Merges, splits and duplicates appear here.</EmptyState>;
  return (
    <div className="table-wrap table-wrap--auto">
      <table className="dt">
        <thead>
          <tr>
            <th>Relation</th>
            <th>Finding</th>
            <th>Reason</th>
            <th>By</th>
          </tr>
        </thead>
        <tbody>
          {f.links.map((l, i) => (
            <tr key={`${l.kind}-${l.other_finding_id}-${i}`}>
              <td className="nowrap">
                {humanize(l.kind)} <span className="muted">({l.direction === "outgoing" ? "this → other" : "other → this"})</span>
              </td>
              <td>
                <Link to={`/findings/${l.other_finding_id}`} className="fkey">
                  {l.other_finding_key}
                </Link>
              </td>
              <td style={{ maxWidth: 380 }}>
                <span className="pre-wrap" style={{ fontSize: "var(--fs-xs)" }}>
                  {l.reason ?? "—"}
                </span>
              </td>
              <td className="nowrap">
                {l.actor}
                <span className="sub num">{fmtDateTime(l.created_at)}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
