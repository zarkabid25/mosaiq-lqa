"use client";

import React from "react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Loader2 } from "lucide-react";
import { useTermBase } from "@/reactQuery/hooks/use-term-base";
import { ConfirmationModal } from "@/components/clients/confirmation-modal";
import { useLanguageSelection } from "./hooks/use-language-selection";
import { useTermBaseFileUpload } from "./hooks/use-termbase-file-upload";
import { useTermBaseConfig } from "./hooks/use-termbase-config";
import { useTermBaseRows } from "./hooks/use-termbase-rows";
import { useRowPagination } from "./hooks/use-row-pagination";
import { UploadStep } from "./termbase-components/upload-step";
import { ConfigureStep } from "./termbase-components/configure-step";
import { getUniqueStrings, shouldShowColumnMappingFields } from "@/lib/tabular-file";

type UploadResult = {
  file: File | null;
  termBaseId?: number;
  availableColumns?: string[];
};

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onConfirm: (result: UploadResult) => void;
  // required to build the term-base upload payload
  clientId: number;
  sourceLanguageId?: number;
  targetLanguageId?: number;
  customName?: string;
  editTermBaseId?: number | null;
};

export default function UploadTermBaseModal({
  open,
  onOpenChange,
  onConfirm,
  clientId,
  sourceLanguageId,
  targetLanguageId,
  customName,
  editTermBaseId,
}: Props) {
  // React Query hooks
  const { data: termBaseDetails, isLoading: isLoadingTermBase } = useTermBase(clientId, editTermBaseId as number);

  // Track initial values for change detection (only when editing)
  const [initialValues, setInitialValues] = React.useState<{
    name: string;
    sourceLanguageId: number | null;
    targetLanguageId: number | null;
    srcHeader: string;
    trgHeader: string;
  } | null>(null);

  // Custom hooks
  const languageSelection = useLanguageSelection(sourceLanguageId, targetLanguageId);
  
  const termBaseConfig = useTermBaseConfig({
    clientId,
    editTermBaseId,
    onSaveComplete: () => {
      termBaseConfig.reset();
      fileUpload.reset();
      languageSelection.reset();
      setInitialValues(null);
      onOpenChange(false);
    },
  });

  const fileUpload = useTermBaseFileUpload({
    clientId,
    editTermBaseId,
    termBaseName: termBaseConfig.termBaseName,
    sourceSel: languageSelection.sourceSel,
    targetSel: languageSelection.targetSel,
    onUploadComplete: (data) => {
      termBaseConfig.setUploadedTermBaseId(data.termBaseId);
      termBaseConfig.setAvailableColumns(getUniqueStrings(data.availableColumns || []));
      termBaseConfig.setSelectedSrcHeader(data.sourceHeader || "");
      termBaseConfig.setSelectedTrgHeader(data.targetHeader || "");
      termBaseConfig.setUploadComplete(true);
    },
  });

  const termBaseRows = useTermBaseRows(editTermBaseId);
  const rowPagination = useRowPagination({ rows: termBaseRows.termBaseRows });
  const requiresColumnMapping = shouldShowColumnMappingFields(
    fileUpload.selectedFile?.name || fileUpload.existingFileName
  );

  const handleSave = async () => {
    const result = await termBaseConfig.handleSave(
      languageSelection.sourceSel,
      languageSelection.targetSel,
      fileUpload.selectedFile,
      fileUpload.existingFileName,
      onConfirm
    );
    
    if (result?.error) {
      fileUpload.setUploadError(result.error);
    }
  };

  // Check if there are any changes when editing
  const hasChanges = React.useMemo(() => {
    if (!editTermBaseId || !initialValues) {
      // For new term bases, check if all required fields are filled
      return (
        !!termBaseConfig.termBaseName.trim() &&
        !!languageSelection.sourceSel &&
        !!languageSelection.targetSel &&
        (!requiresColumnMapping ||
          (!!termBaseConfig.selectedSrcHeader && !!termBaseConfig.selectedTrgHeader))
      );
    }

    // Check if any field has changed
    const nameChanged = termBaseConfig.termBaseName.trim() !== initialValues.name;
    const sourceLangChanged = languageSelection.sourceSel !== initialValues.sourceLanguageId;
    const targetLangChanged = languageSelection.targetSel !== initialValues.targetLanguageId;
    const srcHeaderChanged = termBaseConfig.selectedSrcHeader !== initialValues.srcHeader;
    const trgHeaderChanged = termBaseConfig.selectedTrgHeader !== initialValues.trgHeader;

    // Check if a new file was uploaded (file is selected and different from existing)
    const hasNewFile = !!fileUpload.selectedFile;

    // Check if there are any new rows (rows with IDs starting with "new-")
    const hasNewRows = termBaseRows.termBaseRows.some(
      (row) => typeof row.id === "string" && row.id.startsWith("new-")
    );

    return (
      nameChanged ||
      sourceLangChanged ||
      targetLangChanged ||
      srcHeaderChanged ||
      trgHeaderChanged ||
      hasNewFile ||
      hasNewRows
    );
  }, [
    editTermBaseId,
    initialValues,
    termBaseConfig.termBaseName,
    termBaseConfig.selectedSrcHeader,
    termBaseConfig.selectedTrgHeader,
    languageSelection.sourceSel,
    languageSelection.targetSel,
    fileUpload.selectedFile,
    termBaseRows.termBaseRows,
    requiresColumnMapping,
  ]);

  // Reset all values when modal opens
  React.useEffect(() => {
    if (open) {
      // Reset search text when modal opens
      rowPagination.reset();
      
      if (editTermBaseId) {
        if (termBaseDetails?.termBase) {
          const tb = termBaseDetails.termBase;
          const initialName = tb.name || "";
          const initialSourceLangId = tb.source_language?.id || null;
          const initialTargetLangId = tb.target_language?.id || null;
          const initialSrcHeader = tb.src_header || "";
          const initialTrgHeader = tb.trg_header || "";

          // Store initial values for change detection
          setInitialValues({
            name: initialName,
            sourceLanguageId: initialSourceLangId,
            targetLanguageId: initialTargetLangId,
            srcHeader: initialSrcHeader,
            trgHeader: initialTrgHeader,
          });

          termBaseConfig.setTermBaseName(initialName);
          languageSelection.setSourceSel(initialSourceLangId || undefined);
          languageSelection.setTargetSel(initialTargetLangId || undefined);
          
          termBaseConfig.setUploadedTermBaseId(tb.id);
          fileUpload.setExistingFileName(tb.file_name || null);

          // Only sync headers and columns from backend if we haven't uploaded a new file in this session
          if (!fileUpload.selectedFile) {
            // Ensure src_header and trg_header are in availableColumns even if missing from API
            const cols = getUniqueStrings([...(tb.available_columns || [])]);
            if (tb.src_header && !cols.includes(tb.src_header)) {
              cols.push(tb.src_header);
            }
            if (tb.trg_header && !cols.includes(tb.trg_header)) {
              cols.push(tb.trg_header);
            }

            termBaseConfig.setAvailableColumns(cols);
            termBaseConfig.setSelectedSrcHeader(initialSrcHeader);
            termBaseConfig.setSelectedTrgHeader(initialTrgHeader);
          }
          termBaseConfig.setUploadComplete(true);
          fileUpload.setUploadError(null);
          termBaseConfig.setSaving(false);

          // Load term base data for editing
          termBaseRows.loadTermBaseData();
        }
        // If still loading, we just wait for the next run of this effect
      } else {
        setInitialValues(null);
        termBaseConfig.setTermBaseName(customName || "");
        languageSelection.setSourceSel(sourceLanguageId as number | undefined);
        languageSelection.setTargetSel(targetLanguageId as number | undefined);
        fileUpload.reset();
        termBaseConfig.reset();
        languageSelection.reset();
      }

      // Load languages on open
      languageSelection.fetchLanguages("", "source", 1, false);
      languageSelection.fetchLanguages("", "target", 1, false);
    }
  }, [open, sourceLanguageId, targetLanguageId, customName, editTermBaseId, termBaseDetails]);

  // Ensure selected languages are in the languages list after they're loaded (for edit mode)
  React.useEffect(() => {
    if (editTermBaseId && termBaseDetails?.termBase && open) {
      const tb = termBaseDetails.termBase;
      
      // Ensure source language is in the list
      if (tb.source_language && languageSelection.sourceSel === tb.source_language.id) {
        const sourceLangExists = languageSelection.sourceLanguages.some(
          l => l.id === tb.source_language!.id
        );
        if (!sourceLangExists) {
          languageSelection.ensureLanguageInList(
            {
              id: tb.source_language.id,
              name: tb.source_language.name,
              code: tb.source_language.code,
            } as any,
            'source'
          );
        }
      }
      
      // Ensure target language is in the list
      if (tb.target_language && languageSelection.targetSel === tb.target_language.id) {
        const targetLangExists = languageSelection.targetLanguages.some(
          l => l.id === tb.target_language!.id
        );
        if (!targetLangExists) {
          languageSelection.ensureLanguageInList(
            {
              id: tb.target_language.id,
              name: tb.target_language.name,
              code: tb.target_language.code,
            } as any,
            'target'
          );
        }
      }
    }
  }, [
    editTermBaseId,
    termBaseDetails,
    open,
    languageSelection.sourceLanguages,
    languageSelection.targetLanguages,
    languageSelection.sourceSel,
    languageSelection.targetSel,
  ]);

  /* 
   Removed separate language loading effect as it's now handled in the open effect above
   with proper type distinction
  */


  return (
    <Dialog
      open={open}
      onOpenChange={(openVal: boolean) => {
        onOpenChange(openVal);
        if (!openVal) {
          fileUpload.reset();
          termBaseConfig.reset();
          languageSelection.reset();
          termBaseRows.reset();
          rowPagination.reset();
          setInitialValues(null);
        }
      }}
    >
      <DialogContent
        hideClose
        className="flex max-h-[90vh] max-w-[640px] flex-col gap-0 overflow-hidden rounded-[14px] border-[#ececee] p-0 shadow-[0px_41px_16px_rgba(0,0,0,0.01),0px_23px_14px_rgba(0,0,0,0.02),0px_10px_10px_rgba(0,0,0,0.04),0px_3px_6px_rgba(0,0,0,0.04)]"
        onInteractOutside={(e) => {
          e.preventDefault()
        }}
        onEscapeKeyDown={(e) => {
          e.preventDefault()
        }}
      >
        <DialogHeader className="flex-row items-center justify-between space-y-0 border-b border-[#f0f2f4] px-5 py-0 h-[50px] shrink-0">
          <DialogTitle className="text-[15px] font-semibold text-[#081f40]">
            {editTermBaseId ? "Edit term base" : "Upload term base"}
          </DialogTitle>
          <button
            type="button"
            onClick={() => onOpenChange(false)}
            className="flex h-5 w-5 items-center justify-center text-[#384a65] transition-colors hover:text-[#081f40]"
            aria-label="Close"
          >
            <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true">
              <path d="M6 6L14 14M14 6L6 14" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
            </svg>
          </button>
        </DialogHeader>

        {isLoadingTermBase && editTermBaseId ? (
          <div className="flex flex-1 flex-col items-center justify-center gap-3 py-20">
            <Loader2 className="w-10 h-10 animate-spin text-[#00ab7d]" />
            <p className="text-sm text-gray-500">Loading term base details...</p>
          </div>
        ) : (
          <div className="flex min-h-0 flex-1 flex-col">
            {!termBaseConfig.uploadComplete && (
              <UploadStep
                termBaseName={termBaseConfig.termBaseName}
                onTermBaseNameChange={termBaseConfig.setTermBaseName}
                languageSelection={languageSelection}
                inputRef={fileUpload.inputRef}
                selectedFile={fileUpload.selectedFile}
                existingFileName={fileUpload.existingFileName}
                uploading={fileUpload.uploading}
                uploadProgress={fileUpload.uploadProgress}
                uploadComplete={termBaseConfig.uploadComplete}
                onFileSelect={() => fileUpload.inputRef.current?.click()}
                onFileChange={fileUpload.handleFileChange}
                onDrop={fileUpload.handleDrop}
                onDragOver={(e) => e.preventDefault()}
                onDragEnter={fileUpload.handleDrag}
                onDragLeave={fileUpload.handleDrag}
                onRemoveFile={() => {
                  fileUpload.setSelectedFile(null);
                  fileUpload.setExistingFileName(null);
                  termBaseConfig.setUploadedTermBaseId(null);
                  termBaseConfig.setAvailableColumns([]);
                  termBaseConfig.setUploadComplete(false);
                  termBaseConfig.setSelectedSrcHeader("");
                  termBaseConfig.setSelectedTrgHeader("");
                }}
                onCancel={() => onOpenChange(false)}
                uploadError={fileUpload.uploadError}
              />
            )}

            {termBaseConfig.uploadComplete && (
              <ConfigureStep
                termBaseName={termBaseConfig.termBaseName}
                onTermBaseNameChange={termBaseConfig.setTermBaseName}
                languageSelection={languageSelection}
                selectedFile={fileUpload.selectedFile}
                existingFileName={fileUpload.existingFileName}
                availableColumns={termBaseConfig.availableColumns}
                selectedSrcHeader={termBaseConfig.selectedSrcHeader}
                selectedTrgHeader={termBaseConfig.selectedTrgHeader}
                onSrcHeaderChange={termBaseConfig.setSelectedSrcHeader}
                onTrgHeaderChange={termBaseConfig.setSelectedTrgHeader}
                onRemoveFile={() => {
                  termBaseConfig.setUploadComplete(false);
                  termBaseConfig.setSelectedSrcHeader("");
                  termBaseConfig.setSelectedTrgHeader("");
                  fileUpload.setSelectedFile(null);
                  fileUpload.setExistingFileName(null);
                  if (!editTermBaseId) {
                    termBaseConfig.setUploadedTermBaseId(null);
                    termBaseConfig.setAvailableColumns([]);
                  }
                }}
                editTermBaseId={editTermBaseId}
                loadingTermBaseRows={termBaseRows.loadingTermBaseRows}
                termBaseRowsError={termBaseRows.termBaseRowsError}
                termBaseRows={termBaseRows.termBaseRows}
                filteredRows={rowPagination.filteredRows}
                editingRowId={termBaseRows.editingRowId}
                editedSource={termBaseRows.editedSource}
                editedTarget={termBaseRows.editedTarget}
                savingRowId={termBaseRows.savingRowId}
                deletingRowId={termBaseRows.deletingRowId}
                onSourceChange={termBaseRows.setEditedSource}
                onTargetChange={termBaseRows.setEditedTarget}
                onStartEdit={termBaseRows.handleStartEdit}
                onSaveRow={termBaseRows.handleSaveRow}
                onCancelEdit={termBaseRows.handleCancelEdit}
                onRequestDelete={termBaseRows.handleRequestDelete}
                onAddNewRow={termBaseRows.handleAddNewRow}
                hasUnsavedRow={rowPagination.hasUnsavedRow}
                hasMore={termBaseRows.hasMore}
                isLoadingMore={termBaseRows.isLoadingMore}
                onLoadMore={termBaseRows.loadMoreData}
                searchText={rowPagination.searchText}
                onSearchChange={rowPagination.setSearchText}
                saving={termBaseConfig.saving}
                canSave={
                  !termBaseConfig.saving &&
                  !!termBaseConfig.termBaseName.trim() &&
                  !!languageSelection.sourceSel &&
                  !!languageSelection.targetSel &&
                  (!requiresColumnMapping ||
                    (!!termBaseConfig.selectedSrcHeader &&
                      !!termBaseConfig.selectedTrgHeader)) &&
                  hasChanges
                }
                onSave={handleSave}
                onCancel={() => onOpenChange(false)}
                isEdit={!!editTermBaseId}
                uploadError={fileUpload.uploadError}
              />
            )}
          </div>
        )}
      </DialogContent>

      <ConfirmationModal
        isOpen={termBaseRows.deleteDialogOpen}
        onClose={() => {
          if (termBaseRows.deletingRowId) return;
          termBaseRows.setDeleteDialogOpen(false);
        }}
        onConfirm={termBaseRows.handleConfirmDelete}
        title="Delete Row"
        message="Are you sure you want to delete this row? This action cannot be undone."
        confirmText="Delete"
        variant="danger"
      />
    </Dialog>
  );
}
