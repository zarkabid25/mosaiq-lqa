"use client";

import React from "react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { LanguageSelector } from "./language-selector";
import { FileUploadArea } from "./file-upload-area";
import { useLanguageSelection } from "../hooks/use-language-selection";

type Language = {
  id: number;
  name: string;
  code?: string;
};

type UploadStepProps = {
  termBaseName: string;
  onTermBaseNameChange: (value: string) => void;
  languageSelection: ReturnType<typeof useLanguageSelection>;
  inputRef: React.RefObject<HTMLInputElement | null>;
  selectedFile: File | null;
  existingFileName: string | null;
  uploading: boolean;
  uploadProgress: number;
  uploadComplete: boolean;
  onFileSelect: () => void;
  onFileChange: (e: React.ChangeEvent<HTMLInputElement>) => void;
  onDrop: (e: React.DragEvent<HTMLDivElement>) => void;
  onDragOver: (e: React.DragEvent<HTMLDivElement>) => void;
  onDragEnter: (e: React.DragEvent<HTMLDivElement>) => void;
  onDragLeave: (e: React.DragEvent<HTMLDivElement>) => void;
  onRemoveFile: () => void;
  onCancel: () => void;
  uploadError?: string | null;
};

export function UploadStep({
  termBaseName,
  onTermBaseNameChange,
  languageSelection,
  inputRef,
  selectedFile,
  existingFileName,
  uploading,
  uploadProgress,
  uploadComplete,
  onFileSelect,
  onFileChange,
  onDrop,
  onDragOver,
  onDragEnter,
  onDragLeave,
  onRemoveFile,
  onCancel,
  uploadError,
}: UploadStepProps) {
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

      <input
        ref={inputRef}
        type="file"
        className="hidden"
        onChange={onFileChange}
        accept=".xlsx,.csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/csv"
      />

      <FileUploadArea
        inputRef={inputRef}
        selectedFile={selectedFile}
        existingFileName={existingFileName}
        uploading={uploading}
        uploadProgress={uploadProgress}
        uploadComplete={uploadComplete}
        onFileSelect={onFileSelect}
        onDrop={onDrop}
        onDragOver={onDragOver}
        onDragEnter={onDragEnter}
        onDragLeave={onDragLeave}
        onRemove={onRemoveFile}
        showActions={false}
        onCancel={onCancel}
        supportedFormatsText="Supported formats: .xlsx, .csv"
      />

      {uploadError && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {uploadError}
        </div>
      )}
      </div>

      <div className="flex h-14 shrink-0 items-center justify-end gap-3 border-t border-[#f0f2f4] px-5">
        <Button
          variant="outline"
          onClick={onCancel}
          disabled={uploading}
          className="h-[34px] rounded-[8px] border-[1.3px] border-[#f0f1f3] bg-[#fafbfb] px-[14px] text-[13px] font-medium tracking-[0.5px] text-[#384a65] hover:bg-[#f5f7f8]"
        >
          Cancel
        </Button>
        <Button
          disabled={!selectedFile || uploading}
          className="h-[34px] rounded-[8px] bg-[#1faa73] px-[14px] text-[13px] font-medium tracking-[0.5px] text-white hover:bg-[#1a9b67] disabled:bg-[#cdebdc] disabled:text-white"
        >
          Create
        </Button>
      </div>
    </>
  );
}
