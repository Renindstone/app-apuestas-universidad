"""Qué se baja de cada fuente. Cada descarga queda anotada en `ejecucion` y deja sus lotes listos para entregar.

Aquí no se habla con el núcleo: descargar y entregar son dos cosas distintas, y una puede fallar sin la otra.
"""

import logging
from collections.abc import Callable, Iterable
from datetime import UTC, datetime, time

from sqlalchemy import func, select, update

from app import bsd, cliente, fechas, football_data
from app.competiciones import COMPETICIONES
from app.config import ajustes
from app.datos import FMMatch, a_json
from app.modelos import Ejecucion, Lote, Sesion

log = logging.getLogger("uvicorn.error")
FDCO, BSD = "fdco", "bsd"
Guardar = Callable[[str, dict], None]
# Con estos no tiene sentido seguir pidiendo a la misma fuente
PARAR = (cliente.FuenteBloqueada, cliente.CupoAgotado, cliente.FuenteCaida)


# --------------------------------------------------------------------------- anotar y contar


def gastadas_hoy() -> int:
    """Peticiones a BSD de hoy. Su día empieza a las 00:00 UTC, las 19:00 de Lima."""
    desde = datetime.combine(fechas.ahora().astimezone(UTC).date(), time(), UTC)
    with Sesion() as s:
        return s.scalar(select(func.coalesce(func.sum(Ejecucion.peticiones), 0)).where(Ejecucion.fuente == BSD, Ejecucion.inicio >= desde))


def _contador(ejecucion_id: int, fuente: str) -> Callable[[], None]:
    def contar() -> None:
        if fuente == BSD and gastadas_hoy() >= ajustes.bsd_max_dia:
            raise cliente.CupoAgotado(f"Ya se usaron las {ajustes.bsd_max_dia} peticiones de hoy a BSD. Sigue a las 19:00.")
        with Sesion.begin() as s:
            s.execute(update(Ejecucion).where(Ejecucion.id == ejecucion_id).values(peticiones=Ejecucion.peticiones + 1))
    return contar


def _ejecutar(fuente: str, tarea: str, bajar: Callable[[Guardar], int]) -> tuple[int, Exception | None]:
    """Anota cómo fue. Un fallo no detiene las demás descargas: se devuelve."""
    with Sesion.begin() as s:
        e = Ejecucion(fuente=fuente, tarea=tarea)
        s.add(e)

    def guardar(tipo: str, contenido: dict) -> None:
        with Sesion.begin() as s:
            s.add(Lote(ejecucion_id=e.id, tipo=tipo, contenido=contenido))

    ficha = cliente.antes_de_pedir.set(_contador(e.id, fuente))
    filas, fallo = 0, None
    try:
        filas = bajar(guardar)
    except _AMedias as a:
        filas, fallo = a.filas, a.fallo
    except Exception as x:  # noqa: BLE001 - una fuente rota no puede parar a las demás
        fallo = x
    finally:
        cliente.antes_de_pedir.reset(ficha)
    if fallo:
        if isinstance(fallo, (*PARAR, RuntimeError, cliente.NoExiste)):
            log.warning("%s, %s: %s", fuente, tarea, fallo)
        else:
            log.error("%s, %s", fuente, tarea, exc_info=fallo)
    with Sesion.begin() as s:
        s.execute(update(Ejecucion).where(Ejecucion.id == e.id).values(
            fin=fechas.ahora(), estado="error" if fallo else "ok", filas=filas, error=fallo and (str(fallo) or type(fallo).__name__)[:500]))
    return filas, fallo


class _AMedias(Exception):
    """Falló, pero parte de lo bajado vale."""

    def __init__(self, filas: int, fallo: Exception):
        self.filas, self.fallo = filas, fallo


# --------------------------------------------------------------------------- las descargas


def calendarios(anos: list[int]) -> int:
    """Partidos de cada liga, jugados y por jugar (BSD)."""
    total = 0
    for c in COMPETICIONES if ajustes.bsd_clave else ():
        suyos = [a for a in anos if c.ano_bsd(a) is not None]
        if c.bsd is None or not suyos:
            continue

        def bajar(guardar: Guardar, c=c, suyos=suyos) -> int:
            temporadas = {a: bsd.calendario(c.bsd, c.ano_bsd(a), actual=a >= fechas.temporada_actual()) for a in suyos}
            return _guardar_temporadas(guardar, "calendario", c.codigo, temporadas)

        filas, fallo = _ejecutar(BSD, f"calendario {c.codigo} {_rango(suyos)}", bajar)
        total += filas
        if isinstance(fallo, PARAR):
            break
    return total


def resultados(anos: list[int]) -> int:
    """Resultados, estadísticas y cuotas de cierre de cada liga (football-data)."""
    total = 0
    for c in COMPETICIONES:
        if not (c.fd or c.fd_extra):
            continue

        def bajar(guardar: Guardar, c=c) -> int:
            if c.fd_extra:  # la temporada europea 2026-27 abarca los años naturales 2026 y 2027
                temporadas = football_data.liga_extra(c.fd_extra, {*anos, *(a + 1 for a in anos if c.por_ano)})
            else:
                temporadas = {a: f for a in anos if (f := _temporada(c.fd, a))}
            return _guardar_temporadas(guardar, "resultados", c.codigo, temporadas)

        filas, fallo = _ejecutar(FDCO, f"{c.codigo} {_rango(anos)}", bajar)
        total += filas
        if isinstance(fallo, PARAR):
            break
    return total


def _temporada(liga: str, ano: int) -> list:
    try:
        return football_data.temporada(liga, ano, actual=ano >= fechas.temporada_actual())
    except cliente.NoExiste:  # aún no publicaron el archivo de esa temporada
        return []


def _rango(anos: list[int]) -> str:
    return str(anos[0]) if len(anos) == 1 else f"{min(anos)}-{max(anos)}"


def _guardar_temporadas(guardar: Guardar, tipo: str, codigo: str, temporadas: dict[int, list]) -> int:
    llenas = {str(a): [a_json(x) for x in filas] for a, filas in temporadas.items() if filas}
    if llenas:
        guardar(tipo, {"competition": codigo, "seasons": llenas})
    return sum(map(len, llenas.values()))


def cuotas() -> int:
    """Próximos partidos con sus cuotas (football-data)."""
    def bajar(guardar: Guardar) -> int:
        filas = [a_json(x) for x in football_data.proximos()]
        if filas:
            guardar("cuotas", {"rows": filas})
        return len(filas)

    return _ejecutar(FDCO, "próximos partidos", bajar)[0]


def detalles(partidos: Iterable[dict], caduca: float | None) -> int:
    """Alineaciones, bajas, árbitro y estadísticas de los partidos que pide el núcleo (BSD). Un lote por partido: lo que se bajó
    se queda aunque falle el siguiente."""
    partidos = list(partidos)
    if not partidos or not ajustes.bsd_clave:
        return 0

    def bajar(guardar: Guardar) -> int:
        hechos, fallos = 0, []
        for p in partidos:
            sabido = p["known"] and FMMatch(**p["known"] | {"kickoff_utc": datetime.fromisoformat(p["known"]["kickoff_utc"])})
            try:
                detalle = bsd.detalle(p["bsd_id"], sabido, caduca, p["stats_only"])
            except PARAR as e:
                raise _AMedias(hechos, e) from e
            except Exception as e:  # noqa: BLE001 - un partido con datos raros no detiene a los demás
                log.warning("Detalle del partido %s: %s", p["match_id"], e)
                fallos.append(e)
                continue
            guardar("detalle", {"match_id": p["match_id"], "stats_only": p["stats_only"], "detail": a_json(detalle)})
            hechos += 1
        if fallos:
            raise _AMedias(hechos, RuntimeError(f"{len(fallos)} de {len(partidos)} partidos fallaron: {fallos[0]}"))
        return hechos

    return _ejecutar(BSD, f"detalle de {len(partidos)} partidos", bajar)[0]
