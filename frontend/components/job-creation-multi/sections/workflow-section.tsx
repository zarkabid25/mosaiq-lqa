"use client";

import { WorkflowStep } from "@/components/job-creation/humans-config-step";
import { useMultiFileJob } from "../multi-file-context";

const EMPTY_USERS: any[] = [];

export function WorkflowSection() {
  const {
    activeTab,
    updateActiveNested,
    getWizardBootstrapSection,
    isWizardBootstrapLoading,
    wizardBootstrapError,
  } = useMultiFileJob();
  const usersResponse = getWizardBootstrapSection<{ data?: any[] }>("users");
  const users = usersResponse?.data ?? EMPTY_USERS;

  if (!activeTab) return null;

  const data = activeTab.formData.humanConfig;
  const handleChange = (next: any) => {
    updateActiveNested("humanConfig", {
      translator: next.translator ?? "",
      reviewer: next.reviewer ?? "",
      arbitrator: next.arbitrator ?? "",
    });
  };
  return (
    <div className="w-[690px]">
      <WorkflowStep
        data={data}
        onChange={handleChange}
        users={users}
        usersLoading={isWizardBootstrapLoading}
        usersError={Boolean(wizardBootstrapError)}
      />
    </div>
  );
}
