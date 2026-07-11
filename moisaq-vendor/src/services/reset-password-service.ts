import { apiClient } from "@/lib/axios-config";
import type { ResetPasswordRequest, ResetPasswordResponse } from "@/types";

const AUTH_RESET_PASSWORD_PATH = "/api/password/reset/";

export async function resetPassword(
  payload: ResetPasswordRequest
): Promise<ResetPasswordResponse> {
  const { data } = await apiClient.post<ResetPasswordResponse>(
    AUTH_RESET_PASSWORD_PATH,
    payload
  );
  return data;
}
