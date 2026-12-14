"""Primer ensayo multivelocidad: referencias por software, sin comandos de marcha."""
from decimal import Decimal, ROUND_HALF_UP
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from .variador import ErrorVariador, SinComunicacion

MAX_HZ = Decimal("50.0")
MIN_HZ = Decimal("5.0")
# STO, marcha, fire mode, parada rápida, configuración, alarma, girando,
# habilitado, JOG, subtensión, PID y falla.
BLOQUEO = sum(1 << b for b in (0, 1, 2, 4, 6, 7, 8, 9, 11, 13, 14, 15))


class Referencia(BaseModel):
    hz: Decimal = Field(ge=MIN_HZ, le=MAX_HZ, max_digits=3, decimal_places=1)


def referencia_cruda(hz: Decimal, nominal: int) -> int:
    if nominal != 50:
        raise HTTPException(409, "P0403 debe ser 50 Hz para este banco.")
    return int((hz * 8192 / nominal).to_integral_value(rounding=ROUND_HALF_UP))


def rutas_multispeed(s, variador, operaciones):
    router = APIRouter(prefix="/api/multispeed")

    def lectura_estado():
        nominal = 50 if s.fuente == "simulador" else variador.leer(403)
        crudo = variador.leer(683)
        firmado = crudo - 65536 if crudo >= 32768 else crudo
        estado = variador.leer(680)
        return {
            "fuente": s.fuente, "habilitado": s.fuente == "simulador" or s.multispeed_prueba_real,
            "nominal_hz": nominal, "referencia_hz": round(firmado * nominal / 8192, 2),
            "crudo": crudo, "salida_hz": variador.leer(5) / 10,
            "girando": bool(estado & (1 << 8)),
            "motor_habilitado": bool(estado & (1 << 9)),
            "falla": bool(estado & (1 << 15)),
        }

    @router.get("/estado")
    def estado():
        with operaciones:
            try:
                return lectura_estado()
            except ErrorVariador as e:
                raise HTTPException(503, f"No se pudo leer el estado: {e}") from e

    @router.post("/referencia")
    def aplicar(cambio: Referencia, request: Request):
        origen = request.headers.get("origin")
        if origen is not None and urlparse(origen).netloc != request.headers.get("host"):
            raise HTTPException(403, "Origen no permitido.")
        real = s.fuente == "modbus"
        if real and (not s.multispeed_prueba_real or s.host not in ("127.0.0.1", "::1", "localhost")
                     or request.client is None or request.client.host not in ("127.0.0.1", "::1")):
            raise HTTPException(403, "Prueba real deshabilitada o acceso no local.")
        with operaciones:
            try:
                nominal = variador.leer(403) if real else 50
                crudo = referencia_cruda(cambio.hz, nominal)
                if real:
                    if variador.leer(222) != 9:
                        raise HTTPException(409, "P0222 debe seleccionar referencia serial (9).")
                    if not variador.leer(133) <= cambio.hz * 10 <= variador.leer(134):
                        raise HTTPException(409, "Referencia fuera de los límites P0133/P0134.")
                    if variador.leer(682) & 0b1011 or variador.leer(680) & BLOQUEO:
                        raise HTTPException(409, "Detené y deshabilitá el motor antes de aplicar.")
            except ErrorVariador as e:
                raise HTTPException(503, f"Lectura previa fallida. No se escribió: {e}") from e

            # Una escritura, nunca reenviar automáticamente ante acuse perdido.
            try:
                variador.escribir(683, crudo)
            except SinComunicacion:
                pass
            except ErrorVariador as e:
                raise HTTPException(409, f"Escritura rechazada: {e}") from e
            try:
                datos = lectura_estado()
            except ErrorVariador as e:
                raise HTTPException(503, f"No se verificó P0683; el valor pudo haber cambiado: {e}") from e
            if datos["crudo"] != crudo:
                raise HTTPException(409, "P0683 leído no coincide. No se confirma el cambio.")
            return {**datos, "solicitado_hz": float(cambio.hz), "confirmado": True}

    return router
