"use client";

import { ArrowRight, Loader2 } from "lucide-react";
import { useMultiFileJob } from "./multi-file-context";
import { cn } from "@/lib/utils";

interface SubmitBarProps {
  onCancel: () => void;
  onSubmit: () => void;
}

export function SubmitBar({ onCancel, onSubmit }: SubmitBarProps) {
  const {
    canSubmit,
    canSubmitAll,
    pendingTabCount,
    isSubmitting,
    activeTab,
    validations,
    state,
  } = useMultiFileJob();

  const bulk = state.applyToAll && pendingTabCount > 1;
  const label = bulk
    ? `Create ${pendingTabCount} job${pendingTabCount === 1 ? "" : "s"}`
    : "Create job";
  const disabled = (bulk ? !canSubmitAll : !canSubmit) || isSubmitting;

  // For the bulk path, surface the first invalid tab's missing fields so
  // the user knows where to look. For the single path, mirror the
  // existing per-active-tab reason.
  let disabledReason: string | undefined;
  if (disabled && !isSubmitting) {
    if (bulk) {
      const offending = state.tabs.find(
        (t) => t.status === "uploaded" && !validations[t.id]?.valid,
      );
      if (offending) {
        const errors = Object.values(validations[offending.id]?.errors ?? {}).flat();
        const fileName =
          offending.fileUpload?.original_name ?? offending.originalFile?.name ?? offending.id;
        if (errors.length > 0) disabledReason = `${fileName}: ${errors.join(" • ")}`;
      } else if (pendingTabCount === 0) {
        disabledReason = "No files ready to submit";
      }
    } else if (activeTab) {
      const missing =
        activeTab.status === "uploaded"
          ? Object.values(validations[activeTab.id]?.errors ?? {}).flat()
          : [];
      if (missing.length > 0) {
        disabledReason = missing.join(" • ");
      } else if (activeTab.status === "uploading") {
        disabledReason = "Upload in progress…";
      } else if (activeTab.status === "upload-error") {
        disabledReason = activeTab.uploadError || "Upload failed";
      } else if (activeTab.status === "completed") {
        disabledReason = "Job already created for this file";
      }
    }
  }

  return (
    <div className="sticky bottom-0 z-10 flex items-center justify-end gap-[16px] border-t border-[rgba(8,31,64,0.06)] bg-white p-[20px]">
      <button
        type="button"
        onClick={onCancel}
        className="flex h-[36px] items-center justify-center gap-[8px] rounded-[8px] border-[1.3px] border-[rgba(8,31,64,0.03)] bg-[#f7f8f9] px-[16px] py-[13px] text-[13px] font-medium tracking-[0.5px] text-[rgba(8,31,64,0.8)] transition-colors hover:bg-[#eef0f2]"
      >
        Cancel
      </button>
      <button
        type="button"
        disabled={disabled}
        onClick={onSubmit}
        title={disabledReason}
        className={cn(
          "flex h-[36px] items-center justify-center gap-[8px] rounded-[8px] bg-[#1faa73] pl-[16px] pr-[12px] py-[13px] text-[14px] font-medium tracking-[0.5px] text-white transition-opacity",
          disabled ? "opacity-35" : "hover:bg-[#188c5f]",
        )}
      >
        {isSubmitting ? (
          <>
            <Loader2 className="h-4 w-4 animate-spin" />
            Creating…
          </>
        ) : (
          <>
            {label}
            <ArrowRight className="h-4 w-4" />
          </>
        )}
      </button>
    </div>
  );
}
