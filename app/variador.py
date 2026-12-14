"""Acceso al CFW500 por Modbus RTU o con registros simulados."""

from __future__ import annotations

import logging
import math
import threading
from decimal import Decimal
import time

import serial
from serial.tools.list_ports import comports

from .parametros import CATALOGO

log = logging.getLogger(__name__)

INTENTOS = 3  # como pymodbus en los scripts del laboratorio: un pedido perdido por ruido no corta la lectura

ESCALA_REFERENCIA = 8192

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
    """Cliente Modbus RTU mínimo: funciones 03 (lectura) y 06 (escritura individual)."""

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

    def escribir(self, registro: int, crudo: int) -> None:
        pdu = bytes([6]) + registro.to_bytes(2, "big") + crudo.to_bytes(2, "big")
        respuesta = self._intercambiar(pdu, 8)
        if respuesta[1:6] != pdu:
            raise SinComunicacion("El acuse de escritura no coincide con el registro o valor enviado.")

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
        pdu = bytes([3]) + registro.to_bytes(2, "big") + cantidad.to_bytes(2, "big")
        respuesta = self._intercambiar(pdu, 5 + 2 * cantidad)
        if respuesta[2] != 2 * cantidad:
            raise SinComunicacion(f"La cantidad de registros recibida no coincide en {self.descripcion}.")
        return respuesta

    def _intercambiar(self, pdu: bytes, largo: int) -> bytes:
        funcion = pdu[0]
        trama = con_crc(bytes([self.direccion]) + pdu)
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
                    r += self._ser.read(largo - 5)
            except (serial.SerialException, OSError) as e:
                self._cerrar_sin_lock()
                raise PuertoNoDisponible(f"Se interrumpió el acceso al puerto {self.descripcion}: {e}") from e
            finally:
                self._proximo_pedido = time.monotonic() + self._silencio_s
        # Respuesta de excepción: dirección, función + 0x80, código, CRC (5 bytes).
        if len(r) >= 5 and r[0] == self.direccion and r[1] == funcion | 0x80 and crc16(r[:5]) == 0:
            error = RangoNoDisponible if r[2] in (2, 3) else ErrorVariador
            raise error(EXCEPCIONES.get(r[2], f"excepción Modbus {r[2]}"))
        if not r:
            raise SinComunicacion(f"El variador no responde en {self.descripcion}. "
                                  "Verificá el enlace RS-485 y la configuración Modbus RTU.")
        if len(r) != largo:
            raise SinComunicacion(f"Respuesta Modbus incompleta en {self.descripcion}: "
                                  f"{len(r)} de {largo} bytes recibidos.")
        if crc16(r) != 0 or r[0] != self.direccion or r[1] != funcion:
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
    """Registros en memoria para probar la edición sin hardware."""

    def __init__(self) -> None:
        self._registros = {}
        self._di_virtuales = 0
        for par in CATALOGO:
            minimo = par.limites[0] if par.limites else Decimal(0)
            if par.opciones:
                minimo = Decimal(next(iter(par.opciones_validas or par.opciones)))
            self._registros[par.p, par.perfil] = int(minimo * 10 ** par.dec) & 0xFFFF
        self._registros.update({
            (23, "general"): 382, (121, "general"): 300,
            (209, "general"): 13, (210, "general"): 1,
            (100, "general"): 50, (101, "general"): 50,
            (221, "general"): 9, (403, "general"): 60, (683, "general"): 4096,
            (133, "general"): 30, (134, "general"): 500,
        })

    def _remoto(self) -> bool:
        seleccion = self._registros[220, "general"]
        return seleccion in (1, 3, 6, 10) or (seleccion == 5 and bool(self._registros[682, "general"] & 16))

    def sentido_di(self) -> str | None:
        seleccion = self.leer(226 if self._remoto() else 223)
        if seleccion != 4:
            return None
        di = [entrada for entrada in (2, 3, 4) if self.leer(262 + entrada) == 8]
        if len(di) != 1:
            return None
        return "antihorario" if self._di_virtuales & (1 << (4 - di[0])) else "horario"

    def multispeed(self) -> dict:
        remoto = self._remoto()
        p_ref, p_mando = (222, 227) if remoto else (221, 224)
        leer = self.leer
        activo = leer(p_ref) == 8
        errores = []
        if not activo:
            errores.append(f"P{p_ref:04d} = 8 (Multispeed)")
        if leer(p_mando) != 1:
            errores.append(f"P{p_mando:04d} = 1 (DIx)")
        if leer(263) != 1:
            errores.append("P0263 = 1 (Marcha/Parada)")
        mascara = sum(1 << (4 - di) for di in (2, 3, 4) if leer(262 + di) == 13)
        if not mascara:
            errores.append("Asigná Multispeed (13) a una o más entradas DI2–DI4")
        for p in range(264, 271):
            if leer(p) == 32 or (p >= 267 and leer(p) == 13):
                errores.append(f"P{p:04d}: asignación fuera de las entradas virtuales Multispeed")
        bits = self._di_virtuales & mascara
        refs = [leer(p) for p in range(124, 132)]
        inferior, superior = leer(133), min(leer(134), 500)
        if not 0 <= inferior < superior:
            errores.append("Límites P0133/P0134 incompatibles con el banco")
        for p, valor in enumerate(refs, 124):
            if (p - 124) & mascara == p - 124 and not inferior <= valor <= superior:
                errores.append(f"P{p:04d}: fuera de los límites positivos del banco")
        habilitado = not errores
        return {"activo": activo, "habilitado": habilitado,
                "modo": "REM" if remoto else "LOC", "errores": errores,
                "bits": bits, "parametro": 124 + bits,
                "referencia_hz": refs[bits] / 10 if habilitado else None}

    def estado_di(self) -> dict:
        """Estado de los contactos virtuales, independiente de su función asignada."""
        entradas = []
        for di in (2, 3, 4):
            p = 262 + di
            funcion = self._registros[p, "general"]
            entradas.append({"entrada": di, "valor": bool(self._di_virtuales & (1 << (4 - di))),
                             "funcion": funcion, "simulada": funcion in (0, 13) or (funcion == 8 and self.sentido_di() is not None)})
        return {"habilitadas": True, "entradas": entradas}

    def seleccionar_di(self, entrada: int, valor: bool) -> dict:
        if entrada not in (2, 3, 4):
            raise ErrorVariador("Entrada digital no disponible.")
        mascara = 1 << (4 - entrada)
        self._di_virtuales = (self._di_virtuales | mascara) if valor else (self._di_virtuales & ~mascara)
        return self.estado_di()

    def _clave(self, registro: int) -> tuple[int, str]:
        if 1010 <= registro <= 1059:
            perfil = "rapp" if self.leer(1003) == 1 else "softplc"
            return registro, perfil
        return registro, "general"

    def leer(self, registro: int) -> int:
        marcha = self._registros[682, "general"] & 1
        if registro == 6:
            return int(bool(marcha))
        if registro == 680:
            estado = (1 << 8) | (1 << 1) if marcha else 0
            if marcha and self.sentido_di() == "horario":
                estado |= 1 << 10
            return estado | (1 << 12 if self._remoto() else 0)
        if registro == 12:
            bits = self._di_virtuales
            return int(bool(marcha)) | ((bits & 4) >> 1) | ((bits & 2) << 1) | ((bits & 1) << 3)
        if registro in (1, 2, 3, 4, 5, 7, 9, 10, 11, 30):
            fuente = self.leer(222 if self._remoto() else 221)
            if fuente == 8:
                ms = self.multispeed()
                ref = round(ms["referencia_hz"] * 10) if ms["habilitado"] else 0
            elif fuente == 9:
                crudo = self._registros[683, "general"]
                firmado = crudo if crudo < 32768 else crudo - 65536
                ref = round(abs(firmado) * self._registros[403, "general"] * 10 / ESCALA_REFERENCIA)
            else:
                ref = self._registros[121, "general"]
            if not marcha:
                ref = 0
            velocidad = ref if fuente == 8 else max(0, ref - int(2 + math.sin(time.monotonic() * 3) * 2))
            valores = {1: ref, 2: velocidad, 3: 14 if marcha else 0, 4: 535, 5: velocidad,
                       7: round(velocidad * 0.76), 9: 360 if marcha else 0, 10: 5 if marcha else 0,
                       11: 82 if marcha else 0, 30: 34 if marcha else 28}
            return valores[registro]
        try:
            return self._registros[self._clave(registro)]
        except KeyError as e:
            raise RangoNoDisponible(EXCEPCIONES[2]) from e

    def escribir(self, registro: int, crudo: int) -> None:
        self._registros[self._clave(registro)] = crudo

    def cerrar(self) -> None:
        pass
