import { useMutation } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  forgotPassword,
  type ForgotPasswordRequest,
  type ForgotPasswordResponse,
} from "@/services/forgot-password-service";

interface UseForgotPasswordOptions {
  onSuccess?: (data: ForgotPasswordResponse) => void;
  onError?: (error: Error) => void;
}

export function useForgotPassword(options?: UseForgotPasswordOptions) {
  return useMutation({
    mutationFn: (payload: ForgotPasswordRequest) => forgotPassword(payload),
    onSuccess: (data) => {
      toast.success(data.message || data.detail || "Reset link sent", {
        duration: 3000,
      });
      options?.onSuccess?.(data);
    },
    onError: (error: any) => {
      const errorMessage =
        error.response?.data?.message ||
        error.response?.data?.detail ||
        error.message ||
        "Failed to send reset email. Please try again.";

      toast.error("Forgot password failed", {
        description: errorMessage,
        duration: 4000,
      });

      options?.onError?.(error);
    },
  });
}
