import clsx from "clsx";
import { type ReactNode } from "react";

export interface Column<T> {
  key: string;
  header: string;
  render: (row: T) => ReactNode;
  numeric?: boolean;
  className?: string;
}

export interface TableProps<T> {
  columns: Array<Column<T>>;
  rows: T[];
  getRowId: (row: T) => string;
  onRowClick?: (row: T) => void;
  empty?: ReactNode;
  caption: string;
  selectedId?: string | null;
}

export function Table<T>({
  columns,
  rows,
  getRowId,
  onRowClick,
  empty,
  caption,
  selectedId,
}: TableProps<T>) {
  return (
    <div className="overflow-auto rounded-md border border-border bg-surface">
      <table className="w-full border-collapse text-left">
        <caption className="type-section-label px-4 py-2 text-left">{caption}</caption>
        <thead className="sticky top-0 z-10 bg-surface">
          <tr className="border-b border-border">
            {columns.map((column) => (
              <th
                key={column.key}
                scope="col"
                className={clsx(
                  "type-section-label h-9 px-4 font-medium",
                  column.numeric && "text-right",
                  column.className,
                )}
              >
                {column.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 ? (
            <tr>
              <td colSpan={columns.length} className="p-0">
                {empty ?? null}
              </td>
            </tr>
          ) : (
            rows.map((row) => {
              const id = getRowId(row);
              return (
                <tr
                  key={id}
                  tabIndex={onRowClick ? 0 : undefined}
                  aria-selected={selectedId === id || undefined}
                  onClick={onRowClick ? () => onRowClick(row) : undefined}
                  onKeyDown={
                    onRowClick
                      ? (event) => {
                          if (event.key === "Enter" || event.key === " ") {
                            event.preventDefault();
                            onRowClick(row);
                          }
                        }
                      : undefined
                  }
                  className={clsx(
                    "h-11 border-b border-border last:border-b-0",
                    onRowClick && "cursor-pointer hover:bg-surface-2",
                    selectedId === id && "bg-accent-soft",
                  )}
                >
                  {columns.map((column) => (
                    <td
                      key={column.key}
                      className={clsx(
                        "px-4 type-small",
                        column.numeric && "tabular text-right",
                        column.className,
                      )}
                    >
                      {column.render(row)}
                    </td>
                  ))}
                </tr>
              );
            })
          )}
        </tbody>
      </table>
    </div>
  );
}
