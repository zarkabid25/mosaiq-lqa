"use client";

import type React from "react";
import { Upload, AlertCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { useMultiFileJob } from "./multi-file-context";
import { LanguagesSection } from "./sections/languages-section";
import { ColumnMappingSection } from "./sections/column-mapping-section";
import { TermBaseSection } from "./sections/term-base-section";
import { StyleGuideSection } from "./sections/style-guide-section";
import { TranslationMemorySection } from "./sections/translation-memory-section";
import { QualityFrameworkSection } from "./sections/quality-framework-section";
import { WorkflowSection } from "./sections/workflow-section";
import { AgentsSection } from "./sections/agents-section";

export function FileTabConfigPanel({ onRequestUpload }: { onRequestUpload: () => void }) {
  const {
    state,
    activeTab,
    retryUpload,
    wizardBootstrap,
    isWizardBootstrapLoading,
    setApplyToAll,
  } = useMultiFileJob();

  if (state.tabs.length === 0) {
    return (
      <div className="flex h-full items-center justify-center p-10">
        <button
          type="button"
          onClick={onRequestUpload}
          className="flex h-[280px] w-full max-w-[560px] flex-col items-center justify-center gap-3 rounded-[12px] border border-dashed border-[#d5dae1] bg-[#fafbfb] text-[#526279] transition-colors hover:border-[#1faa73] hover:bg-[#f4fbf7]"
        >
          <Upload className="h-10 w-10 text-[#1faa73]" />
          <p className="text-[15px] font-semibold text-[#081f40]">Upload file(s)</p>
          <p className="text-[13px] text-[#526279]">Select one or more files to start creating jobs</p>
        </button>
      </div>
    );
  }

  if (!activeTab) return null;

  if (activeTab.status === "uploading") {
    return (
      <div className="flex h-full flex-col items-center gap-[24px] pt-[240px]">
        <img
          src="/empty-uploading.svg"
          alt=""
          aria-hidden
          className="h-[72px] w-[72px]"
        />
        <div className="flex w-full flex-col items-center gap-[8px]">
          <p className="text-center text-[16px] font-semibold leading-normal text-[#081f40]">
            Uploading ...
          </p>
          <p className="text-center text-[14px] font-normal leading-[23px] text-[rgba(8,31,64,0.7)]">
            Preparing file for analysis
          </p>
        </div>
      </div>
    );
  }

  if (activeTab.status === "upload-error") {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-4 text-[#526279]">
        <AlertCircle className="h-8 w-8 text-red-500" />
        <p className="text-[14px] font-medium text-[#081f40]">Upload failed</p>
        <p className="max-w-md text-center text-[12px]">{activeTab.uploadError}</p>
        <Button
          variant="outline"
          className="h-9 rounded-[8px]"
          onClick={() => retryUpload(activeTab.id)}
        >
          Retry upload
        </Button>
      </div>
    );
  }

  if (
    activeTab.status === "uploaded" &&
    isWizardBootstrapLoading &&
    !wizardBootstrap
  ) {
    return <OnePagerSectionsSkeleton />;
  }

  // Show the apply-to-all toggle only when there are multiple non-completed
  // files in play. With one file (or only completed files left), there's
  // nothing to broadcast to, so the control would just be noise.
  const showApplyToAllToggle =
    state.tabs.filter((t) => t.status !== "completed").length > 1;

  return (
    <div className="flex w-full flex-col items-center gap-[24px] px-[16px] pb-[40px] pt-[24px]">
      {activeTab.draftError && (
        <div className="flex w-[690px] items-center gap-2 rounded-[8px] border border-amber-200 bg-amber-50 px-4 py-2 text-[12px] text-amber-800">
          <AlertCircle className="h-4 w-4" />
          {activeTab.draftError}
        </div>
      )}
      {showApplyToAllToggle && (
        <div className="flex w-[690px] items-start justify-between gap-4 rounded-[16px] border border-[#f0f2f4] bg-white px-[16px] py-[14px]">
          <div className="flex flex-col items-start justify-center gap-[6px]">
            <p className="text-[13px] font-semibold leading-none text-[#081f40]">
              Apply configuration to all files
            </p>
            <p className="text-[12px] leading-[16px] text-[#526279]">
              Languages, framework, term base, style guide, agents and workflow stay in
              sync across files. Job name and column mapping remain per file. Submit
              creates a job for every uploaded file at once.
            </p>
          </div>
          <Switch
            checked={state.applyToAll}
            onCheckedChange={setApplyToAll}
            aria-label="Apply configuration to all files"
            className="mt-[2px] h-5 w-[37px] border-0 bg-[#e5e5e5] data-[state=checked]:bg-[#1faa73] data-[state=unchecked]:bg-[#e5e5e5] [&>span]:h-4 [&>span]:w-4 [&>span]:bg-white [&>span]:shadow-none [&>span[data-state=checked]]:translate-x-[19px] [&>span[data-state=unchecked]]:translate-x-[2px]"
          />
        </div>
      )}
      <LanguagesSection />
      <ColumnMappingSection />
      {/*
        TermBaseSection wraps the legacy TermBaseStep, which keeps local
        state (mode, search inputs, etc.) and depends on a per-language
        useQuery. The term-base list is fetched lazily once the user
        toggles isActive on a given tab, so we remount on tab switch to
        ensure each tab gets its own auto-default-selection pass with
        the right local state. QF + SG defaults are applied at the
        provider level (no remount needed).
      */}
      <TermBaseSection key={activeTab.id} />
      <StyleGuideSection />
      <TranslationMemorySection />
      <QualityFrameworkSection />
      <WorkflowSection />
      <AgentsSection />
    </div>
  );
}

function OnePagerSectionsSkeleton() {
  return (
    <div className="flex w-full flex-col items-center gap-[24px] px-[16px] pb-[40px] pt-[24px]">
      <SkeletonSection
        titleWidth="w-40"
        helperWidth="w-56"
        rows={[
          ["w-28", "w-full"],
          ["w-28", "w-full"],
        ]}
      />
      <SkeletonSection
        titleWidth="w-36"
        helperWidth="w-48"
        rows={[
          ["w-24", "w-full"],
          ["w-28", "w-full"],
        ]}
        extra={<Skeleton className="mt-4 h-[96px] w-full rounded-[10px]" />}
      />
      <SkeletonSection
        titleWidth="w-24"
        helperWidth="w-40"
        rows={[["w-32", "w-[319px]"]]}
      />
      <SkeletonSection
        titleWidth="w-24"
        helperWidth="w-52"
        rows={[["w-32", "w-[319px]"]]}
      />
      <SkeletonSection
        titleWidth="w-36"
        helperWidth="w-64"
        rows={[
          ["w-16", "w-full"],
          ["w-20", "w-full"],
          ["w-20", "w-full"],
        ]}
      />
      <SkeletonSection
        titleWidth="w-32"
        helperWidth="w-56"
        rows={[
          ["w-20", "w-full"],
          ["w-16", "w-full"],
          ["w-20", "w-full"],
          ["w-16", "w-full"],
        ]}
      />
    </div>
  );
}

function SkeletonSection({
  titleWidth,
  helperWidth,
  rows,
  extra,
}: {
  titleWidth: string;
  helperWidth: string;
  rows: Array<[string, string]>;
  extra?: React.ReactNode;
}) {
  return (
    <section className="w-[690px] overflow-hidden rounded-[16px] border border-[#f0f2f4] bg-white shadow-none">
      <div className="border-b border-[rgba(8,31,64,0.05)] bg-white px-[16px] py-[14px]">
        <div className="flex flex-col gap-[6px]">
          <Skeleton className={`h-[13px] rounded-md ${titleWidth}`} />
          <Skeleton className={`h-3 rounded-md ${helperWidth}`} />
        </div>
      </div>
      <div className="p-[16px]">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {rows.map(([labelWidth, inputWidth], index) => (
            <div key={index} className="space-y-2">
              <Skeleton className={`h-3 rounded-md ${labelWidth}`} />
              <Skeleton className={`h-9 rounded-[8px] ${inputWidth}`} />
            </div>
          ))}
        </div>
        {extra}
      </div>
    </section>
  );
}
