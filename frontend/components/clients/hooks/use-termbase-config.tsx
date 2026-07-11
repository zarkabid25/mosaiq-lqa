import { useState } from "react";
import { toast } from "@/lib/toast";
import { useUpdateTermBaseWithConfig } from "@/reactQuery/hooks/use-term-base";
import { termBaseSuccessToastOptions } from "@/lib/term-base-toast";
import { shouldShowColumnMappingFields } from "@/lib/tabular-file";

type UseTermBaseConfigProps = {
  clientId: number;
  editTermBaseId?: number | null;
  onSaveComplete: () => void;
};

export function useTermBaseConfig({
  clientId,
  editTermBaseId,
  onSaveComplete,
}: UseTermBaseConfigProps) {
  const updateTermBaseMutation = useUpdateTermBaseWithConfig();

  const [termBaseName, setTermBaseName] = useState<string>("");
  const [availableColumns, setAvailableColumns] = useState<string[]>([]);
  const [selectedSrcHeader, setSelectedSrcHeader] = useState<string>("");
  const [selectedTrgHeader, setSelectedTrgHeader] = useState<string>("");
  const [saving, setSaving] = useState(false);
  const [uploadComplete, setUploadComplete] = useState(false);
  const [uploadedTermBaseId, setUploadedTermBaseId] = useState<number | null>(null);

  const handleSave = async (
    sourceSel: number | undefined,
    targetSel: number | undefined,
    selectedFile: File | null,
    existingFileName: string | null,
    onConfirm: (result: {
      file: File | null;
      termBaseId?: number;
      availableColumns?: string[];
    }) => void
  ) => {
    const requiresColumnMapping = shouldShowColumnMappingFields(
      selectedFile?.name || existingFileName
    );

    if (
      !uploadedTermBaseId ||
      !sourceSel ||
      !targetSel ||
      !termBaseName.trim() ||
      (requiresColumnMapping && (!selectedSrcHeader || !selectedTrgHeader))
    ) {
      return {
        error: !termBaseName.trim()
          ? "Please enter a term base name"
          : !sourceSel || !targetSel
          ? "Please select source and target languages"
          : requiresColumnMapping && (!selectedSrcHeader || !selectedTrgHeader)
          ? "Please select source and target column headers"
          : "Missing required fields",
      };
    }

    setSaving(true);

    try {
      console.log('[TermBase] Updating term base configuration');

      const updatePayload: any = {
        name: termBaseName.trim(),
        source_language_id: sourceSel,
        target_language_id: targetSel,
      };

      if (requiresColumnMapping) {
        updatePayload.src_header = selectedSrcHeader;
        updatePayload.trg_header = selectedTrgHeader;
      }

      // Include file in payload if a new file was selected (for edit mode)
      if (selectedFile && editTermBaseId) {
        updatePayload.file = selectedFile;
      }

      const updateRes = await updateTermBaseMutation.mutateAsync({
        clientId,
        termBaseId: uploadedTermBaseId,
        payload: updatePayload,
      });

      console.log('[TermBase] Update response:', updateRes);

      if (updateRes.status !== "success") {
        throw new Error(updateRes.message || "Failed to update term base");
      }

      toast.success(
        editTermBaseId
          ? "Term base updated successfully"
          : "Term base created successfully",
        termBaseSuccessToastOptions
      );

      onConfirm({
        file: selectedFile,
        termBaseId: uploadedTermBaseId,
        availableColumns,
      });

      onSaveComplete();
      return { success: true };
    } catch (err: any) {
      console.error("Failed to save term base:", err);
      const errorMessage = err?.message || "Failed to save term base. Please try again.";
      toast.error(errorMessage);
      return { error: errorMessage };
    } finally {
      setSaving(false);
    }
  };

  const reset = () => {
    setTermBaseName("");
    setAvailableColumns([]);
    setSelectedSrcHeader("");
    setSelectedTrgHeader("");
    setSaving(false);
    setUploadComplete(false);
    setUploadedTermBaseId(null);
  };

  return {
    termBaseName,
    setTermBaseName,
    availableColumns,
    setAvailableColumns,
    selectedSrcHeader,
    setSelectedSrcHeader,
    selectedTrgHeader,
    setSelectedTrgHeader,
    saving,
    setSaving,
    uploadComplete,
    setUploadComplete,
    uploadedTermBaseId,
    setUploadedTermBaseId,
    handleSave,
    reset,
  };
}
