"""Edición individual de parámetros del CFW500 con verificación por lectura."""

from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path
from threading import Lock
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import Settings
from .parametros import EDITABLES
from .variador import ErrorVariador, SinComunicacion, VariadorModbus, VariadorSimulado

STATIC = Path(__file__).parent / "static"


class Cambio(BaseModel):
    valor: Decimal = Field(max_digits=5, decimal_places=1)


def crear_app(settings: Settings | None = None) -> FastAPI:
    s = settings or Settings()
    variador = (VariadorModbus(s.puerto_serie, s.baudios, s.paridad, s.bits_parada,
                              s.direccion, s.timeout_s, s.pausa_s)
                if s.fuente == "modbus" else VariadorSimulado())
    operaciones = Lock()

    @asynccontextmanager
    async def ciclo_de_vida(app: FastAPI):
        try:
            yield
        finally:
            variador.cerrar()

    app = FastAPI(
        lifespan=ciclo_de_vida,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        telemetry={"logs": False, "tracing": False, "metrics": False},
    )

    @app.middleware("http")
    async def cabeceras(request: Request, call_next):
        respuesta = await call_next(request)
        respuesta.headers["X-Content-Type-Options"] = "nosniff"
        respuesta.headers["Referrer-Policy"] = "no-referrer"
        respuesta.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
        respuesta.headers.setdefault("Cache-Control", "no-cache")
        return respuesta

    @app.get("/api/info")
    def info():
        return {
            "fuente": s.fuente,
            "parametros": [
                {"p": par.p, "codigo": par.codigo, "nombre": par.nombre, "unidad": par.unidad,
                 "minimo": par.minimo, "maximo": par.maximo, "dec": par.dec}
                for par in EDITABLES.values()
            ],
        }

    @app.post("/api/parametros/{p}")
    def aplicar(p: int, cambio: Cambio, request: Request):
        origen = request.headers.get("origin")
        if origen is not None and urlparse(origen).netloc != request.headers.get("host"):
            raise HTTPException(403, "Origen no permitido.")

        par = EDITABLES.get(p)
        if par is None:
            raise HTTPException(422, "Este parámetro no está habilitado para edición.")
        try:
            solicitado = par.a_crudo(cambio.valor)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e

        with operaciones:
            try:
                anterior = variador.leer(p)
                if anterior != solicitado:
                    if p == 133 and solicitado >= variador.leer(134):
                        raise HTTPException(422, "La velocidad mínima debe ser menor que la máxima del variador.")
                    if p == 134 and solicitado <= variador.leer(133):
                        raise HTTPException(422, "La velocidad máxima debe ser mayor que la mínima del variador.")
            except ErrorVariador as e:
                codigo = 503 if isinstance(e, SinComunicacion) else 409
                raise HTTPException(codigo, f"No se pudo completar la lectura previa de {par.codigo}. "
                                            f"No se envió la escritura. {e}") from e

            if anterior == solicitado:
                estado, leido = "sin_cambio", anterior
            else:
                error_escritura = None
                try:
                    variador.escribir(p, solicitado)
                except SinComunicacion as e:
                    # El equipo pudo aplicar el valor y perderse el acuse. Solo se repite la lectura.
                    error_escritura = e
                except ErrorVariador as e:
                    raise HTTPException(409, f"El variador rechazó la escritura de {par.codigo}. {e}") from e
                try:
                    leido = variador.leer(p)
                except ErrorVariador as e:
                    codigo = 503 if isinstance(e, SinComunicacion) else 409
                    raise HTTPException(codigo, f"No se pudo verificar {par.codigo}. "
                                                f"El valor pudo haber cambiado. {e}") from e
                estado = "confirmado" if leido == solicitado else "no_coincide"
                if error_escritura is not None and estado == "no_coincide":
                    raise HTTPException(409, f"No se confirmó la escritura de {par.codigo}. "
                                             f"El variador devolvió {par.a_valor(leido):g} {par.unidad}.") from error_escritura

        return {
            "codigo": par.codigo,
            "unidad": par.unidad,
            "estado": estado,
            "anterior": par.a_valor(anterior),
            "solicitado": par.a_valor(solicitado),
            "leido": par.a_valor(leido),
            "fuente": s.fuente,
        }

    app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
    return app
