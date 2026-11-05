import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { PriorityBadge, PriorityCell, SlaChip } from "../components/Badges";
import { spreadLabels, niceTicks } from "../components/charts/chartUtils";
import { ProgressMeter, RunResultCell, SeverityCount } from "../components/Portfolio";
import { DqHero, ImportedCell } from "../components/RunCells";
import { STATUSES, statusMeta } from "../lib/vocab";

describe("severity visual system", () => {
  it("pairs every priority colour with a glyph and a text label", () => {
    render(<PriorityBadge value="critical" />);
    const badge = screen.getByText("Critical");
    expect(badge).toHaveClass("badge--critical");
    expect(badge.querySelector(".glyph")?.textContent).toBe("◆");
  });

  it("shows business priority first and scanner severity as secondary", () => {
    render(<PriorityCell business="medium" scanner="high" />);
    expect(screen.getByText("Medium")).toBeInTheDocument();
    expect(screen.getByText("Scanner: High")).toBeInTheDocument();
  });

  it("marks untriaged findings explicitly", () => {
    render(<PriorityCell business={null} scanner="high" />);
    expect(screen.getByText("Untriaged · scanner")).toBeInTheDocument();
  });

  it("states overdue days in text", () => {
    render(<SlaChip state="overdue" dueAt="2026-10-01T00:00:00Z" overdueDays={12} />);
    expect(screen.getByText("Overdue 12 d")).toBeInTheDocument();
  });
});

describe("data quality never reads as zero findings", () => {
  for (const status of ["missing_artifact", "unsupported_schema", "partial_import", "failed"]) {
    it(`${status}: imported cell says "Not counted" instead of 0`, () => {
      const { container } = render(<ImportedCell run={{ dq_status: status as never, imported_observation_count: 0, raw_record_count: 13 }} />);
      expect(screen.getByText(/Not counted/)).toBeInTheDocument();
      expect(container.textContent).not.toMatch(/\b0\b/);
    });
  }

  it("the hero banner explains that results are withheld", () => {
    render(
      <DqHero
        status="failed"
        messages={[{ code: "severity_unresolved", level: "error", message: "13 results without severity", file: "semgrep.sarif" }]}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Data quality failed — results not counted");
    expect(screen.getByText("severity_unresolved")).toBeInTheDocument();
  });

  it("passed runs show imported / raw counts", () => {
    render(<ImportedCell run={{ dq_status: "passed", imported_observation_count: 13, raw_record_count: 13 }} />);
    expect(screen.getByText("13")).toBeInTheDocument();
  });

  it("no hero for passing runs", () => {
    const { container } = render(<DqHero status="passed" messages={[]} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("chart utilities", () => {
  it("produces clean ticks covering the max", () => {
    expect(niceTicks(13)).toEqual([0, 5, 10, 15]);
    expect(niceTicks(0)).toEqual([0, 1]);
  });

  it("spreads colliding end labels apart while keeping order", () => {
    const out = spreadLabels([50, 52, 120], 13, 0, 200);
    expect(out[1]! - out[0]!).toBeGreaterThanOrEqual(13);
    expect(out[2]).toBe(120);
  });
});

describe("portfolio building blocks (spec 0002)", () => {
  it("severity counts always pair the shape with a number", () => {
    const { container } = render(<SeverityCount level="critical" value={0} />);
    expect(screen.getByLabelText("Critical: 0")).toHaveTextContent("0");
    expect(container.querySelector(".sev-icon--critical")).not.toBeNull();
  });

  it("30 d progress without findings in scope reads — not 0%", () => {
    render(<ProgressMeter progress={{ completed: 0, total: 0, rate: null }} />);
    expect(screen.getByText("—")).toBeInTheDocument();
    expect(screen.queryByText("0%")).toBeNull();
  });

  it("30 d progress shows rate and completed / total", () => {
    render(<ProgressMeter progress={{ completed: 3, total: 12, rate: 0.25 }} />);
    expect(screen.getByText("25%")).toBeInTheDocument();
    expect(screen.getByText("3/12")).toBeInTheDocument();
  });

  it("a quarantined run result is not counted, a pending one is pending", () => {
    const { rerender } = render(<RunResultCell run={{ result: null, result_status: "not_counted" }} />);
    expect(screen.getByText("Not counted")).toBeInTheDocument();
    rerender(<RunResultCell run={{ result: null, result_status: "pending" }} />);
    expect(screen.getByText("Pending")).toBeInTheDocument();
  });

  it("the legacy Assigned status stays readable in history", () => {
    expect(statusMeta("assigned").label).toBe("Assigned (legacy)");
    expect(STATUSES).not.toContain("assigned");
  });
});
