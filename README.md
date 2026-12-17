# Popepo-Bet con 3 microservicios (proyecto universitario)

Análisis de apuestas de fútbol antes del partido: descarga datos gratuitos, estima probabilidades con un modelo estadístico y las compara con las cuotas de las casas. Esta rama toma el programa [Popepo-Bet](https://github.com/Renindstone/Popepo-Bet), que funciona como un solo bloque, y separa tres de sus partes en microservicios.

> **Estado: funcionan Usuarios, Apuestas, el gateway con JWT, Eureka y el panel.** Falta Carga de datos, que de momento sigue dentro del núcleo. Avance en [docs/universidad/estado.md](docs/universidad/estado.md).

## Las piezas

| Pieza | Puerto | Qué hace | Base de datos | ¿Hecho? |
|---|---|---|---|---|
| [**ms-usuarios**](servicios/ms-usuarios/README.md) | 8081 | Registro, login con JWT, perfil, banca y administración de cuentas | `usuarios_db` | Sí |
| [**ms-apuestas**](servicios/ms-apuestas/README.md) | 8083 | Apuesta del día, mis apuestas, liquidación y rendimiento | `apuestas_db` | Sí |
| **ms-carga-datos** | 8082 | Descarga resultados, calendario, cuotas y alineaciones. Solo ADMIN | `carga_db` | Etapa 3 |
| [API gateway](servicios/gateway/README.md) | 8080 | Única entrada: valida el JWT, comprueba el rol y enruta | No tiene | Sí |
| [Eureka](servicios/discovery-server/README.md) | 8761 | Registro donde se apuntan los servicios | No tiene | Sí |
| Núcleo (`src/apuestas`) | 8084 | El resto del programa: partidos, modelo y sorpresas | `nucleo_db` | Sí |
| Panel web (`web`) | 8090 | La página que usa la gente | No tiene | Sí |

Solo se puede entrar desde fuera al panel, al gateway y a Eureka. Los demás puertos existen solo dentro de la red de Docker.

El diseño completo está en [docs/universidad/diseno.md](docs/universidad/diseno.md): rutas, tablas, validaciones, seguridad y qué pasa cuando un servicio se cae.

## Encenderlo

Hace falta [Docker Desktop](https://www.docker.com/products/docker-desktop/) encendido, con 6 GB de memoria para su máquina virtual (*Settings → Resources*). Los comandos van en una terminal Bash (en Windows, Git Bash), desde la carpeta del proyecto.

1. Copia `.env.example` a `.env` y rellena las claves. Dentro dice para qué es cada una y cómo inventarlas.
2. Enciende todo. La primera vez tarda varios minutos, porque construye las imágenes:

   ```bash
   docker compose -f infra/docker-compose.yml --env-file .env up -d --build --wait
   ```

3. Abre **http://localhost:8090**. Crea una cuenta, o entra como administrador con el usuario `admin` y la contraseña que pusiste en `ADMIN_CLAVE`.

Con la base recién creada no hay partidos ni modelo, y la portada dice que no está entrenado. Hay dos formas de llenarla:

- **Sin copia:** entra como `admin`, ve a «Datos» y pulsa «Sincronizar». Baja la temporada y entrena el modelo en unos minutos. Sin una clave gratuita de BSD en el `.env` pueden faltar los próximos partidos.
- **Con una copia del programa principal:** trae todo el historial.

  ```bash
  pg_dump -Fc -f var/nucleo.dump <dirección de la base del programa principal>
  infra/cargar-nucleo.sh var/nucleo.dump
  ```

  **Reemplaza todo lo que tenga el núcleo.** Las cuentas y las apuestas se conservan, porque son de otros servicios. Al liquidar, cada apuesta busca su partido por los equipos y la fecha si su número cambió.

## Comprobarlo, mirarlo y apagarlo

```bash
infra/probar.sh                                                          # prueba completa, en un minuto
docker compose -f infra/docker-compose.yml --env-file .env ps            # qué está encendido
docker compose -f infra/docker-compose.yml --env-file .env logs -f gateway   # qué dice un servicio
docker compose -f infra/docker-compose.yml --env-file .env down          # apagar; los datos se conservan
```

`infra/probar.sh` crea una cuenta, registra una apuesta, comprueba los permisos y apaga el núcleo, ms-apuestas y ms-usuarios, uno a uno, para ver que el resto sigue funcionando. Deja una cuenta `prueba…` desactivada cada vez que se ejecuta. **No uses `down -v`**: borra las bases de datos.

## Si algo falla

| Qué ves | Qué hacer |
|---|---|
| `Falta … en el .env` al encender | Falta rellenar esa clave en el `.env` |
| `docker-credential-desktop` no se encuentra | Añade al PATH la carpeta `resources\bin` de Docker Desktop |
| El panel dice que no hay conexión con el servidor | Mira con `ps` si el gateway está encendido |
| «… no está disponible ahora» | Ese servicio está apagado o arrancando. En http://localhost:8761 se ve quién está registrado; al encender, espera medio minuto |
| Cambiaste `ADMIN_CLAVE` y no te deja entrar | Solo se usa la primera vez, al crear la cuenta `admin`. Después, la contraseña se cambia en «Mi cuenta» |
| Algún contenedor se reinicia solo | Suele ser falta de memoria: comprueba los 6 GB de Docker Desktop |

## Para trabajar en el proyecto

- **Agentes de IA:** empiecen por [AGENTS.md](AGENTS.md).
- **Personas:** primero el [estado](docs/universidad/estado.md), después el [diseño](docs/universidad/diseno.md) y el README de cada servicio.

## Las otras ramas

`universidad/microservicios` tiene la entrega anterior: 9 microservicios en Java con Spring Boot, hechos en equipo.

## Aviso

Es un proyecto académico. El modelo **no le gana a las casas de apuestas** y el sistema no mueve dinero real. Solo para mayores de edad.
