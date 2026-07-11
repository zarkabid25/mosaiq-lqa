"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, CheckCircle2, CloudUpload, Files, Layers, RotateCcw, Trash2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { AnimatedCheckbox } from "@/components/ui/animated-checkbox";
import { ConfirmationModal } from "@/components/clients/confirmation-modal";
import { toast } from "@/lib/toast";
import {
  MERGE_MAX_FILES,
  buildMergeErrorMessage,
  getFileExtension,
  headersMatch,
  isMergeSupportedExtension,
} from "@/lib/file-merge";
import { useMultiFileJob } from "./multi-file-context";
import type { FileTab } from "./types";

type RowSelectability =
  | { showCheckbox: false }
  | { showCheckbox: true; selectable: true }
  | { showCheckbox: true; selectable: false; reason: string };

const HEADER_PRECHECK_EXTENSIONS = new Set([".csv", ".xlsx"]);

function fileNameOf(tab: FileTab): string {
  return tab.fileUpload?.original_name ?? tab.originalFile?.name ?? "";
}

function rowSelectability(
  tab: FileTab,
  lockedExt: string | null,
  selectedSize: number,
  isSelected: boolean,
  groupCounts: Map<string, number>,
): RowSelectability {
  const name = fileNameOf(tab);
  if (!isMergeSupportedExtension(name)) {
    return { showCheckbox: false };
  }
  // No sibling of the same extension — nothing to merge this with, so don't
  // surface a checkbox at all (e.g. a lone .xlsx, or the merged file when
  // it's the only one left of its kind).
  const ext = getFileExtension(name);
  if ((groupCounts.get(ext) ?? 0) < 2) {
    return { showCheckbox: false };
  }
  if (tab.status !== "uploaded") {
    return {
      showCheckbox: true,
      selectable: false,
      reason:
        tab.status === "completed"
          ? "Already submitted"
          : "Wait for upload to finish",
    };
  }
  if (lockedExt && ext !== lockedExt) {
    return {
      showCheckbox: true,
      selectable: false,
      reason: "Only files with the same extension can be merged",
    };
  }
  // Cap reached — block NEW selections, but always allow unchecking an
  // already-selected row.
  if (!isSelected && selectedSize >= MERGE_MAX_FILES) {
    return {
      showCheckbox: true,
      selectable: false,
      reason: `You can merge up to ${MERGE_MAX_FILES} files at once`,
    };
  }
  return { showCheckbox: true, selectable: true };
}

export function FileListSidebar() {
  const {
    state,
    project,
    addFiles,
    setActiveTab,
    removeTab,
    retryUpload,
    mergeTabs,
  } = useMultiFileJob();
  const inputRef = useRef<HTMLInputElement | null>(null);

  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [mergeConfirmOpen, setMergeConfirmOpen] = useState(false);
  const [isMerging, setIsMerging] = useState(false);

  // Drop selections that vanish from state.tabs (e.g. user trashed a file).
  useEffect(() => {
    setSelectedIds((prev) => {
      const ids = new Set(state.tabs.map((t) => t.id));
      const next = new Set(Array.from(prev).filter((id) => ids.has(id)));
      return next.size === prev.size ? prev : next;
    });
  }, [state.tabs]);

  // Selection in sidebar order (= upload order, = order sent to the API).
  const selectedTabs = useMemo(
    () => state.tabs.filter((t) => selectedIds.has(t.id)),
    [state.tabs, selectedIds],
  );

  const lockedExt = selectedTabs.length > 0
    ? getFileExtension(fileNameOf(selectedTabs[0]))
    : null;

  // Count of merge-eligible tabs per extension. A row only gets a checkbox
  // when it has at least one same-extension sibling — a lone file has
  // nothing to merge with.
  const groupCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const t of state.tabs) {
      if (t.status !== "uploaded") continue;
      const name = fileNameOf(t);
      if (!isMergeSupportedExtension(name)) continue;
      const ext = getFileExtension(name);
      counts.set(ext, (counts.get(ext) ?? 0) + 1);
    }
    return counts;
  }, [state.tabs]);

  // Extensions that have 2+ uploaded files in the list — these are the
  // groups the user can pick "select all" on. Stored as a stable array so
  // chips render in insertion order.
  const mergeableGroups = useMemo(() => {
    const groups: Array<{ ext: string; count: number }> = [];
    for (const [ext, count] of groupCounts) {
      if (count >= 2) groups.push({ ext, count });
    }
    return groups;
  }, [groupCounts]);

  const selectAllOfExtension = (ext: string) => {
    const ids = state.tabs
      .filter(
        (t) =>
          t.status === "uploaded" &&
          isMergeSupportedExtension(fileNameOf(t)) &&
          getFileExtension(fileNameOf(t)) === ext,
      )
      .slice(0, MERGE_MAX_FILES)
      .map((t) => t.id);
    setSelectedIds(new Set(ids));
  };

  const toggleSelected = (id: string) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const clearSelection = () => setSelectedIds(new Set());

  // All tabs of the locked extension that are eligible to participate in the
  // merge (uploaded, supported format, same ext as the first selected). Used
  // by the "Select all" affordance — same-format-only is naturally enforced
  // because lockedExt is the first selection's extension.
  const eligibleSameExtTabs = useMemo(() => {
    if (!lockedExt) return [] as FileTab[];
    return state.tabs.filter(
      (t) =>
        t.status === "uploaded" &&
        isMergeSupportedExtension(fileNameOf(t)) &&
        getFileExtension(fileNameOf(t)) === lockedExt,
    );
  }, [state.tabs, lockedExt]);

  const eligibleCount = eligibleSameExtTabs.length;
  // Up to the merge cap. Select-all picks the FIRST N in sidebar order so the
  // structural template (first id sent to the API) stays predictable.
  const targetSelectAllCount = Math.min(eligibleCount, MERGE_MAX_FILES);
  const targetSelectAllIds = useMemo(
    () => eligibleSameExtTabs.slice(0, targetSelectAllCount).map((t) => t.id),
    [eligibleSameExtTabs, targetSelectAllCount],
  );
  const isAtSelectAllTarget =
    targetSelectAllCount > 0 &&
    selectedIds.size === targetSelectAllCount &&
    targetSelectAllIds.every((id) => selectedIds.has(id));

  const handleToggleSelectAll = () => {
    if (isAtSelectAllTarget) {
      clearSelection();
      return;
    }
    setSelectedIds(new Set(targetSelectAllIds));
  };

  const tooManySelected = selectedTabs.length > MERGE_MAX_FILES;
  const firstSelectedName = selectedTabs[0] ? fileNameOf(selectedTabs[0]) : "";

  const handleConfirmMerge = async () => {
    // Client-side header precheck for CSV / XLSX — saves a round trip when the
    // user has selected files with mismatched columns. Server enforces too.
    if (lockedExt && HEADER_PRECHECK_EXTENSIONS.has(lockedExt)) {
      const expected = selectedTabs[0].fileUpload?.headers ?? [];
      for (let i = 1; i < selectedTabs.length; i++) {
        const got = selectedTabs[i].fileUpload?.headers ?? [];
        if (!headersMatch(expected, got)) {
          toast.error(
            buildMergeErrorMessage(
              "COLUMN_MISMATCH",
              {
                file_name: fileNameOf(selectedTabs[i]),
                expected_columns: expected,
                got_columns: got,
              },
              "Selected files have different columns",
            ),
          );
          return;
        }
      }
    }

    setIsMerging(true);
    try {
      await mergeTabs(Array.from(selectedIds));
      clearSelection();
      setMergeConfirmOpen(false);
    } catch {
      // toast surfaced inside mergeTabs; keep modal open so user can cancel
    } finally {
      setIsMerging(false);
    }
  };

  return (
    <>
      <aside className="flex h-full w-[280px] shrink-0 flex-col gap-[16px] border-r border-[#f0f2f4] bg-white px-[20px] py-[16px]">
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          className="flex h-[34px] w-full items-center justify-center gap-[10px] overflow-hidden rounded-[8px] border-[1.3px] border-[rgba(8,31,64,0.06)] bg-white py-[13px] transition-colors hover:bg-[#f5f6f8]"
        >
          <CloudUpload className="h-4 w-4 text-[rgba(8,31,64,0.8)]" strokeWidth={1.5} />
          <span className="text-[12px] font-medium tracking-[0.5px] text-[rgba(8,31,64,0.8)]">
            Upload file(s)
          </span>
        </button>
        <input
          ref={inputRef}
          type="file"
          multiple
          className="hidden"
          accept=".xlf,.xliff,.mqxliff,.mxliff,.sdlxliff,.xlsx,.csv,.tsv"
          onChange={(e) => {
            if (e.target.files && e.target.files.length > 0) {
              addFiles(e.target.files);
              e.target.value = "";
            }
          }}
        />

        {selectedIds.size >= 1 && (
          <div className="shrink-0 flex flex-col gap-[10px] rounded-[8px] border border-[rgba(31,170,115,0.25)] bg-[rgba(31,170,115,0.06)] px-[10px] py-[8px]">
            <div className="flex items-center justify-between gap-[6px]">
              <span className="truncate text-[11px] font-medium text-[#081f40]">
                <span className="tabular-nums">{selectedIds.size}</span>
                <span className="text-[rgba(8,31,64,0.55)]"> / {targetSelectAllCount}</span>
                {lockedExt && (
                  <span className="ml-[4px] text-[rgba(8,31,64,0.55)]">{lockedExt}</span>
                )}
              </span>
              <div className="flex shrink-0 items-center gap-[10px]">
                {targetSelectAllCount > 1 && (
                  <button
                    type="button"
                    onClick={handleToggleSelectAll}
                    disabled={isMerging}
                    title={
                      eligibleCount > MERGE_MAX_FILES
                        ? `Selects the first ${MERGE_MAX_FILES} ${lockedExt} files (merge cap)`
                        : undefined
                    }
                    className="text-[11px] font-medium text-[#1faa73] underline-offset-2 hover:underline disabled:opacity-50"
                  >
                    {isAtSelectAllTarget
                      ? "Deselect all"
                      : `Select all${
                          eligibleCount > MERGE_MAX_FILES
                            ? ` (${MERGE_MAX_FILES})`
                            : ""
                        }`}
                  </button>
                )}
                <button
                  type="button"
                  onClick={clearSelection}
                  disabled={isMerging}
                  className="text-[11px] font-medium text-[#526279] underline-offset-2 hover:underline disabled:opacity-50"
                >
                  Clear
                </button>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setMergeConfirmOpen(true)}
              disabled={isMerging || tooManySelected || selectedIds.size < 2}
              title={
                tooManySelected
                  ? `You can merge up to ${MERGE_MAX_FILES} files at once`
                  : undefined
              }
              className="flex h-[32px] w-full items-center justify-center gap-[6px] rounded-[8px] bg-[#1faa73] px-[12px] text-[12px] font-semibold tracking-[0.4px] text-white transition-colors hover:bg-[#159b67] disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Files className="h-[13px] w-[13px]" strokeWidth={2} />
              {isMerging
                ? "Merging…"
                : selectedIds.size < 2
                  ? "Select 1 more to merge"
                  : `Merge files (${selectedIds.size})`}
            </button>
          </div>
        )}

        {state.tabs.length > 0 && (
          <div className="flex min-h-0 flex-1 flex-col gap-[12px]">
            <div className="shrink-0 px-[4px] text-[12px] font-medium text-[#081f40]">
              Uploaded files
            </div>

            {selectedIds.size === 0 && mergeableGroups.length > 0 && (
              <div className="shrink-0 flex flex-wrap items-center gap-[6px] px-[4px]">
                <span className="text-[11px] font-medium text-[rgba(8,31,64,0.5)]">
                  Select all
                </span>
                {mergeableGroups.map(({ ext, count }) => {
                  const display = Math.min(count, MERGE_MAX_FILES);
                  return (
                    <button
                      key={ext}
                      type="button"
                      onClick={() => selectAllOfExtension(ext)}
                      title={
                        count > MERGE_MAX_FILES
                          ? `Selects the first ${MERGE_MAX_FILES} of ${count} ${ext} files (merge cap)`
                          : undefined
                      }
                      className="rounded-full border border-[rgba(31,170,115,0.3)] bg-[rgba(31,170,115,0.08)] px-[8px] py-[2px] text-[11px] font-medium text-[#1faa73] transition-colors hover:bg-[rgba(31,170,115,0.16)]"
                    >
                      {ext} ({display})
                    </button>
                  );
                })}
              </div>
            )}

            <div className="flex flex-1 flex-col gap-[12px] overflow-y-auto">
              {state.tabs.map((tab) => {
                const sel = rowSelectability(
                  tab,
                  lockedExt,
                  selectedIds.size,
                  selectedIds.has(tab.id),
                  groupCounts,
                );
                return (
                  <FileRow
                    key={tab.id}
                    tab={tab}
                    active={state.activeFileTabId === tab.id}
                    selected={selectedIds.has(tab.id)}
                    selectability={sel}
                    sourceLangs={project.source_languages}
                    targetLangs={project.target_languages}
                    onSelect={() => setActiveTab(tab.id)}
                    onRemove={() => removeTab(tab.id)}
                    onRetry={() => retryUpload(tab.id)}
                    onToggleSelected={() => toggleSelected(tab.id)}
                  />
                );
              })}
            </div>
          </div>
        )}

      </aside>

      <ConfirmationModal
        isOpen={mergeConfirmOpen}
        onClose={() => setMergeConfirmOpen(false)}
        onConfirm={handleConfirmMerge}
        title="Merge files"
        message={`Are you sure you want to merge ${selectedIds.size} files?`}
        subMessage={
          firstSelectedName
            ? `The first file (${firstSelectedName}) will be used as the structural template. The selected files will be combined into one and removed from the list. This action cannot be undone.`
            : undefined
        }
        confirmText={isMerging ? "Merging…" : "Merge"}
        cancelText="Cancel"
        variant="success"
        loading={isMerging}
        closeOnConfirm={false}
        hideIcon
      />
    </>
  );
}

function FileRow({
  tab,
  active,
  selected,
  selectability,
  sourceLangs,
  targetLangs,
  onSelect,
  onRemove,
  onRetry,
  onToggleSelected,
}: {
  tab: FileTab;
  active: boolean;
  selected: boolean;
  selectability: RowSelectability;
  sourceLangs: Array<{ id: number; code: string }>;
  targetLangs: Array<{ id: number; code: string }>;
  onSelect: () => void;
  onRemove: () => void;
  onRetry: () => void;
  onToggleSelected: () => void;
}) {
  const fileName = fileNameOf(tab) || "Untitled";
  const isUploading = tab.status === "uploading";
  const hasUploadError = tab.status === "upload-error";
  const isCompleted = tab.status === "completed";
  const fileSizeLabel = formatFileSize(tab.originalFile?.size);

  const srcCode = sourceLangs.find(
    (l) => String(l.id) === String(tab.formData.sourceLanguage),
  )?.code;
  const tgtId = Array.isArray(tab.formData.targetLanguage)
    ? tab.formData.targetLanguage[0]
    : tab.formData.targetLanguage;
  const tgtCode = targetLangs.find((l) => String(l.id) === String(tgtId))?.code;
  const pairLabel =
    srcCode && tgtCode ? `${srcCode.toUpperCase()} → ${tgtCode.toUpperCase()}` : "—";

  return (
    <div
      role="button"
      tabIndex={isCompleted ? -1 : 0}
      aria-disabled={isCompleted || undefined}
      onClick={isCompleted ? undefined : onSelect}
      onKeyDown={(e) => {
        if (isCompleted) return;
        if (e.key === "Enter" || e.key === " ") onSelect();
      }}
      className={cn(
        "flex w-full items-start gap-[10px] rounded-[10px] px-[16px] py-[12px] text-left transition-colors",
        isCompleted
          ? "cursor-default border border-[rgba(31,170,115,0.25)] bg-[rgba(31,170,115,0.08)] opacity-70"
          : active
            ? "cursor-pointer border-l-[3px] border-solid border-[rgba(31,170,115,0.8)] bg-[#d7faec]"
            : tab.isMerged
              ? "cursor-pointer border border-[rgba(31,170,115,0.22)] bg-[rgba(31,170,115,0.04)] hover:bg-[rgba(31,170,115,0.07)]"
              : "cursor-pointer border border-[#f0f1f1] bg-[#fafbfb] hover:border-[rgba(8,31,64,0.12)] hover:bg-white",
      )}
    >
      <span
        className="flex h-[20px] w-[18px] shrink-0 items-center justify-center pt-[1px]"
        onClick={(e) => e.stopPropagation()}
      >
        {selectability.showCheckbox ? (
          <AnimatedCheckbox
            checked={selected}
            onCheckedChange={() => onToggleSelected()}
            disabled={!selectability.selectable}
            title={
              selectability.selectable === false
                ? selectability.reason
                : undefined
            }
            aria-label={`Select ${fileName} for merge`}
          />
        ) : null}
      </span>

      <div className="flex min-w-0 flex-1 flex-col justify-center gap-[10px]">
        <div className="flex w-full min-w-0 items-center gap-[8px]">
          {tab.isMerged && (
            <Layers
              className="h-[14px] w-[14px] shrink-0 text-[#1faa73]"
              strokeWidth={2}
              aria-label="Merged file"
            />
          )}
          <p
            className={cn(
              "min-w-0 flex-1 truncate text-start text-[13px] font-medium",
              active || tab.isMerged ? "text-[#081f40]" : "text-[#4f5f77]",
            )}
          >
            {fileName}
          </p>
          {fileSizeLabel && !isUploading && !hasUploadError && !tab.isMerged && (
            <span className="shrink-0 whitespace-nowrap text-[10px] font-semibold uppercase tracking-[0.4px] text-[rgba(8,31,64,0.45)] tabular-nums">
              {fileSizeLabel}
            </span>
          )}
        </div>

        {isCompleted ? (
          <div className="flex items-center justify-center">
            <div className="flex items-center gap-[6px] rounded-[100px] border border-[rgba(31,170,115,0.3)] bg-white px-[10px] py-[5px]">
              <CheckCircle2 className="h-[12px] w-[12px] text-[#1faa73]" strokeWidth={2} />
              <span className="text-[11px] font-medium text-[#1faa73]">Job created</span>
            </div>
          </div>
        ) : isUploading ? (
          <div className="flex items-center justify-between">
            <div className="h-[4px] w-[168px] overflow-hidden rounded-full bg-[rgba(31,170,115,0.16)]">
              <div
                className="h-full bg-[#1faa73] transition-all"
                style={{ width: `${tab.uploadProgress}%` }}
              />
            </div>
            <RowActions
              hasUploadError={false}
              onRetry={onRetry}
              onRemove={onRemove}
            />
          </div>
        ) : hasUploadError ? (
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-[4px] rounded-[100px] border border-red-200 bg-white px-[10px] py-[5px]">
              <AlertCircle className="h-[11px] w-[11px] text-red-500" />
              <span className="text-[11px] font-medium text-red-600">Upload failed</span>
            </div>
            <RowActions
              hasUploadError
              onRetry={onRetry}
              onRemove={onRemove}
            />
          </div>
        ) : tab.isMerged ? (
          <div className="flex items-center justify-between">
            <div
              title={tab.mergedFromNames?.join("\n")}
              className="flex items-center gap-[5px] rounded-[100px] border border-[rgba(31,170,115,0.25)] bg-white px-[10px] py-[5px]"
            >
              <Files className="h-[11px] w-[11px] text-[#1faa73]" strokeWidth={2} />
              <span className="whitespace-nowrap text-[11px] font-medium text-[#1faa73]">
                {srcCode && tgtCode
                  ? `${pairLabel} · ${tab.mergeFilesCount ?? tab.mergedFromNames?.length ?? 0} files`
                  : `${tab.mergeFilesCount ?? tab.mergedFromNames?.length ?? 0} files merged`}
              </span>
            </div>
            <RowActions onRetry={onRetry} onRemove={onRemove} />
          </div>
        ) : (
          <div className="flex items-center justify-between">
            <div
              className={cn(
                "flex items-center rounded-[100px] px-[10px] py-[5px]",
                active
                  ? "bg-[rgba(255,255,255,0.75)]"
                  : "border border-[rgba(28,51,84,0.06)] bg-white",
              )}
            >
              <span
                className={cn(
                  "whitespace-nowrap text-[11px] font-medium",
                  active ? "text-[#4f5f77]" : "text-[rgba(8,31,64,0.7)]",
                )}
              >
                {pairLabel}
              </span>
            </div>
            <RowActions onRetry={onRetry} onRemove={onRemove} />
          </div>
        )}
      </div>
    </div>
  );
}

function formatFileSize(bytes?: number): string | null {
  if (typeof bytes !== "number" || !Number.isFinite(bytes) || bytes <= 0) return null;
  if (bytes < 1024) return `${bytes} B`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${kb.toFixed(kb < 10 ? 1 : 0)} KB`;
  const mb = kb / 1024;
  return `${mb.toFixed(mb < 10 ? 1 : 0)} MB`;
}

function RowActions({
  hasUploadError,
  onRetry,
  onRemove,
}: {
  hasUploadError?: boolean;
  onRetry: () => void;
  onRemove: () => void;
}) {
  return (
    <div className="flex items-center gap-[4px]">
      {hasUploadError && (
        <button
          type="button"
          title="Retry upload"
          onClick={(e) => {
            e.stopPropagation();
            onRetry();
          }}
          className="rounded p-[2px] text-[#526279] opacity-80 hover:opacity-100"
        >
          <RotateCcw className="h-[14px] w-[14px]" />
        </button>
      )}
      <button
        type="button"
        title="Remove file"
        onClick={(e) => {
          e.stopPropagation();
          onRemove();
        }}
        className="rounded p-[2px] opacity-80 transition-opacity hover:opacity-100"
      >
        <Trash2 className="h-[16px] w-[16px] text-[#081f40]" strokeWidth={1.5} />
      </button>
    </div>
  );
}
