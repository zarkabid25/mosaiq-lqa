import { useMutation } from "@tanstack/react-query";
import { toast } from "sonner";
import { resetPassword } from "@/services";
import type { ResetPasswordRequest, ResetPasswordResponse } from "@/types";

function extractResetPasswordErrorMessage(error: any) {
  const responseData = error?.response?.data;

  return (
    responseData?.message ||
    responseData?.detail ||
    error?.message ||
    "Failed to reset password"
  );
}

interface UseResetPasswordOptions {
  onSuccess?: (data: ResetPasswordResponse) => void;
  onError?: (error: Error) => void;
}

export function useResetPassword(options?: UseResetPasswordOptions) {
  return useMutation({
    mutationFn: (payload: ResetPasswordRequest) => resetPassword(payload),
    onSuccess: (data) => {
      toast.success(data.message || data.detail || "Password reset successful", {
        duration: 3000,
      });
      options?.onSuccess?.(data);
    },
    onError: (error: any) => {
      const errorMessage = extractResetPasswordErrorMessage(error);

      toast.error("Failed to reset password", {
        description: errorMessage,
        duration: 4000,
      });

      options?.onError?.(error);
    },
  });
}
