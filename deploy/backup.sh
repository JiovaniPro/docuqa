#!/usr/bin/env bash
# Sauvegarde compressée de la base ; conserve les 7 plus récentes.
# Variables facultatives : BACKUP_DIR (défaut ~/backups), KEEP (défaut 7).
set -euo pipefail
cd "$(dirname "$0")/.."
export COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
BACKUP_DIR="${BACKUP_DIR:-$HOME/backups}"
KEEP="${KEEP:-7}"

umask 077 # les sauvegardes ne sont lisibles que par leur propriétaire
mkdir -p "$BACKUP_DIR"
file="$BACKUP_DIR/docuqa-$(date +%Y%m%d-%H%M%S).sql.gz"
trap 'rm -f "$file.partial"' EXIT

docker compose exec -T db pg_dump -U docuqa -d docuqa </dev/null | gzip >"$file.partial"
gzip -t "$file.partial" # archive lisible, sinon on s'arrête sans toucher aux anciennes
mv "$file.partial" "$file"

# Les noms contiennent la date : un tri inverse place les plus récentes en tête.
ls -1 "$BACKUP_DIR"/docuqa-*.sql.gz | sort -r | tail -n +"$((KEEP + 1))" | xargs -r -d '\n' rm --
echo "$(date '+%F %T') sauvegarde : $file ($(du -h "$file" | cut -f1))"
