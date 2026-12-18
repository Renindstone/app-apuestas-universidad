# Eureka (`discovery-server`) · puerto 8761

El registro de servicios. Cada servicio se apunta aquí al arrancar, y los demás lo encuentran por su nombre, sin direcciones fijas. Es la única pieza en Java: se reutilizó de la entrega anterior (rama `universidad/microservicios`) y se compila dentro de Docker, así que no hace falta instalar Java.

No tiene base de datos ni reglas de negocio. Su página, http://localhost:8761, enseña quién está encendido.

## Quién se registra

| Nombre en Eureka | Pieza |
|---|---|
| `GATEWAY` | API gateway |
| `MS-USUARIOS`, `MS-APUESTAS`, `MS-CARGA-DATOS` | Los tres microservicios |
| `NUCLEO` | El resto del programa |

Con todo encendido son cinco. El panel no se registra: habla solo con el gateway.

Los servicios están en Python y usan la librería `py-eureka-client` (`app/eureka.py` en cada uno; en el núcleo, `src/apuestas/api/interno.py`). La dirección les llega en `EUREKA_URL`, que pone `infra/docker-compose.yml`.

## Configuración (`application.yml`)

| Propiedad | Valor | Por qué |
|---|---|---|
| `register-with-eureka`, `fetch-registry` | false | Es el único Eureka: no se registra a sí mismo |
| `enable-self-preservation` | false | Un servicio apagado desaparece enseguida. Por eso la página muestra en rojo «THE SELF PRESERVATION MODE IS TURNED OFF»: es normal |
| `eviction-interval-timer-in-ms` | 5000 | Revisa cada 5 segundos quién dejó de avisar |
| `use-read-only-response-cache` | false | Los cambios se ven al momento, sin una copia de 30 segundos |

Cada servicio avisa cada 5 segundos y se da por caído a los 10. Si Eureka se cae, los demás siguen con las últimas direcciones que conocían.

## Tecnología

Spring Boot 4.1.2, Spring Cloud 2025.1.4 y Java 21. Para cambiarlo: `docker compose -f infra/docker-compose.yml --env-file .env up -d --build --wait eureka`.
