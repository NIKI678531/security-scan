import { Fragment, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { useReplayRun, useScanRun } from "../api/hooks";
import type { ArtifactOut } from "../api/types";
import { ConclusionText, DqBadge, PriorityBadge } from "../components/Badges";
import { ExternalLink } from "../components/Controls";
import { FormDialog } from "../components/Dialog";
import { PageHeader } from "../components/Layout";
import { DqHero, ImportedCell } from "../components/RunCells";
import { BlockSkeleton, EmptyState, ErrorState } from "../components/States";
import { useToast } from "../components/toastContext";
import { fmtBytes, fmtDateTime, fmtInt, shortSha } from "../lib/format";
import { applicationBoardLink, workflowRunMonitoringLink } from "../lib/links";
import { humanize, isDqProblem, PRIORITIES } from "../lib/vocab";

export default function ScanRunDetailPage() {
  const { id } = useParams();
  const runId = Number(id);
  const run = useScanRun(runId);
  const [replayOpen, setReplayOpen] = useState(false);

  if (run.isPending) return <div className="page"><BlockSkeleton height={300} /></div>;
  if (run.isError)
    return (
      <div className="page">
        <PageHeader title="Scan run" crumbs={[{ label: "Findings", to: "/findings" }, { label: `Run ${id}` }]} />
        <div className="card">
          <ErrorState error={run.error} onRetry={() => void run.refetch()} />
        </div>
      </div>
    );

  const r = run.data;
  const problem = isDqProblem(r.dq_status);
  const warnings = r.dq_messages.filter((m) => m.level !== "error");

  return (
    <div className="page">
      <PageHeader
        crumbs={[
          { label: "Findings", to: "/findings" },
          { label: r.application_name, to: workflowRunMonitoringLink(r.application_id, r.workflow_id) },
          { label: `${r.workflow_name} #${r.run_number ?? r.github_run_id}` },
        ]}
        title={`${r.workflow_name} #${r.run_number ?? r.github_run_id}`}
        badges={
          <>
            <ConclusionText value={r.conclusion} />
            <DqBadge value={r.dq_status} />
          </>
        }
        actions={
          <>
            <ExternalLink href={r.html_url} className="btn">
              Open in GitHub
            </ExternalLink>
            {r.can_replay && (
              <button type="button" className="btn" onClick={() => setReplayOpen(true)}>
                Replay import…
              </button>
            )}
          </>
        }
      />

      <DqHero status={r.dq_status} messages={r.dq_messages} />

      <div className="grid grid-wide-narrow">
        <section className="card" aria-label="Run details">
          <div className="card__header">
            <h2 className="card__title">Run</h2>
          </div>
          <div className="card__body">
            <dl className="kv kv--cols">
              <div>
                <dt>Application</dt>
                <dd>
                  <Link to={`/applications/${encodeURIComponent(r.application_id)}`}>{r.application_name}</Link>
                </dd>
              </div>
              <div>
                <dt>Repository</dt>
                <dd className="mono">{r.repository}</dd>
              </div>
              {r.display_title && (
                <div>
                  <dt>Title</dt>
                  <dd>{r.display_title}</dd>
                </div>
              )}
              <div>
                <dt>Branch</dt>
                <dd className="mono">
                  {r.head_branch ?? "—"} {r.is_default_branch && <span className="tag">DEFAULT</span>}
                </dd>
              </div>
              <div>
                <dt>Commit</dt>
                <dd className="mono" title={r.head_sha ?? undefined}>
                  {shortSha(r.head_sha)}
                </dd>
              </div>
              <div>
                <dt>Event</dt>
                <dd>{r.event ?? "—"}</dd>
              </div>
              <div>
                <dt>Actor</dt>
                <dd>{r.actor ?? "—"}</dd>
              </div>
              <div>
                <dt>Environment</dt>
                <dd>{r.environment ?? "—"}</dd>
              </div>
              <div>
                <dt>GitHub run ID</dt>
                <dd className="num">
                  {r.github_run_id}
                  {r.run_attempt > 1 ? ` · attempt ${r.run_attempt}` : ""}
                </dd>
              </div>
              <div>
                <dt>Started (HKT)</dt>
                <dd className="num">{fmtDateTime(r.started_at)}</dd>
              </div>
              <div>
                <dt>Completed (HKT)</dt>
                <dd className="num">{fmtDateTime(r.completed_at)}</dd>
              </div>
              <div>
                <dt>Ingestion</dt>
                <dd>{humanize(r.ingest_status)}</dd>
              </div>
              <div>
                <dt>Artifacts</dt>
                <dd>
                  {humanize(r.artifact_status)} · {r.artifact_count}
                </dd>
              </div>
              <div>
                <dt>Observations / raw records</dt>
                <dd className="num">
                  <ImportedCell run={r} />
                </dd>
              </div>
              <div>
                <dt>Pull requests</dt>
                <dd>
                  {r.pull_requests.length === 0
                    ? "—"
                    : r.pull_requests.map((pr, i) => {
                        const num = typeof pr.number === "number" ? pr.number : null;
                        const url = typeof pr.url === "string" ? pr.url : typeof pr.html_url === "string" ? pr.html_url : null;
                        return (
                          <Fragment key={i}>
                            {i > 0 && ", "}
                            {url ? <ExternalLink href={url}>#{num ?? i + 1}</ExternalLink> : `#${num ?? "?"}`}
                          </Fragment>
                        );
                      })}
                </dd>
              </div>
            </dl>
          </div>
        </section>

        <section className="card" aria-label="Results">
          <div className="card__header">
            <h2 className="card__title">Results</h2>
            {!problem && <span className="card__hint">{r.is_default_branch ? "Official backlog" : "Preliminary (non-default branch)"}</span>}
          </div>
          <div className="card__body stack">
            {problem ? (
              <p className="dq-blocked dq-blocked--block">
                <span aria-hidden="true">⊘</span> Counts withheld — this run did not pass data quality.
              </p>
            ) : r.dq_status === "pending" ? (
              <p className="muted">Import in progress. Counts appear once parsing and data-quality checks finish.</p>
            ) : (
              <>
                <div className="sev-counts">
                  {PRIORITIES.map((p) => (
                    <div className="sev-count" key={p}>
                      <PriorityBadge value={p} />
                      <strong className="num">{fmtInt(r.severity_counts[p] ?? 0)}</strong>
                    </div>
                  ))}
                </div>
                <p className="muted">
                  {fmtInt(r.new_finding_count)} new finding(s) created by this run.{" "}
                  {r.new_finding_count > 0 && <Link to={applicationBoardLink(r.application_id)}>Newest findings</Link>}
                </p>
              </>
            )}
            {warnings.length > 0 && (
              <div className="alert alert--warn">
                <span className="alert__icon" aria-hidden="true">
                  !
                </span>
                <div>
                  <div className="alert__title">Data-quality warnings</div>
                  <ul>
                    {warnings.map((m, i) => (
                      <li key={`${m.code}-${i}`}>
                        <code>{m.code}</code> — {m.message}
                        {m.file ? <span className="mono"> ({m.file})</span> : null}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            )}
          </div>
        </section>
      </div>

      <section className="card" aria-label="Artifacts">
        <div className="card__header">
          <h2 className="card__title">Artifacts and parsers</h2>
          <span className="card__hint">Stored privately with SHA-256 on first download. HTML/Markdown reports are kept for reference only and are never parsed.</span>
        </div>
        {r.artifacts.length === 0 ? (
          <EmptyState title="No artifacts">
            {r.artifact_status === "missing" ? "The run did not publish the expected artifacts." : "No artifacts were published for this run."}
          </EmptyState>
        ) : (
          <div className="table-wrap table-wrap--auto">
            <table className="dt">
              <thead>
                <tr>
                  <th>Artifact / file</th>
                  <th>Parser</th>
                  <th className="col-opt">Schema · tool</th>
                  <th className="num">Raw</th>
                  <th className="num">Parsed</th>
                  <th>Status</th>
                  <th className="col-opt">SHA-256</th>
                </tr>
              </thead>
              <tbody>
                {r.artifacts.map((a) => (
                  <ArtifactRows key={a.id} artifact={a} />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <ReplayDialog runId={runId} open={replayOpen} onClose={() => setReplayOpen(false)} />
    </div>
  );
}

function ArtifactRows({ artifact }: { artifact: ArtifactOut }) {
  return (
    <>
      <tr>
        <td>
          <strong>{artifact.name}</strong>
          <span className="sub">
            {fmtBytes(artifact.size_bytes)} · {humanize(artifact.download_status)}
            {artifact.expired ? " · expired in GitHub" : ""}
            {artifact.gh_expires_at && !artifact.expired ? ` · GitHub expiry ${fmtDateTime(artifact.gh_expires_at)}` : ""}
          </span>
          {artifact.download_error && <span className="sub mismatch">{artifact.download_error}</span>}
        </td>
        <td colSpan={5} className="muted text-xs">
          {artifact.parses.length === 0 ? "Not parsed" : `${artifact.parses.length} file(s)`}
        </td>
        <td className="col-opt mono text-2xs" title={artifact.sha256 ?? undefined}>
          {artifact.sha256 ? `${artifact.sha256.slice(0, 16)}…` : "—"}
        </td>
      </tr>
      {artifact.parses.map((p) => {
        const mismatch = p.raw_count !== null && p.parsed_count !== null && p.raw_count !== p.parsed_count;
        const msg = p.messages
          .map((m) => (typeof m.message === "string" ? m.message : null))
          .filter(Boolean)
          .join("; ");
        return (
          <tr key={`p-${p.id}`}>
            <td className="parse-row__file">
              <span className="mono text-xs">
                ↳ {p.file_path}
              </span>
              {msg && <span className="sub">{msg}</span>}
            </td>
            <td className="nowrap">
              {p.status === "ignored" ? (
                <span className="muted">Not parsed</span>
              ) : (
                <>
                  {p.parser_name} <span className="muted">v{p.parser_version}</span>
                </>
              )}
            </td>
            <td className="col-opt nowrap">
              {p.schema_id ?? "—"}
              <span className="sub">
                {p.tool_name ?? "—"} {p.tool_version ?? ""}
              </span>
            </td>
            <td className="num">{fmtInt(p.raw_count)}</td>
            <td className={`num${mismatch ? " mismatch" : ""}`} title={mismatch ? "Parsed count differs from raw records" : undefined}>
              {fmtInt(p.parsed_count)}
              {mismatch && <span aria-hidden="true"> ≠</span>}
            </td>
            <td>
              <span className={`chip chip--${p.status === "parsed" ? "good" : p.status === "ignored" ? "muted" : "bad"}`}>{humanize(p.status)}</span>
            </td>
            <td className="col-opt" />
          </tr>
        );
      })}
    </>
  );
}

function ReplayDialog({ runId, open, onClose }: { runId: number; open: boolean; onClose: () => void }) {
  const replay = useReplayRun(runId);
  const toast = useToast();
  const [reason, setReason] = useState("");
  return (
    <FormDialog
      open={open}
      title="Replay import"
      description="Re-parses this run's stored artifacts with the current parser versions. Idempotent: existing observations are never duplicated. The replay is audited."
      onClose={() => {
        replay.reset();
        onClose();
      }}
      onSubmit={() =>
        replay.mutate(reason.trim(), {
          onSuccess: (job) => {
            toast(`Replay queued (job ${job.id})`);
            setReason("");
            onClose();
          },
        })
      }
      submitLabel="Queue replay"
      submitDisabled={reason.trim().length < 5}
      busy={replay.isPending}
      error={replay.error}
    >
      <div className="field">
        <label htmlFor="replay-reason" className="req">
          Reason
        </label>
        <textarea
          id="replay-reason"
          className="textarea"
          value={reason}
          maxLength={1000}
          onChange={(e) => setReason(e.target.value)}
          placeholder="e.g. Semgrep parser 1.3 fixes rule-default severity resolution"
        />
        <div className="field__hint">At least 5 characters. Recorded in the audit log.</div>
      </div>
    </FormDialog>
  );
}
