"""Lectura del CFW500 por Modbus RTU o con datos simulados."""

from __future__ import annotations

import logging
import math
import threading
import time

import serial
from serial.tools.list_ports import comports

from .parametros import POR_NUMERO

log = logging.getLogger(__name__)

INTENTOS = 3  # como pymodbus en los scripts del laboratorio: un pedido perdido por ruido no corta la lectura

EXCEPCIONES = {
    1: "función no soportada",
    2: "el parámetro no existe",
    3: "valor fuera de rango",
    4: "falla interna del variador",
}


class ErrorVariador(Exception):
    """El variador contestó que no (parámetro inexistente, valor fuera de rango...)."""


class RangoNoDisponible(ErrorVariador):
    """El variador rechazó el rango de registros solicitado."""


class SinComunicacion(ErrorVariador):
    """No hay diálogo con el variador: puerto, cable, configuración serie o ruido."""


class PuertoNoDisponible(SinComunicacion):
    """Windows no permite abrir o usar el puerto serie."""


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
    """Cliente Modbus RTU mínimo: función 03 (leer un registro)."""

    def __init__(self, puerto: str, baudios: int, paridad: str, bits_parada: int, direccion: int,
                 timeout_s: float, pausa_s: float = 0.0, abrir_puerto=serial.Serial) -> None:
        self.direccion = direccion
        self.descripcion = f"{puerto} a {baudios} {8}{paridad}{bits_parada}, ID {direccion}"  # para los errores
        self._abrir_puerto = lambda: abrir_puerto(puerto, baudios, bytesize=8, parity=paridad,
                                                  stopbits=bits_parada, timeout=timeout_s, write_timeout=timeout_s)
        self._ser = None
        self._lock = threading.Lock()
        # Modbus RTU separa tramas por 3,5 caracteres (1,75 ms por encima de 19200 baud).
        bits_por_caracter = 1 + 8 + (paridad != "N") + bits_parada
        self._silencio_s = 0.00175 if baudios > 19200 else 3.5 * bits_por_caracter / baudios
        # Ese mínimo del protocolo no siempre alcanza: con pedidos pegados el CFW500 deja de contestar algunos
        # (laboratorio, 04/12: "no responde" de a ratos en cualquier registro). pausa_s = BANCO_PAUSA_S.
        self._silencio_s = max(self._silencio_s, pausa_s)
        self._proximo_pedido = 0.0

    def leer(self, registro: int, *, intentos: int | None = None) -> int:
        return self.leer_bloque(registro, 1, intentos=intentos)[0]

    def leer_bloque(self, registro: int, cantidad: int, *, intentos: int | None = None) -> list[int]:
        r = self._pedir(registro, cantidad, INTENTOS if intentos is None else intentos)
        return [int.from_bytes(r[i:i + 2], "big") for i in range(3, len(r) - 2, 2)]

    def _pedir(self, registro: int, cantidad: int, intentos: int) -> bytes:
        """Reintenta una lectura si no hay respuesta o llega corrupta."""
        for intento in range(1, intentos + 1):
            try:
                return self._pedir_una_vez(registro, cantidad)
            except SinComunicacion as e:
                if intento == intentos or self._ser is None:  # el puerto no abre: insistir no sirve
                    raise
                log.warning("Reintento %d en %s (registro %d): %s", intento, self.descripcion,
                            registro, e)
        raise AssertionError("inalcanzable")

    def _pedir_una_vez(self, registro: int, cantidad: int) -> bytes:
        trama = con_crc(bytes([self.direccion, 3]) + registro.to_bytes(2, "big") + cantidad.to_bytes(2, "big"))
        with self._lock:
            if self._ser is None:
                try:
                    self._ser = self._abrir_puerto()
                except (serial.SerialException, OSError) as e:
                    raise PuertoNoDisponible(f"No se pudo abrir {self.descripcion}. "
                                             f"Puertos detectados: {puertos_serie()}. Detalle: {e}") from e
            try:
                espera = self._proximo_pedido - time.monotonic()
                if espera > 0:
                    time.sleep(espera)
                self._ser.reset_input_buffer()
                self._ser.write(trama)
                # Primero 5 bytes: si es una excepción (parámetro que no existe) ya está completa y no se espera el
                # timeout entero por los bytes que nunca llegan; si no, se lee el resto.
                r = self._ser.read(5)
                if len(r) == 5 and not r[1] & 0x80:
                    r += self._ser.read(2 * cantidad)
            except (serial.SerialException, OSError) as e:
                self._cerrar_sin_lock()
                raise PuertoNoDisponible(f"Se interrumpió el acceso al puerto {self.descripcion}: {e}") from e
            finally:
                self._proximo_pedido = time.monotonic() + self._silencio_s
        # Respuesta de excepción: dirección, función + 0x80, código, CRC (5 bytes).
        if len(r) >= 5 and r[0] == self.direccion and r[1] == 0x83 and crc16(r[:5]) == 0:
            error = RangoNoDisponible if r[2] in (2, 3) else ErrorVariador
            raise error(EXCEPCIONES.get(r[2], f"excepción Modbus {r[2]}"))
        if not r:
            raise SinComunicacion(f"El variador no responde en {self.descripcion}. "
                                  "Verificá el enlace RS-485 y la configuración Modbus RTU.")
        if len(r) != 5 + 2 * cantidad:
            raise SinComunicacion(f"Respuesta Modbus incompleta en {self.descripcion}: "
                                  f"{len(r)} de {5 + 2 * cantidad} bytes recibidos.")
        if crc16(r) != 0 or r[0] != self.direccion or r[1] != 3 or r[2] != 2 * cantidad:
            raise SinComunicacion(f"Respuesta Modbus inválida en {self.descripcion} "
                                  "(CRC, dirección, función o longitud no coinciden).")
        return r

    def cerrar(self) -> None:
        with self._lock:
            self._cerrar_sin_lock()

    def _cerrar_sin_lock(self) -> None:
        if self._ser is not None:
            try:
                self._ser.close()
            except Exception:
                pass
            self._ser = None


class VariadorSimulado:
    """Serie de ejemplo para ver el monitor sin conectar hardware."""

    def __init__(self) -> None:
        self._inicio = time.monotonic()

    def leer(self, registro: int) -> int:
        if registro == 6:
            return 1  # En marcha
        par = POR_NUMERO.get(registro)
        if par is None:
            raise ErrorVariador(EXCEPCIONES[2])
        fase = (time.monotonic() - self._inicio) / 4
        referencia = 1000 + 300 * math.sin(fase)
        velocidad = 1000 + 300 * math.sin(fase - 0.2)
        valores = {
            1: referencia,
            2: velocidad,
            3: 0.9 + 0.2 * math.cos(fase),
            5: velocidad / 30,
            7: velocidad / 1500 * 380,
            9: 30 + 12 * math.cos(fase),
        }
        return par.a_crudo(valores[registro])

    def cerrar(self) -> None:
        pass
