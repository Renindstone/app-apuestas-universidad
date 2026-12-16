"""La base de datos de este servicio (usuarios_db). Ningún otro servicio la lee."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Index, Numeric, String, create_engine, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from app.config import ajustes

ADMIN, APOSTADOR = "ADMIN", "APOSTADOR"

motor = create_engine(ajustes.database_url, pool_pre_ping=True)
Sesion = sessionmaker(motor, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Usuario(Base):
    __tablename__ = "usuario"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre_usuario: Mapped[str] = mapped_column(String(30))
    correo: Mapped[str] = mapped_column(String(100))
    clave_hash: Mapped[str] = mapped_column(String(60))
    rol: Mapped[str] = mapped_column(String(10), default=APOSTADOR)
    activo: Mapped[bool] = mapped_column(default=True)
    banca: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    moneda: Mapped[str] = mapped_column(String(3), default="PEN")
    intentos_fallidos: Mapped[int] = mapped_column(default=0)
    bloqueado_hasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ultimo_acceso: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# «Ana» y «ana» son la misma cuenta. Lo garantiza la base, también si llegan dos registros a la vez
Index("uq_usuario_nombre", func.lower(Usuario.nombre_usuario), unique=True)
Index("uq_usuario_correo", func.lower(Usuario.correo), unique=True)
