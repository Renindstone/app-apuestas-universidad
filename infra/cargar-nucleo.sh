#!/usr/bin/env bash
# Pone en el núcleo una copia de la base del programa principal y reentrena el modelo. REEMPLAZA lo que el núcleo tenga.
# No copia usuarios, apuestas de personas, capturas ni textos de agentes.
#   pg_dump -Fc -f var/nucleo.dump <dirección de la base del programa principal>
#   infra/cargar-nucleo.sh var/nucleo.dump
set -euo pipefail
COPIA="$(realpath "${1:?Indica la copia: infra/cargar-nucleo.sh var/nucleo.dump}")"
cd "$(dirname "${BASH_SOURCE[0]}")/.."
DC=(docker compose -f infra/docker-compose.yml --env-file .env)
PRIVADAS='app_user|user_bet|user_bet_leg|odds_capture|pick_review|review_vote|ai_note'

"${DC[@]}" up -d --wait nucleo-db
"${DC[@]}" stop nucleo nucleo-worker
"${DC[@]}" exec -T nucleo-db sh -c 'cat > /tmp/copia.dump' < "$COPIA"
"${DC[@]}" exec -T nucleo-db sh -c "
  set -e
  dropdb -U nucleo --if-exists --force nucleo_db && createdb -U nucleo nucleo_db
  pg_restore -l /tmp/copia.dump | grep -vE ' TABLE DATA public ($PRIVADAS) ' > /tmp/lista
  pg_restore -U nucleo -d nucleo_db --no-owner --no-acl -L /tmp/lista /tmp/copia.dump
  rm /tmp/copia.dump /tmp/lista
  psql -U nucleo -d nucleo_db -Atc \"select 'partidos: ' || count(*) from match\""
"${DC[@]}" up -d --wait nucleo
"${DC[@]}" exec -T nucleo apuestas train
"${DC[@]}" up -d nucleo-worker
