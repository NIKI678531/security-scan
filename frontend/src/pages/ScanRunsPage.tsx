import { useCallback } from "react";
import { Link, useNavigate } from "react-router-dom";

import { useApplications, useScanRuns } from "../api/hooks";
import { ConclusionText, DqBadge } from "../components/Badges";
import { ExternalLink, MultiSelect, Pagination, SearchInput, SortHeader } from "../components/Controls";
import { PageHeader } from "../components/Layout";
import { ImportedCell } from "../components/RunCells";
import { EmptyState, ErrorState, TableSkeleton } from "../components/States";
import { fmtDateTime, hkToday, shortSha } from "../lib/format";
import { nextSort, useUrlFilters } from "../lib/url";
import { DQ_META, humanize } from "../lib/vocab";

const DATE_PRESETS = [
  { key: "7", label: "7 d" },
  { key: "30", label: "30 d" },
  { key: "90", label: "90 d" },
];

export default function ScanRunsPage() {
  const f = useUrlFilters();
  const navigate = useNavigate();
  const apps = useApplications();
  const sort = f.get("sort") || "-completed_at";
  const page = f.getNumber("page", 1);
  const pageSize = f.getNumber("page_size", 50);
  const runs = useScanRuns({ ...f.asParams, sort, page, page_size: pageSize });

  const onSort = useCallback((key: string) => f.update({ sort: nextSort(sort, key) || null }), [f, sort]);
  const preset = f.get("date_from") && !f.get("date_to") ? DATE_PRESETS.find((p) => f.get("date_from") === hkToday(-Number(p.key)))?.key : undefined;

  return (
    <div className="page">
      <PageHeader
        title="Scan Runs"
        subtitle="GitHub Actions workflow runs imported from the read-only GitHub App. Job logs stay in GitHub."
      />

      <div className="toolbar" role="search" aria-label="Filter scan runs">
        <SearchInput
          value={f.get("q")}
          onCommit={(q) => f.update({ q })}
          placeholder="Workflow, branch, commit, run #"
          label="Search scan runs"
        />
        <select
          className="select"
          aria-label="Application"
          value={f.get("application_id")}
          onChange={(e) => f.update({ application_id: e.target.value || null })}
        >
          <option value="">All applications</option>
          {(apps.data ?? []).map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
        <MultiSelect
          label="Data quality"
          options={Object.entries(DQ_META).map(([value, meta]) => ({ value, label: meta.label }))}
          selected={f.getList("dq_status")}
          onChange={(values) => f.update({ dq_status: values })}
        />
        <select
          className="select"
          aria-label="Conclusion"
          value={f.get("conclusion")}
          onChange={(e) => f.update({ conclusion: e.target.value || null })}
        >
          <option value="">Any conclusion</option>
          {["success", "failure", "cancelled", "skipped", "timed_out"].map((c) => (
            <option key={c} value={c}>
              {humanize(c)}
            </option>
          ))}
        </select>
        <input
          className="input"
          style={{ width: 150 }}
          aria-label="Branch"
          placeholder="Branch"
          defaultValue={f.get("branch")}
          key={f.get("branch")}
          maxLength={200}
          onBlur={(e) => f.update({ branch: e.target.value.trim() || null })}
          onKeyDown={(e) => {
            if (e.key === "Enter") f.update({ branch: (e.target as HTMLInputElement).value.trim() || null });
          }}
        />
        <label className="checkbox">
          <input
            type="checkbox"
            checked={f.get("default_branch_only") === "true"}
            onChange={(e) => f.update({ default_branch_only: e.target.checked ? "true" : null })}
          />
          Default branch only
        </label>
        <span className="toolbar__sep" aria-hidden="true" />
        <div className="toolbar__group" role="group" aria-label="Completed within">
          {DATE_PRESETS.map((p) => (
            <button
              key={p.key}
              type="button"
              className="btn btn--sm"
              aria-pressed={preset === p.key}
              onClick={() => f.update({ date_from: preset === p.key ? null : hkToday(-Number(p.key)), date_to: null })}
            >
              {p.label}
            </button>
          ))}
          <input
            type="date"
            className="input input--sm"
            aria-label="Completed from"
            value={f.get("date_from")}
            onChange={(e) => f.update({ date_from: e.target.value || null })}
          />
          <span className="muted">–</span>
          <input
            type="date"
            className="input input--sm"
            aria-label="Completed to"
            value={f.get("date_to")}
            onChange={(e) => f.update({ date_to: e.target.value || null })}
          />
        </div>
        <span className="spacer" />
        {f.raw && (
          <button type="button" className="btn btn--sm btn--ghost" onClick={() => f.replaceAll("")}>
            Clear filters
          </button>
        )}
      </div>

      <section className="card" aria-label="Scan runs">
        {runs.isPending ? (
          <TableSkeleton cols={9} />
        ) : runs.isError ? (
          <ErrorState error={runs.error} onRetry={() => void runs.refetch()} />
        ) : runs.data.items.length === 0 ? (
          <EmptyState title="No scan runs match these filters">
            Widen the date range or clear filters. Runs appear here within 15 minutes of completing in GitHub.
          </EmptyState>
        ) : (
          <>
            <div className={`table-wrap${runs.isFetching ? " is-fetching" : ""}`}>
              <table className="dt">
                <thead>
                  <tr>
                    <th>Application</th>
                    <SortHeader label="Workflow" sortKey="workflow" current={sort} onSort={onSort} />
                    <th className="col-opt">Repository</th>
                    <th>Branch · commit</th>
                    <th className="col-opt-lg">Env</th>
                    <SortHeader label="Started" sortKey="started_at" current={sort} onSort={onSort} className="col-opt-lg" />
                    <SortHeader label="Completed" sortKey="completed_at" current={sort} onSort={onSort} />
                    <th>Conclusion</th>
                    <th className="col-opt">Artifacts</th>
                    <th className="num">Imported</th>
                    <SortHeader label="Data quality" sortKey="dq_status" current={sort} onSort={onSort} />
                    <th className="col-opt-lg">Error reason</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.data.items.map((r) => (
                    <tr
                      key={r.id}
                      className="is-clickable"
                      onClick={(e) => {
                        if ((e.target as HTMLElement).closest("a,button")) return;
                        navigate(`/scan-runs/${r.id}`);
                      }}
                    >
                      <td className="nowrap">{r.application_name}</td>
                      <td style={{ maxWidth: 260 }}>
                        <Link to={`/scan-runs/${r.id}`} className="cell-title" title={r.workflow_name}>
                          {r.workflow_name}
                        </Link>
                        <span className="sub">
                          #{r.run_number ?? "—"}
                          {r.run_attempt > 1 ? ` · attempt ${r.run_attempt}` : ""} · {r.event ?? "—"} ·{" "}
                          <ExternalLink href={r.html_url}>GitHub</ExternalLink>
                        </span>
                      </td>
                      <td className="col-opt nowrap muted">{r.repository}</td>
                      <td className="nowrap">
                        <span className="mono" title={r.head_branch ?? undefined}>
                          {r.head_branch ?? "—"}
                        </span>
                        {r.is_default_branch && (
                          <span className="tag" style={{ marginLeft: 5 }} title="Default branch — counts toward official backlog">
                            DEFAULT
                          </span>
                        )}
                        <span className="sub mono">{shortSha(r.head_sha)}</span>
                      </td>
                      <td className="col-opt-lg">{r.environment ?? <span className="muted">—</span>}</td>
                      <td className="col-opt-lg tabular nowrap">{fmtDateTime(r.started_at)}</td>
                      <td className="tabular nowrap">{fmtDateTime(r.completed_at)}</td>
                      <td>
                        <ConclusionText value={r.conclusion} />
                      </td>
                      <td className="col-opt nowrap">
                        <span className={r.artifact_status === "missing" || r.artifact_status === "expired" ? "mismatch" : undefined}>
                          {humanize(r.artifact_status)}
                        </span>
                        <span className="sub">{r.artifact_count} file(s)</span>
                      </td>
                      <td className="num nowrap">
                        <ImportedCell run={r} />
                      </td>
                      <td>
                        <DqBadge value={r.dq_status} />
                      </td>
                      <td className="col-opt-lg" style={{ maxWidth: 260 }}>
                        <span className="truncate" style={{ display: "block" }} title={r.dq_summary ?? undefined}>
                          {r.dq_summary ?? <span className="muted">—</span>}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination
              page={page}
              pageSize={pageSize}
              total={runs.data.total}
              onPage={(p) => f.update({ page: p })}
              onPageSize={(size) => f.update({ page_size: size })}
            />
          </>
        )}
      </section>
    </div>
  );
}
