#!/bin/sh
# Start the postgres practice database. "./run-postgres.sh reset" wipes it and reloads the same data.
set -e
cd "$(dirname "$0")"
# The seed container writes build/ as you, not root. Bash's UID is read-only, so pass it via env.
dc() { env UID="$(id -u)" GID="$(id -g)" docker compose "$@"; }

if [ "$1" = reset ]; then
  dc rm -sf postgres
  docker volume rm -f sql-practice_pgdata >/dev/null
fi
dc up -d --wait postgres

echo "Connect: psql -h 127.0.0.1 -p 15432 -U learner shop   (or: docker compose exec postgres psql -U learner shop)"
echo "Stop:    docker compose stop postgres"
