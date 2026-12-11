"""Lecturas en vivo y mando de marcha por la interfaz serie del banco."""

from contextlib import suppress
from threading import Lock
from time import monotonic
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from .parametros import POR_CLAVE
from .variador import ErrorVariador, RangoNoDisponible, SinComunicacion

REGISTROS = (1, 2, 3, 4, 5, 7, 9, 10, 11, 30)
PALABRA_CONTROL = 682
ESTADO_LOGICO = 680
MARCHA = 1
HABILITACION = 1 << 1
GIRANDO = 1 << 8
REMOTO = 1 << 12
PLAZO_SESION_S = 5.0


class Orden(BaseModel):
    marcha: bool
    sesion: str = Field(pattern=r"^[0-9a-f]{32}$")


class Telemetria:
    def __init__(self, variador, operaciones: Lock, fuente: str, habilitada: bool) -> None:
        self.variador, self.operaciones, self.fuente = variador, operaciones, fuente
        self.habilitada = habilitada or fuente == "simulador"
        self.sesion = None
        self.hasta = 0.0
        self.parada = None
        self.pendiente = False
        self.bloque = True
        self.formato = None
        self.renovar_formato = 0.0

    @property
    def con_mando(self) -> bool:
        return self.parada is not None

    def _parar(self) -> None:
        if not self.con_mando:
            return
        self.pendiente = True
        self.variador.escribir(PALABRA_CONTROL, self.parada)
        if self.variador.leer(PALABRA_CONTROL) & MARCHA:
            raise SinComunicacion("La parada sigue sin confirmar.")
        self.parada = self.sesion = None
        self.pendiente = False

    def revisar_sesion(self, cerrar: bool = False) -> None:
        with self.operaciones:
            if self.con_mando and (cerrar or self.pendiente or monotonic() >= self.hasta):
                with suppress(ErrorVariador):
                    self._parar()

    def ordenar(self, orden: Orden) -> dict:
        with self.operaciones:
            if not orden.marcha:
                self._parar()
                return {"marcha": False}
            if not self.habilitada:
                raise HTTPException(403, "El mando del banco físico está deshabilitado en la mini PC.")
            if self.con_mando:
                if self.sesion == orden.sesion and not self.pendiente:
                    return {"marcha": True}
                raise HTTPException(409, "Ya hay un mando activo o una parada pendiente.")

            estado = self.variador.leer(ESTADO_LOGICO)
            if self.variador.leer(6) != 0 or estado & (GIRANDO | (1 << 1)):
                raise HTTPException(409, "El variador debe estar listo, parado y sin una orden de marcha activa.")
            if self.fuente == "modbus":
                seleccion = 227 if estado & REMOTO else 224
                if self.variador.leer(seleccion) != 2:
                    raise HTTPException(409, f"P{seleccion:04d} debe seleccionar marcha/parada por Serie/USB.")
                if self.variador.leer(313) != 1 or not 10 <= self.variador.leer(314) <= 30:
                    raise HTTPException(409, "Configurá el watchdog serie para parar por rampa (P0313 = 1 y P0314 de 1,0 a 3,0 s).")

            palabra = self.variador.leer(PALABRA_CONTROL)
            if palabra & (MARCHA | (1 << 3) | (1 << 6) | (1 << 7)):
                raise HTTPException(409, "La palabra serie tiene una orden de marcha, JOG, parada rápida o rearme activa.")
            self.parada = (palabra | HABILITACION) & ~MARCHA
            self.sesion = orden.sesion
            self.hasta = monotonic() + PLAZO_SESION_S
            try:
                self.variador.escribir(PALABRA_CONTROL, self.parada | MARCHA)
                leida = self.variador.leer(PALABRA_CONTROL)
                if (leida & (MARCHA | HABILITACION)) != (MARCHA | HABILITACION):
                    raise SinComunicacion("El variador no confirmó la orden de marcha.")
            except ErrorVariador:
                with suppress(ErrorVariador):
                    self._parar()
                raise
            return {"marcha": True}

    def muestra(self, sesion: str | None) -> dict:
        with self.operaciones:
            ahora = monotonic()
            if self.con_mando:
                if self.pendiente or ahora >= self.hasta:
                    self._parar()

            if ahora >= self.renovar_formato:
                self.renovar_formato = ahora + 5
                with suppress(ErrorVariador):
                    unidad, dec = self._leer_una_vez(209), self._leer_una_vez(210)
                    unidades = POR_CLAVE[209, "general"].opciones
                    self.formato = (unidades.get(str(unidad), ""), dec) if 0 <= dec <= 3 else None
            crudos = {}
            error = None
            if self.bloque and self.fuente == "modbus":
                try:
                    crudos.update(enumerate(self.variador.leer_bloque(1, 11, intentos=1), 1))
                except RangoNoDisponible:
                    self.bloque = False
                except SinComunicacion as e:
                    error = str(e)
            if not crudos:
                for p in (r for r in REGISTROS if r != 30):
                    try:
                        crudos[p] = self._leer_una_vez(p)
                    except ErrorVariador as e:
                        error = str(e)
                        if isinstance(e, SinComunicacion) and not crudos:
                            break
            try:
                crudos[30] = self._leer_una_vez(30)
            except ErrorVariador as e:
                error = str(e)
            if self.con_mando:
                if not crudos or monotonic() >= self.hasta:
                    self._parar()
                elif self.sesion == sesion:
                    self.hasta = monotonic() + PLAZO_SESION_S

            lecturas = []
            for p in REGISTROS:
                par = POR_CLAVE[p, "general"]
                unidad = par.unidad
                valor = par.a_valor(crudos[p]) if p in crudos else None
                if p in (1, 2):
                    unidad, dec = self.formato or ("registro", 0)
                    if valor is not None:
                        valor = crudos[p] / 10 ** dec
                lecturas.append({"codigo": par.codigo, "valor": valor, "unidad": unidad})
            return {"lecturas": lecturas, "error": error, "habilitada": self.habilitada,
                    "marcha": self.con_mando and not self.pendiente, "pendiente": self.pendiente,
                    "propia": self.sesion == sesion and sesion is not None, "fuente": self.fuente}

    def _leer_una_vez(self, p: int) -> int:
        if self.fuente == "modbus":
            return self.variador.leer(p, intentos=1)
        return self.variador.leer(p)


def rutas_telemetria(telemetria: Telemetria) -> APIRouter:
    router = APIRouter(prefix="/api/telemetria")

    @router.get("")
    def leer(request: Request):
        try:
            return telemetria.muestra(request.headers.get("X-Sesion-Telemetria"))
        except ErrorVariador as e:
            raise HTTPException(503, str(e)) from e

    @router.post("/mando")
    def mando(orden: Orden, request: Request):
        origen = request.headers.get("origin")
        if origen is not None and urlparse(origen).netloc != request.headers.get("host"):
            raise HTTPException(403, "Origen no permitido.")
        try:
            return telemetria.ordenar(orden)
        except ErrorVariador as e:
            raise HTTPException(503 if isinstance(e, SinComunicacion) else 409, str(e)) from e

    return router
