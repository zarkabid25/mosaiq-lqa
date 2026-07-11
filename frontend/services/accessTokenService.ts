import { apiRequest } from "./api";
import type { AccessToken } from "@/components/access-token/types";

// ContentQuo access-token admin API — ViewSet actions exposed at
// /api/contentquo/access-tokens/ (apps/contentquo/access_token_views.py).
// Backend already returns camelCase matching the AccessToken type.
const BASE = "/contentquo/access-tokens/";

// The create response additionally carries the plaintext key + secret, shown
// to the operator exactly once (the generated-token modal).
export type CreatedAccessToken = AccessToken & {
  key: string;
  secret: string;
};

export function listAccessTokens(): Promise<AccessToken[]> {
  return apiRequest<AccessToken[]>(BASE, "GET");
}

export function createAccessToken(values: {
  name: string;
  description?: string;
}): Promise<CreatedAccessToken> {
  return apiRequest<CreatedAccessToken>(BASE, "POST", values);
}

export function updateAccessToken(
  id: string,
  values: Partial<{ name: string; description: string; isActive: boolean }>
): Promise<AccessToken> {
  return apiRequest<AccessToken>(`${BASE}${id}/`, "PATCH", values);
}

// "Delete" soft-revokes the key. Backend returns 200 + body (not 204) so the
// shared apiRequest — which always parses JSON — doesn't choke.
export function deleteAccessToken(
  id: string
): Promise<{ success: boolean; id: string }> {
  return apiRequest<{ success: boolean; id: string }>(`${BASE}${id}/`, "DELETE");
}
