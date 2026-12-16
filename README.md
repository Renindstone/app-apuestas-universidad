# Popepo-Bet con 3 microservicios (proyecto universitario)

Análisis de apuestas de fútbol antes del partido: descarga datos gratuitos, estima probabilidades con un modelo estadístico y las compara con las cuotas de las casas. Esta rama toma el programa [Popepo-Bet](https://github.com/Renindstone/Popepo-Bet), que funciona como un solo bloque, y separa tres de sus partes en microservicios.

> **Estado: diseño aprobado y plan escrito.** Los microservicios aún no están programados. Avance en [docs/universidad/estado.md](docs/universidad/estado.md).

## Qué tendrá

| Pieza | Puerto | Qué hace | Base de datos |
|---|---|---|---|
| **ms-usuarios** | 8081 | Registro, login con JWT, perfil, banca y administración de cuentas | `usuarios_db` |
| **ms-carga-datos** | 8082 | Descarga resultados, calendario, cuotas y alineaciones. Solo ADMIN | `carga_db` |
| **ms-apuestas** | 8083 | Apuesta del día, mis apuestas y rendimiento | `apuestas_db` |
| API gateway | 8080 | Única entrada: valida el JWT, comprueba el rol y enruta | No tiene |
| Eureka | 8761 | Registro donde se apuntan los servicios | No tiene |
| Núcleo | 8084 | El resto del programa: partidos, modelo y sorpresas | `nucleo_db` |
| Panel web | 8090 | La página que usa la gente | No tiene |

El diseño completo está en [docs/universidad/diseno.md](docs/universidad/diseno.md): rutas, tablas, validaciones, seguridad y qué pasa cuando un servicio se cae.

## Para trabajar en el proyecto

- **Agentes de IA:** empiecen por [AGENTS.md](AGENTS.md).
- **Personas:** primero el estado y después el diseño.
- Hará falta [Docker Desktop](https://www.docker.com/products/docker-desktop/).

## Las otras ramas

`universidad/microservicios` tiene la entrega anterior: 9 microservicios en Java con Spring Boot, hechos en equipo.

## Aviso

Es un proyecto académico. El modelo **no le gana a las casas de apuestas** y el sistema no mueve dinero real. Solo para mayores de edad.
