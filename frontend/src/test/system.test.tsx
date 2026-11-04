import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import type { JobQueueOut, SystemStatusOut } from "../api/types";
import { SyncBadge } from "../components/Badges";

const status: SystemStatusOut = {
  github: { credential: "none", configured: false, org: "csop-ai", rate_limit_remaining: null, last_error: null },
  sync: {
    last_reconcile_at: null,
    next_reconcile_at: null,
    interval_minutes: 15,
    lookback_hours: 48,
    consecutive_failures: 3,
    health: "failing",
    last_consistency_check_at: null,
    last_consistency_result: null,
  },
  storage: {
    engine: "sqlite",
    database_path: "/data/sscc-dev.db",
    database_bytes: 1048576,
    wal_bytes: null,
    schema_version: "0002",
    artifact_dir: "/data/.sscc-blobs",
    artifact_bytes: 0,
    artifact_files: 0,
    backup_dir: "/data/backups",
    last_backup_at: null,
    last_backup_path: null,
    last_backup_bytes: null,
  },
  generated_at: "2026-11-04T08:00:00Z",
};

const jobs: JobQueueOut = { counts: { pending: 0, running: 0, done: 12, dead: 0 }, oldest_pending_age_s: null, dead: [] };

const query = <T,>(data: T) => ({ data, isPending: false, isError: false, isFetching: false, error: null, refetch: vi.fn() });
const mutation = () => ({ mutate: vi.fn(), isPending: false, error: null, reset: vi.fn() });

let admin = true;
vi.mock("../lib/access", () => ({
  useAccess: () => ({ me: { global_role: admin ? "security_admin" : "assignee" }, isAdmin: admin }),
}));
vi.mock("../api/hooks", () => ({
  useSystemStatus: () => query(status),
  useAdminJobs: () => query(jobs),
  useAuditChain: () => query({ ok: true, checked: 245, first_bad_event_id: null, reason: null }),
  useHolidays: () => query([{ day: "2026-12-25", name: "Christmas Day", source: "hk_public" }]),
  useSyncNow: mutation,
  useRetryJob: mutation,
  useBackupNow: mutation,
  useAddHoliday: mutation,
  useRemoveHoliday: mutation,
}));

const { default: SystemPage } = await import("../pages/SystemPage");

describe("sync badge", () => {
  it("never shows a time when there was no sync", () => {
    render(
      <MemoryRouter>
        <SyncBadge health="never" lastSyncAt={null} />
      </MemoryRouter>,
    );
    expect(screen.getByRole("link")).toHaveTextContent("Last sync — · Never synced");
    expect(screen.getByRole("link")).toHaveAttribute("href", "/system");
  });

  it("shows health tone for a failing sync", () => {
    render(
      <MemoryRouter>
        <SyncBadge health="failing" lastSyncAt="2026-11-03T02:00:00Z" />
      </MemoryRouter>,
    );
    expect(screen.getByRole("link")).toHaveClass("chip--bad");
    expect(screen.getByRole("link")).toHaveTextContent(/Failing/);
  });
});

describe("system page", () => {
  it("renders status words, never zeros, when nothing is configured", () => {
    admin = true;
    render(
      <MemoryRouter>
        <SystemPage />
      </MemoryRouter>,
    );
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("System");
    expect(screen.getByText("Not configured")).toBeInTheDocument();
    expect(screen.getAllByText("Never").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText("Failing")).toBeInTheDocument();
    expect(screen.getByText("No dead-letter jobs")).toBeInTheDocument();
    expect(screen.getByText("Intact")).toBeInTheDocument();
    const sync = screen.getByRole("button", { name: "Sync now" });
    expect(sync).toBeDisabled();
    expect(sync).toHaveAttribute("title", "GitHub is not configured");
    expect(document.querySelector(".page-sub")).toBeNull();
    expect(document.querySelector("[style]")).toBeNull();
  });

  it("is not found for non-admins", () => {
    admin = false;
    render(
      <MemoryRouter>
        <SystemPage />
      </MemoryRouter>,
    );
    expect(screen.getByText("Page not found")).toBeInTheDocument();
  });
});
