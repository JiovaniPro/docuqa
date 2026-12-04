#!/usr/bin/env bash
# Restaure une sauvegarde. Usage : bash deploy/restore.sh ~/backups/docuqa-AAAAMMJJ-HHMMSS.sql.gz
# La sauvegarde est d'abord chargée dans une base à part : en cas d'échec, la base en place est intacte.
set -euo pipefail
file="$(realpath "${1:?usage : bash deploy/restore.sh <fichier.sql.gz>}")"
cd "$(dirname "$0")/.."
export COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
gzip -t "$file"

read -r -p "Remplacer la base actuelle par $(basename "$file") ? (tapez oui) " answer
[ "$answer" = "oui" ] || { echo "Annulé."; exit 1; }

db() { docker compose exec -T db "$@"; }

db dropdb -U docuqa --if-exists --force docuqa_restore </dev/null
db createdb -U docuqa docuqa_restore </dev/null
gunzip -c "$file" | db psql -U docuqa -d docuqa_restore -v ON_ERROR_STOP=1 -q >/dev/null
echo "Sauvegarde chargée sans erreur, remplacement de la base..."

docker compose stop backend
db dropdb -U docuqa --force docuqa </dev/null
db psql -U docuqa -d postgres -v ON_ERROR_STOP=1 -c "ALTER DATABASE docuqa_restore RENAME TO docuqa" </dev/null
docker compose start backend
echo "Restauration terminée."
