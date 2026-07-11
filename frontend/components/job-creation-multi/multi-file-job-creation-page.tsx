"use client";

import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  CloudUpload,
  Database,
  Download,
  FileText,
  Info,
  Loader2,
  Pencil,
  X,
} from "lucide-react";
import { MultiFileJobProvider, useMultiFileJob } from "./multi-file-context";
import { FileListSidebar } from "./file-list-sidebar";
import { FileTabConfigPanel } from "./file-tab-config-panel";
import { SubmitBar } from "./submit-bar";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { queueJobsForAiProcessing } from "@/services/jobService";
import {
  s3IngestService,
  type S3BucketFile,
} from "@/services/s3IngestService";
import {
  useS3ImportMutation,
  useS3ListMutation,
} from "@/reactQuery/hooks/use-s3-ingest";
import { adjustJobQueueCount, requestJobQueueRefresh } from "@/lib/job-queue-events";
import { toast } from "@/lib/toast";

const AI_PROMPT_SHADOW =
  "0px 3px 6px 0px rgba(0, 0, 0, 0.04), 0px 10px 10px 0px rgba(0, 0, 0, 0.04), 0px 23px 14px 0px rgba(0, 0, 0, 0.02), 0px 41px 16px 0px rgba(0, 0, 0, 0.01), 0px 64px 18px 0px rgba(0, 0, 0, 0)";

const SHOW_S3_BUCKET_BUTTON = true;

interface S3Connection {
  name: string;
  bucket: string;
  path: string;
  region: string;
}

// Backend re-parses the URL authoritatively; this only powers the
// pre-submit preview field shown below the input. Errors fall back to
// "" so the modal stays usable while the user is still typing.
function previewBucketHostFromUrl(raw: string): string {
  const trimmed = raw.trim();
  if (!trimmed) return "";

  if (trimmed.startsWith("s3://")) {
    const rest = trimmed.slice(5);
    const slashIdx = rest.indexOf("/");
    return slashIdx === -1 ? rest : rest.slice(0, slashIdx);
  }

  try {
    const url = new URL(trimmed);
    const hostBucketMatch = url.hostname.match(/^([^.]+)\.s3[.-]/);
    if (hostBucketMatch) return hostBucketMatch[1];
    const first = url.pathname.replace(/^\//, "").split("/")[0];
    return first ?? "";
  } catch {
    return "";
  }
}

function formatS3FileSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 KB";
  const units = ["B", "KB", "MB", "GB"];
  let value = bytes;
  let idx = 0;
  while (value >= 1024 && idx < units.length - 1) {
    value /= 1024;
    idx += 1;
  }
  return `${value < 10 && idx > 0 ? value.toFixed(1) : Math.round(value)} ${units[idx]}`;
}

function formatS3FileModified(iso: string): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

// Per the design doc: warn before submit if any selected file is > 200 MB
// so the user doesn't hit a `rejected` from the size cap.
const S3_PER_FILE_SIZE_WARN_BYTES = 200 * 1024 * 1024;

function basenameFromKey(key: string): string {
  const idx = key.lastIndexOf("/");
  return idx === -1 ? key : key.slice(idx + 1);
}

// Maps backend's structured error envelope to a human-readable line for
// the modal banner. Falls back to the backend's message when the code
// isn't one we have custom copy for.
function s3MessageFromCode(code: string | undefined, fallback: string): string {
  switch (code) {
    case "invalid_bucket_url":
      return "That doesn't look like a valid S3 bucket URL. Use s3://bucket/prefix/ or the HTTPS form.";
    case "bucket_wrong_region":
      return "Bucket is in a different region. Pick the right region above and try again.";
    case "bucket_list_too_large":
      return "More than 1000 files at that prefix — narrow the prefix and try again.";
    case "bucket_access_denied":
      return "MosAIQ doesn't have read access to that bucket. Contact support to onboard it.";
    case "bucket_not_found":
      return "Bucket or object not found. Check the URL.";
    case "bucket_upstream_error":
      return "Couldn't reach S3. Try again in a minute.";
    case "feature_disabled":
      return "S3 import is coming soon.";
    default:
      return fallback;
  }
}

// Polls /status/ every 2s until parse_status leaves "pending". Returns the
// terminal status string. Mirrors the helper sketched in the design doc.
async function pollS3ImportUntilTerminal(
  projectId: number,
  fileUploadId: number,
): Promise<"validated" | "parsed" | "failed"> {
  // 5 min ceiling — well above the seconds-scale 200 MB ingest budget.
  const maxAttempts = 150;
  for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
    try {
      const status = await s3IngestService.getImportStatus(
        projectId,
        fileUploadId,
      );
      if (status.parse_status === "validated" || status.parse_status === "parsed") {
        return status.parse_status;
      }
      if (status.parse_status === "failed") {
        return "failed";
      }
    } catch {
      // Transient network error — fall through and re-poll. The 5 min
      // ceiling above bounds the total wait.
    }
    await new Promise((resolve) => setTimeout(resolve, 2000));
  }
  return "failed";
}

interface Props {
  projectId: number;
  onBack: () => void;
  onFinish: () => void;
}

export function MultiFileJobCreationPage({ projectId, onBack, onFinish }: Props) {
  return (
    <MultiFileJobProvider projectId={projectId}>
      <PageInner onBack={onBack} onFinish={onFinish} />
    </MultiFileJobProvider>
  );
}

function PageInner({ onBack, onFinish }: { onBack: () => void; onFinish: () => void }) {
  const {
    submitActive,
    submitAll,
    state,
    addFiles,
    addImportedFiles,
    project,
    isSubmitting: isSubmittingJobs,
  } = useMultiFileJob();
  const projectId = project.id;
  const promptedJobIdsRef = useRef<Set<number>>(new Set());
  const hasFinishedRef = useRef(false);
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const [aiPromptOpen, setAiPromptOpen] = useState(false);
  const [createdJobIds, setCreatedJobIds] = useState<number[]>([]);
  const [isQueueing, setIsQueueing] = useState(false);
  const [s3DialogOpen, setS3DialogOpen] = useState(false);
  const [s3ConnectionName, setS3ConnectionName] = useState("");
  const [s3BucketUrl, setS3BucketUrl] = useState("");
  const [s3Region, setS3Region] = useState("");
  const [s3Connection, setS3Connection] = useState<S3Connection | null>(null);
  const [s3Files, setS3Files] = useState<S3BucketFile[]>([]);
  // Selection identity is the full S3 key — names alone can collide
  // across prefixes within the same bucket.
  const [s3SelectedKeys, setS3SelectedKeys] = useState<Set<string>>(new Set());
  const [s3ListError, setS3ListError] = useState<string | null>(null);
  const [s3Importing, setS3Importing] = useState(false);

  const s3ListMutation = useS3ListMutation(projectId);
  const s3ImportMutation = useS3ImportMutation(projectId);

  const resetS3Form = () => {
    setS3ConnectionName("");
    setS3BucketUrl("");
    setS3Region("");
    setS3ListError(null);
  };

  const closeS3Dialog = () => {
    resetS3Form();
    setS3DialogOpen(false);
  };

  const handleS3Submit = async () => {
    const trimmed = s3BucketUrl.trim();
    if (!trimmed) return;
    setS3ListError(null);
    try {
      const res = await s3ListMutation.mutateAsync({
        bucket_url: trimmed,
        region: s3Region.trim() || undefined,
      });
      setS3Connection({
        name: s3ConnectionName.trim() || res.bucket,
        bucket: res.bucket,
        path: res.prefix ? `/${res.prefix}` : "/",
        region: s3Region.trim() || "us-east-1",
      });
      setS3Files(res.files);
      // Default to none selected — explicit opt-in matches the design-doc
      // recommendation now that we're listing real customer data.
      setS3SelectedKeys(new Set());
      closeS3Dialog();
    } catch (err: any) {
      const code = err?.payload?.error?.code;
      const message =
        err?.payload?.error?.message || err?.message || "Couldn't list bucket.";
      setS3ListError(s3MessageFromCode(code, message));
    }
  };

  const toggleS3File = (key: string) => {
    setS3SelectedKeys((prev) => {
      const next = new Set(prev);
      if (next.has(key)) {
        next.delete(key);
      } else {
        next.add(key);
      }
      return next;
    });
  };

  const toggleSelectAllS3 = () => {
    setS3SelectedKeys((prev) =>
      prev.size === s3Files.length && s3Files.length > 0
        ? new Set()
        : new Set(s3Files.map((f) => f.key)),
    );
  };

  const handleS3Cancel = () => {
    setS3Connection(null);
    setS3Files([]);
    setS3SelectedKeys(new Set());
  };

  const handleS3ChangeBucket = () => {
    if (s3Connection) {
      setS3BucketUrl(`s3://${s3Connection.bucket}${s3Connection.path}`);
      setS3ConnectionName(s3Connection.name === s3Connection.bucket ? "" : s3Connection.name);
      setS3Region(s3Connection.region === "us-east-1" ? "" : s3Connection.region);
    }
    setS3DialogOpen(true);
  };

  const handleS3Import = async () => {
    if (!s3Connection || s3SelectedKeys.size === 0) return;

    // Per design-doc §9: warn (but don't block) when any selection exceeds
    // the 200 MB per-file cap so users can deselect before the backend
    // rejects it.
    const oversized = s3Files.filter(
      (f) => s3SelectedKeys.has(f.key) && f.size > S3_PER_FILE_SIZE_WARN_BYTES,
    );
    if (oversized.length > 0) {
      const proceed = window.confirm(
        `${oversized.length} selected file${oversized.length === 1 ? " is" : "s are"} larger than 200 MB and may be rejected by the server. Continue anyway?`,
      );
      if (!proceed) return;
    }

    setS3Importing(true);
    try {
      const res = await s3ImportMutation.mutateAsync({
        bucket: s3Connection.bucket,
        region: s3Connection.region || undefined,
        keys: Array.from(s3SelectedKeys),
      });

      // Inline-surface rejected entries; don't poll them.
      const rejected = res.imports.filter((i) => i.status === "rejected");
      rejected.forEach((r) => {
        const msg =
          r.error?.message || r.error?.code || "Rejected by the server.";
        toast.error(`${basenameFromKey(r.key)}: ${msg}`);
      });

      // `deduped` entries already point at a ready FileUpload — collect
      // them straight into the import-ready list. `queued` entries need
      // polling first.
      const queued = res.imports.filter(
        (i) => i.status === "queued" && typeof i.file_upload_id === "number",
      );
      const deduped = res.imports.filter(
        (i) => i.status === "deduped" && typeof i.file_upload_id === "number",
      );

      const ready: Array<{ fileUploadId: number; fileName: string }> = [];
      let failedCount = 0;

      deduped.forEach((d) =>
        ready.push({
          fileUploadId: d.file_upload_id as number,
          fileName: basenameFromKey(d.key),
        }),
      );

      if (queued.length > 0) {
        const results = await Promise.all(
          queued.map((q) =>
            pollS3ImportUntilTerminal(projectId, q.file_upload_id as number),
          ),
        );
        results.forEach((status, idx) => {
          const q = queued[idx];
          if (status === "validated" || status === "parsed") {
            ready.push({
              fileUploadId: q.file_upload_id as number,
              fileName: basenameFromKey(q.key),
            });
          } else {
            failedCount += 1;
            toast.error(
              `${basenameFromKey(q.key)}: import failed during parse.`,
            );
          }
        });
      }

      // Hand validated + deduped rows to the multi-file context so they
      // appear as tabs in the same FileListSidebar + FileTabConfigPanel
      // view drag-and-drop uploads land in. Drop the redirect — the
      // user stays on the page to configure / submit the new tabs.
      let addedCount = 0;
      if (ready.length > 0) {
        const { added, failed: addFailed } = await addImportedFiles(ready);
        addedCount = added;
        failedCount += addFailed;
      }

      if (addedCount > 0) {
        toast.success(
          `${addedCount} file${addedCount === 1 ? "" : "s"} imported from S3.`,
        );
      }

      setS3Connection(null);
      setS3Files([]);
      setS3SelectedKeys(new Set());
    } catch (err: any) {
      const message =
        err?.payload?.error?.message || err?.message || "Import failed.";
      toast.error(message);
    } finally {
      setS3Importing(false);
    }
  };

  const handleSubmit = async () => {
    if (state.applyToAll) {
      await submitAll();
    } else {
      await submitActive();
    }
  };

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: 0 });
  }, [state.activeFileTabId]);

  // After each successful job creation, prompt the user about queueing
  // that job for AI processing. We wait until the bulk submit run has
  // finished so all newly-completed jobs are batched into a single
  // modal instead of stacking one per tab. Once every completed tab
  // has been prompted and all tabs are terminal, fire onFinish exactly
  // once to redirect away.
  useEffect(() => {
    if (aiPromptOpen) return;
    if (state.tabs.length === 0) return;

    // submitAll dispatches MARK_COMPLETED after each tab finishes, so
    // the effect re-runs mid-loop. Defer until the whole run resolves
    // so we batch every completed job into one prompt.
    if (isSubmittingJobs) return;

    const unprompted = state.tabs
      .filter(
        (t) =>
          t.status === "completed" &&
          typeof t.jobId === "number" &&
          !promptedJobIdsRef.current.has(t.jobId as number),
      )
      .map((t) => t.jobId as number);

    if (unprompted.length > 0) {
      unprompted.forEach((id) => promptedJobIdsRef.current.add(id));
      setCreatedJobIds(unprompted);
      setAiPromptOpen(true);
      return;
    }

    if (hasFinishedRef.current) return;
    const allTerminal = state.tabs.every(
      (t) => t.status === "completed" || t.status === "upload-error",
    );
    const hasAnyCompleted = state.tabs.some((t) => t.status === "completed");
    if (allTerminal && hasAnyCompleted) {
      hasFinishedRef.current = true;
      onFinish();
    }
  }, [state.tabs, aiPromptOpen, onFinish, isSubmittingJobs]);

  const handleStartAiProcessing = async () => {
    setIsQueueing(true);
    try {
      const result = await queueJobsForAiProcessing(createdJobIds);
      if (result.success) {
        toast.success(
          createdJobIds.length === 1
            ? "Job added to AI processing queue"
            : `${createdJobIds.length} jobs added to AI processing queue`,
        );
        adjustJobQueueCount(createdJobIds.length);
        requestJobQueueRefresh();
      } else {
        toast.error(result.message || "Failed to add jobs to AI processing queue");
      }
    } finally {
      setIsQueueing(false);
      setCreatedJobIds([]);
      setAiPromptOpen(false);
    }
  };

  const handleSkipAiProcessing = () => {
    setCreatedJobIds([]);
    setAiPromptOpen(false);
  };

  const isEmpty = state.tabs.length === 0;

  return (
    <div className="flex h-screen flex-col bg-[#fcfcfd]">
      <div className="flex flex-1 flex-col overflow-hidden bg-white rounded-tr-[16px] rounded-b-[16px]">
        <header className="flex shrink-0 items-center gap-[13px] border-b border-[rgba(8,31,64,0.06)] bg-white p-[20px] rounded-tr-[16px]">
          <button
            type="button"
            onClick={onBack}
            className="flex items-center justify-center rounded-full bg-[#f5f6f8] p-[4px] text-[#081f40] transition-colors hover:bg-[#eceff3]"
            aria-label="Go back"
          >
            <ArrowLeft className="h-4 w-4" strokeWidth={2} />
          </button>
          <h1 className="text-[16px] font-semibold leading-none text-[#081f40]">Create Job(s)</h1>
        </header>

        {isEmpty && s3Connection ? (
          <div className="flex flex-1 overflow-hidden rounded-b-[16px]">
            <aside className="flex w-[260px] shrink-0 flex-col gap-[14px] border-r border-[rgba(8,31,64,0.06)] bg-white px-[14px] py-[18px]">
              <div className="flex items-center gap-[8px] rounded-[10px] border border-[rgba(8,31,64,0.08)] bg-white px-[12px] py-[10px]">
                <CloudUpload className="h-4 w-4 text-[rgba(8,31,64,0.8)]" strokeWidth={1.5} />
                <span className="text-[13px] font-medium leading-none text-[#081f40]">
                  Upload file(s)
                </span>
              </div>

              <div className="flex flex-col gap-[8px]">
                <p className="px-[2px] text-[11px] font-semibold uppercase tracking-[0.6px] text-[rgba(8,31,64,0.5)]">
                  Connected bucket
                </p>
                <div className="flex items-start gap-[10px] rounded-[10px] border border-[#1FAA73] bg-[#F1FBF6] px-[12px] py-[10px]">
                  <div className="mt-[2px] flex h-[22px] w-[22px] shrink-0 items-center justify-center rounded-[6px] bg-white">
                    <Database className="h-[13px] w-[13px] text-[#1FAA73]" strokeWidth={1.75} />
                  </div>
                  <div className="flex min-w-0 flex-col gap-[2px]">
                    <span className="truncate text-[13px] font-semibold leading-tight text-[#081f40]">
                      {s3Connection.bucket}
                    </span>
                    <span className="truncate text-[12px] font-normal leading-tight text-[rgba(8,31,64,0.6)]">
                      {s3Connection.path}
                    </span>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={handleS3ChangeBucket}
                  className="flex items-center justify-center gap-[6px] rounded-[8px] border border-transparent px-[10px] py-[8px] text-[12px] font-medium text-[rgba(8,31,64,0.7)] transition-colors hover:bg-[#f5f6f8]"
                >
                  <Pencil className="h-[13px] w-[13px]" strokeWidth={1.75} />
                  Change bucket
                </button>
              </div>
            </aside>

            <main className="flex flex-1 flex-col overflow-hidden bg-white rounded-br-[16px]">
              <div className="flex shrink-0 items-center gap-[8px] border-b border-[rgba(8,31,64,0.06)] px-[20px] py-[16px]">
                <CheckCircle2 className="h-[18px] w-[18px] text-[#1FAA73]" strokeWidth={2} />
                <h2 className="text-[14px] font-semibold leading-none text-[#081f40]">
                  Files in bucket
                </h2>
              </div>

              <div className="flex shrink-0 items-center justify-between px-[20px] py-[12px]">
                <p className="text-[12px] font-normal leading-none text-[rgba(8,31,64,0.65)]">
                  <span className="font-semibold text-[#081f40]">
                    {s3Files.length} file{s3Files.length === 1 ? "" : "s"}
                  </span>
                  {" "}found · {s3SelectedKeys.size} selected
                </p>
                <button
                  type="button"
                  onClick={toggleSelectAllS3}
                  disabled={s3Files.length === 0}
                  className="text-[12px] font-medium leading-none text-[#1FAA73] transition-colors hover:text-[#189764] disabled:opacity-40"
                >
                  {s3SelectedKeys.size === s3Files.length && s3Files.length > 0
                    ? "Clear all"
                    : "Select all"}
                </button>
              </div>

              <div className="flex-1 overflow-y-auto px-[20px] pb-[20px]">
                {s3Files.length === 0 ? (
                  <p className="px-[2px] py-[10px] text-[12px] text-[rgba(8,31,64,0.6)]">
                    No supported files at this prefix.
                  </p>
                ) : (
                  <div className="flex flex-col gap-[8px]">
                    {s3Files.map((file) => {
                      const selected = s3SelectedKeys.has(file.key);
                      return (
                        <button
                          type="button"
                          key={file.key}
                          onClick={() => toggleS3File(file.key)}
                          className={`flex items-center gap-[12px] rounded-[10px] border px-[14px] py-[12px] text-left transition-colors ${
                            selected
                              ? "border-[#1FAA73] bg-[#F1FBF6]"
                              : "border-[rgba(8,31,64,0.08)] bg-white hover:border-[rgba(8,31,64,0.16)] hover:bg-[#fafbfb]"
                          }`}
                        >
                          <span
                            className={`flex h-[18px] w-[18px] shrink-0 items-center justify-center rounded-[5px] border ${
                              selected
                                ? "border-[#1FAA73] bg-[#1FAA73] text-white"
                                : "border-[rgba(8,31,64,0.25)] bg-white"
                            }`}
                            aria-hidden
                          >
                            {selected ? <Check className="h-[12px] w-[12px]" strokeWidth={3} /> : null}
                          </span>
                          <FileText
                            className="h-[18px] w-[18px] shrink-0 text-[rgba(8,31,64,0.55)]"
                            strokeWidth={1.5}
                          />
                          <div className="flex min-w-0 flex-1 flex-col gap-[2px]">
                            <span className="truncate text-[13px] font-medium leading-tight text-[#081f40]">
                              {file.name}
                            </span>
                            <span className="truncate text-[12px] font-normal leading-tight text-[rgba(8,31,64,0.55)]">
                              Modified {formatS3FileModified(file.modified)}
                            </span>
                          </div>
                          <span className="shrink-0 text-[12px] font-normal text-[rgba(8,31,64,0.55)]">
                            {formatS3FileSize(file.size)}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>

              <div className="flex h-[64px] shrink-0 items-center justify-end gap-[12px] border-t border-[rgba(8,31,64,0.06)] px-[20px]">
                <Button
                  variant="ghost"
                  onClick={handleS3Cancel}
                  disabled={s3Importing}
                  className="h-[34px] rounded-[8px] bg-transparent px-[14px] py-[10px] text-[13px] font-medium tracking-[0.5px] text-[#081f40] shadow-none hover:bg-[#f5f6f8]"
                >
                  Cancel
                </Button>
                <Button
                  onClick={handleS3Import}
                  disabled={s3SelectedKeys.size === 0 || s3Importing}
                  className="h-[34px] gap-[8px] rounded-[8px] border-0 bg-[#1FAA73] px-[14px] py-[10px] text-[13px] font-medium tracking-[0.5px] text-white hover:bg-[#189764] disabled:opacity-30"
                >
                  {s3Importing ? (
                    <>
                      <Loader2 className="h-[14px] w-[14px] animate-spin" strokeWidth={2} />
                      Importing…
                    </>
                  ) : (
                    <>
                      Import {s3SelectedKeys.size} file{s3SelectedKeys.size === 1 ? "" : "s"}
                      <ArrowRight className="h-[14px] w-[14px]" strokeWidth={2} />
                    </>
                  )}
                </Button>
              </div>
            </main>
          </div>
        ) : isEmpty ? (
          <div className="flex flex-1 flex-col items-center overflow-y-auto bg-white pt-[24px] rounded-b-[16px]">
            <div className="flex flex-col items-start gap-[12px]">
              <div className="flex items-center justify-center px-[4px]">
                <p className="text-[13px] font-semibold leading-none text-[#081f40]">Upload file(s)</p>
              </div>
              <label
                className="flex w-[600px] cursor-pointer flex-col items-center justify-center gap-[14px] rounded-[16px] border border-dashed border-[rgba(8,31,64,0.08)] bg-[#fafbfb] px-[10px] py-[16px] transition-colors hover:border-[rgba(8,31,64,0.2)] hover:bg-[#f5f6f8]"
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault();
                  if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
                    addFiles(e.dataTransfer.files);
                  }
                }}
              >
                <input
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
                <CloudUpload className="h-[18px] w-[18px] text-[#526279]" strokeWidth={1.5} />
                <p className="text-[13px] leading-none tracking-[0.14px] text-[#526279]">
                  <span className="font-normal">Drop your file here, or </span>
                  <span className="font-normal underline">browse</span>
                </p>
                <p className="text-[12px] leading-none tracking-[0.14px] text-[rgba(8,31,64,0.6)]">
                  Supported formats: .mqxliff, .mxliff, .sdlxliff, .xlsx, .csv, .tsv
                </p>
              </label>

              {SHOW_S3_BUCKET_BUTTON && (
                <>
                  <div className="flex w-[600px] items-center gap-[10px] py-[2px]">
                    <div className="h-px flex-1 bg-[rgba(8,31,64,0.08)]" />
                    <span className="text-[11px] font-medium uppercase tracking-[0.6px] text-[rgba(8,31,64,0.5)]">
                      OR
                    </span>
                    <div className="h-px flex-1 bg-[rgba(8,31,64,0.08)]" />
                  </div>

                  <button
                    type="button"
                    onClick={() => setS3DialogOpen(true)}
                    className="flex w-[600px] items-center justify-center gap-[8px] rounded-[12px] border border-[rgba(8,31,64,0.08)] bg-white px-[10px] py-[14px] transition-colors hover:border-[rgba(8,31,64,0.2)] hover:bg-[#fafbfb]"
                  >
                    <Database className="h-[16px] w-[16px] text-[#526279]" strokeWidth={1.5} />
                    <span className="text-[13px] font-medium leading-none text-[#081f40]">
                      Add S3 bucket link
                    </span>
                  </button>
                </>
              )}
            </div>
          </div>
        ) : (
          <div className="flex flex-1 overflow-hidden rounded-b-[16px]">
            <FileListSidebar />
            <main className="flex flex-1 flex-col overflow-hidden bg-[#fafbfb] rounded-br-[16px]">
              <div ref={scrollRef} className="flex-1 overflow-y-auto">
                <FileTabConfigPanel
                  onRequestUpload={() => {
                    const input = document.querySelector<HTMLInputElement>(
                      'aside input[type="file"]',
                    );
                    input?.click();
                  }}
                />
              </div>
              <SubmitBar onCancel={onBack} onSubmit={handleSubmit} />
            </main>
          </div>
        )}
      </div>

      <Dialog
        open={s3DialogOpen}
        onOpenChange={(open) => {
          if (!open) {
            resetS3Form();
          }
          setS3DialogOpen(open);
        }}
      >
        <DialogContent
          hideClose
          className="w-[520px] max-w-[520px] overflow-hidden rounded-[14px] p-0 gap-0"
          style={{
            background: "#FFFFFF",
            border: "1px solid #ECECEE",
            boxShadow: AI_PROMPT_SHADOW,
          }}
        >
          <DialogHeader className="flex h-[58px] flex-row items-center justify-between space-y-0 border-b border-[#F0F2F4] px-5 py-0 text-left">
            <div className="flex items-center gap-[10px]">
              <div className="flex h-7 w-7 items-center justify-center rounded-[8px] bg-[#E6F6EF]">
                <Database className="h-[15px] w-[15px] text-[#1FAA73]" strokeWidth={1.75} />
              </div>
              <DialogTitle
                className="text-[15px] font-semibold leading-none text-[#081F40]"
                style={{ fontFamily: "Inter, sans-serif" }}
              >
                Add S3 bucket link
              </DialogTitle>
            </div>
            <button
              type="button"
              onClick={closeS3Dialog}
              className="flex h-5 w-5 items-center justify-center text-[#081F40]"
              aria-label="Close"
            >
              <X className="h-5 w-5" strokeWidth={1.75} />
            </button>
          </DialogHeader>

          <div className="flex flex-col gap-5 px-5 py-5">
            <div className="flex flex-col gap-[6px]">
              <label
                htmlFor="s3-connection-name"
                className="text-[12px] font-semibold leading-none text-[#081F40]"
              >
                Connection name{" "}
                <span className="font-normal text-[rgba(8,31,64,0.55)]">(optional)</span>
              </label>
              <Input
                id="s3-connection-name"
                value={s3ConnectionName}
                onChange={(e) => setS3ConnectionName(e.target.value)}
                placeholder="Q4 source files"
                className="h-9 rounded-[8px] border-[1.3px] border-[#F0F1F3] bg-white text-[13px] text-[#081F40] placeholder:text-[rgba(8,31,64,0.35)]"
              />
              <p className="text-[12px] font-normal leading-[1.4] tracking-[0.14px] text-[rgba(8,31,64,0.55)]">
                Used as a label in the file picker. Defaults to the bucket name.
              </p>
            </div>

            <div className="flex flex-col gap-[6px]">
              <label
                htmlFor="s3-bucket-url"
                className="text-[12px] font-semibold leading-none text-[#081F40]"
              >
                Bucket URL <span className="text-[#E5484D]">*</span>
              </label>
              <Input
                id="s3-bucket-url"
                value={s3BucketUrl}
                onChange={(e) => setS3BucketUrl(e.target.value)}
                placeholder="s3://acme-translations/q4-2026/source-files/"
                className="h-9 rounded-[8px] border-[1.3px] border-[#F0F1F3] bg-white font-mono text-[13px] text-[#081F40] placeholder:text-[rgba(8,31,64,0.35)]"
              />
              {(() => {
                const previewBucket = previewBucketHostFromUrl(s3BucketUrl);
                if (!previewBucket) {
                  return (
                    <p className="text-[12px] font-normal leading-[1.4] tracking-[0.14px] text-[rgba(8,31,64,0.55)]">
                      Accepts s3://bucket-name/path/ or https://s3.region.amazonaws.com/bucket-name/...
                    </p>
                  );
                }
                return (
                  <p className="text-[12px] font-normal leading-[1.4] tracking-[0.14px] text-[rgba(8,31,64,0.55)]">
                    Will connect to bucket{" "}
                    <span className="font-mono text-[#081F40]">{previewBucket}</span>.
                  </p>
                );
              })()}
            </div>

            <div className="flex flex-col gap-[6px]">
              <label
                htmlFor="s3-region"
                className="text-[12px] font-semibold leading-none text-[#081F40]"
              >
                Region{" "}
                <span className="font-normal text-[rgba(8,31,64,0.55)]">(optional)</span>
              </label>
              <Input
                id="s3-region"
                value={s3Region}
                onChange={(e) => setS3Region(e.target.value)}
                placeholder="eu-west-1"
                className="h-9 rounded-[8px] border-[1.3px] border-[#F0F1F3] bg-white font-mono text-[13px] text-[#081F40] placeholder:text-[rgba(8,31,64,0.35)]"
              />
              <p className="text-[12px] font-normal leading-[1.4] tracking-[0.14px] text-[rgba(8,31,64,0.55)]">
                Required only if the bucket policy enforces a region.
              </p>
            </div>

            {s3ListError && (
              <div className="flex items-start gap-[10px] rounded-[10px] border border-[#FACBCB] bg-[#FEF2F2] px-3 py-[10px]">
                <Info className="mt-[1px] h-[15px] w-[15px] shrink-0 text-[#B42318]" strokeWidth={1.75} />
                <p className="text-[12px] font-normal leading-[1.5] tracking-[0.14px] text-[#B42318]">
                  {s3ListError}
                </p>
              </div>
            )}

            <div className="flex items-start gap-[10px] rounded-[10px] border border-[#E1E7F5] bg-[#F4F7FE] px-3 py-[10px]">
              <Info className="mt-[1px] h-[15px] w-[15px] shrink-0 text-[#4A6AAF]" strokeWidth={1.75} />
              <p className="text-[12px] font-normal leading-[1.5] tracking-[0.14px] text-[#384A65]">
                MosAIQ uses a read-only IAM role to list files. We never store your bucket credentials.
              </p>
            </div>
          </div>

          <div className="flex h-[60px] items-center justify-end gap-3 border-t border-[#F0F2F4] px-5">
            <Button
              variant="ghost"
              onClick={closeS3Dialog}
              disabled={s3ListMutation.isPending}
              className="h-[34px] rounded-[8px] bg-transparent px-[14px] py-[10px] text-[13px] font-medium tracking-[0.5px] text-[#081F40] shadow-none hover:bg-[#F5F6F8]"
            >
              Cancel
            </Button>
            <Button
              onClick={handleS3Submit}
              disabled={!s3BucketUrl.trim() || s3ListMutation.isPending}
              className="h-[34px] gap-[6px] rounded-[8px] border-0 bg-[#1FAA73] px-[14px] py-2 text-[13px] font-medium tracking-[0.5px] text-white hover:bg-[#1FAA73] disabled:opacity-30"
            >
              {s3ListMutation.isPending ? (
                <>
                  <Loader2 className="h-[14px] w-[14px] animate-spin" strokeWidth={2} />
                  Fetching…
                </>
              ) : (
                <>
                  <Download className="h-[14px] w-[14px]" strokeWidth={2} />
                  Fetch files
                </>
              )}
            </Button>
          </div>
        </DialogContent>
      </Dialog>

      <Dialog
        open={aiPromptOpen}
        onOpenChange={(open) => {
          if (!open && !isQueueing) handleSkipAiProcessing();
        }}
      >
        <DialogContent
          hideClose
          className="w-[400px] max-w-[400px] overflow-hidden rounded-[14px] p-0 gap-0"
          style={{
            background: "#FFFFFF",
            border: "1px solid #ECECEE",
            boxShadow: AI_PROMPT_SHADOW,
          }}
          onInteractOutside={(e) => {
            if (isQueueing) e.preventDefault();
          }}
          onEscapeKeyDown={(e) => {
            if (isQueueing) e.preventDefault();
          }}
        >
          <DialogHeader className="flex h-[50px] flex-row items-center justify-between space-y-0 border-b border-[#F0F2F4] px-5 py-0 text-left">
            <DialogTitle
              className="text-[15px] font-semibold leading-none text-[#081F40]"
              style={{ fontFamily: "Inter, sans-serif" }}
            >
              Start AI processing now?
            </DialogTitle>
            <button
              type="button"
              onClick={handleSkipAiProcessing}
              disabled={isQueueing}
              className="flex h-5 w-5 items-center justify-center text-[#081F40] disabled:opacity-40"
              aria-label="Close"
            >
              <X className="h-5 w-5" strokeWidth={1.75} />
            </button>
          </DialogHeader>

          <div className="flex flex-col gap-6 px-5 py-5">
            <p
              className="text-[13px] font-normal leading-[1.5] tracking-[0.14px] text-[#526279]"
              style={{ fontFamily: "Inter, sans-serif" }}
            >
              {createdJobIds.length === 1
                ? "Your job has been created. Would you like to start AI processing for it right away?"
                : `${createdJobIds.length} jobs have been created. Would you like to start AI processing for all of them right away?`}
            </p>
          </div>

          <div className="flex h-[56px] items-center justify-end gap-3 border-t border-[#F0F2F4] px-5">
            <Button
              variant="outline"
              onClick={handleSkipAiProcessing}
              disabled={isQueueing}
              className="h-[34px] rounded-[8px] border-[1.3px] border-[#F0F1F3] bg-[#FAFBFB] px-[14px] py-[10px] text-[13px] font-medium tracking-[0.5px] text-[#384A65] shadow-none hover:bg-[#FAFBFB]"
            >
              No, just save
            </Button>
            <Button
              onClick={handleStartAiProcessing}
              disabled={isQueueing}
              className="h-[34px] rounded-[8px] border-0 bg-[#1FAA73] px-[14px] py-2 text-[13px] font-medium tracking-[0.5px] text-white hover:bg-[#1FAA73] disabled:opacity-30"
            >
              {isQueueing ? "Starting..." : "Yes, start now"}
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
