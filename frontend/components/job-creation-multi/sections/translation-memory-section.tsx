"use client";

import { TranslationMemoryStep } from "@/components/job-creation/translation-memory-step";
import { useMultiFileJob } from "../multi-file-context";

/**
 * Translation Memory ("References") section for the multi-file create-job
 * page. Mirrors the shape of ``StyleGuideSection`` — pulls the per-tab
 * form data, hands it to the shared ``TranslationMemoryStep`` toggle card,
 * and broadcasts changes via ``updateActiveNested`` (which respects the
 * "Apply to all" flag).
 */
export function TranslationMemorySection() {
  const { project, activeTab, updateActiveNested, getWizardBootstrapSection } =
    useMultiFileJob();

  if (!activeTab) return null;

  const tm = activeTab.formData.translationMemory;

  // Surfaces the project's default TM (if any) so we can re-apply it when
  // the user toggles the switch back ON without an existing selection.
  // The initial seed lives in multi-file-context and runs exactly once
  // per tab — this handles the off→on re-entry the seed deliberately
  // skips.
  const translationMemoriesRaw = getWizardBootstrapSection<any>(
    "translation_memories",
  );
  const translationMemoriesList: any[] = Array.isArray(translationMemoriesRaw)
    ? translationMemoriesRaw
    : Array.isArray(translationMemoriesRaw?.data)
      ? translationMemoriesRaw.data
      : [];
  const defaultTranslationMemoryId = (() => {
    const m = translationMemoriesList.find(
      (t: any) => t?.is_default || t?.default || t?.isDefault,
    );
    return m ? Number(m.id) : null;
  })();

  return (
    <div className="w-[690px]">
      <TranslationMemoryStep
        data={tm}
        onChange={(next) => {
          const turningOnWithNoSelection =
            next.isActive &&
            !tm.isActive &&
            next.selectedTranslationMemoryId == null;
          updateActiveNested("translationMemory", {
            isActive: next.isActive,
            selectedTranslationMemoryId:
              turningOnWithNoSelection && defaultTranslationMemoryId != null
                ? defaultTranslationMemoryId
                : next.selectedTranslationMemoryId,
          });
        }}
        project={project as any}
        jobSourceLanguageId={activeTab.formData.sourceLanguage}
        jobTargetLanguageId={
          Array.isArray(activeTab.formData.targetLanguage)
            ? activeTab.formData.targetLanguage[0]
            : activeTab.formData.targetLanguage
        }
        allowUpload={false}
        title="Reference (Translation Memories)"
      />
    </div>
  );
}
