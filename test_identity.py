"""Run with pytest. No cloud calls, GitHub account or Salesforce org required."""
import base64
import io
import os
import tarfile
from types import SimpleNamespace as Obj
from unittest.mock import Mock
import pytest
from starlette.testclient import TestClient

for name in ("GITHUB", "SALESFORCE"):
    os.environ[name + "_AUTH_PROVIDER_URI"] = (
        "projects/example/locations/us-central1/authProviders/" + name.lower()
    )
os.environ.update(SALESFORCE_DOMAIN="example.my.salesforce.com", MODEL="example-model")
from deploy_github import package
from github_agent import github_mcp_toolset, GITHUB_TOOL_FILTER
from main import create_app
from salesforce_client import SalesforceClient, build_sosl
from salesforce_tools import build_search_salesforce


def test_source_allowlist():
    with tarfile.open(fileobj=io.BytesIO(base64.b64decode(package()))) as archive:
        assert set(archive.getnames()) == {"Dockerfile", "requirements.txt", "github_agent.py", "main.py"}


@pytest.mark.parametrize("kind,path", [("github", "agent"), ("salesforce", "app")])
def test_discovery(kind, path):
    with TestClient(create_app(kind, "https://example.org")) as client:
        assert client.get("/health").json()["status"] == "ready"
        card = client.get(f"/a2a/{path}/.well-known/agent-card.json")
        assert card.status_code == 200
        assert f"https://example.org/a2a/{path}" in card.text


def test_read_only_transport():
    header = github_mcp_toolset().header_provider
    assert set(GITHUB_TOOL_FILTER) == {"search_repositories", "search_issues", "list_issues"}
    assert header(Obj()) == {}
    cred = Obj(http=Obj(credentials=Obj(token="example")))
    assert header(Obj(get_credential=lambda key: cred)) == {"Authorization": "Bearer example"}


def test_search_contract():
    client = Mock()
    tool = build_search_salesforce(client)
    assert tool.func("timeouts", Obj())["status"] == "error"
    client.search_files.assert_not_called()
    client.search_files.return_value = []
    credential = Obj(oauth2=Obj(access_token="fixture"))
    result = tool.func("timeouts", credential)
    assert result == {"status": "success", "query": "timeouts", "data": []}
    client.search_files.assert_called_once_with("fixture", "timeouts")
    client.search_files.side_effect = RuntimeError("fixture")
    error = tool.func("timeouts", credential)
    assert error["status"] == "error" and "fixture" not in str(error)


def test_file_scope():
    with pytest.raises(ValueError):
        SalesforceClient("example.org")
    with pytest.raises(ValueError):
        build_sosl("and OR")
    query = build_sosl("timeouts and deadlines")
    assert query.startswith('FIND {"timeouts" OR "deadlines"}')
    assert "ContentVersion(" in query and "IsLatest = true LIMIT 25" in query
