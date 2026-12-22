"""Mando DI por USB y confirmación independiente en el CFW500."""

from contextlib import suppress

import serial
from fastapi import HTTPException

from .variador import ErrorVariador, SinComunicacion


class ArduinoReles:
    def __init__(self, puerto: str, abrir=serial.Serial) -> None:
        self.puerto = puerto
        self.abrir = abrir
        self.enlace = None
        self.mascara = 0

    def conectar(self) -> None:
        if self.enlace is not None:
            return
        try:
            enlace = self.abrir(self.puerto, 115200, timeout=2.5, write_timeout=0.25)
            self.enlace = enlace
            # Abrir el COM reinicia normalmente el Mega. Esperamos el mensaje de su firmware.
            if enlace.readline(64).strip() != b"READY BANCO-MEGA-1":
                raise SinComunicacion("El Arduino no confirmó el inicio del firmware BANCO-MEGA-1.")
            enlace.timeout = 0.25
            self.enviar("OFF", 0)
        except (OSError, ErrorVariador) as e:
            self.cerrar()
            raise SinComunicacion(f"No se pudo inicializar el Arduino en {self.puerto}: {e}") from e

    def _intercambiar(self, orden: str) -> bytes:
        if self.enlace is None:
            raise SinComunicacion("El Arduino está desconectado.")
        self.enlace.write((orden + "\n").encode("ascii"))
        return self.enlace.readline(64).strip()

    def enviar(self, orden: str, esperado: int) -> None:
        try:
            if self._intercambiar(orden) != f"STATE {esperado}".encode("ascii"):
                raise SinComunicacion("El Arduino no confirmó el estado esperado de los relés.")
            self.mascara = esperado
        except (OSError, ErrorVariador) as e:
            self.cerrar()
            raise SinComunicacion(str(e)) from e

    def ajustar_dac(self, codigo: int) -> None:
        try:
            respuesta = self._intercambiar(f"DAC {codigo}")
        except OSError as e:
            raise SinComunicacion(f"Se perdió el enlace con el Arduino: {e}") from e
        if respuesta != f"DAC {codigo}".encode("ascii"):
            raise SinComunicacion("El Mega no confirmó el MCP4725. Revisá el bus I²C y el firmware.")

    def cambiar(self, entrada: int, valor: bool) -> None:
        bit = 1 << (entrada - 1)
        nueva = self.mascara | bit if valor else self.mascara & ~bit
        self.enviar(f"SET {entrada} {int(valor)} {self.mascara}", nueva)

    def cerrar(self) -> None:
        if self.enlace is not None:
            with suppress(OSError):
                self.enlace.close()
        self.enlace = None
        self.mascara = 0


class MandoArduino:
    def __init__(self, reles: ArduinoReles, leer) -> None:
        self.reles, self.leer = reles, leer
        self.entradas = None
        self.marcha = False
        self.pendiente = False

    def verificar(self) -> None:
        for _ in range(3):
            if self.leer(12) & 0xF == self.reles.mascara:
                return
        raise SinComunicacion("P0012 no coincide con los relés del Arduino. Revisá el cableado y P0271.")

    def consultar(self) -> None:
        self.reles.conectar()
        try:
            self.verificar()
            self.entradas = [self.leer(p) for p in range(263, 267)]
        except ErrorVariador:
            self.desactivar()
            raise

    def mover(self, entrada: int, valor: bool) -> None:
        if entrada == 1 and not valor:
            self.parar()
            return
        if self.pendiente:
            raise HTTPException(409, "Confirmá primero la parada del Arduino.")
        if self.reles.enlace is None:
            raise HTTPException(409, "Volvé a abrir Telemetría para comprobar el Arduino.")
        funcion = self.leer(262 + entrada)
        estado = self.leer(680)
        if entrada == 1 and (funcion != 1 or self.leer(227 if estado & (1 << 12) else 224) != 1):
            raise HTTPException(409, "Configurá DI1 con P0263 = 1 y seleccioná DIx en P0224 o P0227.")
        if entrada != 1 and funcion not in (8, 13):
            raise HTTPException(409, "Configurá la entrada física con función 8 (sentido) o 13 (Multispeed).")
        if funcion == 13 and self.leer(222 if estado & (1 << 12) else 221) != 8:
            raise HTTPException(409, "Seleccioná Multispeed (8) en la fuente de referencia activa.")
        if funcion == 8 and self.leer(226 if estado & (1 << 12) else 223) != 4:
            raise HTTPException(409, "Seleccioná DIx (4) como fuente activa del sentido de giro.")
        if funcion == 8 and (self.marcha or estado & ((1 << 8) | 2) or self.leer(5)):
            raise HTTPException(409, "Poné DI1 en Parada y esperá que P0005 llegue a cero.")
        if not self.marcha and (self.leer(6) != 0 or estado & ((1 << 8) | 2)):
            raise HTTPException(409, "El variador no está listo para el mando Arduino. Consultá P0006 y P0047.")
        try:
            self.verificar()
            self.reles.cambiar(entrada, valor)
            self.verificar()
            self.marcha = bool(self.reles.mascara & 1)
        except ErrorVariador:
            self.desactivar()
            raise

    def parar(self) -> None:
        self.pendiente = True
        if self.reles.enlace is None:
            # La reconexión inicializa todas las salidas en O.
            self.reles.conectar()
        try:
            self.reles.cambiar(1, False)
            self.verificar()
        except ErrorVariador:
            self.desactivar()
            raise
        self.marcha = self.pendiente = False

    def desactivar(self) -> None:
        self.pendiente = True
        with suppress(ErrorVariador):
            self.reles.enviar("OFF", 0)
            self.verificar()
            self.marcha = self.pendiente = False
        self.reles.cerrar()
        self.entradas = None

    def vigilar(self) -> None:
        if self.reles.enlace is None:
            return
        try:
            self.verificar()
            self.reles.enviar("PING", self.reles.mascara)
        except ErrorVariador:
            self.desactivar()
            raise

    def estado(self) -> dict:
        listo = self.entradas is not None and self.reles.enlace is not None
        return {"habilitadas": listo, "mensaje": "Arduino · contactos verificados en P0012." if listo
                else "Arduino sin confirmar. Volvé a abrir Telemetría para comprobar el enlace.",
                "entradas": [{"entrada": di, "funcion": self.entradas[di - 1],
                              "valor": bool(self.reles.mascara & (1 << (di - 1))),
                              "disponible": self.entradas[di - 1] in (8, 13)}
                             for di in (2, 3, 4)] if listo else []}
