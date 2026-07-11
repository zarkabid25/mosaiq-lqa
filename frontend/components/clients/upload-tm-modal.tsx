"use client";

import React, { useEffect, useRef, useState } from "react";
import { FileText, Loader2, Upload, X } from "lucide-react";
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
import { LanguageSelector } from "./termbase-components/language-selector";
import { useLanguageSelection } from "./hooks/use-language-selection";
import {
  useSelectTranslationMemoryColumns,
  useUploadTranslationMemory,
} from "@/reactQuery/hooks/use-translation-memory";
import * as XLSX from "xlsx";
import { getUniqueStrings } from "@/lib/tabular-file";
import { toast } from "@/lib/toast";

/**
 * Read header row from an XLSX file, scanning all sheets and the first few
 * rows of each to find where the actual data table lives. Two real-world
 * cases this handles:
 *
 * 1. Title rows above the data (scorecard exports start with "LQA Quality
 *    Scorecard — AI Run …" on row 0; real columns start on row 1 or 2).
 * 2. Multiple sheets where sheet 1 is summary/metadata and sheet 2 is the
 *    actual data table.
 *
 * Heuristic: for every (sheet, row) in the first ~8 rows of every sheet,
 * score = number of unique non-empty string cells. Pick the (sheet, row)
 * with the highest score. The backend uses an identical heuristic.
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
  clientId: number;
  onConfirm?: () => Promise<void> | void;
};

/**
 * Single-form upload UX (mirrors term-base wizard step). Headers are read
 * client-side via xlsx the moment a file is selected, so the source /
 * edited target dropdowns appear inline below the file. On submit the
 * modal calls upload + column-selection back-to-back; the user only ever
 * sees one form and one "Upload" button.
 */
export default function UploadTranslationMemoryModal({
  open,
  onOpenChange,
  clientId,
  onConfirm,
}: Props) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [headers, setHeaders] = useState<string[]>([]);
  const [srcHeader, setSrcHeader] = useState("");
  const [trgHeader, setTrgHeader] = useState("");
  const [readingHeaders, setReadingHeaders] = useState(false);

  const [uploadProgress, setUploadProgress] = useState(0);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const languageSelection = useLanguageSelection();

  const uploadMutation = useUploadTranslationMemory();
  const columnSelectionMutation = useSelectTranslationMemoryColumns();

  const isUploading =
    uploadMutation.isPending || columnSelectionMutation.isPending;

  const reset = () => {
    setName("");
    setDescription("");
    setSelectedFile(null);
    setHeaders([]);
    setSrcHeader("");
    setTrgHeader("");
    setUploadProgress(0);
    setErrorMessage(null);
    setReadingHeaders(false);
    languageSelection.reset();
  };

  // Load language options once when modal opens; mirror upload-termbase-modal.
  useEffect(() => {
    if (!open) return;
    languageSelection.fetchLanguages("", "source", 1, false);
    languageSelection.fetchLanguages("", "target", 1, false);
  }, [open]);

  // Reset state on close
  useEffect(() => {
    if (!open) reset();
  }, [open]);

  const canUpload =
    !!name.trim() &&
    !!selectedFile &&
    !!languageSelection.sourceSel &&
    !!languageSelection.targetSel &&
    !!srcHeader &&
    !!trgHeader &&
    srcHeader !== trgHeader &&
    !isUploading &&
    !readingHeaders;

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] || null;
    e.target.value = "";
    if (!file) return;
    if (!/\.xlsx$/i.test(file.name)) {
      toast.error("Only .xlsx files are supported in v1.");
      return;
    }
    setSelectedFile(file);
    setErrorMessage(null);
    setSrcHeader("");
    setTrgHeader("");
    setReadingHeaders(true);
    try {
      const cols = await readHeadersSmart(file);
      setHeaders(cols);
      // Auto-suggest matches on common column names so the user can just
      // confirm. They can override before clicking Upload.
      const lower = (s: string) => s.toLowerCase();
      const src = cols.find((h) =>
        ["source", "src", "source text"].includes(lower(h)),
      );
      const trg =
        cols.find((h) =>
          ["edited_target", "edited target"].includes(lower(h)),
        ) ??
        cols.find((h) => ["target", "edited"].includes(lower(h)));
      if (src) setSrcHeader(src);
      if (trg && trg !== src) setTrgHeader(trg);
    } catch (err) {
      console.warn("Could not read headers from file:", err);
      setHeaders([]);
      toast.error("Could not read columns from this file.");
    } finally {
      setReadingHeaders(false);
    }
  };

  const handleRemoveFile = () => {
    setSelectedFile(null);
    setHeaders([]);
    setSrcHeader("");
    setTrgHeader("");
    setErrorMessage(null);
  };

  const handleSubmit = async () => {
    if (!canUpload || !selectedFile) return;
    setErrorMessage(null);
    setUploadProgress(0);

    try {
      const uploaded = await uploadMutation.mutateAsync({
        payload: {
          file: selectedFile,
          name: name.trim(),
          description: description.trim(),
          client_id: clientId,
          source_language_id: languageSelection.sourceSel as number,
          target_language_id: languageSelection.targetSel as number,
        },
        onUploadProgress: (p) => {
          if (p.percent != null) setUploadProgress(p.percent);
        },
      });

      // Cross-check: server may report a different header set than what we
      // read client-side (different sheet, encoding quirks). If the user's
      // pick isn't in the server-side list, surface a clear error rather
      // than letting backend reject silently.
      const serverHeaders = uploaded.extracted_headers || [];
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

      await columnSelectionMutation.mutateAsync({
        tmId: uploaded.id,
        clientId,
        payload: { src_header: srcHeader, trg_header: trgHeader },
      });

      toast.success("Reference uploaded");
      await onConfirm?.();
      onOpenChange(false);
    } catch (err: any) {
      const message = err?.message || "Upload failed";
      setErrorMessage(message);
      toast.error(message);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        hideClose
        className="max-h-[90vh] max-w-[640px] gap-0 overflow-hidden rounded-[14px] border-[#ececee] p-0 shadow-[0px_41px_16px_rgba(0,0,0,0.01),0px_23px_14px_rgba(0,0,0,0.02),0px_10px_10px_rgba(0,0,0,0.04),0px_3px_6px_rgba(0,0,0,0.04)]"
        onInteractOutside={(e) => e.preventDefault()}
        onEscapeKeyDown={(e) => e.preventDefault()}
      >
        <DialogHeader className="flex-row items-center justify-between space-y-0 border-b border-[#f0f2f4] px-5 py-0 h-[50px]">
          <DialogTitle className="text-[15px] font-semibold text-[#081f40]">
            Upload reference
          </DialogTitle>
          <button
            type="button"
            onClick={() => onOpenChange(false)}
            className="flex h-5 w-5 items-center justify-center text-[#384a65] transition-colors hover:text-[#081f40]"
            aria-label="Close"
          >
            <X className="h-4 w-4" />
          </button>
        </DialogHeader>

        <div className="overflow-y-auto">
          <div className="space-y-6 px-5 py-5">
            <div className="space-y-[6px]">
              <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
                Reference name*
              </Label>
              <Input
                type="text"
                placeholder="e.g. Past EN→FR archive"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="h-9 w-full max-w-[320px] rounded-[6px] border-[#ececee] px-[10px] text-[13px] text-[#081f40] placeholder:text-[#818d9d]"
              />
            </div>

            <div className="space-y-[6px]">
              <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
                Description (optional)
              </Label>
              <Input
                type="text"
                placeholder="What's in this archive?"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                className="h-9 w-full rounded-[6px] border-[#ececee] px-[10px] text-[13px] text-[#081f40] placeholder:text-[#818d9d]"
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
                onSearchChange={(v) =>
                  languageSelection.searchLanguages(v, "source")
                }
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
                onSearchChange={(v) =>
                  languageSelection.searchLanguages(v, "target")
                }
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

            <div>
              {!selectedFile ? (
                <label className="flex cursor-pointer flex-col items-center justify-center gap-3 rounded-[10px] border border-dashed border-[rgba(8,31,64,0.08)] bg-[#fafbfb] px-[10px] py-6 text-center">
                  <Upload className="h-5 w-5 text-[#98a2b3]" />
                  <p className="text-[13px] font-medium leading-normal text-[#526279]">
                    Drop your file here, or <span className="underline">browse</span>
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
                    disabled={isUploading}
                  />
                </label>
              ) : (
                <div className="rounded-[10px] border border-[rgba(8,31,64,0.04)] bg-[#fafbfb] px-[14px] py-4">
                  <div className="flex items-start gap-2">
                    <FileText
                      className="mt-[2px] h-7 w-7 text-[#1faa73]"
                      strokeWidth={1.8}
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-start justify-between gap-3">
                        <p className="truncate text-[13px] font-medium leading-normal text-[#081f40]">
                          {selectedFile.name}
                        </p>
                        <button
                          type="button"
                          onClick={handleRemoveFile}
                          className="flex h-[14px] w-[14px] items-center justify-center text-[#526279]"
                          disabled={isUploading}
                        >
                          <X className="h-[14px] w-[14px]" strokeWidth={1.8} />
                        </button>
                      </div>
                      <p className="mt-[6px] text-[11px] leading-normal tracking-[0.14px] text-[#526279]">
                        {(selectedFile.size / 1024 / 1024).toFixed(1)} MB
                      </p>
                      {readingHeaders ? (
                        <p className="mt-2 text-[11px] text-[#526279]">
                          Reading columns…
                        </p>
                      ) : null}
                      {isUploading ? (
                        <div className="mt-3 space-y-2">
                          <div className="flex items-center justify-between text-[11px]">
                            <span className="text-[#526279]">
                              Uploading reference...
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

            {selectedFile && headers.length > 0 ? (
              <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
                <div className="flex flex-col gap-[6px]">
                  <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
                    Source column*
                  </Label>
                  <Select value={srcHeader} onValueChange={setSrcHeader}>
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
                  <Select value={trgHeader} onValueChange={setTrgHeader}>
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
                className="h-9 rounded-[8px] px-4 text-[13px]"
              >
                Cancel
              </Button>
              <Button
                type="button"
                onClick={handleSubmit}
                disabled={!canUpload}
                className="h-9 rounded-[8px] bg-[#1faa73] px-4 text-[13px] font-medium text-white hover:bg-[#179764] disabled:opacity-60"
              >
                {isUploading ? (
                  <>
                    <Loader2 className="mr-2 h-3.5 w-3.5 animate-spin" />
                    Uploading
                  </>
                ) : (
                  "Upload"
                )}
              </Button>
            </div>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
