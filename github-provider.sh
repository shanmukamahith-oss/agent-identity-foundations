#!/usr/bin/env bash
# Keep all tool credentials out of .env, terminal output, and command history.
set +x
set -euo pipefail
: "${PROJECT_ID:?}" "${REGION:?}"
[[ $(gcloud config get-value project 2>/dev/null) == "$PROJECT_ID" ]] || exit 1
provider=github-mcp-auth-provider
args=(--project="$PROJECT_ID" --location="$REGION")
trap 'unset key' EXIT
read -rs -p 'GitHub training token: ' key
printf '\n'
[[ -n "$key" ]] || exit 1
gcloud alpha agent-identity auth-providers create "$provider" "${args[@]}" --api-key="$key" --format=none
unset key
state=$(gcloud alpha agent-identity auth-providers describe "$provider" "${args[@]}" --format='value(state)')
[[ "$state" == ENABLED ]] || { echo "Provider state $state" >&2; exit 1; }
printf 'GITHUB_AUTH_PROVIDER_URI=projects/%s/locations/%s/authProviders/%s\n' "$PROJECT_ID" "$REGION" "$provider"
