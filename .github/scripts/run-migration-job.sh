#!/usr/bin/env bash
# Start the SSCC migration Container Apps Job and wait for it to finish.
# Usage: run-migration-job.sh <resource-group> <job-name>
set -euo pipefail
rg="$1"
job="$2"
execution="$(az containerapp job start -g "$rg" -n "$job" --query name -o tsv)"
echo "Started migration execution $execution"
for _ in $(seq 1 90); do
  status="$(az containerapp job execution show -g "$rg" -n "$job" --job-execution-name "$execution" \
    --query properties.status -o tsv)"
  echo "status=$status"
  case "$status" in
    Succeeded) exit 0 ;;
    Failed|Stopped|Degraded) echo "::error::Migration $execution ended with status $status"; exit 1 ;;
  esac
  sleep 20
done
echo "::error::Migration $execution timed out"
exit 1
