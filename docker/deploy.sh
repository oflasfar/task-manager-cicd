#!/usr/bin/env bash
# Runs on the server: deploy an image, check it, roll back if it is broken.
# Usage: docker/deploy.sh <image>
set -euo pipefail

cd "$(dirname "$0")/.."
new_image=${1:?usage: deploy.sh <image>}
state_file=.current_image # last image that passed the health check
previous_image=$(cat "$state_file" 2>/dev/null || true)
domain=$(sed -n 's/^DOMAIN=//p' .env)
domain=${domain:?DOMAIN is missing from .env}

compose() {
  API_IMAGE=$image docker compose -f docker-compose.prod.yml "$@"
}

start() {
  image=$1
  compose up -d --wait --wait-timeout 90 || return 1
  compose exec -T caddy caddy reload --config /etc/caddy/Caddyfile || return 1
}

# Goes through Caddy and HTTPS, like a real user. Retries leave Caddy time to
# obtain its first certificate.
healthy() {
  for _ in $(seq "${HEALTH_RETRIES:-20}"); do
    if curl -fsS --max-time 5 --resolve "$domain:443:127.0.0.1" "https://$domain/health"; then
      echo
      return 0
    fi
    sleep 3
  done
  return 1
}

image=$new_image
echo "==> Deploying $new_image (previous: ${previous_image:-none})"
compose pull

# Migrate before switching. If this fails, the running version is left untouched.
echo "==> Running migrations"
compose run --rm -T api alembic upgrade head </dev/null

if start "$new_image" && healthy; then
  echo "$new_image" >"$state_file"
  echo "==> Deployed"
  exit 0
fi

echo "==> Deployment failed, last API logs:" >&2
compose logs --tail 50 api >&2 || true

if [[ -z $previous_image ]]; then
  echo "==> No previous image to roll back to" >&2
  exit 1
fi

echo "==> Rolling back to $previous_image" >&2
if start "$previous_image" && healthy; then
  echo "==> Rollback succeeded; the new version is NOT live" >&2
else
  echo "==> ROLLBACK FAILED: manual action needed" >&2
fi
exit 1 # keep the pipeline red either way
