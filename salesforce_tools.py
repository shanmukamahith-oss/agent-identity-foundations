"""ADK supplies the credential. Only the query is visible to Gemini."""
import os
from google.adk.auth.auth_credential import AuthCredential
from google.adk.auth.auth_tool import AuthConfig
from google.adk.auth.credential_manager import CredentialManager
from google.adk.integrations.agent_identity import GcpAuthProvider, GcpAuthProviderScheme
from google.adk.tools.authenticated_function_tool import AuthenticatedFunctionTool
from salesforce_client import SalesforceClient

SALESFORCE_AUTH_PROVIDER_URI = os.environ['SALESFORCE_AUTH_PROVIDER_URI']
CredentialManager.register_auth_provider(GcpAuthProvider())
salesforce_auth_config = AuthConfig(
    auth_scheme=GcpAuthProviderScheme(name=SALESFORCE_AUTH_PROVIDER_URI)
)


def _extract_token(credential: AuthCredential) -> str | None:
    oauth = getattr(credential, 'oauth2', None)
    http = getattr(credential, 'http', None)
    headers = getattr(http, 'additional_headers', None) or {}
    return (getattr(oauth, 'access_token', None)
            or getattr(getattr(http, 'credentials', None), 'token', None)
            or headers.get('X-API-Key') or headers.get('X-GOOG-API-KEY')
            or headers.get('Authorization', '').removeprefix('Bearer ') or None)


def build_search_salesforce(client: SalesforceClient) -> AuthenticatedFunctionTool:
    def search_salesforce(query: str, credential: AuthCredential) -> dict:
        """Find Salesforce files using a natural-language search query."""
        token = _extract_token(credential)
        if not token:
            return {'status': 'error', 'error_message': 'No Salesforce credential available.'}
        try:
            matches = client.search_files(token, query)
        except Exception:
            return {'status': 'error', 'error_message': 'Salesforce search unavailable.'}
        return {'status': 'success', 'query': query, 'data': matches}

    return AuthenticatedFunctionTool(func=search_salesforce, auth_config=salesforce_auth_config)
