import { render, screen, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { KpiBand } from "../components/KpiBand";
import { CountOrDash, DataUpdated, Ring, Spill } from "../components/ui";
import { I18nProvider } from "../i18n/Provider";
import type { Lang } from "../i18n";
import { GroupCard, PendingGroup } from "../pages/findings/Groups";
import { RunStatusTag } from "../pages/findings/RunsCard";
import { findingGroup } from "./fixtures";

vi.mock("../api/hooks", () => ({ useFindingList: () => ({ data: undefined, isFetching: false }) }));

function wrap(node: ReactNode, lang: Lang = "zh-CN") {
  return render(
    <I18nProvider initial={lang}>
      <MemoryRouter>{node}</MemoryRouter>
    </I18nProvider>,
  );
}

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
    wrap(<RunStatusTag run={{ status: "not_counted", counted: false, dq_status: "partial_import" }} />);
    expect(screen.getByText("⊘ 不计数")).toBeInTheDocument();
  });

  it("a not-onboarded Application lists — instead of counts", () => {
    const g = findingGroup();
    wrap(<PendingGroup app={{ ...g.application, onboarding_status: "not_onboarded" }} onEditOwners={null} />);
    expect(screen.getByText("未接入")).toBeInTheDocument();
    document.querySelectorAll(".spill b").forEach((b) => expect(b.textContent).toBe("—"));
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

describe("Findings group (ADR 0023: no remediation package on Findings)", () => {
  it("lists the rows with plain-language names and no package action", () => {
    const g = findingGroup();
    wrap(
      <GroupCard
        group={g}
        open
        onToggle={() => undefined}
        filtered={false}
        selected={new Map()}
        onSelect={() => undefined}
        sort="sev"
        dir="asc"
        onSort={() => undefined}
        listParams={{}}
        onEditOwners={null}
      />,
    );
    const card = screen.getByRole("region", { name: "Datafabric2" });
    expect(within(card).getByRole("link", { name: "Pillow 图像库缓冲区溢出" })).toHaveAttribute("href", "/findings/13");
    expect(within(card).getByText("UAT · 结果不完整")).toBeInTheDocument();
    expect(within(card).queryByText(/整改包/)).toBeNull();
    expect(within(card).getByRole("link", { name: "RUN-17000000267" })).toHaveAttribute("href", "/findings/runs/267");
  });
});

describe("language", () => {
  it("renders the same component in English", () => {
    wrap(<RunStatusTag run={{ status: "ok", counted: true, dq_status: "passed" }} />, "en");
    expect(screen.getByText("Succeeded")).toBeInTheDocument();
  });
});
