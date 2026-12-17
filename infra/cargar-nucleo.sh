#!/usr/bin/env bash
# Pone en el núcleo una copia de la base del programa principal y reentrena el modelo. REEMPLAZA todo lo que el núcleo
# tenga. Las cuentas y las apuestas no se tocan: están en ms-usuarios y ms-apuestas. Las apuestas guardan el número de cada
# partido, así que la copia tiene que ser del mismo programa que la anterior.
# Si la copia no sirve, no toca nada: la carga en una base nueva y solo al final cambia una por otra.
# No copia usuarios, apuestas de personas, capturas ni textos de agentes; esas tablas se quitan al arrancar el núcleo.
#   pg_dump -Fc -f var/nucleo.dump <dirección de la base del programa principal>
#   infra/cargar-nucleo.sh var/nucleo.dump
set -euo pipefail
COPIA="$(realpath "${1:?Indica la copia: infra/cargar-nucleo.sh var/nucleo.dump}")"
cd "$(dirname "${BASH_SOURCE[0]}")/.."
DC=(docker compose -f infra/docker-compose.yml --env-file .env)
PRIVADAS='app_user|pick|user_bet|user_bet_leg|odds_capture|pick_review|review_vote|ai_note'

"${DC[@]}" up -d --wait nucleo-db
"${DC[@]}" exec -T nucleo-db sh -c 'cat > /tmp/copia.dump' < "$COPIA"
"${DC[@]}" exec -T nucleo-db sh -c "
  set -e
  trap 'rm -f /tmp/copia.dump /tmp/lista' EXIT
  pg_restore -l /tmp/copia.dump > /tmp/lista || { echo 'Ese archivo no es una copia válida. No se ha tocado nada.' >&2; exit 1; }
  sed -i -E '/ TABLE DATA public ($PRIVADAS) /d' /tmp/lista
  dropdb -U nucleo --if-exists nucleo_nueva && createdb -U nucleo nucleo_nueva
  pg_restore -U nucleo -d nucleo_nueva --no-owner --no-acl --exit-on-error -L /tmp/lista /tmp/copia.dump || {
    dropdb -U nucleo nucleo_nueva; echo 'La copia está incompleta o dañada. No se ha tocado nada.' >&2; exit 1; }"
"${DC[@]}" stop nucleo nucleo-worker
"${DC[@]}" exec -T nucleo-db sh -c "
  set -e
  dropdb -U nucleo --if-exists --force nucleo_db
  psql -U nucleo -d postgres -qc 'alter database nucleo_nueva rename to nucleo_db'
  psql -U nucleo -d nucleo_db -Atc \"select 'partidos: ' || count(*) from match\""
"${DC[@]}" up -d --wait nucleo
"${DC[@]}" exec -T nucleo apuestas train
"${DC[@]}" up -d nucleo-worker
