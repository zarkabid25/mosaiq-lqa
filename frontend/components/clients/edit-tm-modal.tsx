"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { AlertTriangle, FileText, Loader2, Upload, X } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  useReplaceTranslationMemoryFile,
  useSelectTranslationMemoryColumns,
  useTranslationMemory,
  useUpdateTranslationMemory,
} from "@/reactQuery/hooks/use-translation-memory";
import type { UpdateTranslationMemoryPayload } from "@/services/translationMemoryService";
import { getUniqueStrings } from "@/lib/tabular-file";
import { toast } from "@/lib/toast";
import * as XLSX from "xlsx";

/**
 * Mirror of upload-tm-modal's smart-header reader. Walks every sheet and the
 * first ~8 rows to find the actual header row, since real-world XLSX files
 * often have a title row above the data.
 */
async function readHeadersSmart(file: File): Promise<string[]> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = (e) => {
      try {
        const data = new Uint8Array(e.target?.result as ArrayBuffer);
        const workbook = XLSX.read(data, { type: "array" });

        let best: string[] = [];
        let bestScore = 0;

        for (const sheetName of workbook.SheetNames) {
          const sheet = workbook.Sheets[sheetName];
          const rows = XLSX.utils.sheet_to_json(sheet, {
            header: 1,
            blankrows: false,
          }) as unknown[][];

          for (let i = 0; i < Math.min(rows.length, 8); i++) {
            const cells = (rows[i] || [])
              .map((c) => (c == null ? "" : String(c).trim()))
              .filter(Boolean);
            const unique = Array.from(new Set(cells));
            if (unique.length > bestScore) {
              bestScore = unique.length;
              best = unique;
            }
          }
        }
        resolve(getUniqueStrings(best));
      } catch (err) {
        reject(err);
      }
    };
    reader.onerror = () => reject(reader.error);
    reader.readAsArrayBuffer(file);
  });
}

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  tmId: number | null;
  onConfirm?: () => Promise<void> | void;
};

/**
 * Edit an existing Translation Memory (Reference).
 *
 * Save behavior (single click, depends on what changed):
 *  - Metadata only (name / description / column pair): PATCH /<id>/
 *  - File replaced: PUT /<id>/replace-file/ → POST /<id>/column-selection/
 *    (and an additional PATCH if name/description also changed)
 *
 * Language pair stays read-only since it's immutable on the backend.
 */
export default function EditTranslationMemoryModal({
  open,
  onOpenChange,
  tmId,
  onConfirm,
}: Props) {
  const { data: tm, isLoading: loadingTm } = useTranslationMemory(
    open && tmId ? tmId : undefined,
  );
  const updateMutation = useUpdateTranslationMemory();
  const replaceFileMutation = useReplaceTranslationMemoryFile();
  const columnSelectionMutation = useSelectTranslationMemoryColumns();

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");

  // File state. When `replacingFile` is true, the user has dismissed the
  // current file and is in upload mode (new file may or may not be picked yet).
  const [replacingFile, setReplacingFile] = useState(false);
  const [newFile, setNewFile] = useState<File | null>(null);
  const [newFileHeaders, setNewFileHeaders] = useState<string[]>([]);
  const [readingHeaders, setReadingHeaders] = useState(false);

  const [srcHeader, setSrcHeader] = useState("");
  const [trgHeader, setTrgHeader] = useState("");

  const [uploadProgress, setUploadProgress] = useState(0);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);

  // Seed form fields when the TM detail loads.
  useEffect(() => {
    if (!tm) return;
    setName(tm.name || "");
    setDescription(tm.description || "");
    setSrcHeader(tm.src_header || "");
    setTrgHeader(tm.trg_header || "");
    setReplacingFile(false);
    setNewFile(null);
    setNewFileHeaders([]);
    setErrorMessage(null);
  }, [tm]);

  // Reset state when modal closes.
  useEffect(() => {
    if (open) return;
    setName("");
    setDescription("");
    setSrcHeader("");
    setTrgHeader("");
    setReplacingFile(false);
    setNewFile(null);
    setNewFileHeaders([]);
    setReadingHeaders(false);
    setUploadProgress(0);
    setErrorMessage(null);
  }, [open]);

  // Headers to show in the column dropdowns:
  //  - In replace-file mode without a new file yet → nothing to map against.
  //  - If the user picked a new file, use freshly-parsed headers from it.
  //  - Otherwise, use the backend's extracted_headers, but always include
  //    the currently-saved columns so they remain selectable.
  const headers = useMemo(() => {
    if (replacingFile && !newFile) return [];
    if (newFile && newFileHeaders.length > 0) return newFileHeaders;
    const list = tm?.extracted_headers || [];
    const extra: string[] = [];
    if (tm?.src_header && !list.includes(tm.src_header)) extra.push(tm.src_header);
    if (
      tm?.trg_header &&
      !list.includes(tm.trg_header) &&
      tm.trg_header !== tm.src_header
    ) {
      extra.push(tm.trg_header);
    }
    return [...list, ...extra];
  }, [tm, newFile, newFileHeaders, replacingFile]);

  const nameChanged = (tm?.name || "") !== name.trim();
  const descChanged = (tm?.description || "") !== description.trim();
  const srcChanged = (tm?.src_header || "") !== srcHeader;
  const trgChanged = (tm?.trg_header || "") !== trgHeader;
  const columnsChanged = srcChanged || trgChanged;
  const fileChanged = !!newFile;

  const hasChanges = nameChanged || descChanged || columnsChanged || fileChanged;

  const isSaving =
    updateMutation.isPending ||
    replaceFileMutation.isPending ||
    columnSelectionMutation.isPending;

  const languagePair = useMemo(() => {
    const src = (tm?.source_language_code || "").toUpperCase();
    const trg = (tm?.target_language_code || "").toUpperCase();
    if (!src && !trg) return "—";
    if (!trg) return src;
    return `${src} → ${trg}`;
  }, [tm]);

  // Re-column counts as a "destructive rebuild" whenever a new file is
  // uploaded OR existing-file columns are switched.
  const destructiveRebuild = fileChanged || columnsChanged;

  const validate = (): string | null => {
    if (!name.trim()) return "Reference name is required.";
    if (name.trim().length > 255) return "Reference name must be 255 characters or less.";
    if (fileChanged) {
      if (!srcHeader || !trgHeader) {
        return "Pick the source and edited target columns for the new file.";
      }
      if (srcHeader.trim() === trgHeader.trim()) {
        return "Source and edited target columns must be different.";
      }
    } else if (columnsChanged) {
      if (!srcHeader || !trgHeader) {
        return "Source and target columns must both be selected.";
      }
      if (srcHeader.trim() === trgHeader.trim()) {
        return "Source and target columns must be different.";
      }
    }
    return null;
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] || null;
    e.target.value = "";
    if (!file) return;
    if (!/\.xlsx$/i.test(file.name)) {
      toast.error("Only .xlsx files are supported in v1.");
      return;
    }
    setNewFile(file);
    setNewFileHeaders([]);
    setSrcHeader("");
    setTrgHeader("");
    setErrorMessage(null);
    setReadingHeaders(true);
    try {
      const cols = await readHeadersSmart(file);
      setNewFileHeaders(cols);
      // Priority-based auto-pick so "Edited_Target" beats "Target" when both
      // exist. First match wins per slot.
      const lower = (s: string) => s.toLowerCase();
      const findByPriority = (priorities: string[]): string | undefined => {
        for (const candidate of priorities) {
          const hit = cols.find((h) => lower(h) === candidate);
          if (hit) return hit;
        }
        return undefined;
      };
      const src = findByPriority(["source", "src", "source text"]);
      const trg = findByPriority([
        "edited_target",
        "edited target",
        "edited",
        "target",
      ]);
      if (src) setSrcHeader(src);
      if (trg && trg !== src) setTrgHeader(trg);
    } catch (err) {
      console.warn("Could not read headers from file:", err);
      setNewFileHeaders([]);
      toast.error("Could not read columns from this file.");
    } finally {
      setReadingHeaders(false);
    }
  };

  const handleRemoveCurrentFile = () => {
    setReplacingFile(true);
    setNewFile(null);
    setNewFileHeaders([]);
    // Clear column picks — they belong to the old file. If the user changes
    // their mind, "Keep current file" restores them from the loaded TM.
    setSrcHeader("");
    setTrgHeader("");
    setErrorMessage(null);
  };

  const handleRemoveNewFile = () => {
    setNewFile(null);
    setNewFileHeaders([]);
    setSrcHeader(tm?.src_header || "");
    setTrgHeader(tm?.trg_header || "");
    setErrorMessage(null);
  };

  const handleCancelReplace = () => {
    setReplacingFile(false);
    setNewFile(null);
    setNewFileHeaders([]);
    setSrcHeader(tm?.src_header || "");
    setTrgHeader(tm?.trg_header || "");
    setErrorMessage(null);
  };

  const buildMetadataPayload = (): UpdateTranslationMemoryPayload => {
    const payload: UpdateTranslationMemoryPayload = {};
    if (nameChanged) payload.name = name.trim();
    if (descChanged) payload.description = description.trim();
    return payload;
  };

  const handleSave = async () => {
    if (!tmId) return;
    const validationError = validate();
    if (validationError) {
      setErrorMessage(validationError);
      return;
    }
    if (!hasChanges) {
      onOpenChange(false);
      return;
    }

    setErrorMessage(null);
    setUploadProgress(0);

    try {
      if (fileChanged && newFile) {
        // 1. Swap the file. Backend extracts headers afresh.
        const replaced = await replaceFileMutation.mutateAsync({
          tmId,
          file: newFile,
          onUploadProgress: (p) => {
            if (p.percent != null) setUploadProgress(p.percent);
          },
        });

        // Sanity check: the columns the user picked must exist server-side.
        const serverHeaders = replaced.extracted_headers || [];
        if (
          serverHeaders.length > 0 &&
          (!serverHeaders.includes(srcHeader) ||
            !serverHeaders.includes(trgHeader))
        ) {
          setErrorMessage(
            `Selected columns not found in the uploaded file. Server saw: ${serverHeaders.join(", ")}`,
          );
          return;
        }

        // 2. Re-select columns to rebuild entries.
        await columnSelectionMutation.mutateAsync({
          tmId,
          payload: { src_header: srcHeader, trg_header: trgHeader },
        });

        // 3. If name/description also changed, send a metadata PATCH.
        const metadataPayload = buildMetadataPayload();
        if (Object.keys(metadataPayload).length > 0) {
          await updateMutation.mutateAsync({ tmId, payload: metadataPayload });
        }

        toast.success("Reference updated");
      } else {
        // No file change — single PATCH covers everything else, including
        // a column-pair swap on the existing file.
        const payload = buildMetadataPayload();
        if (columnsChanged) {
          payload.src_header = srcHeader;
          payload.trg_header = trgHeader;
        }

        const updated = await updateMutation.mutateAsync({ tmId, payload });
        if (columnsChanged) {
          toast.success(`Rebuilt: ${updated.entries_count} entries`);
        } else {
          toast.success("Reference updated");
        }
      }

      await onConfirm?.();
      onOpenChange(false);
    } catch (err: any) {
      const message = err?.message || "Failed to update reference";
      setErrorMessage(message);
      toast.error(message);
    }
  };

  const saveLabel = isSaving ? null : "Save";

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (isSaving) return;
        onOpenChange(next);
      }}
    >
      <DialogContent
        hideClose
        className="max-h-[90vh] max-w-[640px] gap-0 overflow-hidden rounded-[14px] border-[#ececee] p-0 shadow-[0px_41px_16px_rgba(0,0,0,0.01),0px_23px_14px_rgba(0,0,0,0.02),0px_10px_10px_rgba(0,0,0,0.04),0px_3px_6px_rgba(0,0,0,0.04)]"
        onInteractOutside={(e) => {
          if (isSaving) e.preventDefault();
        }}
        onEscapeKeyDown={(e) => {
          if (isSaving) e.preventDefault();
        }}
      >
        <DialogHeader className="flex-row items-center justify-between space-y-0 border-b border-[#f0f2f4] px-5 py-0 h-[50px]">
          <DialogTitle className="text-[15px] font-semibold text-[#081f40]">
            Edit reference
          </DialogTitle>
          <button
            type="button"
            onClick={() => onOpenChange(false)}
            disabled={isSaving}
            className="flex h-5 w-5 items-center justify-center text-[#384a65] transition-colors hover:text-[#081f40] disabled:opacity-50"
            aria-label="Close"
          >
            <X className="h-4 w-4" />
          </button>
        </DialogHeader>

        <div className="overflow-y-auto">
          <div className="space-y-6 px-5 py-5">
            {loadingTm ? (
              <div className="flex items-center justify-center py-10">
                <Loader2 className="h-5 w-5 animate-spin text-[#1faa73]" />
                <span className="ml-2 text-[13px] text-[#526279]">
                  Loading reference…
                </span>
              </div>
            ) : !tm ? (
              <div className="rounded-[8px] border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                Couldn't load this reference. Close and try again.
              </div>
            ) : (
              <>
                {/* Reference name */}
                <div className="space-y-[6px]">
                  <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
                    Reference name*
                  </Label>
                  <Input
                    type="text"
                    placeholder="e.g. Past EN→FR archive"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    maxLength={255}
                    disabled={isSaving}
                    className="h-9 w-full max-w-[320px] rounded-[6px] border-[#ececee] px-[10px] text-[13px] text-[#081f40] placeholder:text-[#818d9d]"
                  />
                </div>

                {/* Description */}
                <div className="space-y-[6px]">
                  <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
                    Description (optional)
                  </Label>
                  <Input
                    type="text"
                    placeholder="What's in this archive?"
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                    disabled={isSaving}
                    className="h-9 w-full rounded-[6px] border-[#ececee] px-[10px] text-[13px] text-[#081f40] placeholder:text-[#818d9d]"
                  />
                </div>

                {/* Language pair — read-only, immutable on backend */}
                <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
                  <div className="flex flex-col gap-[6px]">
                    <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
                      Source language
                    </Label>
                    <div
                      title="Language pair is fixed once a reference is created."
                      className="flex h-9 items-center rounded-[6px] border border-[#ececee] bg-[#fafbfb] px-[10px] text-[13px] text-[#526279]"
                    >
                      {(tm.source_language_code || "—").toUpperCase()}
                    </div>
                  </div>
                  <div className="flex flex-col gap-[6px]">
                    <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
                      Target language
                    </Label>
                    <div
                      title="Language pair is fixed once a reference is created."
                      className="flex h-9 items-center rounded-[6px] border border-[#ececee] bg-[#fafbfb] px-[10px] text-[13px] text-[#526279]"
                    >
                      {(tm.target_language_code || "—").toUpperCase()}
                    </div>
                  </div>
                </div>

                {/* File: current file box, or replace dropzone, or new file preview */}
                <div>
                  {!replacingFile && !newFile ? (
                    // Current file (existing on backend) — X switches to replace mode.
                    <div className="rounded-[10px] border border-[rgba(8,31,64,0.04)] bg-[#fafbfb] px-[14px] py-4">
                      <div className="flex items-start gap-2">
                        <FileText
                          className="mt-[2px] h-7 w-7 text-[#1faa73]"
                          strokeWidth={1.8}
                        />
                        <div className="min-w-0 flex-1">
                          <div className="flex items-start justify-between gap-3">
                            <p className="truncate text-[13px] font-medium leading-normal text-[#081f40]">
                              {tm.file_name || "—"}
                            </p>
                            <button
                              type="button"
                              onClick={handleRemoveCurrentFile}
                              className="flex h-[14px] w-[14px] items-center justify-center text-[#526279] hover:text-[#081f40]"
                              disabled={isSaving}
                              aria-label="Replace file"
                            >
                              <X className="h-[14px] w-[14px]" strokeWidth={1.8} />
                            </button>
                          </div>
                          <p className="mt-[6px] text-[11px] leading-normal tracking-[0.14px] text-[#526279]">
                            {tm.entries_count?.toLocaleString() || 0} entries · Original file
                          </p>
                        </div>
                      </div>
                    </div>
                  ) : !newFile ? (
                    // Replace mode — show dropzone + a small "keep current file" affordance.
                    <div className="space-y-2">
                      <label className="flex cursor-pointer flex-col items-center justify-center gap-3 rounded-[10px] border border-dashed border-[rgba(8,31,64,0.08)] bg-[#fafbfb] px-[10px] py-6 text-center">
                        <Upload className="h-5 w-5 text-[#98a2b3]" />
                        <p className="text-[13px] font-medium leading-normal text-[#526279]">
                          Drop your file here, or{" "}
                          <span className="underline">browse</span>
                        </p>
                        <p className="text-[12px] leading-normal tracking-[0.14px] text-[rgba(8,31,64,0.6)]">
                          Supported: .xlsx (v1)
                        </p>
                        <input
                          ref={fileInputRef}
                          type="file"
                          className="hidden"
                          accept=".xlsx"
                          onChange={handleFileChange}
                          disabled={isSaving}
                        />
                      </label>
                      <button
                        type="button"
                        onClick={handleCancelReplace}
                        disabled={isSaving}
                        className="text-[11px] text-[#526279] underline hover:text-[#081f40]"
                      >
                        Keep current file
                      </button>
                    </div>
                  ) : (
                    // New file picked — show preview with progress.
                    <div className="rounded-[10px] border border-[rgba(8,31,64,0.04)] bg-[#fafbfb] px-[14px] py-4">
                      <div className="flex items-start gap-2">
                        <FileText
                          className="mt-[2px] h-7 w-7 text-[#1faa73]"
                          strokeWidth={1.8}
                        />
                        <div className="min-w-0 flex-1">
                          <div className="flex items-start justify-between gap-3">
                            <p className="truncate text-[13px] font-medium leading-normal text-[#081f40]">
                              {newFile.name}
                            </p>
                            <button
                              type="button"
                              onClick={handleRemoveNewFile}
                              className="flex h-[14px] w-[14px] items-center justify-center text-[#526279] hover:text-[#081f40]"
                              disabled={isSaving}
                              aria-label="Remove new file"
                            >
                              <X className="h-[14px] w-[14px]" strokeWidth={1.8} />
                            </button>
                          </div>
                          <p className="mt-[6px] text-[11px] leading-normal tracking-[0.14px] text-[#526279]">
                            {(newFile.size / 1024 / 1024).toFixed(1)} MB · New file
                          </p>
                          {readingHeaders ? (
                            <p className="mt-2 text-[11px] text-[#526279]">
                              Reading columns…
                            </p>
                          ) : null}
                          {isSaving && replaceFileMutation.isPending ? (
                            <div className="mt-3 space-y-2">
                              <div className="flex items-center justify-between text-[11px]">
                                <span className="text-[#526279]">
                                  Uploading new file…
                                </span>
                                <span className="font-medium text-[#1faa73]">
                                  {uploadProgress}%
                                </span>
                              </div>
                              <div className="h-2 w-full overflow-hidden rounded-full bg-[rgba(8,31,64,0.08)]">
                                <div
                                  className="h-full rounded-full bg-[#1faa73] transition-all duration-300 ease-out"
                                  style={{ width: `${uploadProgress}%` }}
                                />
                              </div>
                            </div>
                          ) : null}
                        </div>
                      </div>
                    </div>
                  )}
                </div>

                {/* Column dropdowns — visible whenever we have headers to show */}
                {headers.length > 0 ? (
                  <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
                    <div className="flex flex-col gap-[6px]">
                      <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
                        Source column*
                      </Label>
                      <Select
                        value={srcHeader}
                        onValueChange={setSrcHeader}
                        disabled={isSaving}
                      >
                        <SelectTrigger className="h-9 rounded-[8px] border-[#ececee] bg-white px-[10px] text-[13px] text-[#081f40] data-[placeholder]:text-[#818d9d]">
                          <SelectValue placeholder="Select source column" />
                        </SelectTrigger>
                        <SelectContent>
                          {headers
                            .filter((h) => h !== trgHeader)
                            .map((h) => (
                              <SelectItem key={h} value={h}>
                                {h}
                              </SelectItem>
                            ))}
                        </SelectContent>
                      </Select>
                    </div>

                    <div className="flex flex-col gap-[6px]">
                      <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
                        Edited target column*
                      </Label>
                      <Select
                        value={trgHeader}
                        onValueChange={setTrgHeader}
                        disabled={isSaving}
                      >
                        <SelectTrigger className="h-9 rounded-[8px] border-[#ececee] bg-white px-[10px] text-[13px] text-[#081f40] data-[placeholder]:text-[#818d9d]">
                          <SelectValue placeholder="Select edited target column" />
                        </SelectTrigger>
                        <SelectContent>
                          {headers
                            .filter((h) => h !== srcHeader)
                            .map((h) => (
                              <SelectItem key={h} value={h}>
                                {h}
                              </SelectItem>
                            ))}
                        </SelectContent>
                      </Select>
                    </div>
                  </div>
                ) : null}

                {destructiveRebuild ? (
                  <div className="flex items-start gap-2 rounded-[8px] border border-amber-200 bg-amber-50 px-3 py-2 text-[12px] text-amber-800">
                    <AlertTriangle className="mt-[2px] h-3.5 w-3.5 shrink-0" />
                    <span>
                      {fileChanged
                        ? "Replacing the file will clear existing entries and rebuild them from the new XLSX. Per-entry suppression links on past jobs will be cleared; job-level status is preserved."
                        : "Re-selecting columns will rebuild all entries and clear per-entry suppression links on past jobs. Job-level status is preserved."}
                    </span>
                  </div>
                ) : null}

                {errorMessage ? (
                  <div className="rounded-[8px] border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                    {errorMessage}
                  </div>
                ) : null}

                <div className="flex items-center justify-end gap-2 border-t border-[#f0f2f4] pt-4">
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={() => onOpenChange(false)}
                    disabled={isSaving}
                    className="h-9 rounded-[8px] px-4 text-[13px]"
                  >
                    Cancel
                  </Button>
                  <Button
                    type="button"
                    onClick={handleSave}
                    disabled={isSaving || !hasChanges}
                    className="h-9 rounded-[8px] bg-[#1faa73] px-4 text-[13px] font-medium text-white hover:bg-[#179764] disabled:opacity-60"
                  >
                    {isSaving ? (
                      <>
                        <Loader2 className="mr-2 h-3.5 w-3.5 animate-spin" />
                        Saving
                      </>
                    ) : (
                      saveLabel
                    )}
                  </Button>
                </div>
              </>
            )}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
