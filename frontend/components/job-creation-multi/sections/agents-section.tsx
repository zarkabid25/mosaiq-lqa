"use client";

import { useState } from "react";
import { ChooseModelsStep } from "@/components/job-creation/choose-models-step";
import { Switch } from "@/components/ui/switch";
import { getSegmentFilterValidation } from "@/lib/segment-range";
import type { CostEstimateSegmentSelection } from "@/services/costEstimationService";
import { useMultiFileJob } from "../multi-file-context";

export function AgentsSection() {
  const [showPricing, setShowPricing] = useState(true);
  const {
    activeTab,
    updateActiveNested,
    getWizardBootstrapSection,
    wizardBootstrap,
  } = useMultiFileJob();
  if (!activeTab) return null;

  const data = activeTab.formData.models;
  const handleChange = (next: any) => {
    updateActiveNested("models", {
      agent1: {
        provider: next?.agent1?.provider ?? "",
        model: next?.agent1?.model ?? "",
        temperature: next?.agent1?.temperature ?? 1,
        batchSize: next?.agent1?.batchSize ?? 50,
      },
      agent2: {
        provider: next?.agent2?.provider ?? "",
        model: next?.agent2?.model ?? "",
        temperature: next?.agent2?.temperature ?? 1,
        batchSize: next?.agent2?.batchSize ?? 50,
      },
    });
  };

  // The one-pager defers draft creation until submit, so `draftId` is
  // typically undefined while the user is picking agents. We give
  // ChooseModelsStep three identifiers in fastest-first order:
  //   1. fileUploadId — server-side row from the bulk-upload step.
  //      Triggers the fast path: no re-upload, often no re-parse.
  //   2. costEstimateFile — raw File fallback if (somehow) the bulk
  //      upload row hasn't materialized yet.
  //   3. wordCount — last-resort raw number when both above are absent.
  const fileUploadId = activeTab.fileUpload?.id;
  const costEstimateFile = activeTab.originalFile ?? undefined;
  const wordCount = activeTab.fileUpload?.total_words ?? 0;

  // Mirror the Job model's segment-selection knobs in the cost-estimate
  // payload, so the returned cost reflects only the segments AI will
  // actually run on. When the user is mid-edit and the filter is invalid
  // we omit the selection and skip refetching until they fix it.
  const fd = activeTab.formData;
  const totalSegments = activeTab.fileUpload?.total_rows ?? 0;
  const totalWords = activeTab.fileUpload?.total_words ?? 0;
  let segmentSelection: CostEstimateSegmentSelection | undefined;
  if (fd.qaEnabled) {
    segmentSelection = { allSegment: true };
  } else {
    const v = getSegmentFilterValidation({
      qaEnabled: fd.qaEnabled,
      segmentSelectionMode: fd.segmentSelectionMode,
      totalSegments,
      totalWords,
      lowerSegmentRange: fd.lowerSegmentRange,
      upperSegmentRange: fd.upperSegmentRange,
      percentageValue: fd.percentageValue,
      numberOfWordsValue: fd.numberOfWordsValue,
    });
    if (v.valid) {
      segmentSelection = {
        allSegment: false,
        initialRowNumber: v.initialRowNumber ?? 0,
        finalRowNumber: v.finalRowNumber ?? 0,
        percentage: v.percentage ?? 0,
        numberOfWords: v.numberOfWords ?? 0,
      };
    }
  }

  return (
    <div className="w-[690px] [&>div]:!space-y-[24px]">
      <div className="!mb-[24px] flex items-start justify-between gap-4 rounded-[16px] border border-[#f0f2f4] bg-white px-[16px] py-[14px]">
        <div className="flex flex-col items-start justify-center gap-[6px]">
          <p className="text-[13px] font-semibold leading-none text-[#081f40]">
            Show pricing estimate
          </p>
          <p className="text-[12px] leading-none text-[#526279]">
            Display per-agent cost and total once both models are selected
          </p>
        </div>
        <Switch
          checked={showPricing}
          onCheckedChange={setShowPricing}
          aria-label="Show pricing estimate"
          className="h-5 w-[37px] border-0 bg-[#e5e5e5] data-[state=checked]:bg-[#1faa73] data-[state=unchecked]:bg-[#e5e5e5] [&>span]:h-4 [&>span]:w-4 [&>span]:bg-white [&>span]:shadow-none [&>span[data-state=checked]]:translate-x-[19px] [&>span[data-state=unchecked]]:translate-x-[2px]"
        />
      </div>
      <ChooseModelsStep
        data={data as any}
        onChange={handleChange}
        jobId={activeTab.draftId ?? 0}
        fileUploadId={fileUploadId}
        costEstimateFile={costEstimateFile}
        wordCount={wordCount}
        sourceColumn={fd.sourceColumn || undefined}
        targetColumn={fd.targetColumn || undefined}
        segmentSelection={segmentSelection}
        showPricing={showPricing}
        useExternalAiData
        aiProvidersResponse={
          getWizardBootstrapSection<any>("ai_providers") ??
          (wizardBootstrap ? { success: true, data: [], count: 0 } : undefined)
        }
        aiDefaultModelsResponse={
          getWizardBootstrapSection<any>("ai_default_models") ??
          (wizardBootstrap ? { success: true, data: {} } : undefined)
        }
      />
    </div>
  );
}
