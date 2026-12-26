#!/bin/bash
# Bring up the CLOS demo stack: pull images, migrate, seed, wait for health.
# Plain bash: this file is embedded verbatim into EC2 user data (ADR 0034).
set -euo pipefail
cd /opt/clos

log() { echo "[clos-demo-start] $*"; }

set -a
# shellcheck disable=SC1091
. /opt/clos/.env
set +a
# shellcheck disable=SC1091
. /opt/clos/.demo-meta

REGISTRY=${CLOS_API_IMAGE%%/*}
# The instance profile can take a few seconds to propagate on first boot,
# and registry pulls may see transient network errors: retry both.
log "logging in to ${REGISTRY}"
logged_in=""
for attempt in $(seq 1 6); do
  if aws ecr get-login-password --region "$AWS_REGION" \
      | docker login --username AWS --password-stdin "$REGISTRY"; then
    logged_in=1
    break
  fi
  log "ECR login attempt ${attempt} failed; retrying in 10s"
  sleep 10
done
if [ -z "$logged_in" ]; then
  log "ECR login failed after retries"
  echo "failed" > /var/lib/clos-demo/status.txt
  exit 1
fi

log "pulling images"
pulled=""
for attempt in $(seq 1 3); do
  if docker compose pull; then
    pulled=1
    break
  fi
  log "image pull attempt ${attempt} failed; retrying in 15s"
  sleep 15
done
if [ -z "$pulled" ]; then
  log "image pull failed after retries"
  echo "failed" > /var/lib/clos-demo/status.txt
  exit 1
fi

log "starting services"
docker compose up -d

log "waiting for postgres"
for _ in $(seq 1 60); do
  if docker compose exec -T postgres pg_isready -U clos -d clos >/dev/null 2>&1; then
    break
  fi
  sleep 2
done
docker compose exec -T postgres pg_isready -U clos -d clos

log "applying schema migrations"
docker compose run --rm --no-deps api alembic -c /app/alembic.ini upgrade head

log "initializing LangGraph checkpoint tables"
docker compose run --rm --no-deps api python scripts/setup_checkpointer.py

log "seeding demo tenant and owner"
docker compose run --rm --no-deps api python -m clos.adapters.db.seed

log "waiting for API readiness"
for _ in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:8000/health/ready >/dev/null 2>&1; then
    break
  fi
  sleep 5
done
if ! curl -fsS http://127.0.0.1:8000/health/ready >/dev/null 2>&1; then
  log "API did not become ready; see docker compose logs api"
  echo "failed" > /var/lib/clos-demo/status.txt
  exit 1
fi

log "waiting for dashboard"
dashboard_ready=""
for _ in $(seq 1 30); do
  if curl -fsS http://127.0.0.1/ >/dev/null 2>&1; then
    dashboard_ready=1
    break
  fi
  sleep 5
done
if [ -z "$dashboard_ready" ]; then
  log "Dashboard did not become ready; see docker compose logs web"
  echo "failed" > /var/lib/clos-demo/status.txt
  exit 1
fi

if [ -f /opt/clos/.demo-meta ] && grep -q '^PUBLIC_IP=' /opt/clos/.demo-meta; then
  # shellcheck disable=SC1091
  PUBLIC_IP=$(grep '^PUBLIC_IP=' /opt/clos/.demo-meta | cut -d= -f2)
  log "demo stack ready at http://${PUBLIC_IP}"
fi
echo "ready $(date -u +%Y-%m-%dT%H:%M:%SZ)" > /var/lib/clos-demo/status.txt
