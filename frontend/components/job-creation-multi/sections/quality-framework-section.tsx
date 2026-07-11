"use client";

import QualityFrameworkStep from "@/components/job-creation/quality-framework-step";
import { useMultiFileJob } from "../multi-file-context";

export function QualityFrameworkSection() {
  const {
    project,
    activeTab,
    updateActiveNested,
    getWizardBootstrapSection,
    wizardBootstrap,
  } = useMultiFileJob();
  if (!activeTab) return null;

  const data = activeTab.formData.qualityFramework;
  const handleChange = (next: any) => {
    updateActiveNested("qualityFramework", {
      selectedFrameworkId: next.selectedFrameworkId,
    });
  };

  return (
    <div className="w-[690px]">
      <QualityFrameworkStep
        data={data}
        onChange={handleChange}
        project={project}
        projectId={project.id}
        useExternalFrameworks
        frameworks={
          getWizardBootstrapSection<any[]>("quality_frameworks") ??
          (wizardBootstrap ? [] : undefined)
        }
      />
    </div>
  );
}
