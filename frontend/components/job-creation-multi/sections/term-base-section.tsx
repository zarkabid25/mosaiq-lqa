"use client";

import { TermBaseStep } from "@/components/job-creation/term-base-step";
import { useMultiFileJob } from "../multi-file-context";

export function TermBaseSection() {
  const { project, activeTab, updateActiveNested } = useMultiFileJob();
  if (!activeTab) return null;

  const tb = activeTab.formData.termBase;
  const data = {
    isActive: tb.isActive,
    file: tb.file,
    sourceHeader: tb.sourceHeader,
    targetHeader: tb.targetHeader,
    headers: tb.headers,
    selectedTemplate: tb.selectedTemplate,
    selectedTermBase: tb.selectedTermBase,
    cutoffLength: tb.minimumFuzzyLength,
    fuzzyLength: tb.fuzzyScore,
    uploadedFileId: tb.uploadedFileId,
    customName: tb.customName,
    termBaseId: tb.termBaseId,
    jobSourceLanguageId: activeTab.formData.sourceLanguage,
    jobTargetLanguageId: Array.isArray(activeTab.formData.targetLanguage)
      ? activeTab.formData.targetLanguage[0]
      : activeTab.formData.targetLanguage,
  };

  const handleChange = (next: any) => {
    updateActiveNested("termBase", {
      isActive: next.isActive,
      file: next.file ?? null,
      sourceHeader: next.sourceHeader ?? "",
      targetHeader: next.targetHeader ?? "",
      fuzzyScore: next.fuzzyLength ?? tb.fuzzyScore,
      minimumFuzzyLength: next.cutoffLength ?? tb.minimumFuzzyLength,
      headers: next.headers ?? [],
      selectedTemplate: next.selectedTemplate ?? "",
      selectedTermBase: next.selectedTermBase ?? "",
      customName: next.customName ?? "",
      termBaseId: next.termBaseId,
      uploadedFileId: next.uploadedFileId,
    });
  };

  return (
    <div className="w-[690px]">
      <TermBaseStep
        data={data}
        onChange={handleChange}
        jobId={activeTab.draftId ?? 0}
        projectId={project.id}
        project={project as any}
      />
    </div>
  );
}
