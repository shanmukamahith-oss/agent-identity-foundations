#!/usr/bin/env bash
set -euo pipefail
: "${PROJECT_ID:?}" "${REGION:?}" "${ENGINE_ID:?Supply the deployed engine ID}"
[[ "$ENGINE_ID" =~ ^[0-9]+$ && $(gcloud config get-value project 2>/dev/null) == "$PROJECT_ID" ]] || exit 1
number=$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')
url="https://$REGION-aiplatform.googleapis.com/v1/projects/$number/locations/$REGION/reasoningEngines/$ENGINE_ID"
identity=$(curl -fsS -H "Authorization: Bearer $(gcloud auth print-access-token)" "$url" | jq -er '.spec.effectiveIdentity')
identity=${identity#principal://}
[[ "$identity" == agents.global.org-*.system.id.goog/resources/aiplatform/projects/"$number"/locations/"$REGION"/reasoningEngines/"$ENGINE_ID" ]] || { echo 'Unexpected runtime principal' >&2; exit 1; }
gcloud alpha agent-identity auth-providers add-iam-policy-binding github-mcp-auth-provider \
  --location="$REGION" --project="$PROJECT_ID" --role=roles/agentidentity.user \
  --member="principal://$identity" --format=none
gcloud projects get-iam-policy "$PROJECT_ID" --flatten='bindings[].members' \
  --filter="bindings.members:principal://$identity" --format='value(bindings.role)'
printf 'Agent URL %s\n' "$url"
