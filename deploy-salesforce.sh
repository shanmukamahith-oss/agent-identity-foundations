#!/usr/bin/env bash
# Deploy an authenticated service from an explicit file list.
set -euo pipefail
: "${PROJECT_ID:?}" "${REGION:?}" "${SALESFORCE_DOMAIN:?}" "${RUNTIME_SERVICE_ACCOUNT:?}"
[[ $(gcloud config get-value project 2>/dev/null) == "$PROJECT_ID" ]] || exit 1
[[ "$SALESFORCE_DOMAIN" =~ ^[a-zA-Z0-9-]+(\.[a-zA-Z0-9-]+)*\.my\.salesforce\.com$ ]] || exit 1
[[ "$RUNTIME_SERVICE_ACCOUNT" == *@"$PROJECT_ID".iam.gserviceaccount.com ]] || exit 1
cd "$(dirname "$0")"
stage=$(mktemp -d)
trap 'rm -f "$stage"/{Dockerfile,requirements.txt,main.py,salesforce_agent.py,salesforce_client.py,salesforce_tools.py}; rmdir "$stage"' EXIT
cp Dockerfile requirements.txt main.py salesforce_agent.py salesforce_client.py salesforce_tools.py "$stage/"
provider="projects/$PROJECT_ID/locations/$REGION/authProviders/salesforce-2lo-auth-provider"
env="AGENT=salesforce,GOOGLE_CLOUD_PROJECT=$PROJECT_ID,GOOGLE_GENAI_USE_VERTEXAI=True,GOOGLE_CLOUD_LOCATION=global"
env+=",MODEL=${MODEL:-gemini-3.5-flash},SALESFORCE_DOMAIN=$SALESFORCE_DOMAIN,SALESFORCE_AUTH_PROVIDER_URI=$provider"
common=(--project="$PROJECT_ID" --region="$REGION")
gcloud run deploy salesforce-agent "${common[@]}" --source="$stage" --service-account="$RUNTIME_SERVICE_ACCOUNT" \
  --max-instances=4 --no-allow-unauthenticated --set-env-vars="$env" --quiet
info=$(gcloud run services describe salesforce-agent "${common[@]}" --format=json)
sa=$(jq -er '.spec.template.spec.serviceAccountName' <<<"$info")
url=$(jq -er '.status.url' <<<"$info")
[[ "$sa" == "$RUNTIME_SERVICE_ACCOUNT" && "$url" == https://*.run.app ]] || exit 1
gcloud alpha agent-identity auth-providers add-iam-policy-binding salesforce-2lo-auth-provider \
  --location="$REGION" --project="$PROJECT_ID" --role=roles/agentidentity.user \
  --member="serviceAccount:$sa" --format=none
gcloud run services update salesforce-agent "${common[@]}" --update-env-vars="SERVICE_BASE_URL=$url" --quiet
printf 'A2A endpoint %s/a2a/app\n' "$url"
