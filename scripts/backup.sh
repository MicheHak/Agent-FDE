#!/usr/bin/env bash
# Sauvegarde le volume de données dans ./backups, garde les 14 dernières archives.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p backups
stamp=$(date +%Y%m%d-%H%M%S)
docker run --rm --volumes-from "$(docker compose ps -aq app)" -v "$PWD/backups:/backup" alpine \
  tar czf "/backup/fde-data-$stamp.tgz" -C /data .
ls -1t backups/fde-data-*.tgz | tail -n +15 | xargs -r rm --
echo "Sauvegarde : backups/fde-data-$stamp.tgz"
