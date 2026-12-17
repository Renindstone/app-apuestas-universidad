#!/usr/bin/env bash
# Prueba completa con todo encendido: cuentas, permisos, apuestas y qué pasa si se cae cada servicio. Se detiene en el primer fallo.
#   infra/probar.sh
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
DC=(docker compose -f infra/docker-compose.yml --env-file .env)
API=http://localhost:8080/api
NOMBRE="prueba$(date +%s)"
CUERPO="$(mktemp)"
trap 'rm -f "$CUERPO"; "${DC[@]}" start ms-usuarios ms-apuestas ms-carga-datos nucleo >/dev/null 2>&1 || true' EXIT

# pedir MÉTODO RUTA [TOKEN] [JSON]: deja la respuesta en $CUERPO y escribe el código HTTP
pedir() {
  local extra=()
  [[ -n "${3:-}" ]] && extra+=(-H "Authorization: Bearer $3")
  [[ -n "${4:-}" ]] && extra+=(-H 'Content-Type: application/json' --data "$4")
  curl -s -o "$CUERPO" -w '%{http_code}' --max-time 40 -X "$1" "${extra[@]}" "$API$2" || true
}
espera() {  # espera "qué se prueba" CÓDIGO MÉTODO RUTA [TOKEN] [JSON]
  local que=$1 quiero=$2 codigo; shift 2
  codigo=$(pedir "$@")
  if [[ "$codigo" != "$quiero" ]]; then
    echo "FALLA  $que: se esperaba $quiero y llegó $codigo"; head -c 300 "$CUERPO"; echo; exit 1
  fi
  echo "bien   $que ($codigo)"
}
hasta() {  # hasta "qué se prueba" SEGUNDOS CÓDIGO MÉTODO RUTA [TOKEN] [JSON]: repite hasta que llegue ese código
  local que=$1 limite=$((SECONDS + $2)) quiero=$3 inicio=$SECONDS; shift 3
  until [[ "$(pedir "$@")" == "$quiero" ]]; do
    if ((SECONDS >= limite)); then echo "FALLA  $que: no llegó $quiero a tiempo"; head -c 300 "$CUERPO"; echo; exit 1; fi
    sleep 1
  done
  echo "bien   $que ($quiero, en $((SECONDS - inicio)) s)"
}
contiene() { grep -q "$2" "$CUERPO" || { echo "FALLA  $1: no está $2"; head -c 300 "$CUERPO"; echo; exit 1; }; echo "bien   $1"; }
apagar() { echo "...    apagando $1"; "${DC[@]}" stop "$1" >/dev/null 2>&1; }
encender() { echo "...    encendiendo $1"; "${DC[@]}" start "$1" >/dev/null 2>&1; }
cuantas() { { grep -o '"bet_id"' "$CUERPO" || true; } | wc -l; }  # sin ninguna, grep "falla"
dato() { sed -n "s/.*\"$1\":\"\{0,1\}\([^\",}]*\).*/\1/p" "$CUERPO" | head -1; }
login() { printf '{"nombre_usuario":"%s","clave":"%s"}' "$1" "$2"; }

CLAVE=clave-de-prueba
ADMIN_CLAVE="$(sed -n 's/^ADMIN_CLAVE=//p' .env | tr -d '\r')"

espera "crear cuenta" 201 POST /usuarios/auth/registro "" "{\"nombre_usuario\":\"$NOMBRE\",\"correo\":\"$NOMBRE@correo.pe\",\"clave\":\"$CLAVE\",\"clave_repetida\":\"$CLAVE\"}"
ID=$(dato id)
espera "entrar" 200 POST /usuarios/auth/login "" "$(login "$NOMBRE" "$CLAVE")"; TOKEN=$(dato token)
espera "ver mi cuenta" 200 GET /usuarios/me "$TOKEN"
espera "partidos con sesión" 200 GET /futbol/matches "$TOKEN"
espera "partidos sin sesión" 401 GET /futbol/matches
espera "un apostador no ve las cuentas" 403 GET /usuarios "$TOKEN"
espera "las rutas internas no salen" 403 GET "/usuarios/interno/usuarios/$ID" "$TOKEN"
espera "entrar como admin" 200 POST /usuarios/auth/login "" "$(login admin "$ADMIN_CLAVE")"; ADMIN=$(dato token)
espera "el admin ve las cuentas" 200 GET /usuarios "$ADMIN"
espera "un apostador no ve la carga de datos" 403 GET /carga/estado "$TOKEN"
espera "ni puede sincronizar" 403 POST /carga/sincronizaciones "$TOKEN"
espera "el admin ve la carga de datos" 200 GET /carga/estado "$ADMIN"
contiene "con cada fuente y los lotes en espera" '"sources":.*"lots":'

# Una apuesta en un partido de los próximos días. El admin hace de «otra persona»
espera "buscar un partido" 200 GET "/futbol/matches?days=10" "$TOKEN"; PARTIDO=$(sed -n 's/^\[{"match_id":\([0-9]*\).*/\1/p' "$CUERPO")
[[ -n "$PARTIDO" ]] || { echo "FALLA  no hay partidos en 10 días: carga datos (README, «Encenderlo»)"; exit 1; }
orden() { printf '{"match":"%s","market":"1x2","selection":"home","odds":%s,"stake":10}' "$PARTIDO" "$1"; }
espera "la apuesta del día" 200 GET /apuestas/del-dia "$TOKEN"
espera "las apuestas del admin, antes" 200 GET "/apuestas/mias?limite=200" "$ADMIN"; ANTES=$(cuantas)
espera "registrar una apuesta" 201 POST /apuestas/mias "$TOKEN" "$(orden 2.1)"
espera "una cuota de 1 no entra" 400 POST /apuestas/mias "$TOKEN" "$(orden 1)"
espera "poner la banca" 200 PUT /usuarios/me/banca "$TOKEN" '{"banca":500,"moneda":"PEN"}'
espera "mi rendimiento" 200 GET /apuestas/rendimiento "$TOKEN"
contiene "con la banca de ms-usuarios" '"bankroll":500.0'
contiene "y la apuesta pendiente" '"pending_bets":1'
espera "el admin mira las suyas" 200 GET "/apuestas/mias?limite=200" "$ADMIN"
[[ "$(cuantas)" == "$ANTES" ]] || { echo "FALLA  el admin ve la apuesta de otra cuenta"; exit 1; }; echo "bien   y no ve la de la otra cuenta"
espera "las apuestas piden sesión" 401 GET /apuestas/mias

apagar nucleo
espera "sin el núcleo se ven mis apuestas" 200 GET /apuestas/mias "$TOKEN"
espera "pero no se puede registrar otra" 503 POST /apuestas/mias "$TOKEN" "$(orden 2.1)"
encender nucleo
hasta "vuelven los partidos" 60 200 GET /futbol/matches "$TOKEN"

apagar ms-apuestas
espera "sin ms-apuestas no hay mis apuestas" 503 GET /apuestas/mias "$TOKEN"
espera "pero los partidos siguen" 200 GET /futbol/matches "$TOKEN"
encender ms-apuestas
hasta "vuelven mis apuestas" 60 200 GET /apuestas/mias "$TOKEN"

# No se sincroniza: tardaría minutos y gastaría peticiones de la clave
apagar ms-carga-datos
espera "sin ms-carga-datos no hay estado de la carga" 503 GET /carga/estado "$ADMIN"
espera "pero los partidos siguen" 200 GET /futbol/matches "$TOKEN"
espera "la apuesta del día también" 200 GET /apuestas/del-dia "$TOKEN"
espera "y mis apuestas" 200 GET /apuestas/mias "$TOKEN"
encender ms-carga-datos
hasta "vuelve la carga de datos" 60 200 GET /carga/estado "$ADMIN"

espera "el admin desactiva la cuenta" 200 PATCH "/usuarios/$ID" "$ADMIN" '{"activo":false}'
hasta "la sesión abierta deja de valer" 35 403 GET /futbol/matches "$TOKEN"
espera "y ya no puede entrar" 403 POST /usuarios/auth/login "" "$(login "$NOMBRE" "$CLAVE")"

apagar ms-usuarios
espera "sin ms-usuarios no se puede entrar" 503 POST /usuarios/auth/login "" "$(login admin "$ADMIN_CLAVE")"
espera "pero quien ya entró sigue viendo partidos" 200 GET /futbol/matches "$ADMIN"
encender ms-usuarios
hasta "se vuelve a poder entrar" 60 200 POST /usuarios/auth/login "" "$(login admin "$ADMIN_CLAVE")"
echo "Todo bien."
