"use client";

import React from "react";
import { Label } from "@/components/ui/label";
import { FileText, Upload, X as XIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

type FileUploadAreaProps = {
  inputRef: React.RefObject<HTMLInputElement | null>;
  selectedFile: File | null;
  existingFileName: string | null;
  uploading: boolean;
  uploadProgress: number;
  uploadComplete: boolean;
  onFileSelect: () => void;
  onDrop: (e: React.DragEvent<HTMLDivElement>) => void;
  onDragOver: (e: React.DragEvent<HTMLDivElement>) => void;
  onDragEnter: (e: React.DragEvent<HTMLDivElement>) => void;
  onDragLeave: (e: React.DragEvent<HTMLDivElement>) => void;
  onRemove: () => void;
  showActions?: boolean;
  onCancel?: () => void;
  supportedFormatsText?: string;
};

export function FileUploadArea({
  inputRef,
  selectedFile,
  existingFileName,
  uploading,
  uploadProgress,
  uploadComplete,
  onFileSelect,
  onDrop,
  onDragOver,
  onDragEnter,
  onDragLeave,
  onRemove,
  showActions = false,
  onCancel,
  supportedFormatsText = "Supported formats: .mqxliff, .mxliff, .sdlxliff, .xlsx, .csv, .tsv",
}: FileUploadAreaProps) {
  const fileName = selectedFile?.name || existingFileName;
  const fileSize = selectedFile
    ? `${(selectedFile.size / 1024 / 1024).toFixed(1)} MB`
    : null;

  return (
    <div className="space-y-[6px]">
      <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
        {selectedFile || existingFileName ? "Uploaded file*" : "Upload file*"}
      </Label>
      <div
        onDrop={onDrop}
        onDragOver={onDragOver}
        onDragEnter={onDragEnter}
        onDragLeave={onDragLeave}
        className={cn(
          "w-full rounded-[10px] border bg-[#fafbfb] transition-colors",
          !fileName && "cursor-pointer border-dashed border-[rgba(8,31,64,0.08)] px-[10px] py-4 text-center",
          fileName && "border-[rgba(8,31,64,0.04)] px-[14px] py-4",
          uploading && "cursor-not-allowed"
        )}
        role="button"
        aria-label="Drop file here"
        onClick={() => !uploading && inputRef.current?.click()}
      >
        {!fileName ? (
          <div className="flex flex-col items-center justify-center gap-3 py-[2px]">
            <Upload className="h-5 w-5 text-[#98a2b3]" strokeWidth={1.8} />
            <p className="text-[13px] font-medium text-[#526279]">
              Drop your file here, or{" "}
              <span className="text-[#526279] underline">
                browse
              </span>
            </p>
            <p className="text-[12px] text-[rgba(8,31,64,0.6)]">
              {supportedFormatsText}
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="flex items-start gap-2">
              <div className="mt-[2px] flex h-7 w-7 items-center justify-center text-[#1faa73]">
                {uploading ? (
                  <FileText className="h-7 w-7 text-[#98a2b3]" strokeWidth={1.6} />
                ) : (
                  <FileText className="h-7 w-7" strokeWidth={1.8} />
                )}
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-start justify-between gap-3">
                  <p className="truncate text-[13px] font-medium text-[#081f40]">
                    {fileName}
                  </p>
                  <button
                    type="button"
                    className="rounded p-0.5 text-[#526279] transition-colors hover:bg-[#eef2f6]"
                    onClick={(e) => {
                      e.stopPropagation();
                      onRemove();
                    }}
                    aria-label="Remove file"
                  >
                    <XIcon className="h-[14px] w-[14px]" />
                  </button>
                </div>
                <div>
                  {uploading ? (
                    <p className="text-[11px] text-[#526279]">
                      {fileSize || "0 MB"} <span className="px-2">\u2022</span> {uploadProgress}% Uploaded
                    </p>
                  ) : fileSize ? (
                    <p className="text-[11px] text-[#526279]">{fileSize}</p>
                  ) : null}
                </div>
              </div>
            </div>

            {uploading && (
              <div className="h-[3px] w-full overflow-hidden rounded-full bg-[#cae9df]">
                <div
                  className="h-full rounded-full bg-[#00ab7d] transition-all duration-300 ease-out"
                  style={{ width: `${uploadProgress}%` }}
                />
              </div>
            )}
          </div>
        )}
      </div>

      {showActions && (
        <div className="border-t border-[#f0f2f4] pt-3">
          <div className="flex justify-end gap-3">
            <Button
              variant="outline"
              onClick={onCancel}
              disabled={uploading}
              className="h-[34px] rounded-[8px] border-[1.3px] border-[#f0f1f3] bg-[#fafbfb] px-[14px] text-[13px] font-medium tracking-[0.5px] text-[#384a65] hover:bg-[#f5f7f8]"
            >
              Cancel
            </Button>
            <Button
              onClick={() => undefined}
              className="h-[34px] rounded-[8px] bg-[#1faa73] px-[14px] text-[13px] font-medium tracking-[0.5px] text-white hover:bg-[#1a9b67] disabled:bg-[#cdebdc] disabled:text-white"
              disabled={!selectedFile || uploading}
            >
              Create
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
