"""Lecturas en vivo y mando de marcha por la interfaz serie del banco."""

from contextlib import suppress
from decimal import Decimal
from threading import Event, Lock
from time import monotonic
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from .arduino import ArduinoReles, MandoArduino
from .parametros import POR_CLAVE
from .variador import ESCALA_REFERENCIA, ErrorVariador, RangoNoDisponible, SinComunicacion

REGISTROS = (1, 2, 3, 4, 5, 7, 9, 10, 11, 30)
PALABRA_CONTROL = 682
REFERENCIA_SERIE = 683
ESTADO_LOGICO = 680
MARCHA = 1
HABILITACION = 1 << 1
HORARIO = 1 << 2
MANDOS_AJENOS = (1 << 3) | (1 << 6) | (1 << 7)
GIRANDO = 1 << 8
REMOTO = 1 << 12
COMANDO_GIRA = 1 << 1
CONFIGURACION = 1 << 6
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
    def __init__(self, variador, operaciones: Lock, fuente: str, habilitada: bool,
                 funciones_di: tuple[int, int, int] = (13, 8, 13),
                 reles: ArduinoReles | None = None, dac_fondo_escala_mv: int | None = None) -> None:
        self.variador, self.operaciones, self.fuente = variador, operaciones, fuente
        self.habilitada = habilitada or fuente == "simulador"
        self.funciones_di = funciones_di
        self.verificacion_ai1: Event | None = None
        self.dac_fondo_escala_mv = dac_fondo_escala_mv
        self.arduino = MandoArduino(reles, self._leer_una_vez) if reles else None
        self.estado = None
        self.error_mando = None
        self.parada = None
        self.pendiente = False
        self.sentido_pendiente = False
        self.di_serie = None
        self.ms_serie = None
        self.bloques = [(1, 11)]
        self.temperatura = None
        self.renovar_temperatura = 0.0
        self.formato = None
        self.renovar_formato = 0.0

    @property
    def con_mando(self) -> bool:
        if self.arduino:
            return self.arduino.marcha or self.arduino.pendiente
        return self.parada is not None

    def _parar(self) -> None:
        if self.verificacion_ai1 is not None:
            self.verificacion_ai1.set()
        if self.arduino:
            self._mover_rele(1, False)
            return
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
            if self.arduino:
                try:
                    if cerrar:
                        if self.verificacion_ai1 is not None:
                            self.verificacion_ai1.set()
                        self.arduino.desactivar()
                    elif self.habilitada:
                        if self.arduino.marcha:
                            self.estado = self._leer_una_vez(ESTADO_LOGICO)
                        self.arduino.vigilar()
                except ErrorVariador as e:
                    if self.arduino.reles.enlace is not None:
                        self.arduino.desactivar()
                    self.estado = None
                    self.error_mando = str(e)
                finally:
                    self.pendiente = self.arduino.pendiente
                return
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

    def estado_multispeed(self) -> dict | None:
        return self.variador.multispeed() if self.fuente == "simulador" else self.ms_serie

    def estado_di(self) -> dict | None:
        if self.fuente == "simulador":
            return self.variador.estado_di()
        if not self.habilitada:
            return {"habilitadas": False, "entradas": [], "mensaje": "Mando serie deshabilitado en la mini PC."}
        return self.arduino.estado() if self.arduino else self.di_serie

    def _configurar_di_serie(self, estado: int) -> tuple[int, tuple[bool, int, tuple[int, ...]]]:
        remoto = bool(estado & REMOTO)
        fuente = self._leer_una_vez(222 if remoto else 221)
        giro = self._leer_una_vez(226 if remoto else 223)
        funciones = self.funciones_di
        palabra = self._leer_una_vez(PALABRA_CONTROL)
        anteriores = {e["entrada"]: e for e in self.di_serie["entradas"]} if self.di_serie else {}
        entradas = []
        for di, funcion in enumerate(funciones, 2):
            disponible = fuente == 9 and (funcion == 13 or (funcion == 8 and giro == 5 and funciones.count(8) == 1))
            anterior = anteriores.get(di, {})
            valor = not bool(palabra & HORARIO) if funcion == 8 else (
                anterior.get("valor", False) if anterior.get("funcion") == funcion else False)
            entradas.append({"entrada": di, "funcion": funcion, "valor": valor if disponible else None,
                             "disponible": disponible})
        firma = (remoto, fuente, tuple(funciones))
        if self.ms_serie and self.ms_serie["firma"] != firma:
            self.ms_serie = None
            for entrada in entradas:
                if entrada["funcion"] == 13 and entrada["disponible"]:
                    entrada["valor"] = False
        self.di_serie = {"habilitadas": any(e["disponible"] for e in entradas), "entradas": entradas,
                         "mensaje": "Serie/USB · 13 = Multispeed · 8 = sentido (P0223/P0226 = 5)."
                         if fuente == 9 else "Configurá P0221/P0222 = 9 para usar las manetas por Serie/USB."}
        return palabra, firma

    def consultar_di(self) -> dict:
        with self.operaciones:
            if self.fuente == "modbus" and self.habilitada and not self.pendiente:
                if self.arduino:
                    try:
                        self.arduino.consultar()
                    finally:
                        self.pendiente = self.arduino.pendiente
                else:
                    self._configurar_di_serie(self._leer_una_vez(ESTADO_LOGICO))
            return self._respuesta_di()

    def _respuesta_di(self) -> dict:
        return {"entradas_digitales": self.estado_di(), "multispeed": self.estado_multispeed()}

    def _mover_rele(self, entrada: int, valor: bool) -> None:
        try:
            self.arduino.mover(entrada, valor)
            self.error_mando = None
            if entrada == 1:
                self.estado = None
        finally:
            self.pendiente = self.arduino.pendiente

    def seleccionar_di(self, orden: EntradaDigital) -> dict:
        with self.operaciones:
            if self.verificacion_ai1 is not None:
                raise HTTPException(409, "Esperá a que termine la verificación de AI1.")
            if not self.habilitada:
                raise HTTPException(403, "Mando serie deshabilitado en la mini PC.")
            if self.pendiente:
                raise HTTPException(409, "Parada pendiente.")
            if self.arduino:
                self._mover_rele(orden.entrada, orden.valor)
                return self._respuesta_di()
            if self.fuente == "simulador":
                self.variador.seleccionar_di(orden.entrada, orden.valor)
                return self._respuesta_di()

            estado = self._leer_una_vez(ESTADO_LOGICO)
            palabra, firma = self._configurar_di_serie(estado)
            entrada = self.di_serie["entradas"][orden.entrada - 2]
            if not entrada["disponible"]:
                raise HTTPException(409, "La asignación de esa maneta no está disponible en el modo serie actual.")
            if estado & (FALLA | SUBTENSION) or palabra & MANDOS_AJENOS:
                raise HTTPException(409, "El variador informa falla, subtensión u otro mando activo.")
            if not self.con_mando and (estado & (GIRANDO | COMANDO_GIRA) or palabra & MARCHA):
                raise HTTPException(409, "El motor está bajo un mando ajeno a Telemetría.")
            if entrada["funcion"] == 8:
                if self.con_mando or self._leer_una_vez(5):
                    raise HTTPException(409, "Pasá DI1 a Parada y esperá que P0005 llegue a cero antes de invertir.")
                if self._leer_una_vez(REFERENCIA_SERIE) >= 32768:
                    raise HTTPException(409, "Aplicá primero una referencia positiva desde el potenciómetro.")
                nueva = palabra & ~HORARIO if orden.valor else palabra | HORARIO
                self.sentido_pendiente = True
                self._escribir_confirmado(PALABRA_CONTROL, nueva)
                self.sentido_pendiente = False
            else:
                bits = sum(1 << (4 - e["entrada"]) for e in self.di_serie["entradas"]
                           if e["funcion"] == 13 and (orden.valor if e is entrada else e["valor"]))
                parametro = 124 + bits
                crudo = self._leer_una_vez(parametro)
                if crudo >= 32768:
                    raise HTTPException(422, f"P{parametro:04d} debe contener una referencia positiva o cero.")
                hz = Decimal(crudo) / 10
                self._referencia(hz)
                self.ms_serie = {"activo": True, "habilitado": True, "bits": bits, "parametro": parametro,
                                 "referencia_hz": float(hz), "modo": "Serie/USB", "firma": firma}
            entrada["valor"] = orden.valor
            return self._respuesta_di()

    def _escribir_confirmado(self, registro: int, crudo: int) -> None:
        try:
            self.variador.escribir(registro, crudo)
            leido = self._leer_una_vez(registro)
        except SinComunicacion as e:
            self.di_serie = self.ms_serie = None
            raise SinComunicacion(f"No se pudo confirmar P{registro:04d}. Consultá el estado antes de repetir.") from e
        if leido != crudo:
            self.di_serie = self.ms_serie = None
            raise HTTPException(409, f"P{registro:04d} leído no coincide con el valor enviado.")

    def ordenar(self, orden: Orden) -> dict:
        with self.operaciones:
            if self.arduino and not self.habilitada:
                raise HTTPException(403, "Mando Arduino deshabilitado en la mini PC.")
            if not orden.marcha:
                self._parar()
                return {"marcha": False}
            if self.verificacion_ai1 is not None:
                raise HTTPException(409, "Esperá a que termine la verificación de AI1.")
            if not self.habilitada:
                raise HTTPException(403, "El mando del banco físico está deshabilitado en la mini PC.")
            if self.arduino:
                self._mover_rele(1, True)
                return {"marcha": True}
            if self.sentido_pendiente:
                raise HTTPException(409, "Confirmá el sentido con la maneta antes de dar marcha.")
            if self.con_mando:
                if self.pendiente:
                    raise HTTPException(409, "Todavía hay una parada pendiente.")
                return {"marcha": True}

            estado = self.variador.leer(ESTADO_LOGICO)
            estado_hmi = self.variador.leer(6)
            if estado_hmi == 5 or estado & CONFIGURACION:
                codigo = None
                with suppress(ErrorVariador):
                    codigo = self._leer_una_vez(47)
                if codigo == 17:
                    mensaje = ("Configuración incompatible (P0047 = 17). Retirá la función Multispeed (13) "
                               "de las entradas físicas que la tengan asignada y conservá Serie/USB como referencia.")
                elif codigo is None:
                    mensaje = "El variador indica CONF. Consultá P0047 para identificar la incompatibilidad."
                else:
                    mensaje = f"El variador indica CONF (P0047 = {codigo}). Revisá la parametrización."
                raise HTTPException(409, mensaje)
            if estado_hmi != 0 or estado & (GIRANDO | COMANDO_GIRA):
                nombre = POR_CLAVE[6, "general"].opciones.get(str(estado_hmi), "estado desconocido")
                raise HTTPException(409, f"Arranque bloqueado. P0006 = {estado_hmi} ({nombre}), "
                                        f"P0680 = 0x{estado:04X}.")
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
            if palabra & (MARCHA | MANDOS_AJENOS):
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
            if ajuste is not None and self.verificacion_ai1 is not None:
                raise HTTPException(409, "Ya se está verificando una referencia de AI1.")
            hz = ajuste.hz if ajuste is not None else None
            if self.arduino and self.dac_fondo_escala_mv is not None:
                estado = self._leer_una_vez(ESTADO_LOGICO)
                seleccion = 222 if estado & REMOTO else 221
                if self._leer_una_vez(seleccion) == 1:
                    return self._referencia_dac(hz, estado)
            resultado = self._referencia(hz)
            if ajuste is not None:
                self.ms_serie = None
            return resultado

    def _referencia_dac(self, hz: Decimal | None, estado: int) -> dict:
        if not self.habilitada or self.pendiente:
            raise HTTPException(409, "El mando Arduino debe estar habilitado y sin parada pendiente.")
        if self._leer_una_vez(231) != 0 or self._leer_una_vez(233) != 0 or self._leer_una_vez(234) != 0:
            raise HTTPException(409, "Configurá AI1 para referencia, tensión directa y offset cero (P0231, P0233 y P0234 = 0).")
        if self._leer_una_vez(235) != 0:
            raise HTTPException(409, "Para verificar AI1 en esta práctica, configurá P0235 = 0.")
        ganancia = Decimal(self._leer_una_vez(232)) / 1000
        fondo = Decimal(self._leer_una_vez(134)) / 10
        minimo = Decimal(self._leer_una_vez(133)) / 10
        escala = fondo * ganancia * self.dac_fondo_escala_mv / 10000
        maximo = min(fondo, POR_CLAVE[134, "general"].limites[1],
                     (escala * 4095 / 4096 * 10 // 1) / 10)
        if escala <= 0 or maximo <= 0 or minimo > maximo:
            raise HTTPException(409, "Revisá la ganancia P0232, los límites P0133/P0134 y el fondo de escala del DAC.")
        if hz is not None:
            if estado & (FALLA | SUBTENSION | CONFIGURACION) or not minimo <= hz <= maximo:
                raise HTTPException(422, f"Revisá el estado del variador y usá una referencia entre {minimo} y {maximo} Hz.")
            if self.arduino.reles.enlace is None:
                raise HTTPException(409, "Volvé a abrir Telemetría para conectar el Mega.")
            codigo = round(hz * 4096 / escala)
            esperado = float(escala * codigo / 4096 * 100 / fondo)
            porcentaje = self._ajustar_y_verificar_ai1(codigo, esperado)
        else:
            porcentaje = POR_CLAVE[18, "general"].a_valor(self._leer_una_vez(18))
        referencia = max(minimo, min(fondo, Decimal(str(porcentaje)) * fondo / 100))
        return {"hz": float(round(referencia, 1)), "minimo": float(minimo), "maximo": float(maximo),
                "fuente": "AI1", "porcentaje": porcentaje}

    def _ajustar_y_verificar_ai1(self, codigo: int, esperado: float) -> float:
        cancelacion = Event()
        self.verificacion_ai1 = cancelacion
        try:
            self.arduino.reles.ajustar_dac(codigo)
            limite = monotonic() + 2
            while True:
                porcentaje = POR_CLAVE[18, "general"].a_valor(self._leer_una_vez(18))
                if abs(porcentaje - esperado) <= 2:
                    return porcentaje
                restante = limite - monotonic()
                if restante <= 0:
                    raise SinComunicacion(
                        f"AI1 no confirmó la referencia. P0018 midió {porcentaje:.1f} % "
                        f"y se esperaba {esperado:.1f} %."
                    )
                # El llamador posee operaciones. Dejar pasar Parada y la vigilancia del Mega entre lecturas.
                self.operaciones.release()
                try:
                    cancelacion.wait(min(0.05, restante))
                finally:
                    self.operaciones.acquire()
                if cancelacion.is_set() or self.arduino.reles.enlace is None or self.pendiente:
                    raise HTTPException(409, "Verificación de AI1 interrumpida por una parada o pérdida de enlace.")
        except ErrorVariador:
            self.arduino.desactivar()
            self.pendiente = self.arduino.pendiente
            raise
        finally:
            self.verificacion_ai1 = None

    def _referencia(self, hz: Decimal | None) -> dict:
        if not self.habilitada:
            raise HTTPException(403, "El mando del banco físico está deshabilitado en la mini PC.")
        if self.pendiente:
            raise HTTPException(409, "Todavía hay una parada pendiente.")
        estado = self._leer_una_vez(ESTADO_LOGICO)
        seleccion = 222 if estado & REMOTO else 221
        if self._leer_una_vez(seleccion) != 9:
            raise HTTPException(409, f"Seleccioná Serie/USB (9) en P{seleccion:04d}, o AI1 (1) si configuraste el DAC.")
        nominal = self._leer_una_vez(403)
        if not 0 < nominal <= 500:
            raise HTTPException(409, "La frecuencia nominal del motor en P0403 no es válida.")
        minimo = Decimal(self._leer_una_vez(133)) / 10
        maximo_banco = POR_CLAVE[134, "general"].limites[1]
        maximo_serie = Decimal(32767 * nominal * 10 // ESCALA_REFERENCIA) / 10
        maximo = min(Decimal(self._leer_una_vez(134)) / 10, maximo_banco, maximo_serie)
        if minimo > maximo:
            raise HTTPException(409, "Revisá los límites de referencia P0133 y P0134.")
        if hz is not None:
            if estado & (FALLA | SUBTENSION):
                raise HTTPException(409, "El variador informa una falla o subtensión.")
            if not minimo <= hz <= maximo:
                raise HTTPException(422, f"La referencia debe estar entre {minimo} y {maximo} Hz.")
            crudo = round(hz * ESCALA_REFERENCIA / nominal)
            self._escribir_confirmado(REFERENCIA_SERIE, crudo)
            leido = crudo
        else:
            leido = self._leer_una_vez(REFERENCIA_SERIE)
        firmado = leido if leido < 32768 else leido - 65536
        return {"hz": round(firmado * nominal / ESCALA_REFERENCIA, 1),
                "minimo": float(minimo), "maximo": float(maximo), "fuente": "P0683"}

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
                "girando": girando, "fuente": self.fuente, "mando_arduino": self.arduino is not None, "multispeed": self.estado_multispeed(),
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

    @router.get("/di")
    def leer_di():
        try:
            return telemetria.consultar_di()
        except ErrorVariador as e:
            raise HTTPException(503, str(e)) from e

    @router.post("/di")
    def di(orden: EntradaDigital, request: Request):
        validar_origen(request)
        try:
            return telemetria.seleccionar_di(orden)
        except ErrorVariador as e:
            raise HTTPException(503 if isinstance(e, SinComunicacion) else 409, str(e)) from e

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
