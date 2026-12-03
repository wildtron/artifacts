#!/bin/sh
# Start the mysql practice database. "./run-mysql.sh reset" wipes it and reloads the same data.
set -e
cd "$(dirname "$0")"
# The seed container writes build/ as you, not root. Bash's UID is read-only, so pass it via env.
dc() { env UID="$(id -u)" GID="$(id -g)" docker compose "$@"; }

if [ "$1" = reset ]; then
  dc rm -sf mysql
  docker volume rm -f sql-practice_mysqldata >/dev/null
fi
dc up -d --wait mysql

echo "Connect: mysql -h 127.0.0.1 -P 13306 -u learner -plearner shop   (or: docker compose exec mysql mysql -ulearner -plearner shop)"
echo "Stop:    docker compose stop mysql"
