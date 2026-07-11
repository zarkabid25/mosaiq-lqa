"use client";

import React, { useRef, useCallback } from "react";
import { Button } from "@/components/ui/button";
import {
  Tooltip,
  TooltipArrow,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { Pencil, Trash2, Search, X, Plus, Loader2 } from "lucide-react";

const tooltipContentClass =
  "rounded-lg border-0 bg-[#262626] px-3 py-1.5 text-sm text-white shadow-md data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2";

type Row = {
  id: number | string;
  source: string;
  target: string;
};

type TermBaseDataTableProps = {
  loadingTermBaseRows: boolean;
  termBaseRowsError: string | null;
  termBaseRows: Row[];
  filteredRows: Row[];
  editingRowId: number | string | null;
  editedSource: string;
  editedTarget: string;
  savingRowId: number | string | null;
  deletingRowId: number | string | null;
  onSourceChange: (value: string) => void;
  onTargetChange: (value: string) => void;
  onStartEdit: (row: Row) => void;
  onSaveRow: (row: Row) => void;
  onCancelEdit: (row: Row) => void;
  onRequestDelete: (row: Row) => void;
  onAddNewRow: () => void;
  hasUnsavedRow: boolean;
  // Infinite scroll props
  hasMore: boolean;
  isLoadingMore: boolean;
  onLoadMore: () => void;
  // Search props
  searchText: string;
  onSearchChange: (value: string) => void;
};

export function TermBaseDataTable({
  loadingTermBaseRows,
  termBaseRowsError,
  termBaseRows,
  filteredRows,
  editingRowId,
  editedSource,
  editedTarget,
  savingRowId,
  deletingRowId,
  onSourceChange,
  onTargetChange,
  onStartEdit,
  onSaveRow,
  onCancelEdit,
  onRequestDelete,
  onAddNewRow,
  hasUnsavedRow,
  hasMore,
  isLoadingMore,
  onLoadMore,
  searchText,
  onSearchChange,
}: TermBaseDataTableProps) {
  const scrollContainerRef = useRef<HTMLDivElement>(null);

  // Handle scroll for infinite loading
  const handleScroll = useCallback(
    (e: React.UIEvent<HTMLDivElement>) => {
      const target = e.currentTarget;
      const scrollPercentage =
        (target.scrollTop + target.clientHeight) / target.scrollHeight;

      // Load more when scrolled to 80% of the content
      if (scrollPercentage > 0.8 && hasMore && !isLoadingMore && !loadingTermBaseRows) {
        onLoadMore();
      }
    },
    [hasMore, isLoadingMore, loadingTermBaseRows, onLoadMore]
  );
  return (
    <TooltipProvider delayDuration={150}>
    <div className="space-y-4 pt-6 border-t">
      <div className="flex items-center justify-between">
        <h4 className="text-base font-semibold text-gray-900">Term Base Data</h4>
        <Button
          size="sm"
          onClick={onAddNewRow}
          aria-label="Add new row"
          className="flex items-center gap-2 bg-[#00ab7d] hover:bg-[#00ab7d]/90 text-white disabled:bg-gray-300 disabled:text-gray-600"
          disabled={hasUnsavedRow}
        >
          <Plus className="w-4 h-4" />
          Add row
        </Button>
      </div>

      <div className="border rounded-lg overflow-hidden">
        {loadingTermBaseRows ? (
          <div className="overflow-x-auto max-h-[400px] overflow-y-auto">
            <table className="min-w-full text-left">
              <thead className="sticky top-0 bg-white z-10">
                <tr className="text-sm text-gray-500 border-b">
                  <th className="p-3">#</th>
                  <th className="p-3">Source</th>
                  <th className="p-3">Target</th>
                  <th className="p-3">Actions</th>
                </tr>
              </thead>
              <tbody>
                {[...Array(5)].map((_, index) => (
                  <tr key={`skeleton-${index}`} className="border-b">
                    <td className="p-3">
                      <div className="h-4 w-8 bg-gray-200 rounded animate-pulse" />
                    </td>
                    <td className="p-3">
                      <div className="h-4 w-full max-w-[200px] bg-gray-200 rounded animate-pulse" />
                    </td>
                    <td className="p-3">
                      <div className="h-4 w-full max-w-[200px] bg-gray-200 rounded animate-pulse" />
                    </td>
                    <td className="p-3">
                      <div className="flex items-center gap-2">
                        <div className="h-8 w-8 bg-gray-200 rounded animate-pulse" />
                        <div className="h-8 w-8 bg-gray-200 rounded animate-pulse" />
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : termBaseRowsError ? (
          <div className="p-6 text-center text-red-600">{termBaseRowsError}</div>
        ) : termBaseRows.length === 0 ? (
          <div className="p-6 text-center text-gray-600">No rows found.</div>
        ) : (
          <>
            {filteredRows.length === 0 ? (
              <div className="p-6 text-center text-gray-600">
                No rows match your search.
              </div>
            ) : (
              <div
                ref={scrollContainerRef}
                className="overflow-x-auto max-h-[400px] overflow-y-auto"
                onScroll={handleScroll}
              >
                <table className="min-w-full text-left">
                  <thead className="sticky top-0 bg-white z-10">
                    <tr className="text-sm text-gray-500 border-b">
                      <th className="p-3">#</th>
                      <th className="p-3">Source</th>
                      <th className="p-3">Target</th>
                      <th className="p-3">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredRows.map((row, index) => (
                      <tr key={row.id} className="hover:bg-gray-50">
                        <td className="p-3 text-sm text-gray-700">
                          {index + 1}
                        </td>
                        <td className="p-3 text-sm text-gray-800">
                          {editingRowId === row.id ? (
                            <input
                              className="w-full border rounded px-2 py-1 text-sm"
                              value={editedSource}
                              onChange={(e) => onSourceChange(e.target.value)}
                              disabled={savingRowId === row.id}
                            />
                          ) : (
                            row.source
                          )}
                        </td>
                        <td className="p-3 text-sm text-gray-800">
                          {editingRowId === row.id ? (
                            <input
                              className="w-full border rounded px-2 py-1 text-sm"
                              value={editedTarget}
                              onChange={(e) => onTargetChange(e.target.value)}
                              disabled={savingRowId === row.id}
                            />
                          ) : (
                            row.target
                          )}
                        </td>
                        <td className="p-3 text-sm text-gray-700">
                          <div className="flex items-center gap-2">
                            {editingRowId === row.id ? (
                              <>
                                <Button
                                  size="sm"
                                  onClick={() => onSaveRow(row)}
                                  disabled={savingRowId === row.id}
                                  className="bg-[#00ab7d] hover:bg-[#00ab7d]/90 text-white"
                                >
                                  {savingRowId === row.id ? "Saving..." : "Save"}
                                </Button>
                                <Button
                                  variant="outline"
                                  size="sm"
                                  onClick={() => onCancelEdit(row)}
                                  disabled={savingRowId === row.id}
                                >
                                  Cancel
                                </Button>
                              </>
                            ) : (
                              <>
                                <Tooltip>
                                  <TooltipTrigger asChild>
                                    <Button
                                      variant="ghost"
                                      size="sm"
                                      onClick={() => onStartEdit(row)}
                                      aria-label={`Edit row ${row.id}`}
                                      className="p-2"
                                    >
                                      <Pencil className="w-4 h-4 text-gray-700" />
                                    </Button>
                                  </TooltipTrigger>
                                  <TooltipContent side="top" sideOffset={8} className={tooltipContentClass}>
                                    Edit
                                    <TooltipArrow className="fill-[#262626]" />
                                  </TooltipContent>
                                </Tooltip>
                                <Tooltip>
                                  <TooltipTrigger asChild>
                                    <Button
                                      variant="ghost"
                                      size="sm"
                                      onClick={() => onRequestDelete(row)}
                                      disabled={deletingRowId === row.id}
                                      aria-label={`Delete row ${row.id}`}
                                      className="p-2"
                                    >
                                      {deletingRowId === row.id ? (
                                        <span className="text-sm">...</span>
                                      ) : (
                                        <Trash2 className="w-4 h-4 text-red-500" />
                                      )}
                                    </Button>
                                  </TooltipTrigger>
                                  <TooltipContent side="top" sideOffset={8} className={tooltipContentClass}>
                                    Delete
                                    <TooltipArrow className="fill-[#262626]" />
                                  </TooltipContent>
                                </Tooltip>
                              </>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {/* Loading more indicator */}
                {isLoadingMore && (
                  <div className="flex items-center justify-center p-4">
                    <Loader2 className="h-5 w-5 animate-spin text-[#00ab7d] mr-2" />
                    <span className="text-sm text-gray-600">Loading more...</span>
                  </div>
                )}
                {/* End of list indicator */}
                {!hasMore && filteredRows.length > 0 && (
                  <div className="flex items-center justify-center p-4">
                    <span className="text-sm text-gray-500">No more rows to load</span>
                  </div>
                )}
              </div>
            )}
          </>
        )}
      </div>

      {/* Footer with search */}
      <div className="flex items-center justify-between gap-2 pt-2">
        <div className="flex items-center gap-2 flex-none">
          <div className="relative w-[220px]">
            <div className="absolute left-2 top-1/2 -translate-y-1/2 pointer-events-none">
              <Search className="w-3 h-3 text-gray-400" />
            </div>
            <input
              type="text"
              value={searchText}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder="Search source or target..."
              className="w-full border rounded-xl pl-8 pr-8 h-8 text-sm placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-indigo-100"
              aria-label="Footer search source or target"
            />
            {searchText ? (
              <button
                type="button"
                onClick={() => onSearchChange("")}
                className="absolute right-2 top-1/2 -translate-y-1/2 text-gray-500 hover:text-gray-700 inline-flex items-center justify-center"
                aria-label="Clear footer search"
              >
                <X className="w-3 h-3" />
              </button>
            ) : null}
          </div>

          <div className="text-sm text-gray-600">
            Showing {filteredRows.length} of {termBaseRows.length} rows
            {hasMore && !isLoadingMore && " (scroll to load more)"}
          </div>
        </div>
      </div>
    </div>
    </TooltipProvider>
  );
}

