"use client";

import { StyleGuideStep } from "@/components/job-creation/style-guide-step";
import { useMultiFileJob } from "../multi-file-context";

export function StyleGuideSection() {
  const { project, activeTab, updateActiveNested } = useMultiFileJob();

  if (!activeTab) return null;

  const sg = activeTab.formData.styleGuide;

  const rawTargetLang = Array.isArray(activeTab.formData.targetLanguage)
    ? activeTab.formData.targetLanguage[0]
    : activeTab.formData.targetLanguage;

  const data = {
    isActive: sg.isActive,
    files: sg.files,
    styleGuidePrompt: sg.styleGuidePrompt,
    selectedTemplate: sg.selectedTemplate,
    selectedTemplateName: sg.selectedTemplateName,
    isGenerating: sg.isGenerating,
    uploadedStyleGuideId: sg.uploadedStyleGuideId,
    uploadedFileIds: sg.uploadedFileIds,
    jobSourceLanguageId: activeTab.formData.sourceLanguage,
    jobTargetLanguageId: rawTargetLang,
  };

  const handleChange = (next: any) => {
    updateActiveNested("styleGuide", {
      isActive: next.isActive ?? sg.isActive,
      files: next.files ?? [],
      styleGuidePrompt: next.styleGuidePrompt ?? "",
      selectedTemplate: next.selectedTemplate ?? "",
      selectedTemplateName: next.selectedTemplateName ?? "",
      isGenerating: Boolean(next.isGenerating),
      uploadedStyleGuideId: next.uploadedStyleGuideId,
      uploadedFileIds: next.uploadedFileIds,
    });
  };

  return (
    <div className="w-[690px]">
      <StyleGuideStep
        data={data}
        onChange={handleChange}
        jobId={activeTab.draftId ?? 0}
        project={project as any}
      />
    </div>
  );
}
