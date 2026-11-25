import { render, screen, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import type { ManualInfo } from "../api/types";
import { KpiBand } from "../components/KpiBand";
import { CountOrDash, DataUpdated, Ring, Spill } from "../components/ui";
import { I18nProvider } from "../i18n/Provider";
import type { Lang } from "../i18n";
import { filterDefaults, listDefaults } from "../lib/filters";
import { FindingsFilterCard } from "../pages/findings/FilterCard";
import { GroupCard, PendingGroup, type GroupActions } from "../pages/findings/Groups";
import { RunStatusTag } from "../pages/findings/RunsCard";
import { findingGroup, laneCard, SLA_POLICY } from "./fixtures";

vi.mock("../api/hooks", () => ({
  useLane: () => ({ data: undefined, isFetching: false }),
  useScope: () => ({ data: undefined, isFetching: false }),
}));

function wrap(node: ReactNode, lang: Lang = "zh-CN") {
  return render(
    <I18nProvider initial={lang}>
      <MemoryRouter>{node}</MemoryRouter>
    </I18nProvider>,
  );
}

const actions = (): GroupActions => ({ onOwners: vi.fn(), onPackage: vi.fn(), onUpload: vi.fn() });

const MANUAL: ManualInfo = {
  upload_id: 1,
  status: "draft",
  method: "report",
  test_type: "pentest",
  tool_vendor: "Acme",
  test_completed_on: "2026-11-20",
  version_ref: null,
  notes: null,
  uploaded_by: "Niki Li",
  uploaded_at: "2026-11-21T02:00:00Z",
  confirmed_by: null,
  confirmed_at: null,
  voided_by: null,
  voided_at: null,
  void_reason: null,
  row_version: 1,
};

describe("count-or-status (CLAUDE.md iron rule 3)", () => {
  it("KPI band without data shows — in every cell, never 0", () => {
    wrap(<KpiBand kpis={null} label="KPI" withDueSoon drillable={() => false} onDrill={() => undefined} />);
    const band = screen.getByRole("region", { name: "KPI" });
    const values = band.querySelectorAll(".kpi__value");
    expect(values.length).toBe(10);
    values.forEach((v) => expect(v.textContent).toBe("—"));
  });

  it("severity pills and rings show — for unknown and 0 for a real zero", () => {
    wrap(
      <>
        <Spill sev="critical" n={null} />
        <Spill sev="high" n={0} />
        <Ring kind="todo" n={null} />
        <CountOrDash value={undefined} />
      </>,
    );
    expect(document.querySelector(".spill--critical b")?.textContent).toBe("—");
    expect(document.querySelector(".spill--high b")?.textContent).toBe("0");
    expect(screen.getByRole("img", { name: "待整改 —" })).toBeInTheDocument();
  });

  it("a Run that was not counted says so instead of showing a number", () => {
    wrap(<RunStatusTag run={{ status: "not_counted", counted: false, dq_status: "partial_import", manual: null }} />);
    expect(screen.getByText("⊘ 不计数")).toBeInTheDocument();
  });

  it("a manual upload shows its own status: a draft is 待确认, never counted", () => {
    wrap(<RunStatusTag run={{ status: "ok", counted: true, dq_status: "passed", manual: MANUAL }} />);
    expect(screen.getByText("待确认")).toBeInTheDocument();
  });

  it("a not-onboarded Application lists — instead of counts and can take a manual upload", () => {
    const g = findingGroup();
    const acts = actions();
    wrap(
      <PendingGroup
        app={{ ...g.application, onboarding_status: "not_onboarded", counts: null, sla_policy: SLA_POLICY, permissions: g.permissions }}
        permissions={g.permissions}
        actions={acts}
      />,
    );
    expect(screen.getByText("未接入")).toBeInTheDocument();
    document.querySelectorAll(".spill b").forEach((b) => expect(b.textContent).toBe("—"));
    screen.getByRole("button", { name: "上传扫描结果" }).click();
    expect(acts.onUpload).toHaveBeenCalledWith("datafabric2");
  });
});

describe("data freshness badge", () => {
  it("shows the HKT time, and the old time with a warning when refresh fails", () => {
    const { rerender } = wrap(<DataUpdated at="2026-11-20T07:40:00Z" />);
    expect(screen.getByText(/2026-11-20 15:40/)).toBeInTheDocument();
    rerender(
      <I18nProvider initial="zh-CN">
        <DataUpdated at="2026-11-20T07:40:00Z" failedSince="2026-11-20T07:41:00Z" />
      </I18nProvider>,
    );
    expect(screen.getByText(/更新失败/)).toBeInTheDocument();
  });
});

describe("Findings group (Spec 0014, ADR 0035 D5)", () => {
  const renderGroup = (group = findingGroup(), acts = actions()) =>
    wrap(<GroupCard group={group} open onToggle={() => undefined} filtered={false} lanes={["todo", "done"]} params={{}} cardSort="urgency" actions={acts} />);

  it("shows the To do | Done columns with plain-language names, Priority and no ticks", () => {
    renderGroup(findingGroup([laneCard()], [laneCard({ id: 14, key: "F-000014", name: "已修复的问题", state: "done", sla_state: "done", done_at: "2026-11-01T00:00:00Z" })]));
    const card = screen.getByRole("region", { name: "Datafabric2" });
    expect(within(card).getByRole("link", { name: "Pillow 图像库缓冲区溢出" })).toHaveAttribute("href", "/findings/13");
    expect(within(card).getByRole("link", { name: "已修复的问题" })).toHaveAttribute("href", "/findings/14");
    expect(within(card).getByText("UAT · 结果不完整")).toBeInTheDocument();
    expect(within(card).getByText("P0")).toBeInTheDocument();
    expect(within(card).getByRole("link", { name: "RUN-17000000267" })).toHaveAttribute("href", "/findings/runs/267");
    expect(within(card).queryByRole("checkbox")).toBeNull();
  });

  it("downloads one package per Application with all its To do Findings", () => {
    const acts = actions();
    renderGroup(findingGroup(), acts);
    screen.getByRole("button", { name: "下载整改包（1）" }).click();
    expect(acts.onPackage).toHaveBeenCalledWith(expect.objectContaining({ id: "datafabric2" }), 1);
  });

  it("has no package button without the permission or without To do Findings", () => {
    const g = findingGroup();
    renderGroup({ ...g, permissions: { ...g.permissions, package: false } });
    expect(screen.queryByRole("button", { name: /整改包/ })).toBeNull();
  });
});

describe("Findings filter card", () => {
  it("a quick view sets the state and the preset in one URL update", () => {
    const calls = { filter: vi.fn(), list: vi.fn(), both: vi.fn() };
    wrap(
      <FindingsFilterCard
        filter={filterDefaults("findings")}
        list={listDefaults()}
        onFilter={calls.filter}
        onList={calls.list}
        onBoth={calls.both}
        onClear={() => undefined}
        canBulkSla={false}
        onBulkSla={() => undefined}
        canBulkPriority={false}
        onBulkPriority={() => undefined}
      />,
    );
    screen.getByRole("button", { name: "已逾期" }).click();
    expect(calls.both).toHaveBeenCalledWith(expect.objectContaining({ state: "to_do" }), expect.objectContaining({ preset: "overdue", sla: "all" }));
    expect(calls.filter).not.toHaveBeenCalled();
    expect(calls.list).not.toHaveBeenCalled();
  });
});

describe("language", () => {
  it("renders the same component in English", () => {
    wrap(<RunStatusTag run={{ status: "ok", counted: true, dq_status: "passed", manual: null }} />, "en");
    expect(screen.getByText("Succeeded")).toBeInTheDocument();
  });
});
