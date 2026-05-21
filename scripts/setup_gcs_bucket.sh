#!/usr/bin/env bash
# Create GCS golden bucket for trios + interactions (run once).
set -euo pipefail

PROJECT_ID="${1:?Usage: $0 YOUR_GCP_PROJECT_ID}"
BUCKET="${2:-${PROJECT_ID}-golden-bucket}"
LOCATION="${3:-us-central1}"

echo "Project: $PROJECT_ID"
echo "Bucket:  gs://$BUCKET"

gcloud config set project "$PROJECT_ID"
gcloud storage buckets create "gs://${BUCKET}" --location="${LOCATION}" 2>/dev/null \
  || echo "Bucket may already exist — continuing."

echo ""
echo "Add to .env:"
echo "  GCS_GOLDEN_BUCKET=${BUCKET}"
echo "  GOLDEN_BUCKET_MODE=gcs"
echo "  BQ_PROJECT_ID=${PROJECT_ID}"
echo ""
echo "Then run:"
echo "  python scripts/golden_bucket_sync.py"
echo "  python scripts/interactions_sync.py"
