import type { Dispatch, SetStateAction } from "react";
import type { UploadProgress } from "@/services/api";

type UploadProgressControllerOptions = {
  setUploading: Dispatch<SetStateAction<boolean>>;
  setUploadProgress: Dispatch<SetStateAction<number>>;
  setUploadError?: Dispatch<SetStateAction<string | null>>;
};

export function createUploadProgressController({
  setUploading,
  setUploadProgress,
  setUploadError,
}: UploadProgressControllerOptions) {
  return {
    start() {
      setUploading(true);
      setUploadProgress(0);
      setUploadError?.(null);
    },
    onProgress({ percent }: UploadProgress) {
      if (typeof percent === "number") {
        setUploadProgress(percent);
      }
    },
    complete() {
      setUploadProgress(100);
    },
    fail(message: string) {
      setUploadError?.(message);
      setUploadProgress(0);
    },
    finish(resetDelayMs = 1000) {
      setUploading(false);
      setTimeout(() => setUploadProgress(0), resetDelayMs);
    },
    reset() {
      setUploading(false);
      setUploadProgress(0);
      setUploadError?.(null);
    },
  };
}
