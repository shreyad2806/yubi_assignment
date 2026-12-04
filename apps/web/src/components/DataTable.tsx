"use client";

import * as React from "react";
import {
  type ColumnDef,
  type SortingState,
  flexRender,
  getCoreRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
} from "@tanstack/react-table";
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/Button";
import { Select } from "@/components/ui/fields";
import { EmptyState, LoadingSkeleton } from "@/components/ui/states";

interface Controlled {
  /** Server/URL-controlled mode: sorting and pagination are applied by the caller. */
  sort: { id: string; desc: boolean };
  onSortChange: (s: { id: string; desc: boolean }) => void;
  page: number;
  pageSize: number;
  total: number;
  onPageChange: (p: number) => void;
  onPageSizeChange?: (n: number) => void;
}

export interface DataTableProps<T> {
  columns: ColumnDef<T, unknown>[];
  data: T[];
  caption: string;
  getRowId?: (row: T) => string;
  onRowClick?: (row: T) => void;
  rowLabel?: (row: T) => string;
  isLoading?: boolean;
  empty?: React.ReactNode;
  pageSize?: number;
  /** Hide pagination footer (e.g. tiny tables). */
  noPagination?: boolean;
  controlled?: Controlled;
  minWidth?: number;
  dense?: boolean;
  selectedId?: string | null;
}

export function DataTable<T>({
  columns,
  data,
  caption,
  getRowId,
  onRowClick,
  rowLabel,
  isLoading,
  empty,
  pageSize = 10,
  noPagination,
  controlled,
  minWidth = 760,
  dense,
  selectedId,
}: DataTableProps<T>) {
  const [sorting, setSorting] = React.useState<SortingState>([]);
  const sortingState: SortingState = controlled ? [{ id: controlled.sort.id, desc: controlled.sort.desc }] : sorting;

  const table = useReactTable({
    data,
    columns,
    getRowId,
    state: { sorting: sortingState },
    onSortingChange: (updater) => {
      const next = typeof updater === "function" ? updater(sortingState) : updater;
      if (controlled) {
        const n = next[0];
        if (n) controlled.onSortChange({ id: n.id, desc: n.desc });
      } else setSorting(next);
    },
    manualSorting: !!controlled,
    manualPagination: !!controlled,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: controlled ? undefined : getSortedRowModel(),
    getPaginationRowModel: controlled || noPagination ? undefined : getPaginationRowModel(),
    initialState: { pagination: { pageSize } },
    enableSortingRemoval: false,
  });

  const rows = table.getRowModel().rows;
  const total = controlled ? controlled.total : data.length;
  const size = controlled ? controlled.pageSize : table.getState().pagination.pageSize;
  const page = controlled ? controlled.page : table.getState().pagination.pageIndex + 1;
  const pageCount = Math.max(1, Math.ceil(total / size));
  const from = total === 0 ? 0 : (page - 1) * size + 1;
  const to = Math.min(total, page * size);

  const goto = (p: number) => {
    const clamped = Math.min(pageCount, Math.max(1, p));
    if (controlled) controlled.onPageChange(clamped);
    else table.setPageIndex(clamped - 1);
  };

  return (
    <div>
      <div className="scroll-thin overflow-x-auto">
        <table className="w-full border-collapse text-left text-[13px]" style={{ minWidth }}>
          <caption className="sr-only">{caption}</caption>
          <thead>
            {table.getHeaderGroups().map((hg) => (
              <tr key={hg.id} className="border-b border-line bg-canvas/70">
                {hg.headers.map((h) => {
                  const sorted = h.column.getIsSorted();
                  const canSort = h.column.getCanSort();
                  return (
                    <th
                      key={h.id}
                      scope="col"
                      aria-sort={sorted === "asc" ? "ascending" : sorted === "desc" ? "descending" : canSort ? "none" : undefined}
                      className={cn("whitespace-nowrap px-3 py-2 text-xs font-semibold uppercase tracking-wide text-ink-3", (h.column.columnDef.meta as { align?: string } | undefined)?.align === "right" && "text-right")}
                    >
                      {h.isPlaceholder ? null : canSort ? (
                        <button type="button" onClick={h.column.getToggleSortingHandler()} className="inline-flex items-center gap-1 rounded hover:text-ink">
                          {flexRender(h.column.columnDef.header, h.getContext())}
                          {sorted === "asc" ? <ArrowUp className="size-3" aria-hidden /> : sorted === "desc" ? <ArrowDown className="size-3" aria-hidden /> : <ArrowUpDown className="size-3 opacity-50" aria-hidden />}
                        </button>
                      ) : (
                        flexRender(h.column.columnDef.header, h.getContext())
                      )}
                    </th>
                  );
                })}
              </tr>
            ))}
          </thead>
          {!isLoading && rows.length > 0 ? (
            <tbody>
              {rows.map((row) => (
                <tr
                  key={row.id}
                  onClick={onRowClick ? () => onRowClick(row.original) : undefined}
                  onKeyDown={
                    onRowClick
                      ? (e) => {
                          if (e.key === "Enter" && e.target === e.currentTarget) onRowClick(row.original);
                        }
                      : undefined
                  }
                  tabIndex={onRowClick ? 0 : undefined}
                  aria-label={onRowClick && rowLabel ? rowLabel(row.original) : undefined}
                  aria-selected={selectedId !== undefined && selectedId !== null ? row.id === selectedId : undefined}
                  className={cn(
                    "border-b border-line last:border-0",
                    onRowClick && "cursor-pointer hover:bg-accent-soft/40 focus-visible:bg-accent-soft/60",
                    selectedId === row.id && "bg-accent-soft/50",
                  )}
                >
                  {row.getVisibleCells().map((cell) => (
                    <td key={cell.id} className={cn("px-3 align-middle text-ink-2", dense ? "py-2" : "py-2.5", (cell.column.columnDef.meta as { align?: string } | undefined)?.align === "right" && "text-right")}>
                      {flexRender(cell.column.columnDef.cell, cell.getContext())}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          ) : null}
        </table>
      </div>
      {isLoading ? <LoadingSkeleton rows={Math.min(size, 6)} label={`Loading ${caption}`} /> : null}
      {!isLoading && rows.length === 0 ? (empty ?? <EmptyState title="No results" description="Nothing matches the current view." />) : null}
      {!noPagination && !isLoading && total > 0 ? (
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-3 py-2.5 text-[13px] text-ink-3">
          <span className="tnum" aria-live="polite">
            {from}–{to} of {total}
          </span>
          <div className="flex items-center gap-2">
            {controlled?.onPageSizeChange ? (
              <Select
                label="Rows per page"
                value={String(size)}
                onChange={(v) => controlled.onPageSizeChange?.(Number(v))}
                options={[15, 25, 50].map((n) => ({ value: String(n), label: `${n} / page` }))}
                className="w-28"
              />
            ) : null}
            <Button size="sm" onClick={() => goto(page - 1)} disabled={page <= 1} aria-label="Previous page">
              <ChevronLeft className="size-4" aria-hidden />
            </Button>
            <span className="tnum min-w-16 text-center">
              Page {page} / {pageCount}
            </span>
            <Button size="sm" onClick={() => goto(page + 1)} disabled={page >= pageCount} aria-label="Next page">
              <ChevronRight className="size-4" aria-hidden />
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
