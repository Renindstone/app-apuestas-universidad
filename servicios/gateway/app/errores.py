"""Errores con el mismo formato que los servicios: {"error": "CODIGO", "detalle": "..."}."""

from fastapi.responses import JSONResponse


class ErrorGateway(Exception):
    def __init__(self, estado: int, codigo: str, detalle: str):
        super().__init__(detalle)
        self.estado, self.codigo, self.detalle = estado, codigo, detalle

    def respuesta(self) -> JSONResponse:
        return JSONResponse({"error": self.codigo, "detalle": self.detalle}, self.estado)
