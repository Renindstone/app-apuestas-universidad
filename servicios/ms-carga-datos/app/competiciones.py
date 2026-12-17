"""Qué ligas se descargan y cómo las llama cada fuente.

Es una copia de lo que necesita este servicio de `src/apuestas/core/competitions.py`: los servicios no comparten código. Una
prueba compara las dos, para que una liga nueva no se quede a medias.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Competicion:
    codigo: str
    fd: str | None = None  # football-data: archivo por temporada
    fd_extra: str | None = None  # football-data: un solo archivo con todas las temporadas
    bsd: int | None = None
    por_ano: bool = False  # se juega de marzo a noviembre: la temporada es un año natural
    # Torneos que no hay cada año: año en que empieza nuestra temporada -> año con que lo identifica BSD
    ediciones: tuple[tuple[int, int], ...] | None = None

    def ano_bsd(self, ano: int) -> int | None:
        return ano if self.ediciones is None else dict(self.ediciones).get(ano)


COMPETICIONES = [
    Competicion("EPL", fd="E0", bsd=1), Competicion("BUN", fd="D1", bsd=5), Competicion("LAL", fd="SP1", bsd=3),
    Competicion("SA", fd="I1", bsd=4), Competicion("L1", fd="F1", bsd=6), Competicion("POR", fd="P1", bsd=2),
    Competicion("BEL", fd="B1", bsd=14), Competicion("TUR", fd="T1", bsd=11), Competicion("NED", fd="N1", bsd=10),
    Competicion("UCL", bsd=7), Competicion("UNL", bsd=64, ediciones=((2024, 2024), (2026, 2026))),
    # Solo para comparar la fuerza entre ligas
    Competicion("SCO", fd="SC0"), Competicion("GRE", fd="G1"), Competicion("ENG2", fd="E1"), Competicion("GER2", fd="D2"),
    Competicion("ESP2", fd="SP2"), Competicion("AUT", fd_extra="AUT"), Competicion("DEN", fd_extra="DNK"),
    Competicion("NOR", fd_extra="NOR", por_ano=True), Competicion("SUI", fd_extra="SWZ"), Competicion("POL", fd_extra="POL"),
    Competicion("SWE", fd_extra="SWE", por_ano=True), Competicion("ROU", fd_extra="ROU"), Competicion("FIN", fd_extra="FIN", por_ano=True),
    Competicion("IRL", fd_extra="IRL", por_ano=True), Competicion("UEL", bsd=8), Competicion("UECL", bsd=83),
    Competicion("WCQ", bsd=58, ediciones=((2025, 2026),)), Competicion("WC", bsd=27, ediciones=((2025, 2026),)),
    Competicion("EURO", bsd=66, ediciones=((2023, 2024),)),
]
