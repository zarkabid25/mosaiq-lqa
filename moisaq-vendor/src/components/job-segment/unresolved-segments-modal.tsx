"use client";

import { AlertCircle, X } from "lucide-react";

export interface UnresolvedSegmentsModalProps {
  open: boolean;
  unresolvedCount: number;
  onClose: () => void;
  onReviewSegments: () => void;
}

export function UnresolvedSegmentsModal({
  open,
  unresolvedCount,
  onClose,
  onReviewSegments,
}: UnresolvedSegmentsModalProps) {
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30">
    <div
      className="w-[420px] overflow-hidden rounded-[14px] bg-white shadow-[0px_3px_3px_rgba(0,0,0,0.04),0px_10px_5px_rgba(0,0,0,0.04),0px_23px_7px_rgba(0,0,0,0.02),0px_41px_8px_rgba(0,0,0,0.01),0px_64px_9px_rgba(0,0,0,0)]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="unresolved-title"
    >
      {/* Header */}
      <div className="flex h-[50px] items-center justify-between border-b border-[#f0f2f4] px-5">
        <div className="flex items-center gap-4">
          {/* Alert icon with ring */}
          <div className="relative flex h-[28.8px] w-[28.8px] shrink-0 items-center justify-center rounded-full bg-[#fee4e2] outline outline-[3.6px] outline-[#fef3f2]">
            <AlertCircle className="h-[14.4px] w-[14.4px] text-[#D92D20]" />
          </div>
          <p
            id="unresolved-title"
            className="text-[14px] font-semibold text-[#081F40]"
          >
            Unresolved segments
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="flex h-6 w-6 items-center justify-center rounded text-[#081F40] transition-colors hover:bg-[#081F400A]"
          aria-label="Close"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Body */}
      <div className="px-5 py-4">
        <p className="text-[13px] leading-[23px] text-[rgba(8,31,64,0.7)]">
          You still have {unresolvedCount} segment{unresolvedCount !== 1 ? "s" : ""} with unresolved issues
        </p>
      </div>

      {/* Footer */}
      <div className="flex h-[56px] items-center justify-end border-t border-[#f0f2f4] px-5">
        <button
          type="button"
          onClick={onReviewSegments}
          className="flex h-[34px] items-center justify-center rounded-[8px] bg-[#1faa73] px-[14px] text-[13px] font-medium tracking-[0.5px] text-white transition-colors hover:bg-[#1d9f6a]"
        >
          Review segments
        </button>
      </div>
    </div>
    </div>
  );
}
