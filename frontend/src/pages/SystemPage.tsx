import { useState, type ReactNode } from "react";

import {
  useAddHoliday,
  useAdminJobs,
  useAuditChain,
  useBackupNow,
  useHolidays,
  useRemoveHoliday,
  useRetryJob,
  useSyncNow,
  useSystemStatus,
} from "../api/hooks";
import type { AdminJobOut, StorageStatusOut, SyncHealth, SystemStatusOut } from "../api/types";
import { Field } from "../components/Controls";
import { FormDialog } from "../components/Dialog";
import { PageHeader } from "../components/Layout";
import { BlockSkeleton, EmptyState, ErrorState, InlineError } from "../components/States";
import { useToast } from "../components/toastContext";
import { useAccess } from "../lib/access";
import { fmtBytes, fmtDate, fmtDateTime, fmtInt, hkToday } from "../lib/format";
import { JOB_KIND_LABEL, SYNC_HEALTH_META } from "../lib/vocab";
import NotFoundPage from "./NotFoundPage";

const NEVER = "Never";
const NA = "—";

function Tone({ tone, children }: { tone: "good" | "warn" | "bad" | "muted"; children: ReactNode }) {
  return <span className={`tone tone--${tone}`}>{children}</span>;
}

function HealthValue({ health }: { health: SyncHealth }) {
  const meta = SYNC_HEALTH_META[health];
  return (
    <Tone tone={meta.tone}>
      <span className="glyph" aria-hidden="true">
        {meta.glyph}
      </span>{" "}
      {meta.label}
    </Tone>
  );
}

function Module({ title, actions, children }: { title: string; actions?: ReactNode; children: ReactNode }) {
  return (
    <section className="card" aria-label={title}>
      <div className="card__header">
        <h2 className="card__title">{title}</h2>
        <span className="spacer" />
        {actions}
      </div>
      <div className="card__body">{children}</div>
    </section>
  );
}

function GithubModule({ status }: { status: SystemStatusOut }) {
  const g = status.github;
  return (
    <Module title="GitHub">
      <dl className="kv">
        <dt>Credential</dt>
        <dd>{g.configured ? (g.credential === "app" ? "GitHub App" : g.credential) : <Tone tone="warn">Not configured</Tone>}</dd>
        <dt>Organisation</dt>
        <dd className="mono">{g.org}</dd>
        <dt>Rate limit remaining</dt>
        <dd className="num">{g.rate_limit_remaining === null ? NA : fmtInt(g.rate_limit_remaining)}</dd>
        <dt>Last error</dt>
        <dd>{g.last_error ? <Tone tone="bad">{g.last_error}</Tone> : NA}</dd>
      </dl>
    </Module>
  );
}

function SyncModule({ status }: { status: SystemStatusOut }) {
  const s = status.sync;
  const sync = useSyncNow();
  const toast = useToast();
  const disabledReason = !status.github.configured ? "GitHub is not configured" : undefined;
  const run = (hours: 48 | 168) =>
    sync.mutate(hours, {
      onSuccess: (job) => toast(`Sync queued (job ${job.id})`),
      onError: () => toast("Sync could not be queued", "bad"),
    });
  const consistency = s.last_consistency_result;
  return (
    <Module
      title="Sync"
      actions={
        <>
          <button type="button" className="btn btn--sm" disabled={Boolean(disabledReason) || sync.isPending} title={disabledReason} onClick={() => run(48)}>
            Sync now
          </button>
          <button type="button" className="btn btn--sm" disabled={Boolean(disabledReason) || sync.isPending} title={disabledReason} onClick={() => run(168)}>
            Backfill 7 days
          </button>
        </>
      }
    >
      <dl className="kv">
        <dt>Health</dt>
        <dd>
          <HealthValue health={s.health} />
        </dd>
        <dt>Last reconcile</dt>
        <dd>{s.last_reconcile_at ? `${fmtDateTime(s.last_reconcile_at)} HKT` : NEVER}</dd>
        <dt>Next reconcile</dt>
        <dd>{s.next_reconcile_at ? `${fmtDateTime(s.next_reconcile_at)} HKT` : NA}</dd>
        <dt>Interval · lookback</dt>
        <dd>
          {s.interval_minutes} min · {s.lookback_hours} h
        </dd>
        <dt>Consecutive failures</dt>
        <dd className="num">{s.consecutive_failures > 0 ? <Tone tone="bad">{s.consecutive_failures}</Tone> : "0"}</dd>
        <dt>Last consistency check</dt>
        <dd>{s.last_consistency_check_at ? `${fmtDateTime(s.last_consistency_check_at)} HKT` : NEVER}</dd>
        <dt>Consistency result</dt>
        <dd>
          {consistency ? (
            <>
              {consistency.audit_chain_ok === false ? <Tone tone="bad">Audit chain broken</Tone> : "Audit chain intact"}
              {" · "}
              {(consistency.count_mismatches?.length ?? 0) > 0 ? (
                <Tone tone="bad">{consistency.count_mismatches?.length} run(s) recounted</Tone>
              ) : (
                "No recount differences"
              )}
            </>
          ) : (
            NA
          )}
        </dd>
      </dl>
      <InlineError error={sync.error} />
    </Module>
  );
}

function JobsModule() {
  const jobs = useAdminJobs();
  const retry = useRetryJob();
  const toast = useToast();
  if (jobs.isPending) return <BlockSkeleton height={160} />;
  if (jobs.isError) return <ErrorState error={jobs.error} onRetry={() => void jobs.refetch()} />;
  const q = jobs.data;
  return (
    <Module title="Jobs">
      <dl className="kv kv--cols">
        {(["pending", "running", "done", "dead"] as const).map((k) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd className="num">{k === "dead" && q.counts.dead > 0 ? <Tone tone="bad">{fmtInt(q.counts.dead)}</Tone> : fmtInt(q.counts[k])}</dd>
          </div>
        ))}
        <div>
          <dt>Oldest pending</dt>
          <dd className="num">{q.oldest_pending_age_s === null ? NA : `${Math.round(q.oldest_pending_age_s / 60)} min`}</dd>
        </div>
      </dl>
      {q.dead.length === 0 ? (
        <EmptyState title="No dead-letter jobs" />
      ) : (
        <div className="table-wrap table-wrap--auto">
          <table className="dt dt--compact">
            <thead>
              <tr>
                <th>Job</th>
                <th>Key</th>
                <th>Error</th>
                <th className="num">Attempts</th>
                <th>Last attempt</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {q.dead.map((job: AdminJobOut) => (
                <tr key={job.id}>
                  <td>
                    {JOB_KIND_LABEL[job.kind] ?? job.kind} <span className="muted">#{job.id}</span>
                  </td>
                  <td className="mono truncate" title={job.dedupe_key ?? undefined}>
                    {job.dedupe_key ?? NA}
                  </td>
                  <td className="truncate" title={job.last_error ?? undefined}>
                    {job.last_error ?? NA}
                  </td>
                  <td className="num">{job.attempts}</td>
                  <td>{job.finished_at ? fmtDateTime(job.finished_at) : NA}</td>
                  <td className="num">
                    <button
                      type="button"
                      className="btn btn--sm"
                      disabled={retry.isPending}
                      onClick={() =>
                        retry.mutate(job.id, {
                          onSuccess: () => toast(`Job ${job.id} queued again`),
                          onError: () => toast(`Job ${job.id} could not be retried`, "bad"),
                        })
                      }
                    >
                      Retry
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <InlineError error={retry.error} />
    </Module>
  );
}

function StorageModule({ storage }: { storage: StorageStatusOut }) {
  const backup = useBackupNow();
  const toast = useToast();
  const canBackup = storage.engine === "sqlite";
  return (
    <Module
      title="Storage"
      actions={
        <button
          type="button"
          className="btn btn--sm"
          disabled={!canBackup || backup.isPending}
          title={canBackup ? undefined : "Backups are managed by Azure SQL"}
          onClick={() =>
            backup.mutate(undefined, {
              onSuccess: (r) => toast(`Backup written (${fmtBytes(r.bytes)})`),
              onError: () => toast("Backup failed", "bad"),
            })
          }
        >
          Backup now
        </button>
      }
    >
      <dl className="kv">
        <dt>Database</dt>
        <dd className="mono">{storage.database_path ?? storage.engine}</dd>
        <dt>Size · WAL</dt>
        <dd className="num">
          {storage.database_bytes === null ? NA : fmtBytes(storage.database_bytes)} · {storage.wal_bytes === null ? NA : fmtBytes(storage.wal_bytes)}
        </dd>
        <dt>Schema version</dt>
        <dd className="mono">{storage.schema_version ?? NA}</dd>
        <dt>Artifacts</dt>
        <dd>
          {storage.artifact_dir ? (
            <>
              <span className="mono">{storage.artifact_dir}</span> · {fmtInt(storage.artifact_files)} files · {fmtBytes(storage.artifact_bytes)}
            </>
          ) : (
            "Azure Blob Storage"
          )}
        </dd>
        <dt>Last backup</dt>
        <dd>
          {storage.last_backup_at ? (
            <>
              {fmtDateTime(storage.last_backup_at)} HKT · <span className="mono">{storage.last_backup_path}</span>
              {storage.last_backup_bytes !== null && <> · {fmtBytes(storage.last_backup_bytes)}</>}
            </>
          ) : canBackup ? (
            <Tone tone="warn">{NEVER}</Tone>
          ) : (
            NA
          )}
        </dd>
      </dl>
      <InlineError error={backup.error} />
    </Module>
  );
}

function IntegrityModule() {
  const chain = useAuditChain();
  return (
    <Module
      title="Integrity"
      actions={
        <button type="button" className="btn btn--sm" disabled={chain.isFetching} onClick={() => void chain.refetch()}>
          Verify now
        </button>
      }
    >
      {chain.isPending ? (
        <BlockSkeleton height={80} />
      ) : chain.isError ? (
        <ErrorState error={chain.error} onRetry={() => void chain.refetch()} />
      ) : (
        <dl className="kv">
          <dt>Audit chain</dt>
          <dd>{chain.data.ok ? <Tone tone="good">Intact</Tone> : <Tone tone="bad">Broken</Tone>}</dd>
          <dt>Events checked</dt>
          <dd className="num">{fmtInt(chain.data.checked)}</dd>
          {!chain.data.ok && (
            <>
              <dt>First break</dt>
              <dd>
                #{chain.data.first_bad_event_id} — {chain.data.reason}
              </dd>
            </>
          )}
        </dl>
      )}
    </Module>
  );
}

function HolidaysModule() {
  const holidays = useHolidays();
  const add = useAddHoliday();
  const remove = useRemoveHoliday();
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [day, setDay] = useState(hkToday());
  const [name, setName] = useState("");
  const close = () => {
    setOpen(false);
    setName("");
    add.reset();
  };
  return (
    <Module
      title="Holidays"
      actions={
        <button type="button" className="btn btn--sm" onClick={() => setOpen(true)}>
          Add company holiday
        </button>
      }
    >
      {holidays.isPending ? (
        <BlockSkeleton height={120} />
      ) : holidays.isError ? (
        <ErrorState error={holidays.error} onRetry={() => void holidays.refetch()} />
      ) : holidays.data.length === 0 ? (
        <EmptyState title="No holidays loaded" />
      ) : (
        <div className="table-wrap table-wrap--auto">
          <table className="dt dt--compact">
            <thead>
              <tr>
                <th>Date</th>
                <th>Name</th>
                <th>Source</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {holidays.data.map((h) => (
                <tr key={h.day}>
                  <td className="mono">{fmtDate(h.day)}</td>
                  <td>{h.name}</td>
                  <td>{h.source === "company" ? "Company" : "HK public"}</td>
                  <td className="num">
                    {h.source === "company" && (
                      <button
                        type="button"
                        className="btn btn--sm btn--ghost"
                        disabled={remove.isPending}
                        onClick={() =>
                          remove.mutate(h.day, {
                            onSuccess: () => toast(`Removed ${h.name}`),
                            onError: () => toast("Holiday could not be removed", "bad"),
                          })
                        }
                      >
                        Delete
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <FormDialog
        open={open}
        title="Add company holiday"
        onClose={close}
        submitLabel="Add"
        busy={add.isPending}
        submitDisabled={name.trim().length < 2}
        error={add.error}
        onSubmit={() =>
          add.mutate(
            { day, name: name.trim() },
            {
              onSuccess: () => {
                toast(`Added ${name.trim()}`);
                close();
              },
            },
          )
        }
      >
        <Field label="Date" required htmlFor="holiday-day">
          <input id="holiday-day" className="input" type="date" value={day} onChange={(e) => setDay(e.target.value)} required />
        </Field>
        <Field label="Name" required htmlFor="holiday-name">
          <input id="holiday-name" className="input" value={name} onChange={(e) => setName(e.target.value)} maxLength={200} required />
        </Field>
      </FormDialog>
    </Module>
  );
}

export default function SystemPage() {
  const { me, isAdmin } = useAccess();
  const status = useSystemStatus(isAdmin);
  if (me && !isAdmin) return <NotFoundPage />;
  return (
    <div className="page">
      <PageHeader title="System" />
      {status.isPending ? (
        <BlockSkeleton height={320} />
      ) : status.isError ? (
        <div className="card">
          <ErrorState error={status.error} onRetry={() => void status.refetch()} />
        </div>
      ) : (
        <div className="system-grid">
          <GithubModule status={status.data} />
          <SyncModule status={status.data} />
          <JobsModule />
          <StorageModule storage={status.data.storage} />
          <IntegrityModule />
          <HolidaysModule />
        </div>
      )}
    </div>
  );
}
