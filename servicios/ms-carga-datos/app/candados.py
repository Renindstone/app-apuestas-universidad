"""Candados de PostgreSQL: valen también entre dos copias del servicio, y se sueltan solos si una se apaga."""

import time
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import func, select, text

from app.modelos import motor

DESCARGA, ENTREGA = 8_100_000, 8_100_001


@contextmanager
def candado(numero: int, espera_s: float = 0) -> Iterator[bool]:
    """True si se consiguió; False si ya lo tiene otro. `espera_s`: cuánto se insiste antes de rendirse."""
    with motor.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        limite = time.monotonic() + espera_s
        while not (mio := c.scalar(select(func.pg_try_advisory_lock(numero)))) and time.monotonic() < limite:
            time.sleep(0.05)
        try:
            yield mio
        finally:
            if mio:
                c.scalar(select(func.pg_advisory_unlock(numero)))


def tomado(numero: int) -> bool:
    """Si alguien lo tiene ahora. Se mira sin tocarlo: intentar cogerlo podría estorbar a quien lo necesite."""
    with motor.connect() as c:
        return c.scalar(text("select exists (select 1 from pg_locks where locktype = 'advisory' and classid = 0 and objid = :n and granted "
                             "and database = (select oid from pg_database where datname = current_database()))"), {"n": numero})
