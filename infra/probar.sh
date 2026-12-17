#!/usr/bin/env bash
# Prueba completa con todo encendido: cuentas, permisos y qué pasa si se cae ms-usuarios. Se detiene en el primer fallo.
#   infra/probar.sh
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
DC=(docker compose -f infra/docker-compose.yml --env-file .env)
API=http://localhost:8080/api
NOMBRE="prueba$(date +%s)"
CUERPO="$(mktemp)"
trap 'rm -f "$CUERPO"; "${DC[@]}" start ms-usuarios >/dev/null 2>&1 || true' EXIT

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

espera "el admin desactiva la cuenta" 200 PATCH "/usuarios/$ID" "$ADMIN" '{"activo":false}'
hasta "la sesión abierta deja de valer" 35 403 GET /futbol/matches "$TOKEN"
espera "y ya no puede entrar" 403 POST /usuarios/auth/login "" "$(login "$NOMBRE" "$CLAVE")"

echo "...    apagando ms-usuarios"
"${DC[@]}" stop ms-usuarios >/dev/null 2>&1
espera "sin ms-usuarios no se puede entrar" 503 POST /usuarios/auth/login "" "$(login admin "$ADMIN_CLAVE")"
espera "pero quien ya entró sigue viendo partidos" 200 GET /futbol/matches "$ADMIN"
echo "...    encendiéndolo otra vez"
"${DC[@]}" start ms-usuarios >/dev/null 2>&1
hasta "se vuelve a poder entrar" 60 200 POST /usuarios/auth/login "" "$(login admin "$ADMIN_CLAVE")"
echo "Todo bien."
