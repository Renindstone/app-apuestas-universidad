# Guion de la demostración

Dura unos **10 minutos**. Si tienes 5, haz solo los pasos marcados con ★. Todo se hace con el navegador y Docker Desktop: no hace falta escribir comandos. Los pasos se probaron el 17-12-2026 con un navegador automático, apagando los servicios con comandos. Ensáyalo tú una vez antes de la clase.

## Antes de empezar (15 minutos antes)

1. Abre Docker Desktop. Los contenedores arrancan solos: en *Containers → apuestas-universidad* tienen que estar todos en verde.
2. Abre **http://localhost:8761**. Deben salir cinco nombres: GATEWAY, MS-APUESTAS, MS-CARGA-DATOS, MS-USUARIOS y NUCLEO.
3. Entra en **http://localhost:8090** como `admin` y mira «Datos»: las dos fuentes «Al día» y 0 lotes en espera. Si no, pulsa «Sincronizar»; tarda unos 10 minutos. Cierra la sesión.
4. En «Partidos» con «10 días» debe haber partidos. En un parón de ligas puede no haber: comprueba la víspera.
5. Deja abiertas tres pestañas: el panel, Eureka y `http://localhost:8080/api/futbol/matches`.

**Si algo falla en clase**, sigue con las [capturas](#capturas): están en el mismo orden.

## El guion

### 1. Qué es ★ (1 min)

**Enseña:** el dibujo de [diseno.md](diseno.md).

**Di:** «Es un programa que analiza partidos de fútbol y compara las cuotas de las casas con un modelo estadístico. Era un solo bloque. Le separé tres partes en microservicios: **Usuarios**, **Apuestas** y **Carga de datos**. Cada uno tiene su base de datos. Todo entra por un API gateway, y los servicios se encuentran con Eureka.»

### 2. Los servicios registrados ★ (1 min)

**Haz:** abre la pestaña de Eureka.

**Di:** «Cada servicio se apunta solo al arrancar y avisa cada 5 segundos. El gateway no tiene direcciones fijas: le pregunta a Eureka dónde está cada uno.»

El aviso rojo *self preservation mode is turned off* es normal: está apagado a propósito para que un servicio caído desaparezca enseguida.

### 3. El gateway no deja pasar sin sesión ★ (1 min)

**Haz:** en el navegador, sin sesión, abre estas dos direcciones:

| Dirección | Sale | Qué demuestra |
|---|---|---|
| `http://localhost:8080/api/futbol/matches` | `NO_AUTORIZADO`, «Inicia sesión.» (401) | El autorizador JWT exige un token |
| `http://localhost:8080/api/usuarios/interno/usuarios/1` | `RUTA_INTERNA` (403) | Las rutas entre servicios no salen al exterior |

### 4. Crear una cuenta (1 min)

**Haz:** en el panel, «Crear cuenta». Prueba primero con dos contraseñas distintas, para enseñar la validación. Después créala bien. En «Mi cuenta», pon una banca de 500.

**Di:** «Al entrar, ms-usuarios firma un token que dura 8 horas y lleva el usuario y su rol. La contraseña no se guarda: solo su hash con bcrypt.»

### 5. Registrar una apuesta ★ (2 min)

**Haz:**

1. «Partidos», elige uno y enseña las pestañas «Alineaciones» y «Probabilidades».
2. «Evaluar una cuota de este partido». Escribe una cuota de `1`: el botón se queda apagado, porque la cuota no es válida.
3. Escribe `2.10` y pulsa «Evaluar cuota». Pon un importe de 10, «Registrar apuesta» y confirma.
4. Abre «Mis apuestas».

**Di:** «Aquí trabajan tres servicios. El núcleo calcula la probabilidad, ms-apuestas guarda la apuesta en su base y le pregunta la banca a ms-usuarios.»

Si dice «No pasa el corte», es buena señal: el programa desaconseja la mayoría de las apuestas.

### 6. Los roles (1 min)

**Haz:** con la cuenta nueva, escribe `http://localhost:8090/usuarios`: «No tienes permiso». Cierra la sesión y entra como `admin`: aparecen «Datos» y «Usuarios».

**Di:** «El permiso no se comprueba solo en la página. El gateway también lo mira en cada petición.»

En «Datos», enseña las fuentes y los lotes: «ms-carga-datos descarga y deja cada descarga guardada como un lote. Si el núcleo está apagado, los lotes esperan y se entregan cuando vuelve.»

### 7. Apagar un servicio ★ (2 min)

Es la parte más importante.

**Haz:**

1. En Docker Desktop, dentro de `apuestas-universidad`, pulsa *Stop* en `ms-apuestas`.
2. Espera unos 15 segundos y recarga Eureka: MS-APUESTAS ya no está.
3. En el panel, «Mis apuestas» dice «MS-APUESTAS no está disponible ahora».
4. «Partidos» **sigue funcionando**.
5. Pulsa *Start* y espera medio minuto: «Mis apuestas» vuelve, con la apuesta guardada.

**Di:** «En un programa de un solo bloque, un fallo así lo tira todo. Aquí solo se pierde una parte, y los datos siguen en su base.»

Si sobra tiempo, apaga `ms-usuarios`: nadie nuevo puede entrar, pero quien ya entró sigue trabajando, porque el token se puede comprobar sin ese servicio.

### 8. Cierre (1 min)

**Di:** «El modelo no le gana a las casas de apuestas: lo medí y lo dice la documentación. El objetivo era separar el programa y que aguante la caída de una parte.»

## Preguntas probables

| Pregunta | Respuesta |
|---|---|
| ¿Por qué solo tres microservicios? | Son las partes con un trabajo propio y datos propios. El análisis y el modelo leen los mismos datos casi siempre: separarlos solo añadiría llamadas |
| ¿Qué es entonces el núcleo? | El programa que ya existía, sin esas tres partes. No lo cuento como microservicio |
| ¿Cada uno tiene su base? | Sí, cuatro contenedores de PostgreSQL: tres de los microservicios y el del núcleo. Ninguno entra en la base de otro |
| ¿Cómo se relaciona una apuesta con su usuario sin clave foránea? | Guarda el número del usuario, que llega en una cabecera que pone el gateway. También una copia del nombre de los equipos, para enseñar el historial aunque el núcleo esté apagado |
| ¿Puedo ver las apuestas de otro? | No. El usuario sale del token, nunca de lo que manda el navegador |
| ¿Y si alguien falsifica el token? | La firma no coincide y el gateway responde 401 |
| ¿Y si alguien llama a un servicio sin pasar por el gateway? | Sus puertos no salen de la red de Docker y, además, piden una clave interna |
| ¿Qué pasa si se cae Eureka? | Todo sigue con las últimas direcciones conocidas |
| ¿Y si se cae el gateway? | No se puede usar nada: es la única entrada. Se arreglaría con varias copias y un balanceador delante |
| ¿Y si un lote llega dos veces? | El núcleo apunta el número de cada lote y no lo guarda dos veces |
| ¿Cuándo se nota que desactivas una cuenta? | En 30 segundos como mucho: es lo que el gateway recuerda cada cuenta |
| ¿Por qué Python, y Eureka en Java? | El curso no exige lenguaje y el programa ya era de Python. Eureka es la pieza original de Spring Cloud |
| ¿Cómo lo pruebas? | Cada servicio tiene sus pruebas, y `infra/probar.sh` recorre todo y apaga los servicios uno a uno |

## Para enseñar las bases de datos

Solo si lo piden. En una terminal:

```bash
docker exec apuestas-universidad-usuarios-db-1 psql -U usuarios -d usuarios_db -c "\dt"
docker exec apuestas-universidad-apuestas-db-1 psql -U apuestas -d apuestas_db -c "\dt"
docker exec apuestas-universidad-carga-db-1 psql -U carga -d carga_db -c "\dt"
```

Cada una tiene solo sus tablas: `usuario`; `apuesta`, `recomendacion` y `seleccion`; `ejecucion`, `lote`, `sincronizacion` y `tarea`.

## Cuidado con

- **Cinco contraseñas mal seguidas** bloquean la cuenta 15 minutos.
- **«Sincronizar» en plena demostración:** tarda unos 10 minutos. Hazlo antes.
- **`docker compose down -v`** borra todas las bases. No lo uses.

## Capturas

| Paso | Captura |
|---|---|
| 2. Eureka con todo encendido | ![Eureka con los cinco servicios](capturas/08-eureka.png) |
| 4. Crear cuenta | ![Formulario de crear cuenta](capturas/01-crear-cuenta.png) |
| 4. Mi cuenta, con la banca guardada | ![Mi cuenta](capturas/02-mi-cuenta.png) |
| 5. Hoy: casi todo se descarta | ![Portada sin apuesta del día](capturas/03-hoy.png) |
| 5. Partidos | ![Lista de partidos](capturas/04-partidos.png) |
| 5. Análisis de un partido | ![Alineaciones previstas](capturas/05-analisis.png) |
| 5. Apuesta evaluada y registrada | ![Resultado de evaluar una cuota](capturas/06-registrar-apuesta.png) |
| 5. Mis apuestas | ![La apuesta, pendiente](capturas/07-mis-apuestas.png) |
| 6. Usuarios, solo para el administrador | ![Lista de cuentas](capturas/12-usuarios.png) |
| 6. Datos, solo para el administrador | ![Fuentes y lotes](capturas/13-datos.png) |
| 7. Eureka sin ms-apuestas | ![Eureka con cuatro servicios](capturas/09-eureka-sin-apuestas.png) |
| 7. «Mis apuestas» avisa | ![Aviso de servicio no disponible](capturas/10-sin-apuestas.png) |
| 7. «Partidos» sigue funcionando | ![Partidos sin ms-apuestas](capturas/11-partidos-siguen.png) |
