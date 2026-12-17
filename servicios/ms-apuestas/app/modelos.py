"""Las tablas de apuestas_db.

Los usuarios son de ms-usuarios y los partidos, del núcleo: aquí solo se guarda su número, sin clave foránea, y una copia
de los nombres para enseñar el historial aunque el núcleo esté apagado.
"""

from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, String, Text, create_engine, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

from app.config import ajustes

motor = create_engine(ajustes.database_url, pool_pre_ping=True)
Sesion = sessionmaker(motor, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class ConPartido:
    partido_id: Mapped[int] = mapped_column(index=True)
    local: Mapped[str] = mapped_column(String(80))
    visitante: Mapped[str] = mapped_column(String(80))
    liga: Mapped[str] = mapped_column(String(8))
    liga_nombre: Mapped[str] = mapped_column(String(60))
    inicio: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    @property
    def partido(self) -> str:
        return f"{self.local} vs {self.visitante}"


class Recomendacion(ConPartido, Base):
    """Cuota con valor que propuso el sistema (incluye la apuesta del día)."""

    __tablename__ = "recomendacion"
    id: Mapped[int] = mapped_column(primary_key=True)
    creada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    dia: Mapped[date] = mapped_column(Date, index=True)  # en Lima
    local_id: Mapped[int]  # los equipos, para sus escudos
    visitante_id: Mapped[int]
    etapa: Mapped[str] = mapped_column(String(14))  # con qué alineación se calculó
    mercado: Mapped[str] = mapped_column(String(24))
    seleccion: Mapped[str] = mapped_column(String(24))
    linea: Mapped[float | None] = mapped_column(Float)
    casa: Mapped[str] = mapped_column(String(24))
    etiqueta: Mapped[str] = mapped_column(String(160))  # «Más de 2.5 goles»
    cuota: Mapped[float] = mapped_column(Float)
    probabilidad: Mapped[float] = mapped_column(Float)
    cuota_justa: Mapped[float] = mapped_column(Float)
    valor: Mapped[float] = mapped_column(Float)
    confianza: Mapped[float] = mapped_column(Float)
    importe_pct: Mapped[float] = mapped_column(Float)  # parte de la banca que se sugiere
    motivos: Mapped[list] = mapped_column(JSON, default=list)
    estado: Mapped[str] = mapped_column(String(10), default="open", index=True)  # open | withdrawn (retirada) | settled
    pasa_corte: Mapped[bool] = mapped_column(Boolean, default=False)  # en el último cálculo
    es_del_dia: Mapped[bool] = mapped_column(Boolean, default=False)  # la apuesta del día ahora mismo
    # Copia fija de lo que se vio la primera vez que pasó el corte. Los recálculos no la cambian, y es con lo que se
    # cuentan los aciertos y el CLV, también de las retiradas
    anunciada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cuota_anunciada: Mapped[float | None] = mapped_column(Float)
    prob_anunciada: Mapped[float | None] = mapped_column(Float)
    valor_anunciado: Mapped[float | None] = mapped_column(Float)
    # La que cuenta para los aciertos: una por día, la de más puntos (valor × confianza) de las que fueron apuesta del día
    cuenta_del_dia: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    puntos_del_dia: Mapped[float | None] = mapped_column(Float)
    resultado: Mapped[str | None] = mapped_column(String(10))  # win | half_win | push | void | half_loss | loss
    cuota_cierre: Mapped[float | None] = mapped_column(Float)  # justa, sin el margen de la casa
    casa_cierre: Mapped[str | None] = mapped_column(String(16))
    cierre_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    clv: Mapped[float | None] = mapped_column(Float)


class Apuesta(ConPartido, Base):
    """Apuesta que registró un usuario. En una combinada (mercado «combo») el partido es el que termina último."""

    __tablename__ = "apuesta"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(index=True)
    registrada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    casa: Mapped[str] = mapped_column(String(24))
    mercado: Mapped[str] = mapped_column(String(24))
    seleccion: Mapped[str] = mapped_column(String(40))
    linea: Mapped[float | None] = mapped_column(Float)
    jugador_id: Mapped[int | None]
    jugador: Mapped[str | None] = mapped_column(String(80))
    cuota: Mapped[float] = mapped_column(Float)
    importe: Mapped[float] = mapped_column(Float)
    probabilidad: Mapped[float | None] = mapped_column(Float)  # según el modelo, al registrarla
    resultado: Mapped[str | None] = mapped_column(String(10), index=True)
    ganancia: Mapped[float | None] = mapped_column(Float)
    cuota_cierre: Mapped[float | None] = mapped_column(Float)
    clv: Mapped[float | None] = mapped_column(Float)
    notas: Mapped[str | None] = mapped_column(Text)
    selecciones: Mapped[list["Seleccion"]] = relationship(order_by="Seleccion.posicion", cascade="all, delete-orphan")


class Seleccion(ConPartido, Base):
    """Cada parte de una combinada o Bet Builder."""

    __tablename__ = "seleccion"
    id: Mapped[int] = mapped_column(primary_key=True)
    apuesta_id: Mapped[int] = mapped_column(ForeignKey("apuesta.id", ondelete="CASCADE"), index=True)
    posicion: Mapped[int]
    mercado: Mapped[str] = mapped_column(String(24))
    seleccion: Mapped[str] = mapped_column(String(40))
    linea: Mapped[float | None] = mapped_column(Float)
    jugador_id: Mapped[int | None]
    jugador: Mapped[str | None] = mapped_column(String(80))
    cuota: Mapped[float | None] = mapped_column(Float)  # de la selección sola, si se conoce
    cuota_bloque: Mapped[float | None] = mapped_column(Float)  # del Bet Builder de su partido, si se conoce
    probabilidad: Mapped[float | None] = mapped_column(Float)
    resultado: Mapped[str | None] = mapped_column(String(10))
