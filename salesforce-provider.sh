#!/usr/bin/env bash
set +x
set -euo pipefail
: "${PROJECT_ID:?}" "${REGION:?}" "${SALESFORCE_DOMAIN:?Supply the My Domain host}"
[[ $(gcloud config get-value project 2>/dev/null) == "$PROJECT_ID" ]] || exit 1
[[ "$SALESFORCE_DOMAIN" =~ ^[a-zA-Z0-9-]+(\.[a-zA-Z0-9-]+)*\.my\.salesforce\.com$ ]] || { echo "Use the bare Salesforce My Domain host" >&2; exit 1; }
provider=salesforce-2lo-auth-provider
args=(--project="$PROJECT_ID" --location="$REGION")
trap 'unset client_id client_secret' EXIT
read -rs -p 'Consumer key: ' client_id
printf '\n'
read -rs -p 'Consumer secret: ' client_secret
printf '\n'
[[ -n "$client_id" && -n "$client_secret" ]] || exit 1
gcloud alpha agent-identity auth-providers create "$provider" "${args[@]}" \
  --two-legged-oauth-client-id="$client_id" \
  --two-legged-oauth-client-secret="$client_secret" \
  --two-legged-oauth-token-url="https://$SALESFORCE_DOMAIN/services/oauth2/token" --format=none
unset client_id client_secret
state=$(gcloud alpha agent-identity auth-providers describe "$provider" "${args[@]}" --format='value(state)')
[[ "$state" == ENABLED ]] || { echo "Provider state $state" >&2; exit 1; }
printf 'SALESFORCE_AUTH_PROVIDER_URI=projects/%s/locations/%s/authProviders/%s\n' "$PROJECT_ID" "$REGION" "$provider"
