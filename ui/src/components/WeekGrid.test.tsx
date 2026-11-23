import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "../test-utils";
import { WeekGrid, guayaquilWallClock, layoutDay } from "./WeekGrid";

const DAYS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb"];
const weekStart = new Date(2026, 10, 30);

function item(id: string, start: string, end: string, status = "scheduled") {
  return { id, start_at: start, end_at: end, title: `Cita ${id}`, status };
}

describe("WeekGrid", () => {
  it("converts instants to Guayaquil wall-clock minutes", () => {
    expect(guayaquilWallClock("2026-12-02T08:00:00-05:00")).toEqual({
      year: 2026,
      month: 12,
      day: 2,
      minutes: 480,
    });
    expect(guayaquilWallClock("2026-12-02T13:45:00Z").minutes).toBe(525);
  });

  it("positions a block by start and duration", () => {
    const laid = layoutDay([item("1", "2026-12-02T08:00:00-05:00", "2026-12-02T08:45:00-05:00")]);
    expect(laid).toHaveLength(1);
    expect(laid[0]?.top).toBe(0);
    expect(laid[0]?.height).toBe(46);
    expect(laid[0]?.lanes).toBe(1);
  });

  it("shows overlapping appointments side by side", () => {
    const laid = layoutDay([
      item("1", "2026-12-02T08:00:00-05:00", "2026-12-02T09:00:00-05:00"),
      item("2", "2026-12-02T08:30:00-05:00", "2026-12-02T09:30:00-05:00"),
    ]);
    expect(laid.map((entry) => entry.lanes)).toEqual([2, 2]);
    expect(new Set(laid.map((entry) => entry.lane)).size).toBe(2);
  });

  it("renders six day columns and the appointment button", async () => {
    const onSelect = vi.fn();
    renderWithProviders(
      <WeekGrid
        weekStart={weekStart}
        appointments={[item("1", "2026-12-02T08:00:00-05:00", "2026-12-02T08:45:00-05:00")]}
        dayLabels={DAYS}
        onSelect={onSelect}
        openLabel={(appointment) => `Abrir ${appointment.title}`}
      />,
    );
    expect(screen.getByText("Lun")).toBeInTheDocument();
    expect(screen.getByText("Sáb")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Abrir Cita 1" }));
    expect(onSelect).toHaveBeenCalledWith("1");
  });

  it("ignores invalid and out-of-hours appointments", () => {
    expect(layoutDay([item("bad", "not-a-date", "also-bad")])).toEqual([]);
    expect(
      layoutDay([item("night", "2026-12-02T22:00:00-05:00", "2026-12-02T23:00:00-05:00")]),
    ).toEqual([]);
  });
});
