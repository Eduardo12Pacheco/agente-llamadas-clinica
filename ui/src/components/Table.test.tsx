import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Table, type Column } from "./Table";

interface Row {
  id: string;
  name: string;
  count: number;
}

const columns: Array<Column<Row>> = [
  { key: "name", header: "Nombre", render: (row) => row.name },
  { key: "count", header: "Total", render: (row) => row.count, numeric: true },
];

describe("Table", () => {
  it("renders headers, rows and numeric alignment", () => {
    render(
      <Table
        caption="Llamadas recientes"
        columns={columns}
        rows={[{ id: "A", name: "Ana", count: 2 }]}
        getRowId={(row) => row.id}
      />,
    );
    expect(screen.getByRole("table", { name: "Llamadas recientes" })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Total" }).className).toContain("text-right");
    expect(screen.getByRole("cell", { name: "Ana" })).toBeInTheDocument();
  });

  it("opens a row with the keyboard and shows the empty state", async () => {
    const user = userEvent.setup();
    const onRowClick = vi.fn();
    const { rerender } = render(
      <Table
        caption="Tabla"
        columns={columns}
        rows={[{ id: "A", name: "Ana", count: 2 }]}
        getRowId={(row) => row.id}
        onRowClick={onRowClick}
      />,
    );
    const row = screen.getByRole("row", { name: /Ana/ });
    row.focus();
    await user.keyboard("{Enter}");
    expect(onRowClick).toHaveBeenCalledOnce();
    rerender(
      <Table
        caption="Tabla"
        columns={columns}
        rows={[]}
        getRowId={(row) => row.id}
        empty={<p>Sin filas</p>}
      />,
    );
    expect(screen.getByText("Sin filas")).toBeInTheDocument();
  });
});
