import { apiClient } from "@/lib/axios-config";

const AUTH_FORGOT_PASSWORD_PATH = "/api/password/forgot/";

export interface ForgotPasswordRequest {
  email: string;
}

export interface ForgotPasswordResponse {
  message?: string;
  detail?: string;
}

export async function forgotPassword(
  payload: ForgotPasswordRequest
): Promise<ForgotPasswordResponse> {
  const { data } = await apiClient.post<ForgotPasswordResponse>(
    AUTH_FORGOT_PASSWORD_PATH,
    payload
  );
  return data;
}
