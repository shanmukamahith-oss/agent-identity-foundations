#!/usr/bin/env bash
# Run in a dedicated project. Supply a project and region explicitly.
set -euo pipefail
: "${PROJECT_ID:?Export PROJECT_ID first}" "${REGION:?Export REGION first}"
active=$(gcloud config get-value project 2>/dev/null)
[[ "$active" == "$PROJECT_ID" ]] || { echo "Project mismatch. Select the intended project first." >&2; exit 1; }
gcloud auth application-default print-access-token >/dev/null
apis=(iam agentidentity aiplatform agentidentitycredentials iamcredentials sts)
for i in "${!apis[@]}"; do apis[i]="${apis[i]}.googleapis.com"; done
gcloud services enable --project="$PROJECT_ID" "${apis[@]}"
enabled=$(gcloud services list --enabled --project="$PROJECT_ID" --format='value(config.name)')
for api in "${apis[@]}"; do
  grep -Fxq "$api" <<<"$enabled" || { echo "Missing $api" >&2; exit 1; }
  echo "Enabled $api"
done
gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)'
gcloud projects get-ancestors "$PROJECT_ID" --filter='type=organization' --format='value(id)'
printf 'Provider region %s\n' "$REGION"
