/**
 * Auth API service (login, etc.).
 * Uses apiClient; token from login is stored in cookie and applied by axios-config.
 */

import { apiClient } from "@/lib/axios-config";
import { clearAuthCookies, setAuthCookies } from "@/lib/cookie";
import type { LoginResponse } from "@/types";
import type { SignInValues } from "@/types";

const AUTH_LOGIN_PATH = "/api/token/";
const DISALLOWED_LOGIN_ROLES = new Set(["admin", "project_manager", "client"]);

export class UnsupportedLoginRoleError extends Error {
  constructor(_role: string) {
    super("Only users with the vendor role can login.");
    this.name = "UnsupportedLoginRoleError";
  }
}

/**
 * Logs in with email and password.
 * On success, stores access, refresh, and user_info in cookies and returns the API response.
 */
export async function login(credentials: SignInValues): Promise<LoginResponse> {
  const { data } = await apiClient.post<LoginResponse>(
    AUTH_LOGIN_PATH,
    credentials
  );

  if (DISALLOWED_LOGIN_ROLES.has(data.user_info.role)) {
    clearAuthCookies();
    throw new UnsupportedLoginRoleError(data.user_info.role);
  }

  setAuthCookies(data.access, data.refresh, data.user_info);
  return data;
}
