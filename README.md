# Agent Identity Foundations

Two Gemini agents answer engineering questions across GitHub issues and Salesforce Files. Each workload has its own Google Cloud identity. A provider-level IAM grant determines which external credential the workload can request, keeping the model's inputs limited to the search itself.

## Request flow

```mermaid
flowchart LR
    U[Authenticated A2A caller] --> G[GitHub agent on Agent Runtime]
    U --> S[Files agent on Cloud Run]
    G -->|Agent principal| P[GitHub provider]
    S -->|Service account| O[Salesforce OAuth provider]
    P -->|ADK transport| M[GitHub MCP search]
    O -->|Access token| F[Salesforce Files]
    G --> V[Gemini on Vertex AI]
    S --> V
```

The GitHub agent exposes three read-only MCP operations. Its header callback obtains a credential from ADK at request time. The Salesforce agent uses an authenticated function tool to search current file versions, returning titles, links and bounded text previews. It distinguishes an empty result from an unavailable service.

## Implementation and evidence

| Step | Engineering decision | Verification in the temporary Google Cloud environment |
| --- | --- | --- |
| 1 | Check the active project, Application Default Credentials and six identity and AI APIs with `bootstrap.sh`. | The required APIs were enabled. |
| 2 | Store a public-read GitHub credential in a regional Auth Manager provider. | The provider reached `ENABLED`. |
| 3 | Provision the agent identity before deploying code. Validate the returned principal and scope provider access to it. | Agent discovery returned HTTP 200. Live repository and issue searches ran successfully, including a zero-result issue query. |
| 4 | Use the Salesforce My Domain token endpoint and the OAuth client credentials flow. | The Salesforce provider reached `ENABLED`. |
| 5 | Bind the deployed Cloud Run service account to the Salesforce provider. Keep the client secret out of the container. | The revision became ready and a search retrieved engineering decisions about outbound timeouts and deadlines. |

**Result** — All five cloud checks passed, with a final score of **100/100**. This repository packages the implementation as a standalone example. The live deployment used the training environment's deployment helpers and Agents CLI. The portable scripts below replace those helpers. The six offline tests cover both discovery routes, credential handling, query scope and the deployment archive. The standalone scripts have not been redeployed in a second project.

## Run locally

Use Python 3.12 in a new environment. The tests supply their own fixtures and make no live tool calls.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt pytest
python -m pytest -q
```

## Reproduce in an isolated project

Use a billing-enabled organization project with Agent Identity access, the Google Cloud CLI including alpha commands, Bash, curl and jq. The deployer needs API enablement, IAM policy, provider and deployment permissions, plus permission to act as the selected runtime service account. Source builds require a working Cloud Build service account. Cloud services incur charges.

```bash
export PROJECT_ID=YOUR_PROJECT_ID REGION=YOUR_REGION MODEL=YOUR_AVAILABLE_GEMINI_MODEL
gcloud config set project "$PROJECT_ID"
gcloud auth application-default login
bash bootstrap.sh
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com cloudtrace.googleapis.com
bash github-provider.sh
python deploy_github.py
export ENGINE_ID=YOUR_RETURNED_ENGINE_ID
bash bind-github.sh
```

Enter a short-lived fine-grained token restricted to public reads at the hidden prompt. Provider creation is a one-time step. Set `ENGINE_ID` on subsequent deployments to reuse the same identity. Use an isolated terminal because provider creation sends values to the CLI as process arguments.

For Salesforce, use an external client app with client credentials enabled and a run-as user limited to the target files. Choose a dedicated service account with Vertex AI User, Logs Writer, Cloud Trace Agent and Service Usage Consumer. Give the test caller Cloud Run Invoker on the service.

```bash
export SALESFORCE_DOMAIN=YOUR_SUBDOMAIN.my.salesforce.com
export RUNTIME_SERVICE_ACCOUNT="YOUR_SERVICE_ACCOUNT@$PROJECT_ID.iam.gserviceaccount.com"
bash salesforce-provider.sh
bash deploy-salesforce.sh
URL=$(gcloud run services describe salesforce-agent --region="$REGION" --format='value(status.url)')
curl -fsS -H "Authorization: Bearer $(gcloud auth print-identity-token)" \
  "$URL/a2a/app/.well-known/agent-card.json" | jq .
```

Use an authenticated A2A client to query `/a2a/agent` on the GitHub runtime API and `/a2a/app` on the Files service. Try a repository search and a question about an indexed document whose answer you know. Check the returned links against the source. A successful discovery request alone only validates routing.

## Operational limits

The example keeps sessions and tasks in memory. A production deployment needs persistent state, monitoring and a retention policy for document excerpts. When testing is complete, remove the dedicated runtimes, provider bindings, providers and build artifacts, then revoke the test token. The GitHub example retains a minimum instance while deployed.
