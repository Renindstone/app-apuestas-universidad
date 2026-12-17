"""Las tablas de carga_db: qué se descargó y qué falta por entregar. Los partidos son del núcleo; aquí solo están de paso."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Identity, String, Text, Uuid, create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from app import fechas
from app.config import ajustes

motor = create_engine(ajustes.database_url, pool_pre_ping=True)
Sesion = sessionmaker(motor, expire_on_commit=False)


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True)}


class Ejecucion(Base):
    """Una descarga: bien o mal, queda anotada."""

    __tablename__ = "ejecucion"
    id: Mapped[int] = mapped_column(primary_key=True)
    fuente: Mapped[str] = mapped_column(String(12), index=True)  # fdco | bsd
    tarea: Mapped[str] = mapped_column(String(60))
    inicio: Mapped[datetime] = mapped_column(default=lambda: fechas.ahora(), index=True)
    fin: Mapped[datetime | None]
    estado: Mapped[str] = mapped_column(String(10), default="en_curso")  # en_curso | ok | error
    filas: Mapped[int] = mapped_column(default=0)
    peticiones: Mapped[int] = mapped_column(default=0)  # las que salieron a internet, también si fallaron
    error: Mapped[str | None] = mapped_column(Text)


class Lote(Base):
    """Lo descargado, hasta que el núcleo lo recibe."""

    __tablename__ = "lote"
    # Un UUID y no un número: si se borra esta base, los nuevos no se confunden con los que el núcleo ya recibió
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    orden: Mapped[int] = mapped_column(Identity(), unique=True)
    ejecucion_id: Mapped[int] = mapped_column(ForeignKey("ejecucion.id", ondelete="CASCADE"), index=True)
    tipo: Mapped[str] = mapped_column(String(12))  # calendario | resultados | cuotas | detalle
    contenido: Mapped[dict] = mapped_column(JSONB)
    estado: Mapped[str] = mapped_column(String(10), default="pendiente", index=True)  # pendiente | entregado | error
    intentos: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None] = mapped_column(Text)
    creado_en: Mapped[datetime] = mapped_column(default=lambda: fechas.ahora())
    entregado_en: Mapped[datetime | None]


class Tarea(Base):
    """Última vez que cada tarea diaria terminó bien: sirve para recuperar las que no corrieron."""

    __tablename__ = "tarea"
    nombre: Mapped[str] = mapped_column(String(20), primary_key=True)
    ultimo_exito: Mapped[datetime]


class Sincronizacion(Base):
    """El avance de una sincronización. En la base, para que se vea igual aunque el servicio se reinicie."""

    __tablename__ = "sincronizacion"
    id: Mapped[int] = mapped_column(primary_key=True)
    origen: Mapped[str] = mapped_column(String(8))  # manual | diaria
    inicio: Mapped[datetime] = mapped_column(default=lambda: fechas.ahora())
    fin: Mapped[datetime | None]
    paso: Mapped[str | None] = mapped_column(String(20))
    hechos: Mapped[int] = mapped_column(default=0)
    total: Mapped[int]
    error: Mapped[str | None] = mapped_column(Text)
