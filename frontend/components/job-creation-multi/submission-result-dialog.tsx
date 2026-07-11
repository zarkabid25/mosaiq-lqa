"use client";

import Link from "next/link";
import { CheckCircle2, XCircle } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import type { SubmitResultItem } from "./multi-file-context";

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  results: SubmitResultItem[];
  projectId: number;
  onRetryFailed: () => void;
  onFinish: () => void;
}

export function SubmissionResultDialog({ open, onOpenChange, results, projectId, onRetryFailed, onFinish }: Props) {
  const successes = results.filter((r) => !r.error);
  const failures = results.filter((r) => r.error);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle className="text-[16px] font-semibold text-[#081f40]">
            {failures.length === 0
              ? `${successes.length} job${successes.length === 1 ? "" : "s"} created successfully`
              : "Submission finished with errors"}
          </DialogTitle>
        </DialogHeader>
        <div className="max-h-[320px] space-y-3 overflow-y-auto py-2">
          {successes.length > 0 && (
            <div>
              <p className="mb-2 text-[12px] font-medium text-[#526279]">Created</p>
              <ul className="space-y-1.5">
                {successes.map((r) => (
                  <li key={r.tabId} className="flex items-center justify-between rounded-[8px] border border-[#e8f4ee] bg-[#f2fbf6] px-3 py-2">
                    <span className="flex items-center gap-2 text-[13px] text-[#081f40]">
                      <CheckCircle2 className="h-4 w-4 text-[#1faa73]" />
                      {r.fileName}
                    </span>
                    {r.jobId && (
                      <Link
                        href={`/projects/${projectId}/jobs/${r.jobId}`}
                        className="text-[12px] font-medium text-[#1faa73] hover:underline"
                      >
                        View job #{r.jobId}
                      </Link>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {failures.length > 0 && (
            <div>
              <p className="mb-2 text-[12px] font-medium text-[#526279]">Failed</p>
              <ul className="space-y-1.5">
                {failures.map((r) => (
                  <li key={r.tabId} className="flex items-start gap-2 rounded-[8px] border border-red-100 bg-red-50 px-3 py-2">
                    <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-500" />
                    <div>
                      <p className="text-[13px] font-medium text-[#081f40]">{r.fileName}</p>
                      <p className="text-[12px] text-red-600">{r.error}</p>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
        <DialogFooter className="gap-2">
          {failures.length > 0 && (
            <Button variant="outline" onClick={onRetryFailed} className="h-9 rounded-[8px]">
              Retry failed
            </Button>
          )}
          <Button
            onClick={onFinish}
            className="h-9 rounded-[8px] bg-[#1faa73] text-white hover:bg-[#188c5f]"
          >
            Done
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
