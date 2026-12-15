"""Provision the identity first and update code in a separate operation."""
import base64
import io
import os
from pathlib import Path
import re
import subprocess
import tarfile
import time

import google.auth
from google.auth.transport.requests import AuthorizedSession

ROOT = Path(__file__).parent
SOURCES = ("Dockerfile", "main.py", "github_agent.py", "requirements.txt")


def package():
    """Only include runtime files. Exclude shell configuration and local credentials."""
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as tar:
        for name in SOURCES:
            path = ROOT / name
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"Expected regular source file {name}")
            tar.add(path, arcname=name, recursive=False)
    return base64.b64encode(data.getvalue()).decode("ascii")


def gcloud(*args):
    return subprocess.check_output(["gcloud", *args], text=True).strip()


def deploy():
    project, region = os.environ["PROJECT_ID"], os.environ["REGION"]
    if gcloud("config", "get-value", "project") != project:
        raise SystemExit("Project mismatch")
    if not re.fullmatch(r"[a-z]+-[a-z]+[0-9]+", region):
        raise ValueError("Invalid deployment region")
    number = gcloud("projects", "describe", project, "--format=value(projectNumber)")
    credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    api = AuthorizedSession(credentials)
    origin = f"https://{region}-aiplatform.googleapis.com"
    base = origin + "/v1/"
    parent = f"projects/{number}/locations/{region}/reasoningEngines"

    def call(method, resource, **kwargs):
        response = api.request(method, base + resource, timeout=90, **kwargs)
        response.raise_for_status()
        return response.json()

    def wait(operation):
        deadline = time.monotonic() + 1800
        while not operation.get("done"):
            if time.monotonic() >= deadline:
                raise TimeoutError(operation["name"])
            time.sleep(10)
            operation = call("GET", operation["name"])
        if "error" in operation:
            raise RuntimeError(operation["error"].get("message", "Deployment failed"))
        return operation["response"]

    display = os.getenv("DISPLAY_NAME", "github-agent-v2")
    engine = os.getenv("ENGINE_ID")
    if engine:
        if not engine.isdecimal():
            raise ValueError("Invalid ENGINE_ID")
        resource = call("GET", f"{parent}/{engine}")
        if resource["displayName"] != display:
            raise ValueError("Unexpected engine display name")
    else:
        resource = wait(call("POST", parent, json={
            "displayName": display, "spec": {"identityType": "AGENT_IDENTITY"}
        }))
    name = resource["name"]
    engine = name.rsplit("/", 1)[-1]
    print(f"Existing identity can be reused with ENGINE_ID={engine}", flush=True)
    identity = resource["spec"]["effectiveIdentity"].removeprefix("principal://")
    if not identity.endswith(f"/{parent}/{engine}") or not identity.startswith("agents.global.org-"):
        raise RuntimeError("Identity does not match this project's runtime")
    for role in ("aiplatform.user", "logging.logWriter", "cloudtrace.agent",
                 "monitoring.metricWriter", "serviceusage.serviceUsageConsumer"):
        gcloud("projects", "add-iam-policy-binding", project, "--condition=None",
               f"--member=principal://{identity}", f"--role=roles/{role}", "--format=none", "--quiet")
    env = {
        "AGENT": "github", "GOOGLE_CLOUD_LOCATION": "global", "GOOGLE_GENAI_USE_VERTEXAI": "True",
        "MODEL": os.getenv("MODEL", "gemini-3.5-flash"),
        "GITHUB_MCP_URL": "https://api.githubcopilot.com/mcp/",
        "GITHUB_AUTH_PROVIDER_URI": f"projects/{project}/locations/{region}/authProviders/github-mcp-auth-provider",
        "SERVICE_BASE_URL": f"{origin}/reasoningEngines/v1/{name}/api",
    }
    spec = {
        "sourceCodeSpec": {"inlineSource": {"sourceArchive": package()}, "imageSpec": {}},
        "deploymentSpec": {
            "env": [{"name": k, "value": v} for k, v in env.items()],
            "minInstances": 1, "maxInstances": 2, "containerConcurrency": 8,
            "resourceLimits": {"cpu": "1", "memory": "4Gi"},
        },
        "agentFramework": "google-adk",
    }
    fields = ["spec.sourceCodeSpec.inlineSource.sourceArchive", "spec.sourceCodeSpec.imageSpec",
              "spec.agentFramework"] + [f"spec.deploymentSpec.{k}" for k in spec["deploymentSpec"]]
    wait(call("PATCH", name, params={"updateMask": ",".join(fields)}, json={"spec": spec}))
    print("Deployed", base + name)
    print(f"Next run ENGINE_ID={engine} bash bind-github.sh")


if __name__ == "__main__":
    deploy()
