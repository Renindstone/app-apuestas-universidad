"""Los días van en hora de Lima; en la base, todo está en UTC."""

from datetime import UTC, date, datetime, time, timedelta

from app.config import LIMA


def ahora() -> datetime:
    return datetime.now(UTC)


def dia_de(momento: datetime) -> date:
    return momento.astimezone(LIMA).date()


def limites(dia: date) -> tuple[datetime, datetime]:
    inicio = datetime.combine(dia, time(), LIMA)
    return inicio, inicio + timedelta(days=1)


def local(momento: datetime) -> str:
    return momento.astimezone(LIMA).strftime("%Y-%m-%d %H:%M")


def temporada_actual() -> int:
    """Las temporadas europeas empiezan en julio: en diciembre de 2026, la 2026."""
    hoy = dia_de(ahora())
    return hoy.year if hoy.month >= 7 else hoy.year - 1
