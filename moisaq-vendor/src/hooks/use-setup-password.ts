/**
 * Hook for setting up user password (both regular and client users).
 * Uses TanStack Query for mutation handling.
 */

import { useMutation } from "@tanstack/react-query";
import { toast } from "sonner";
import { setupPassword } from "@/services";
import type {
  SetupPasswordRequest,
  SetupPasswordResponseRegular,
  SetupPasswordResponseClient,
} from "@/types";

function extractSetupPasswordErrorMessage(error: any) {
  const responseData = error?.response?.data;
  const details = responseData?.details;

  if (details && typeof details === "object") {
    for (const value of Object.values(details)) {
      if (Array.isArray(value) && value.length > 0) {
        const firstMessage = value.find(
          (item): item is string =>
            typeof item === "string" && item.trim().length > 0
        );

        if (firstMessage) {
          return firstMessage;
        }
      }

      if (typeof value === "string" && value.trim().length > 0) {
        return value;
      }
    }
  }

  return (
    responseData?.message ||
    responseData?.error ||
    error?.message ||
    "Failed to set up password. Please try again."
  );
}

interface UseSetupPasswordOptions {
  onSuccess?: (
    data: SetupPasswordResponseRegular | SetupPasswordResponseClient
  ) => void;
  onError?: (error: Error) => void;
}

export function useSetupPassword(options?: UseSetupPasswordOptions) {
  return useMutation({
    mutationFn: (payload: SetupPasswordRequest) => setupPassword(payload),
    onSuccess: (data) => {
      toast.success(data.message || "Password set successfully", {
        duration: 3000,
      });
      options?.onSuccess?.(data);
    },
    onError: (error: any) => {
      console.error("Failed to set up password:", error);
      const errorMessage = extractSetupPasswordErrorMessage(error);
      toast.error("Failed to set up password", {
        description: errorMessage,
        duration: 4000,
      });
      options?.onError?.(error);
    },
  });
}
