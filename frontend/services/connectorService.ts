import { apiRequest } from "./api";

// ContentQuo mutual-auth token exchange (apps/contentquo/auth.py TokenObtainView,
// POST /api/contentquo/auth/token/). The endpoint is unauthenticated — it
// verifies an issued key+secret pair and mints a short-lived bearer JWT.
// The Connectors "Test Connection" button uses it as a credential probe:
// a 200 means the key+secret are valid; a 401 means they're not.
export type ContentQuoTokenResponse = {
  access_token: string;
  token_type: string;
  expires_in: number;
};

export function testContentQuoConnection(
  key: string,
  secret: string
): Promise<ContentQuoTokenResponse> {
  return apiRequest<ContentQuoTokenResponse>("/contentquo/auth/token/", "POST", {
    key,
    secret,
  });
}
