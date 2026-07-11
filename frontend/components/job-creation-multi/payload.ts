import type { UpdateDraftJobPayload } from "@/services/jobService";
import { getSegmentFilterValidation } from "@/lib/segment-range";
import type { FileTab } from "./types";

export function buildDraftPayload(tab: FileTab): UpdateDraftJobPayload {
  const { formData } = tab;

  let targetLangId: number | undefined;
  if (Array.isArray(formData.targetLanguage) && formData.targetLanguage.length > 0) {
    targetLangId = Number(formData.targetLanguage[0]);
  } else if (formData.targetLanguage && !Array.isArray(formData.targetLanguage)) {
    targetLangId = Number(formData.targetLanguage);
  }

  let initial_row_number = 0;
  let final_row_number = 0;
  let percentage = 0;
  let number_of_words = 0;

  if (!formData.qaEnabled) {
    const v = getSegmentFilterValidation({
      qaEnabled: formData.qaEnabled,
      segmentSelectionMode: formData.segmentSelectionMode,
      totalSegments: tab.fileUpload?.total_rows ?? 0,
      totalWords: tab.fileUpload?.total_words ?? 0,
      lowerSegmentRange: formData.lowerSegmentRange,
      upperSegmentRange: formData.upperSegmentRange,
      percentageValue: formData.percentageValue,
      numberOfWordsValue: formData.numberOfWordsValue,
    });
    if (v.valid) {
      initial_row_number = v.initialRowNumber ?? 0;
      final_row_number = v.finalRowNumber ?? 0;
      percentage = v.percentage ?? 0;
      number_of_words = v.numberOfWords ?? 0;
    }
  }

  const payload: UpdateDraftJobPayload = {
    job_name: formData.jobName.trim() || undefined,
    source_language_id: formData.sourceLanguage ? Number(formData.sourceLanguage) : undefined,
    target_language_id: targetLangId,
    source_column: formData.sourceColumn || undefined,
    target_column: formData.targetColumn || undefined,
    all_segment: formData.qaEnabled,
    initial_row_number,
    final_row_number,
    percentage,
    number_of_words,
  };

  if (formData.termBase.isActive) {
    payload.term_base_id =
      formData.termBase.termBaseId ||
      (formData.termBase.selectedTermBase ? Number(formData.termBase.selectedTermBase) : undefined);
  } else {
    payload.skip_term_base = true;
  }

  if (formData.styleGuide.isActive && formData.styleGuide.selectedTemplate) {
    payload.style_guide_id = Number(formData.styleGuide.selectedTemplate);
  }

  if (formData.translationMemory.isActive) {
    if (formData.translationMemory.selectedTranslationMemoryId != null) {
      payload.translation_memory_id =
        formData.translationMemory.selectedTranslationMemoryId;
    }
  } else {
    payload.skip_translation_memory = true;
    payload.translation_memory_id = null;
  }

  if (formData.qualityFramework.selectedFrameworkId) {
    payload.quality_framework_id = formData.qualityFramework.selectedFrameworkId;
  }

  if (formData.humanConfig.reviewer) payload.reviewer_id = Number(formData.humanConfig.reviewer);
  if (formData.humanConfig.translator) payload.translator_id = Number(formData.humanConfig.translator);
  if (formData.humanConfig.arbitrator) payload.arbitrator_id = Number(formData.humanConfig.arbitrator);

  if (formData.models.agent1.provider) payload.ai1_provider_id = Number(formData.models.agent1.provider);
  if (formData.models.agent1.model) payload.ai1_model_name = String(formData.models.agent1.model);
  if (formData.models.agent2.provider) payload.ai2_provider_id = Number(formData.models.agent2.provider);
  if (formData.models.agent2.model) payload.ai2_model_name = String(formData.models.agent2.model);

  return Object.fromEntries(
    Object.entries(payload).filter(([, v]) => v !== undefined),
  ) as UpdateDraftJobPayload;
}
