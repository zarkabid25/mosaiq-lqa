import { useState, useRef } from "react";
import { toast } from "@/lib/toast";
import { useUploadTermBaseFiles, useUpdateTermBaseWithConfig } from "@/reactQuery/hooks/use-term-base";
import Papa from "papaparse";
import * as XLSX from "xlsx";
import { getXliffUploadMapping } from "@/lib/xliff";
import { createUploadProgressController } from "@/lib/upload-progress";
import { getUniqueStrings } from "@/lib/tabular-file";

function readHeaders(file: File): Promise<string[]> {
  return new Promise((resolve, reject) => {
    const ext = file.name.toLowerCase();
    const reader = new FileReader();

    if (ext.endsWith(".csv") || ext.endsWith(".tsv")) {
      reader.onload = (e) => {
        const text = e.target?.result as string;
        const delimiter = ext.endsWith(".tsv") ? "\t" : ",";
        Papa.parse(text, {
          delimiter,
          preview: 1,
          complete: (results: any) => {
            resolve(getUniqueStrings((results.data[0] as string[]) || []));
          },
          error: (err: any) => reject(err),
        });
      };
      reader.readAsText(file);
    } else if (ext.endsWith(".xlsx")) {
      reader.onload = (e) => {
        const data = new Uint8Array(e.target?.result as ArrayBuffer);
        const workbook = XLSX.read(data, { type: "array" });
        const firstSheet = workbook.Sheets[workbook.SheetNames[0]];
        const headers = XLSX.utils.sheet_to_json(firstSheet, { header: 1 })[0] as string[];
        resolve(getUniqueStrings(headers || []));
      };
      reader.readAsArrayBuffer(file);
    } else {
      resolve([]); // Not a tabular file
    }
  });
}

type UseTermBaseFileUploadProps = {
  clientId: number;
  editTermBaseId?: number | null;
  termBaseName: string;
  sourceSel?: number;
  targetSel?: number;
  onUploadComplete: (data: {
    termBaseId: number;
    availableColumns: string[];
    sourceHeader?: string;
    targetHeader?: string;
  }) => void;
};

export function useTermBaseFileUpload({
  clientId,
  editTermBaseId,
  termBaseName,
  sourceSel,
  targetSel,
  onUploadComplete,
}: UseTermBaseFileUploadProps) {
  const uploadFilesMutation = useUploadTermBaseFiles();
  const updateTermBaseMutation = useUpdateTermBaseWithConfig();

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [existingFileName, setExistingFileName] = useState<string | null>(null);
  const uploadProgressController = createUploadProgressController({
    setUploading,
    setUploadProgress,
    setUploadError,
  });

  const isSupportedTermBaseFile = (file: File) => /\.(xlsx|csv)$/i.test(file.name);

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    if (inputRef.current) inputRef.current.value = "";
    if (!isSupportedTermBaseFile(f)) {
      toast.error("Unsupported file format. Please upload an .xlsx or .csv file.");
      return;
    }
    setSelectedFile(f);

    // Auto-upload file when selected
    await handleFileUpload(f);
  };

  const handleFileUpload = async (file: File) => {
    if (!file || !clientId) {
      setUploadError("Invalid file or client ID");
      return;
    }

    uploadProgressController.start();

    try {
      console.log('[TermBase] Processing file:', file.name);

      if (editTermBaseId) {
        // If editing, don't upload immediately - just read headers and store the file
        // The file will be uploaded when user clicks "Update Term Base"
        uploadProgressController.complete();

        // Read headers from file locally
        let columns: string[] = [];
        if (/\.(csv|tsv|xlsx)$/i.test(file.name)) {
          columns = await readHeaders(file);
        }

        // For edit mode, we keep the existing term base ID and just prepare the file
        // The file will be sent in the PATCH request when user clicks Update
        onUploadComplete({
          termBaseId: editTermBaseId,
          availableColumns: columns || [],
          sourceHeader: "",
          targetHeader: "",
        });

        setExistingFileName(file.name);
        uploadProgressController.complete();

        toast.success("File selected. Configure your term base and click 'Update Term Base' to save.");
      } else {
        // If creating new, use the upload (POST) API
        const uploadRes = await uploadFilesMutation.mutateAsync({
          clientId,
          payload: { file },
          onUploadProgress: uploadProgressController.onProgress,
        });

        uploadProgressController.complete();

        console.log('[TermBase] Upload response:', uploadRes);

        if (uploadRes.status !== "success") {
          throw new Error("Failed to upload term base file");
        }

        const termBaseId = (uploadRes.data as any).term_base_id || (uploadRes.data as any).id;
        let columns = (uploadRes.data as any).available_columns;

        const responseHeaders = (uploadRes.data as any)?.headers || (uploadRes as any).headers;
        const xliffMapping = getXliffUploadMapping({
          fileName: file.name,
          responseHeaders,
          availableColumns: columns || [],
        });

        if (xliffMapping) {
          columns = xliffMapping.columns;
        }

        const sourceCol = xliffMapping?.sourceColumn || "";
        const targetCol = xliffMapping?.targetColumn || "";

        if (!termBaseId) {
          throw new Error("Failed to get uploaded term base ID");
        }

        // Auto-select Source and Target if they were found in XLIFF
        onUploadComplete({
          termBaseId,
          availableColumns: columns || [],
          sourceHeader: sourceCol || "",
          targetHeader: targetCol || "",
        });

        uploadProgressController.complete();

        toast.success("File uploaded successfully! Now configure your term base with languages and column headers.");
      }
    } catch (err: any) {
      console.error("Upload failed", err);
      uploadProgressController.fail(err?.message || "Upload failed");
    } finally {
      uploadProgressController.finish();
    }
  };

  const handleDrag = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
  };

  const handleDrop = async (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    const f = e.dataTransfer.files?.[0];
    if (!f) return;
    if (!isSupportedTermBaseFile(f)) {
      toast.error("Unsupported file format. Please upload an .xlsx or .csv file.");
      return;
    }
    setSelectedFile(f);
    // Auto-upload file when dropped
    await handleFileUpload(f);
  };

  const reset = () => {
    setSelectedFile(null);
    setUploadProgress(0);
    setUploadError(null);
    setExistingFileName(null);
    if (inputRef.current) {
      inputRef.current.value = "";
    }
  };

  return {
    selectedFile,
    setSelectedFile,
    inputRef,
    uploading,
    uploadProgress,
    uploadError,
    setUploadError,
    existingFileName,
    setExistingFileName,
    handleFileChange,
    handleFileUpload,
    handleDrag,
    handleDrop,
    reset,
  };
}
