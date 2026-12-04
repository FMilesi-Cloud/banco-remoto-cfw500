"""Comunicación con el CFW500: Modbus RTU por el conversor USB-RS485, o un CFW500 simulado.

Las dos clases tienen la misma interfaz (leer / escribir registros crudos), así el resto de la app no sabe con
cuál habla. Las dos son seguras entre hilos: el sondeo de las variables y los pedidos de la página comparten el
mismo puerto serie, de a un pedido por vez.
"""

from __future__ import annotations

import logging
import random
import threading
import time

import serial
from serial.tools.list_ports import comports

from .parametros import BIT_HABILITA_GENERAL, BIT_HABILITA_RAMPA, P_CONTROL, P_REF_SERIE, POR_NUMERO, REF_100

log = logging.getLogger(__name__)

INTENTOS = 3  # como pymodbus en los scripts del laboratorio: un pedido perdido por ruido no corta la lectura

EXCEPCIONES = {
    1: "función no soportada",
    2: "el parámetro no existe",
    3: "valor fuera de rango o no se puede cambiar ahora (¿motor girando? ¿falta la contraseña en P0000?)",
    4: "falla interna del variador",
}


class ErrorVariador(Exception):
    """El variador contestó que no (parámetro inexistente, valor fuera de rango...)."""


class SinComunicacion(ErrorVariador):
    """No hay diálogo con el variador: puerto, cable, configuración serie o ruido."""


def crc16(datos: bytes) -> int:
    crc = 0xFFFF
    for b in datos:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def con_crc(trama: bytes) -> bytes:
    return trama + crc16(trama).to_bytes(2, "little")


def puertos_serie() -> str:
    return ", ".join(sorted(p.device for p in comports())) or "ninguno"


class VariadorModbus:
    """Cliente Modbus RTU mínimo: función 03 (leer un registro) y 06 (escribir un registro)."""

    def __init__(self, puerto: str, baudios: int, paridad: str, bits_parada: int, direccion: int,
                 timeout_s: float, pausa_s: float = 0.0, abrir_puerto=serial.Serial) -> None:
        self.direccion = direccion
        self.descripcion = f"{puerto} a {baudios} {8}{paridad}{bits_parada}, ID {direccion}"  # para los errores
        self._abrir_puerto = lambda: abrir_puerto(puerto, baudios, bytesize=8, parity=paridad,
                                                  stopbits=bits_parada, timeout=timeout_s)
        self._ser = None
        self._lock = threading.Lock()
        # Modbus RTU separa tramas por 3,5 caracteres (1,75 ms por encima de 19200 baud).
        bits_por_caracter = 1 + 8 + (paridad != "N") + bits_parada
        self._silencio_s = 0.00175 if baudios > 19200 else 3.5 * bits_por_caracter / baudios
        # Ese mínimo del protocolo no siempre alcanza: con pedidos pegados el CFW500 deja de contestar algunos
        # (laboratorio, 04/12: "no responde" de a ratos en cualquier registro). pausa_s = BANCO_PAUSA_S.
        self._silencio_s = max(self._silencio_s, pausa_s)
        self._proximo_pedido = 0.0

    def leer(self, registro: int) -> int:
        r = self._pedir(bytes([3]) + registro.to_bytes(2, "big") + (1).to_bytes(2, "big"), 7)
        if r[2] != 2:
            raise SinComunicacion("respuesta de largo inesperado")
        return int.from_bytes(r[3:5], "big")

    def escribir(self, registro: int, crudo: int) -> None:
        pdu = bytes([6]) + registro.to_bytes(2, "big") + (crudo & 0xFFFF).to_bytes(2, "big")
        if self._pedir(pdu, 8)[1:6] != pdu:
            raise SinComunicacion("el variador respondió otra cosa")

    def _pedir(self, pdu: bytes, largo: int) -> bytes:
        """Reintenta si no hay respuesta o llega corrupta (leer o escribir un registro se puede repetir sin efecto).
        Los reintentos quedan en el log: si aparecen seguido, el enlace RS485 está flojo (terminación, A/B, masa)."""
        for intento in range(1, INTENTOS + 1):
            try:
                return self._pedir_una_vez(pdu, largo)
            except SinComunicacion as e:
                if intento == INTENTOS or self._ser is None:  # el puerto no abre: insistir no sirve
                    raise
                log.warning("Reintento %d en %s (registro %d): %s", intento, self.descripcion,
                            int.from_bytes(pdu[1:3], "big"), e)
        raise AssertionError("inalcanzable")

    def _pedir_una_vez(self, pdu: bytes, largo: int) -> bytes:
        trama = con_crc(bytes([self.direccion]) + pdu)
        with self._lock:
            try:
                if self._ser is None:
                    self._ser = self._abrir_puerto()
                espera = self._proximo_pedido - time.monotonic()
                if espera > 0:
                    time.sleep(espera)
                self._ser.reset_input_buffer()
                self._ser.write(trama)
                # Primero 5 bytes: si es una excepción (parámetro que no existe) ya está completa y no se espera el
                # timeout entero por los bytes que nunca llegan; si no, se lee el resto.
                r = self._ser.read(5)
                if len(r) == 5 and not r[1] & 0x80:
                    r += self._ser.read(largo - 5)
            except (serial.SerialException, OSError) as e:
                self.cerrar_sin_lock()
                raise SinComunicacion(f"no se pudo abrir {self.descripcion.split()[0]} (¿lo tiene abierto otro programa, "
                                      f"como VS Code, SuperDrive o WPS? puertos de esta PC: {puertos_serie()}): {e}") from e
            finally:
                self._proximo_pedido = time.monotonic() + self._silencio_s
        # Respuesta de excepción: dirección, función + 0x80, código, CRC (5 bytes).
        if len(r) >= 5 and r[1] == pdu[0] | 0x80 and crc16(r[:5]) == 0:
            raise ErrorVariador(EXCEPCIONES.get(r[2], f"excepción Modbus {r[2]}"))
        if len(r) != largo:
            raise SinComunicacion(f"el variador no responde en {self.descripcion} (¿es el COM del conversor? "
                                  f"puertos de esta PC: {puertos_serie()}. ¿Cable A/B, P0308, P0310, P0311, P0312=2?)")
        if crc16(r) != 0 or r[0] != self.direccion or r[1] != pdu[0]:
            raise SinComunicacion("respuesta corrupta (ruido o configuración serie distinta)")
        return r

    def cerrar_sin_lock(self) -> None:
        if self._ser is not None:
            try:
                self._ser.close()
            except Exception:
                pass
            self._ser = None


class VariadorSimulado:
    """CFW500 de mentira para probar la página sin hardware.

    Guarda los parámetros escribibles y calcula las lecturas. Se maneja como el real por serie: gira si la palabra
    de control (P0682) tiene habilitados rampa y general, y sigue la referencia P0683 (el potenciómetro del tablero)
    con las rampas de P0100/P0101, entre P0133 y P0134. Rechaza escribir lecturas y números que no conoce.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # Lo que el variador guarda (configuración); el resto son lecturas que se calculan.
        self.regs = {par.p: par.a_crudo(par.defecto or 0) for par in POR_NUMERO.values()
                     if not par.grafico and par.p not in (6, 12, 13, 48, 49)}
        self.regs[P_CONTROL] = self.regs[P_REF_SERIE] = 0  # los escribe el servidor desde el tablero
        self.rpm = 0.0
        self.acel = 0.0
        self._t = time.monotonic()

    def _v(self, p: int) -> float:
        return POR_NUMERO[p].a_valor(self.regs[p])

    @property
    def referencia(self) -> float:  # 0..1
        gira = self.regs[P_CONTROL] & (BIT_HABILITA_RAMPA | BIT_HABILITA_GENERAL) == BIT_HABILITA_RAMPA | BIT_HABILITA_GENERAL
        return self.regs[P_REF_SERIE] / REF_100 if gira else 0.0

    def _avanzar(self) -> None:
        ahora = time.monotonic()
        dt, self._t = ahora - self._t, ahora
        maxima, minima = self._v(134), self._v(133)
        objetivo = 0.0 if self.referencia <= 0 else min(maxima, max(minima, self.referencia * maxima))
        rampa = self._v(100) if objetivo > self.rpm else self._v(101)
        paso = maxima / max(rampa, 0.1) * dt
        nuevo = min(objetivo, self.rpm + paso) if objetivo > self.rpm else max(objetivo, self.rpm - paso)
        self.acel = (nuevo - self.rpm) / dt if dt > 0 else 0.0
        self.rpm = nuevo

    def _lectura(self, p: int) -> float:
        girando = self.rpm > 0.5
        frec = self.rpm / self._v(402) * self._v(403)
        ref = 0.0 if self.referencia <= 0 else min(self._v(134), max(self._v(133), self.referencia * self._v(134)))
        torque = (30 + self.acel / max(self._v(134), 1) * 60) if girando else 0.0
        corriente = self._v(401) * (0.45 + max(self.acel, 0) / max(self._v(134), 1) * 1.5) if girando else 0
        tension = self._v(400) * min(frec / self._v(403), 1) if girando else 0
        valores = {
            1: ref,
            2: max(self.rpm + random.gauss(0, 2), 0) if girando else 0,
            3: corriente,
            4: 537 + random.gauss(0, 1),
            5: frec,
            6: 1 if girando or ref > 0 else 0,
            7: tension,
            9: torque,
            10: 3 ** 0.5 * tension * corriente * 0.8 / 1000,
            11: 0.8 if girando else 0,
            30: 35 + corriente * 4,
            37: 0,
            12: 0, 48: 0, 49: 0,
            13: 1 if girando else 0,  # DO1 como "motor girando"; los testigos del tablero muestran las salidas
        }
        return valores[p]

    def leer(self, registro: int) -> int:
        with self._lock:
            self._avanzar()
            if registro in self.regs:
                return self.regs[registro]
            if registro not in POR_NUMERO:
                raise ErrorVariador(EXCEPCIONES[2])
            return POR_NUMERO[registro].a_crudo(self._lectura(registro))

    def escribir(self, registro: int, crudo: int) -> None:
        with self._lock:
            self._avanzar()
            if registro in (P_CONTROL, P_REF_SERIE):
                self.regs[registro] = crudo & 0xFFFF
                return
            if registro not in POR_NUMERO:
                raise ErrorVariador(EXCEPCIONES[2])
            if not POR_NUMERO[registro].escribir:
                raise ErrorVariador(EXCEPCIONES[3])
            self.regs[registro] = crudo & 0xFFFF
