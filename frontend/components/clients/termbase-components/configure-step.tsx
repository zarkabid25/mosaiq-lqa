"use client";

import React from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { LanguageSelector } from "./language-selector";
import { ColumnMapping } from "./column-mapping";
import { TermBaseDataTable } from "./term-base-data-table";
import { useLanguageSelection } from "../hooks/use-language-selection";
import { shouldShowColumnMappingFields } from "@/lib/tabular-file";

type Row = {
  id: number | string;
  source: string;
  target: string;
};

type ConfigureStepProps = {
  termBaseName: string;
  onTermBaseNameChange: (value: string) => void;
  languageSelection: ReturnType<typeof useLanguageSelection>;
  selectedFile: File | null;
  existingFileName: string | null;
  availableColumns: string[];
  selectedSrcHeader: string;
  selectedTrgHeader: string;
  onSrcHeaderChange: (value: string) => void;
  onTrgHeaderChange: (value: string) => void;
  onRemoveFile: () => void;
  editTermBaseId?: number | null;
  // Term base data table props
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
  // Save button props
  saving: boolean;
  canSave: boolean;
  onSave: () => void;
  onCancel: () => void;
  isEdit: boolean;
  uploadError?: string | null;
};

export function ConfigureStep({
  termBaseName,
  onTermBaseNameChange,
  languageSelection,
  selectedFile,
  existingFileName,
  availableColumns,
  selectedSrcHeader,
  selectedTrgHeader,
  onSrcHeaderChange,
  onTrgHeaderChange,
  onRemoveFile,
  editTermBaseId,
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
  saving,
  canSave,
  onSave,
  onCancel,
  isEdit,
  uploadError,
}: ConfigureStepProps) {
  const shouldShowColumnMapping = shouldShowColumnMappingFields(
    selectedFile?.name || existingFileName
  );

  return (
    <>
      <div className="flex-1 space-y-6 overflow-y-auto px-5 py-5">
        <div className="space-y-[6px]">
          <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
            Term base name
          </Label>
          <Input
            type="text"
            placeholder="Enter term base name"
            value={termBaseName}
            onChange={(e) => onTermBaseNameChange(e.target.value)}
            className="h-9 w-full max-w-[288px] rounded-[6px] border-[#ececee] px-[10px] text-[13px] text-[#081f40] placeholder:text-[#818d9d]"
          />
        </div>

        <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
          <LanguageSelector
            label="Source language*"
            type="source"
            selectedId={languageSelection.sourceSel}
            languages={languageSelection.sourceLanguages}
            open={languageSelection.sourceOpen}
            onOpenChange={languageSelection.setSourceOpen}
            onSelect={languageSelection.setSourceSel}
            searchValue={languageSelection.sourceSearch}
            onSearchChange={(v) => languageSelection.searchLanguages(v, "source")}
            scrollRef={languageSelection.sourceScrollRef}
            onScroll={(e) => languageSelection.handleScroll(e, "source")}
            disabledIds={
              languageSelection.targetSel
                ? [languageSelection.targetSel]
                : []
            }
            isSearching={languageSelection.isSearching}
            isLoadingMore={languageSelection.isLoadingMore}
            hasMore={languageSelection.hasMoreSource}
            error={languageSelection.langError}
          />

          <LanguageSelector
            label="Target language*"
            type="target"
            selectedId={languageSelection.targetSel}
            languages={languageSelection.targetLanguages}
            open={languageSelection.targetOpen}
            onOpenChange={languageSelection.setTargetOpen}
            onSelect={languageSelection.setTargetSel}
            searchValue={languageSelection.targetSearch}
            onSearchChange={(v) => languageSelection.searchLanguages(v, "target")}
            scrollRef={languageSelection.targetScrollRef}
            onScroll={(e) => languageSelection.handleScroll(e, "target")}
            disabledIds={
              languageSelection.sourceSel
                ? [languageSelection.sourceSel]
                : []
            }
            isSearching={languageSelection.isSearching}
            isLoadingMore={languageSelection.isLoadingMore}
            hasMore={languageSelection.hasMoreTarget}
            error={languageSelection.langError}
          />
        </div>

        {(selectedFile || existingFileName) && (
          <div className="space-y-[6px]">
            <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
              Uploaded file*
            </Label>
            <div className="rounded-[10px] border border-[rgba(8,31,64,0.04)] bg-[#fafbfb] px-[14px] py-4">
              <div className="flex items-start gap-2">
                <div className="mt-[2px] flex h-7 w-7 items-center justify-center text-[#1faa73]">
                  <svg viewBox="0 0 24 24" fill="currentColor" className="h-7 w-7" aria-hidden="true">
                    <path d="M14 2H7a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7zm0 1.5L18.5 8H14zM8 12h8v1.5H8zm0 3h8v1.5H8zm0-6h4v1.5H8z" />
                  </svg>
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-start justify-between gap-3">
                    <p className="truncate text-[13px] font-medium text-[#081f40]">
                      {selectedFile?.name || existingFileName}
                    </p>
                    <button
                      type="button"
                      className="rounded p-0.5 text-[#526279] transition-colors hover:bg-[#eef2f6]"
                      onClick={onRemoveFile}
                      aria-label="Remove or replace file"
                    >
                      <svg viewBox="0 0 20 20" fill="none" className="h-[14px] w-[14px]" aria-hidden="true">
                        <path d="M5.5 5.5L14.5 14.5M14.5 5.5L5.5 14.5" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
                      </svg>
                    </button>
                  </div>
                  {selectedFile && (
                    <p className="text-[11px] text-[#526279]">
                      {(selectedFile.size / 1024 / 1024).toFixed(1)} MB
                    </p>
                  )}
                </div>
              </div>
            </div>
          </div>
        )}

        {shouldShowColumnMapping && (
          <ColumnMapping
            availableColumns={availableColumns}
            selectedSrcHeader={selectedSrcHeader}
            selectedTrgHeader={selectedTrgHeader}
            onSrcHeaderChange={onSrcHeaderChange}
            onTrgHeaderChange={onTrgHeaderChange}
          />
        )}

        {uploadError && (
          <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
            {uploadError}
          </div>
        )}

        {editTermBaseId && !selectedFile && (
          <TermBaseDataTable
            loadingTermBaseRows={loadingTermBaseRows}
            termBaseRowsError={termBaseRowsError}
            termBaseRows={termBaseRows}
            filteredRows={filteredRows}
            editingRowId={editingRowId}
            editedSource={editedSource}
            editedTarget={editedTarget}
            savingRowId={savingRowId}
            deletingRowId={deletingRowId}
            onSourceChange={onSourceChange}
            onTargetChange={onTargetChange}
            onStartEdit={onStartEdit}
            onSaveRow={onSaveRow}
            onCancelEdit={onCancelEdit}
            onRequestDelete={onRequestDelete}
            onAddNewRow={onAddNewRow}
            hasUnsavedRow={hasUnsavedRow}
            hasMore={hasMore}
            isLoadingMore={isLoadingMore}
            onLoadMore={onLoadMore}
            searchText={searchText}
            onSearchChange={onSearchChange}
          />
        )}
      </div>

      <div className="flex h-14 shrink-0 items-center justify-end gap-3 border-t border-[#f0f2f4] px-5">
        <Button
          variant="outline"
          onClick={onCancel}
          disabled={saving}
          className="h-[34px] rounded-[8px] border-[1.3px] border-[#f0f1f3] bg-[#fafbfb] px-[14px] text-[13px] font-medium tracking-[0.5px] text-[#384a65] hover:bg-[#f5f7f8]"
        >
          Cancel
        </Button>
        <Button
          onClick={onSave}
          disabled={!canSave}
          className="h-[34px] rounded-[8px] bg-[#1faa73] px-[14px] text-[13px] font-medium tracking-[0.5px] text-white hover:bg-[#1a9b67] disabled:bg-[#cdebdc] disabled:text-white"
        >
          {saving ? (
            isEdit ? "Updating..." : "Creating..."
          ) : (
            isEdit ? "Update" : "Create"
          )}
        </Button>
      </div>
    </>
  );
}
