#!/bin/bash
# Stop the demo instance once its TTL expires (ADR 0034).
# The epoch file survives reboots, so the guard cannot be lost by a restart.
# Plain bash: this file is embedded verbatim into EC2 user data (ADR 0034).
set -uo pipefail
EPOCH_FILE=/var/lib/clos-demo/expire.epoch

if [ ! -f "$EPOCH_FILE" ]; then
  # First run: take the epoch written by user data (.demo-meta) or default to now + 7 days.
  if [ -f /opt/clos/.demo-meta ] && grep -q '^EXPIRE_EPOCH=' /opt/clos/.demo-meta; then
    EXPIRE_EPOCH=$(grep '^EXPIRE_EPOCH=' /opt/clos/.demo-meta | cut -d= -f2)
  else
    EXPIRE_EPOCH=$(( $(date +%s) + 7 * 86400 ))
  fi
  echo "$EXPIRE_EPOCH" > "$EPOCH_FILE"
fi

TARGET=$(cat "$EPOCH_FILE")
echo "[autostop] will halt at epoch $TARGET ($(date -u -d @"$TARGET" +%Y-%m-%dT%H:%M:%SZ))"

while [ "$(date +%s)" -lt "$TARGET" ]; do
  sleep 300
done

echo "[autostop] TTL reached; halting instance to stop compute charges"
sync || true
shutdown -h now
