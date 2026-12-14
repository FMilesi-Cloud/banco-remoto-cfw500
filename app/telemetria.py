"""Lecturas en vivo y mando de marcha por la interfaz serie del banco."""

from contextlib import suppress
from decimal import Decimal
from threading import Lock
from time import monotonic
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from .parametros import POR_CLAVE
from .variador import ESCALA_REFERENCIA, ErrorVariador, RangoNoDisponible, SinComunicacion

REGISTROS = (1, 2, 3, 4, 5, 7, 9, 10, 11, 30)
PALABRA_CONTROL = 682
REFERENCIA_SERIE = 683
ESTADO_LOGICO = 680
MARCHA = 1
HABILITACION = 1 << 1
GIRANDO = 1 << 8
REMOTO = 1 << 12
COMANDO_GIRA = 1 << 1
SUBTENSION = 1 << 13
FALLA = 1 << 15


class Orden(BaseModel):
    marcha: bool


class AjusteReferencia(BaseModel):
    hz: Decimal = Field(ge=0, max_digits=4, decimal_places=1)


class EntradaDigital(BaseModel):
    entrada: int = Field(ge=2, le=4)
    valor: bool


class Telemetria:
    def __init__(self, variador, operaciones: Lock, fuente: str, habilitada: bool) -> None:
        self.variador, self.operaciones, self.fuente = variador, operaciones, fuente
        self.habilitada = habilitada or fuente == "simulador"
        self.estado = None
        self.error_mando = None
        self.parada = None
        self.pendiente = False
        self.bloques = [(1, 11)]
        self.temperatura = None
        self.renovar_temperatura = 0.0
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
        self.parada = self.estado = self.error_mando = None
        self.pendiente = False

    def vigilar(self, cerrar: bool = False) -> None:
        with self.operaciones:
            if not self.con_mando:
                return
            try:
                if cerrar or self.pendiente:
                    self._parar()
                else:
                    self.estado = self._leer_una_vez(ESTADO_LOGICO)
                    self.error_mando = None
            except ErrorVariador as e:
                self.estado = None
                self.error_mando = str(e)

    def estado_multispeed(self) -> dict:
        if self.fuente == "simulador":
            return self.variador.multispeed()
        return {"activo": False, "habilitado": False, "bits": 0,
                "parametro": None, "referencia_hz": None,
                "errores": ["DI2–DI4 físicas sin interfaz de actuación verificada. Disponible en simulador."]}

    def estado_di(self) -> dict:
        if self.fuente == "simulador":
            return self.variador.estado_di()
        return {"habilitadas": False, "entradas": [
            {"entrada": di, "valor": None, "funcion": None, "simulada": False}
            for di in (2, 3, 4)]}

    def seleccionar_di(self, orden: EntradaDigital) -> dict:
        with self.operaciones:
            if self.fuente != "simulador":
                raise HTTPException(403, "Las DI virtuales no accionan entradas físicas del CFW500.")
            if self.pendiente:
                raise HTTPException(409, "Parada pendiente.")
            self.variador.seleccionar_di(orden.entrada, orden.valor)
            return {"entradas_digitales": self.estado_di(), "multispeed": self.estado_multispeed()}

    def ordenar(self, orden: Orden) -> dict:
        with self.operaciones:
            if not orden.marcha:
                self._parar()
                return {"marcha": False}
            if not self.habilitada:
                raise HTTPException(403, "El mando del banco físico está deshabilitado en la mini PC.")
            if self.con_mando:
                if self.pendiente:
                    raise HTTPException(409, "Todavía hay una parada pendiente.")
                return {"marcha": True}

            estado = self.variador.leer(ESTADO_LOGICO)
            if self.variador.leer(6) != 0 or estado & (GIRANDO | COMANDO_GIRA):
                raise HTTPException(409, "El variador debe estar listo, parado y sin una orden de marcha activa.")
            if self.fuente == "simulador":
                ms = self.estado_multispeed()
                if ms["activo"] and not ms["habilitado"]:
                    raise HTTPException(409, "Multispeed incompleto: " + "; ".join(ms["errores"]))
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

    def referencia(self, ajuste: AjusteReferencia | None = None) -> dict:
        with self.operaciones:
            if not self.habilitada:
                raise HTTPException(403, "El mando del banco físico está deshabilitado en la mini PC.")
            if self.pendiente:
                raise HTTPException(409, "Todavía hay una parada pendiente.")
            estado = self._leer_una_vez(ESTADO_LOGICO)
            seleccion = 222 if estado & REMOTO else 221
            if self._leer_una_vez(seleccion) != 9:
                raise HTTPException(409, f"Para usar el potenciómetro, configurá P{seleccion:04d} = 9 (Serie/USB).")
            nominal = self._leer_una_vez(403)
            if not 0 < nominal <= 500:
                raise HTTPException(409, "La frecuencia nominal del motor en P0403 no es válida.")
            minimo = Decimal(self._leer_una_vez(133)) / 10
            maximo_banco = POR_CLAVE[134, "general"].limites[1]
            maximo_serie = Decimal(32767 * nominal * 10 // ESCALA_REFERENCIA) / 10
            maximo = min(Decimal(self._leer_una_vez(134)) / 10, maximo_banco, maximo_serie)
            if minimo > maximo:
                raise HTTPException(409, "Revisá los límites de referencia P0133 y P0134.")
            if ajuste is not None:
                if estado & (FALLA | SUBTENSION):
                    raise HTTPException(409, "El variador informa una falla o subtensión.")
                if not minimo <= ajuste.hz <= maximo:
                    raise HTTPException(422, f"La referencia debe estar entre {minimo} y {maximo} Hz.")
                crudo = round(ajuste.hz * ESCALA_REFERENCIA / nominal)
                try:
                    self.variador.escribir(REFERENCIA_SERIE, crudo)
                    leido = self._leer_una_vez(REFERENCIA_SERIE)
                except SinComunicacion as e:
                    raise SinComunicacion("No se pudo confirmar la referencia. Consultá el valor antes de volver a aplicarla.") from e
                if leido != crudo:
                    raise HTTPException(409, "La referencia leída no coincide con la enviada.")
            else:
                leido = self._leer_una_vez(REFERENCIA_SERIE)
            firmado = leido if leido < 32768 else leido - 65536
            return {"hz": round(firmado * nominal / ESCALA_REFERENCIA, 1),
                    "minimo": float(minimo), "maximo": float(maximo)}

    def muestra(self) -> dict:
        with self.operaciones:
            ahora = monotonic()
            if self.pendiente:
                return self._respuesta([], None)

            if ahora >= self.renovar_formato:
                self.renovar_formato = ahora + 5
                with suppress(ErrorVariador):
                    unidad, dec = self._leer_una_vez(209), self._leer_una_vez(210)
                    unidades = POR_CLAVE[209, "general"].opciones
                    self.formato = (unidades.get(str(unidad), ""), dec) if 0 <= dec <= 3 else None
            crudos = {}
            error = None
            try:
                self._leer_variables(crudos)
                if ahora >= self.renovar_temperatura:
                    self.renovar_temperatura = ahora + 1
                    self.temperatura = None
                    self.temperatura = self._leer_una_vez(30)
            except ErrorVariador as e:
                error = str(e)
            if crudos and self.temperatura is not None:
                crudos[30] = self.temperatura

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
            return self._respuesta(lecturas, error)

    def _leer_variables(self, crudos: dict) -> None:
        if self.fuente == "simulador":
            crudos.update((p, self._leer_una_vez(p)) for p in REGISTROS if p != 30)
            return

        i = 0
        while i < len(self.bloques):
            inicio, cantidad = self.bloques[i]
            try:
                valores = self.variador.leer_bloque(inicio, cantidad, intentos=1)
            except RangoNoDisponible:
                if (inicio, cantidad) == (1, 11):
                    # Saltea los huecos que algunas configuraciones rechazan.
                    self.bloques[:] = [(1, 5), (7, 1), (9, 3)]
                elif cantidad > 1:
                    self.bloques[i:i + 1] = [(p, 1) for p in range(inicio, inicio + cantidad)]
                else:
                    i += 1
                continue
            crudos.update(enumerate(valores, inicio))
            i += 1

    def _respuesta(self, lecturas: list, error: str | None) -> dict:
        aviso = self.error_mando
        girando = None
        if self.estado is not None:
            girando = bool(self.estado & GIRANDO)
            if self.estado & FALLA:
                aviso = "El variador informa una falla. Revisá su pantalla."
            elif self.estado & SUBTENSION:
                aviso = "El variador informa subtensión."
            elif not self.estado & COMANDO_GIRA:
                aviso = "El variador dejó de recibir la orden de marcha. Pasá la maneta a Parada antes de volver a arrancar."
        return {"lecturas": lecturas, "error": error, "error_mando": aviso, "habilitada": self.habilitada,
                "marcha": self.con_mando and not self.pendiente, "pendiente": self.pendiente,
                "girando": girando, "fuente": self.fuente, "multispeed": self.estado_multispeed(),
                "sentido": self.variador.sentido_di() if self.fuente == "simulador" else None,
                "entradas_digitales": self.estado_di()}

    def _leer_una_vez(self, p: int) -> int:
        if self.fuente == "modbus":
            return self.variador.leer(p, intentos=1)
        return self.variador.leer(p)


def rutas_telemetria(telemetria: Telemetria) -> APIRouter:
    router = APIRouter(prefix="/api/telemetria")

    @router.get("")
    def leer():
        try:
            return telemetria.muestra()
        except ErrorVariador as e:
            raise HTTPException(503, str(e)) from e

    def validar_origen(request: Request) -> None:
        origen = request.headers.get("origin")
        if origen is not None and urlparse(origen).netloc != request.headers.get("host"):
            raise HTTPException(403, "Origen no permitido.")

    @router.post("/di")
    def di(orden: EntradaDigital, request: Request):
        validar_origen(request)
        return telemetria.seleccionar_di(orden)

    @router.get("/referencia")
    def leer_referencia():
        try:
            return telemetria.referencia()
        except ErrorVariador as e:
            raise HTTPException(503, str(e)) from e

    @router.put("/referencia")
    def ajustar_referencia(ajuste: AjusteReferencia, request: Request):
        validar_origen(request)
        try:
            return telemetria.referencia(ajuste)
        except ErrorVariador as e:
            raise HTTPException(503 if isinstance(e, SinComunicacion) else 409, str(e)) from e

    @router.post("/mando")
    def mando(orden: Orden, request: Request):
        validar_origen(request)
        try:
            return telemetria.ordenar(orden)
        except ErrorVariador as e:
            raise HTTPException(503 if isinstance(e, SinComunicacion) else 409, str(e)) from e

    return router
