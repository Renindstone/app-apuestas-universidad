"""Candados de PostgreSQL: valen también entre dos copias del servicio, y se sueltan solos si una se apaga."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import func, select

from app.modelos import motor

DESCARGA, ENTREGA = 8_100_000, 8_100_001


@contextmanager
def candado(numero: int) -> Iterator[bool]:
    """True si se consiguió; False si ya lo tiene otro. Nunca espera."""
    with motor.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        mio = c.scalar(select(func.pg_try_advisory_lock(numero)))
        try:
            yield mio
        finally:
            if mio:
                c.scalar(select(func.pg_advisory_unlock(numero)))
