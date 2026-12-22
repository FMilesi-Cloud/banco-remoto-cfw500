"""Edición individual de parámetros del CFW500 con verificación por lectura."""

import asyncio
from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path
from threading import Lock
from typing import Literal
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .arduino import ArduinoReles
from .camara import CamaraUSB, TIPO_MJPEG
from .config import Settings
from .documentos import rutas_documentos
from .parametros import CATALOGO, POR_CLAVE, Parametro
from .telemetria import Telemetria, rutas_telemetria
from .variador import ErrorVariador, SinComunicacion, VariadorModbus, VariadorSimulado

STATIC = Path(__file__).parent / "static"


class Cambio(BaseModel):
    valor: Decimal = Field(max_digits=5, decimal_places=3)
    perfil: Literal["general", "softplc", "rapp"] = "general"


def crear_app(settings: Settings | None = None) -> FastAPI:
    s = settings or Settings()
    variador = (VariadorModbus(s.puerto_serie, s.baudios, s.paridad, s.bits_parada,
                              s.direccion, s.timeout_s, s.pausa_s)
                if s.fuente == "modbus" else VariadorSimulado())
    operaciones = Lock()
    puerto_arduino = s.puerto_arduino.strip()
    reles = ArduinoReles(puerto_arduino) if puerto_arduino and s.fuente == "modbus" else None
    telemetria = Telemetria(variador, operaciones, s.fuente, s.mando_habilitado, s.funciones_di_virtuales,
                             reles, s.dac_fondo_escala_mv)
    indices = {"motor": s.camara_motor_usb, "tablero": s.camara_tablero_usb}
    capturas: dict[int, CamaraUSB] = {}

    async def vigilar_mando():
        while True:
            await asyncio.sleep(0.25)
            await asyncio.to_thread(telemetria.vigilar)

    @asynccontextmanager
    async def ciclo_de_vida(app: FastAPI):
        vigilancia = asyncio.create_task(vigilar_mando())
        try:
            for indice in set(indices.values()) - {None}:
                capturas[indice] = CamaraUSB(indice, s.camara_ancho, s.camara_alto, s.camara_fps)
            yield
        finally:
            vigilancia.cancel()
            await asyncio.gather(vigilancia, return_exceptions=True)
            await asyncio.to_thread(telemetria.vigilar, True)
            await asyncio.gather(asyncio.to_thread(variador.cerrar),
                                 *(asyncio.to_thread(camara.cerrar) for camara in capturas.values()))
            capturas.clear()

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
            "parametros": [par.informacion() for par in CATALOGO],
        }

    @app.get("/api/camaras")
    async def estado_camaras():
        estado = {}
        for nombre, indice in indices.items():
            resolucion = capturas[indice].resolucion() if indice in capturas else None
            estado[nombre] = {"configurada": indice is not None, "con_senal": resolucion is not None,
                              "resolucion": resolucion}
        return estado

    @app.get("/camara/{nombre}")
    async def ver_camara(nombre: str):
        indice = indices.get(nombre)
        if indice not in capturas:
            raise HTTPException(404, "Cámara no configurada.")
        return StreamingResponse(
            capturas[indice].transmitir(), media_type=TIPO_MJPEG,
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    def buscar(p: int, perfil: str) -> Parametro:
        par = POR_CLAVE.get((p, perfil))
        if par is None:
            raise HTTPException(422, "El parámetro no figura en el catálogo para ese perfil.")
        return par

    def validar_perfil(par: Parametro) -> None:
        if par.perfil != "general":
            perfil_actual = {0: "softplc", 1: "rapp"}.get(variador.leer(1003))
            if perfil_actual != par.perfil:
                raise HTTPException(409, f"{par.codigo} requiere el perfil {par.perfil} en P1003.")

    @app.get("/api/parametros/{p}")
    def leer(p: int, perfil: Literal["general", "softplc", "rapp"] = "general"):
        par = buscar(p, perfil)
        with operaciones:
            if telemetria.pendiente:
                raise HTTPException(409, "Hay una parada del variador pendiente de confirmar.")
            try:
                validar_perfil(par)
                crudo = variador.leer(p)
            except ErrorVariador as e:
                codigo = 503 if isinstance(e, SinComunicacion) else 409
                raise HTTPException(codigo, f"No se pudo leer {par.codigo}. {e}") from e
        return {"codigo": par.codigo, "valor": par.a_valor(crudo), "crudo": crudo, "fuente": s.fuente,
                "unidad": par.unidad, "opcion": par.opciones.get(str(crudo))}

    @app.post("/api/parametros/{p}")
    def aplicar(p: int, cambio: Cambio, request: Request):
        origen = request.headers.get("origin")
        if origen is not None and urlparse(origen).netloc != request.headers.get("host"):
            raise HTTPException(403, "Origen no permitido.")

        par = buscar(p, cambio.perfil)
        try:
            solicitado = par.a_crudo(cambio.valor)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e

        with operaciones:
            if telemetria.verificacion_ai1 is not None:
                raise HTTPException(409, "Esperá a que termine la verificación de AI1.")
            if telemetria.con_mando:
                raise HTTPException(409, "Detené el mando de Telemetría antes de modificar parámetros.")
            try:
                validar_perfil(par)
                anterior = variador.leer(p)
                if anterior != solicitado:
                    if par.requiere_parada and variador.leer(680) & (1 << 8):
                        raise HTTPException(409, f"{par.codigo} solo se puede cambiar con el motor parado.")
                    if par.modos and variador.leer(202) not in par.modos:
                        raise HTTPException(409, f"{par.codigo} no corresponde al modo de control activo (P0202).")
                    if p == 133 and solicitado >= variador.leer(134):
                        raise HTTPException(422, "P0133 debe ser menor que P0134.")
                    if p == 134 and solicitado <= variador.leer(133):
                        raise HTTPException(422, "P0134 debe ser mayor que P0133.")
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

    app.include_router(rutas_telemetria(telemetria))
    app.include_router(rutas_documentos(s.carpeta_documentos))
    app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
    return app
