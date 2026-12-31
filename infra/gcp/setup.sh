#!/usr/bin/env bash
# Everything the Drop needs in Google Cloud that the deploy does not create.
# Safe to run again: it updates what exists and creates what is missing.
#
#   ALERT_EMAIL=you@example.com WEB_BASE_URL=https://... bash infra/gcp/setup.sh
set -euo pipefail
# Git Bash on Windows would turn --path=/login into C:/Program Files/Git/login.
export MSYS2_ARG_CONV_EXCL="--path="

PROJECT="${PROJECT:-caldas-projects-dev}"
REGION="${REGION:-us-central1}"
UPLOADS_BUCKET="${UPLOADS_BUCKET:-drop-uploads}"
RUNTIME_SA="drop-sa@${PROJECT}.iam.gserviceaccount.com"
: "${ALERT_EMAIL:?Set ALERT_EMAIL}"
: "${WEB_BASE_URL:?Set WEB_BASE_URL}"

cd "$(dirname "$0")"
gc() { gcloud --project="$PROJECT" --quiet "$@"; }

NUMBER="$(gc projects describe "$PROJECT" --format='value(projectNumber)')"
API_HOST="drop-api-${NUMBER}.${REGION}.run.app"
API_ALIAS="$(gc run services describe drop-api --region="$REGION" --format='value(status.url)')"
API_ALIAS="${API_ALIAS#https://}"
WEB_HOST="${WEB_BASE_URL#https://}"

echo "== Secret: the runtime account may read it"
gc secrets describe drop-env >/dev/null || { echo "Create drop-env first (see README)."; exit 1; }
gc secrets add-iam-policy-binding drop-env \
  --member="serviceAccount:${RUNTIME_SA}" --role=roles/secretmanager.secretAccessor >/dev/null

echo "== Uploads bucket: the API may read and write files"
gc storage buckets add-iam-policy-binding "gs://${UPLOADS_BUCKET}" \
  --member="serviceAccount:${RUNTIME_SA}" --role=roles/storage.objectUser >/dev/null

echo "== Queue: few attempts, spaced out, and few LLM calls at once"
# max-attempts must be at least JOB_MAX_ATTEMPTS in apps/api/setup/settings/base.py.
gc tasks queues update drop-jobs --location="$REGION" \
  --max-attempts=5 --min-backoff=10s --max-backoff=60s \
  --max-concurrent-dispatches=5 --log-sampling-ratio=1.0

echo "== Deploy triggers: real URLs"
# Export, edit and import: "triggers update github" fails with INVALID_ARGUMENT here.
trigger_values() { # trigger KEY=value...
  local name="$1" file pair
  shift
  file="$(mktemp)"
  gc beta builds triggers export "$name" --region="$REGION" --destination="$file" >/dev/null
  for pair in "$@"; do
    grep -q "^  ${pair%%=*}:" "$file" || { echo "Trigger $name has no ${pair%%=*}"; exit 1; }
    sed -i "s|^  ${pair%%=*}:.*|  ${pair%%=*}: \"${pair#*=}\"|" "$file"
  done
  gc beta builds triggers import --region="$REGION" --source="$file" >/dev/null
}
trigger_values drop-api-release "_WEB_BASE_URL=${WEB_BASE_URL}" \
  "_API_BASE_URL=https://${API_HOST}" "_ALLOWED_HOSTS=${API_HOST},${API_ALIAS}"
trigger_values drop-web-release "_API_BASE_URL=https://${API_HOST}" "_NEXT_PUBLIC_API_URL=https://${API_HOST}"

echo "== Uptime checks"
uptime() { # name host path
  if [ -z "$(gc monitoring uptime list-configs --filter="displayName=$1" --format='value(name)')" ]; then
    gc monitoring uptime create "$1" --resource-type=uptime-url \
      --resource-labels="host=$2,project_id=${PROJECT}" --protocol=https --path="$3" \
      --period=5 --timeout=10 --regions=usa-iowa,usa-oregon,south-america
  fi
}
uptime drop-web "$WEB_HOST" /login
# No database in this path, so Neon can still sleep. As a bonus it keeps an instance awake.
uptime drop-api "$API_HOST" /health/live/

echo "== Alerts by email"
CHANNEL="$(gc beta monitoring channels list --filter="type=email AND labels.email_address=${ALERT_EMAIL}" --format='value(name)' | head -n 1)"
if [ -z "$CHANNEL" ]; then
  CHANNEL="$(gc beta monitoring channels create --display-name='Alertas por e-mail' \
    --type=email --channel-labels="email_address=${ALERT_EMAIL}" --format='value(name)')"
fi
for file in alerts/*.json; do
  name="$(sed -n 's/^  "displayName": "\(.*\)",$/\1/p' "$file")"
  policy="$(gc monitoring policies list --filter="displayName=\"${name}\"" --format='value(name)' | head -n 1)"
  if [ -n "$policy" ]; then
    gc monitoring policies update "$policy" --policy-from-file="$file" --set-notification-channels="$CHANNEL" >/dev/null
  else
    gc monitoring policies create --policy-from-file="$file" --notification-channels="$CHANNEL" >/dev/null
  fi
  echo "   $name"
done

echo "== Dashboard"
if [ -z "$(gc monitoring dashboards list --filter='displayName=Drop' --format='value(name)')" ]; then
  gc monitoring dashboards create --config-from-file=dashboard.json >/dev/null
fi

echo "Done. Next: push a release/x.y.z branch to deploy."
