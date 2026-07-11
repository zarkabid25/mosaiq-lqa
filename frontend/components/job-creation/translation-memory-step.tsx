"use client";

import { useRef, useState } from "react";
import { Check, FileText, Loader2, Upload, X } from "lucide-react";
import * as XLSX from "xlsx";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import * as SelectPrimitive from "@radix-ui/react-select";
import { Switch } from "@/components/ui/switch";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import {
  useSelectTranslationMemoryColumns,
  useTranslationMemories,
  useUploadTranslationMemory,
} from "@/reactQuery/hooks/use-translation-memory";
import { getUniqueStrings } from "@/lib/tabular-file";
import { toast } from "@/lib/toast";
import { cn } from "@/lib/utils";

/**
 * Translation Memory ("References") wizard section.
 *
 * Two modes, mirroring the term-base step UX:
 *   - "existing"  → pick a TM already uploaded under Clients → Resources.
 *   - "upload"    → drop an .xlsx here, pick source / edited_target columns,
 *                   we POST upload + column-selection back-to-back, then
 *                   auto-select the new TM in the parent wizard state.
 *
 * Both flows update ``selectedTranslationMemoryId`` on the parent — the
 * draft-update payload only carries the ID, regardless of how it got there.
 */
export interface TranslationMemoryStepData {
  isActive: boolean;
  selectedTranslationMemoryId: number | null;
}

interface TranslationMemoryStepProps {
  data: TranslationMemoryStepData;
  onChange: (data: TranslationMemoryStepData) => void;
  project?: {
    id: number;
    client?: { id: number };
  };
  jobSourceLanguageId?: string | number;
  jobTargetLanguageId?: string | number;
  // One-pager job creation passes false to drop the inline upload mode and
  // restrict the picker to existing references. Defaults to true to keep the
  // legacy single-file wizard behavior unchanged.
  allowUpload?: boolean;
  // Override the section heading. Defaults to "Enable References (Translation
  // Memory)" for the legacy wizard; the one-pager passes a shorter label.
  title?: string;
}

/**
 * Read header row from an XLSX file scanning all sheets and the first ~8
 * rows. Picks the (sheet, row) with the most unique non-empty cells —
 * handles scorecard exports with a title row and/or summary sheet 1.
 * (Mirrors backend ``_detect_data_location`` so what the user picks here
 * matches what the server will accept.)
 */
function readHeadersSmart(file: File): Promise<string[]> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = (e) => {
      try {
        const data = new Uint8Array(e.target?.result as ArrayBuffer);
        const workbook = XLSX.read(data, { type: "array" });
        let best: string[] = [];
        let bestScore = 0;
        for (const sheetName of workbook.SheetNames) {
          const rows = XLSX.utils.sheet_to_json(
            workbook.Sheets[sheetName],
            { header: 1, blankrows: false },
          ) as unknown[][];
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

export function TranslationMemoryStep({
  data,
  onChange,
  project,
  jobSourceLanguageId,
  jobTargetLanguageId,
  allowUpload = true,
  title = "Enable References (Translation Memory)",
}: TranslationMemoryStepProps) {
  const clientId =
    project && project.client && typeof project.client === "object"
      ? project.client.id
      : undefined;

  const [mode, setMode] = useState<"existing" | "upload">("existing");

  // ------ Upload state (only used when mode === "upload") ------
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [uploadName, setUploadName] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [headers, setHeaders] = useState<string[]>([]);
  const [srcHeader, setSrcHeader] = useState("");
  const [trgHeader, setTrgHeader] = useState("");
  const [readingHeaders, setReadingHeaders] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const uploadMutation = useUploadTranslationMemory();
  const columnSelectionMutation = useSelectTranslationMemoryColumns();
  const isUploading =
    uploadMutation.isPending || columnSelectionMutation.isPending;

  const sourceLanguageId = jobSourceLanguageId
    ? Number(jobSourceLanguageId)
    : undefined;
  const targetLanguageId = jobTargetLanguageId
    ? Number(jobTargetLanguageId)
    : undefined;

  // Backend filters TMs by language pair so we only show usable options.
  const { data: translationMemories = [], isLoading } = useTranslationMemories(
    data.isActive ? clientId : undefined,
    {
      source_language_id: sourceLanguageId,
      target_language_id: targetLanguageId,
    },
  );

  const handleSelect = (value: string) => {
    if (value === "clear") {
      onChange({ ...data, selectedTranslationMemoryId: null });
      return;
    }
    onChange({ ...data, selectedTranslationMemoryId: Number(value) });
  };

  const selectedValue =
    data.selectedTranslationMemoryId != null
      ? String(data.selectedTranslationMemoryId)
      : "";

  const resetUploadState = () => {
    setUploadName("");
    setSelectedFile(null);
    setHeaders([]);
    setSrcHeader("");
    setTrgHeader("");
    setUploadProgress(0);
    setUploadError(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const handleFilePick = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] || null;
    e.target.value = "";
    if (!file) return;
    if (!/\.xlsx$/i.test(file.name)) {
      toast.error("Only .xlsx files are supported.");
      return;
    }
    setSelectedFile(file);
    setUploadError(null);
    setSrcHeader("");
    setTrgHeader("");
    if (!uploadName.trim()) {
      setUploadName(file.name.replace(/\.[^/.]+$/, ""));
    }
    setReadingHeaders(true);
    try {
      const cols = await readHeadersSmart(file);
      setHeaders(cols);
      const lower = (s: string) => s.toLowerCase();
      const src = cols.find((h) =>
        ["source", "src", "source text"].includes(lower(h)),
      );
      const trg = cols.find((h) =>
        ["edited_target", "edited target", "target", "edited"].includes(
          lower(h),
        ),
      );
      if (src) setSrcHeader(src);
      if (trg && trg !== src) setTrgHeader(trg);
    } catch (err) {
      console.warn("Could not read columns from file:", err);
      setHeaders([]);
      toast.error("Could not read columns from this file.");
    } finally {
      setReadingHeaders(false);
    }
  };

  const canUpload =
    !!uploadName.trim() &&
    !!selectedFile &&
    !!clientId &&
    !!sourceLanguageId &&
    !!targetLanguageId &&
    !!srcHeader &&
    !!trgHeader &&
    srcHeader !== trgHeader &&
    !isUploading &&
    !readingHeaders;

  const handleUpload = async () => {
    if (!canUpload || !selectedFile || !clientId) return;
    setUploadError(null);
    setUploadProgress(0);
    try {
      const uploaded = await uploadMutation.mutateAsync({
        payload: {
          file: selectedFile,
          name: uploadName.trim(),
          description: "",
          client_id: clientId,
          source_language_id: sourceLanguageId as number,
          target_language_id: targetLanguageId as number,
        },
        onUploadProgress: (p) => {
          if (p.percent != null) setUploadProgress(p.percent);
        },
      });

      // Cross-check the user's column picks against the server-extracted
      // headers — different sheet/encoding could mean a mismatch we need
      // to surface before the column-selection POST tries to save.
      const serverHeaders = uploaded.extracted_headers || [];
      if (
        serverHeaders.length > 0 &&
        (!serverHeaders.includes(srcHeader) ||
          !serverHeaders.includes(trgHeader))
      ) {
        setUploadError(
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
      // Auto-select the new TM and switch back to the existing-picker view
      // so the user sees their upload in the dropdown immediately.
      onChange({
        ...data,
        selectedTranslationMemoryId: uploaded.id,
      });
      resetUploadState();
      setMode("existing");
    } catch (err: any) {
      const message = err?.message || "Upload failed";
      setUploadError(message);
      toast.error(message);
    }
  };

  const handleModeChange = (next: "existing" | "upload") => {
    setMode(next);
    if (next === "existing") {
      // Don't blow away the file user picked; just close the upload UI.
    }
    if (next === "upload") {
      // Switching to upload doesn't clear the existing selection — user
      // can still cancel mid-upload and revert. Selection only changes
      // when a successful upload completes.
    }
  };

  const langsReady = !!sourceLanguageId && !!targetLanguageId;

  return (
    <div className="overflow-hidden rounded-[16px] border border-[rgba(8,31,64,0.05)] bg-white shadow-none">
      <div
        className={cn(
          "flex items-start justify-between bg-white p-[16px]",
          data.isActive && "border-b border-[rgba(8,31,64,0.05)]",
        )}
      >
        <div className="flex flex-col items-start justify-center gap-[10px]">
          <p className="text-[13px] font-semibold leading-normal text-[#081f40]">
            {title}
          </p>
          <p className="text-[12px] leading-normal text-[#526279]">
            Use a past translation archive so AI stays consistent with established choices.
          </p>
        </div>
        <Switch
          checked={data.isActive}
          onCheckedChange={(checked) =>
            onChange({
              ...data,
              isActive: checked,
              selectedTranslationMemoryId: checked
                ? data.selectedTranslationMemoryId
                : null,
            })
          }
          className="h-5 w-[37px] border-0 bg-[#e5e5e5] data-[state=checked]:bg-[#1faa73] data-[state=unchecked]:bg-[#e5e5e5] [&>span]:h-4 [&>span]:w-4 [&>span]:bg-white [&>span]:shadow-none [&>span[data-state=checked]]:translate-x-[19px] [&>span[data-state=unchecked]]:translate-x-[2px]"
        />
      </div>

      {data.isActive ? (
        <div className="flex flex-col gap-5 px-4 py-6">
          {/* Mode toggle — mirrors term-base "Existing glossary | Upload glossary".
              Hidden in the one-pager (allowUpload=false), which is existing-only. */}
          {allowUpload ? (
            <div className="flex items-center gap-8">
              <button
                type="button"
                onClick={() => handleModeChange("existing")}
                className="flex items-center gap-2"
              >
                <span className="relative block h-4 w-4 rounded-full border border-[#e5e5e5] bg-white shadow-[0px_1px_2px_0px_rgba(0,0,0,0.1)]">
                  {mode === "existing" ? (
                    <span className="absolute left-[3px] top-[3px] h-2 w-2 rounded-full bg-[#1faa73]" />
                  ) : null}
                </span>
                <span className="text-[13px] font-medium leading-normal text-[#081f40]">
                  Existing reference
                </span>
              </button>

              <button
                type="button"
                onClick={() => handleModeChange("upload")}
                className="flex items-center gap-2"
              >
                <span className="relative block h-4 w-4 rounded-full border border-[#e5e5e5] bg-white shadow-[0px_1px_2px_0px_rgba(0,0,0,0.1)]">
                  {mode === "upload" ? (
                    <span className="absolute left-[3px] top-[3px] h-2 w-2 rounded-full bg-[#1faa73]" />
                  ) : null}
                </span>
                <span className="text-[13px] font-medium leading-normal text-[#081f40]">
                  Upload reference
                </span>
              </button>
            </div>
          ) : null}

          {!allowUpload || mode === "existing" ? (
            <div className="flex w-full max-w-[319px] flex-col gap-2">
              {isLoading ? (
                <div className="flex h-9 items-center rounded-[8px] border border-[#ececee] bg-[#fafbfb] px-[10px]">
                  <div className="mr-2 h-4 w-4 animate-spin rounded-full border-b-2 border-[#1faa73]" />
                  <span className="text-[13px] text-[#526279]">
                    Loading references...
                  </span>
                </div>
              ) : translationMemories.length > 0 ? (
                <Select value={selectedValue} onValueChange={handleSelect}>
                  <SelectTrigger className="h-9 rounded-[8px] border-[#ececee] bg-white px-[10px] text-[13px] text-[#081f40] data-[placeholder]:text-[#818d9d]">
                    <SelectValue placeholder="Choose a reference" />
                  </SelectTrigger>
                  <SelectContent>
                    {translationMemories.map((tm) => {
                      const src = tm.source_language_code || "";
                      const trg = tm.target_language_code || "";
                      const MAX_NAME_CHARS = 24;
                      const displayName =
                        tm.name.length > MAX_NAME_CHARS
                          ? `${tm.name.slice(0, MAX_NAME_CHARS)}…`
                          : tm.name;
                      return (
                        <SelectPrimitive.Item
                          key={tm.id}
                          value={String(tm.id)}
                          className="relative flex w-full cursor-default select-none items-center gap-3 rounded-sm py-1.5 pl-8 pr-2 text-sm outline-none focus:bg-accent focus:text-accent-foreground data-[disabled]:pointer-events-none data-[disabled]:opacity-50"
                        >
                          <span className="absolute left-2 flex h-3.5 w-3.5 items-center justify-center">
                            <SelectPrimitive.ItemIndicator>
                              <Check className="h-4 w-4" />
                            </SelectPrimitive.ItemIndicator>
                          </span>
                          <SelectPrimitive.ItemText
                            className="min-w-0 flex-1"
                            title={tm.name}
                          >
                            {displayName}
                          </SelectPrimitive.ItemText>
                          {src && trg ? (
                            <span className="ml-auto shrink-0 rounded-full border border-[#e5e7eb] bg-[#f1f5f9] px-2 py-[2px] text-[10px] font-medium text-[#526279]">
                              {src} → {trg}
                            </span>
                          ) : null}
                        </SelectPrimitive.Item>
                      );
                    })}
                  </SelectContent>
                </Select>
              ) : (
                <div className="rounded-[8px] border border-[#ececee] bg-[#fafbfb] px-[10px] py-2 text-[13px] text-[#526279]">
                  {allowUpload
                    ? "No references available for this language pair. Switch to “Upload reference” to add one."
                    : "No references available for this language pair. Upload one from Clients → Resources first."}
                </div>
              )}
              <p className="px-[2px] text-[12px] leading-normal text-[#526279]">
                References must match the job&apos;s language pair. After AI
                processing, errors that match the reference exactly are
                auto-suppressed.
              </p>
            </div>
          ) : (
            // ----- Upload mode -----
            <div className="flex w-full flex-col gap-5">
              {!langsReady ? (
                <div className="rounded-[8px] border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
                  Pick the job&apos;s source and target languages first — the
                  reference is saved for that exact language pair.
                </div>
              ) : null}

              <div className="space-y-[6px]">
                <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
                  Reference name*
                </Label>
                <Input
                  type="text"
                  placeholder="e.g. Past EN→FR archive"
                  value={uploadName}
                  onChange={(e) => setUploadName(e.target.value)}
                  className="h-9 w-full max-w-[320px] rounded-[6px] border-[#ececee] px-[10px] text-[13px] text-[#081f40] placeholder:text-[#818d9d]"
                />
              </div>

              {!selectedFile ? (
                <label className="flex cursor-pointer flex-col items-center justify-center gap-3 rounded-[10px] border border-dashed border-[rgba(8,31,64,0.08)] bg-[#fafbfb] px-[10px] py-6 text-center">
                  <Upload className="h-5 w-5 text-[#98a2b3]" />
                  <p className="text-[13px] font-medium leading-normal text-[#526279]">
                    Drop your file here, or <span className="underline">browse</span>
                  </p>
                  <p className="text-[12px] leading-normal tracking-[0.14px] text-[rgba(8,31,64,0.6)]">
                    Supported: .xlsx
                  </p>
                  <input
                    ref={fileInputRef}
                    type="file"
                    className="hidden"
                    accept=".xlsx"
                    onChange={handleFilePick}
                    disabled={isUploading || !langsReady}
                  />
                </label>
              ) : (
                <div className="rounded-[10px] border border-[rgba(8,31,64,0.04)] bg-[#fafbfb] px-[14px] py-4">
                  <div className="flex items-start gap-2">
                    <FileText className="mt-[2px] h-7 w-7 text-[#1faa73]" strokeWidth={1.8} />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-start justify-between gap-3">
                        <p className="truncate text-[13px] font-medium leading-normal text-[#081f40]">
                          {selectedFile.name}
                        </p>
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedFile(null);
                            setHeaders([]);
                            setSrcHeader("");
                            setTrgHeader("");
                          }}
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
                            <span className="text-[#526279]">Uploading reference…</span>
                            <span className="font-medium text-[#1faa73]">{uploadProgress}%</span>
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

              {uploadError ? (
                <div className="rounded-[8px] border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
                  {uploadError}
                </div>
              ) : null}

              <div className="flex items-center justify-end gap-2">
                <Button
                  type="button"
                  variant="ghost"
                  onClick={() => {
                    resetUploadState();
                    setMode("existing");
                  }}
                  disabled={isUploading}
                  className="h-9 rounded-[8px] px-4 text-[13px]"
                >
                  Cancel
                </Button>
                <Button
                  type="button"
                  onClick={handleUpload}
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

              <p className="px-[2px] text-[12px] leading-normal text-[#526279]">
                The reference is saved under this client and auto-selected for
                this job once uploaded. After AI processing, errors that match
                the reference exactly are auto-suppressed.
              </p>
            </div>
          )}
        </div>
      ) : null}
    </div>
  );
}
