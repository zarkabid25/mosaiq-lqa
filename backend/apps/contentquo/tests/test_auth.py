"""
Tests for ContentQuo token-exchange auth (Phase 3).

Run: ./Virtualenv/bin/python manage.py test apps.contentquo.tests.test_auth
"""
from rest_framework.test import APIRequestFactory, APITestCase

from apps.contentquo.auth import ContentQuoJWTAuthentication, mint_access_token
from apps.mqm_audible_apis.models import ApiKey, Scopes
from apps.mqm_audible_apis.services import issue_api_key

TOKEN_URL = "/api/contentquo/auth/token/"


class TokenScopesTests(APITestCase):
    def test_contentquo_scopes_exist(self):
        self.assertEqual(Scopes.CONTENTQUO_READ, "contentquo:read")
        self.assertEqual(Scopes.CONTENTQUO_WRITE, "contentquo:write")
        self.assertIn(Scopes.CONTENTQUO_READ, Scopes.ALL)
        self.assertIn(Scopes.CONTENTQUO_WRITE, Scopes.ALL)


class TokenObtainTests(APITestCase):
    def _issue(self, scopes=None, label="cq-test"):
        return issue_api_key(
            is_wildcard=True,
            scopes=scopes or [Scopes.CONTENTQUO_READ, Scopes.CONTENTQUO_WRITE],
            label=label,
        )

    def test_token_exchange_success(self):
        creds = self._issue()
        resp = self.client.post(
            TOKEN_URL, {"key": creds.key_id, "secret": creds.secret}, format="json"
        )
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp.data["token_type"], "bearer")
        self.assertTrue(isinstance(resp.data["access_token"], str))
        self.assertTrue(resp.data["access_token"])
        self.assertEqual(resp.data["expires_in"], 3600)

    def test_token_exchange_bad_secret(self):
        creds = self._issue(label="cq-bad")
        resp = self.client.post(
            TOKEN_URL, {"key": creds.key_id, "secret": "wrong"}, format="json"
        )
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(resp.data["code"], "INVALID_CREDENTIALS")

    def test_token_exchange_unknown_key(self):
        resp = self.client.post(
            TOKEN_URL, {"key": "does-not-exist", "secret": "x"}, format="json"
        )
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(resp.data["code"], "INVALID_CREDENTIALS")

    def test_token_missing_fields(self):
        resp = self.client.post(TOKEN_URL, {"key": "only-key"}, format="json")
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data["code"], "INVALID_REQUEST_BODY")

    def test_revoked_key_rejected(self):
        creds = self._issue(label="cq-revoked")
        ApiKey.objects.filter(key_id=creds.key_id).update(is_active=False)
        resp = self.client.post(
            TOKEN_URL, {"key": creds.key_id, "secret": creds.secret}, format="json"
        )
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(resp.data["code"], "INVALID_CREDENTIALS")


class ContentQuoJWTAuthenticationTests(APITestCase):
    def test_authenticator_accepts_minted_token(self):
        creds = issue_api_key(
            is_wildcard=True, scopes=[Scopes.CONTENTQUO_READ], label="cq-auth"
        )
        api_key = ApiKey.objects.get(key_id=creds.key_id)
        raw = mint_access_token(api_key)

        request = APIRequestFactory().get(
            "/api/contentquo/health/", HTTP_AUTHORIZATION=f"Bearer {raw}"
        )
        principal, auth = ContentQuoJWTAuthentication().authenticate(request)

        self.assertEqual(auth.id, api_key.id)
        self.assertTrue(principal.is_external)
        self.assertTrue(principal.has_scope(Scopes.CONTENTQUO_READ))

    def test_authenticator_rejects_garbage_token(self):
        from rest_framework.exceptions import AuthenticationFailed

        request = APIRequestFactory().get(
            "/api/contentquo/health/", HTTP_AUTHORIZATION="Bearer not-a-real-jwt"
        )
        with self.assertRaises(AuthenticationFailed):
            ContentQuoJWTAuthentication().authenticate(request)

    def test_authenticator_ignores_missing_header(self):
        request = APIRequestFactory().get("/api/contentquo/health/")
        self.assertIsNone(ContentQuoJWTAuthentication().authenticate(request))
