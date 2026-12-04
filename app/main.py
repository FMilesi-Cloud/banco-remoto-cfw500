"""Banco remoto del CFW500: una sola página, sin login.

- /            la página (datos del motor, parámetros, cámara, tablero)
- /ws          variables de funcionamiento en vivo (WebSocket)
- /api/...     parámetros (leer/escribir), grabaciones CSV (grabar/descargar), tablero digital
- /camara/motor, /camara/tablero   video de las dos webcams (MJPEG)

Sin login a propósito: los turnos y el acceso los maneja la plataforma de CONFEDI/UBA. La única protección que
queda acá es la lista de parámetros escribibles con sus rangos (parametros.py) y el chequeo de origen.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .camara import TIPO as TIPO_MJPEG
from .camara import CamaraUSB
from .config import Settings
from .grabador import ErrorGrabacion, Grabador
from .parametros import (CATALOGO, GRAFICADOS, MAX_PARAMETRO, P_CONTROL, P_REF_SERIE, POR_NUMERO, RESTABLECIBLES,
                         Parametro,
                         palabra_control, referencia_serie)
from .variador import ErrorVariador, SinComunicacion, VariadorModbus, VariadorSimulado

log = logging.getLogger(__name__)
STATIC = Path(__file__).parent / "static"
TAM_COLA_CLIENTE = 500
N_LLAVES = 4


class Escritura(BaseModel):
    valor: float


class CambioTablero(BaseModel):
    elemento: Literal["llaves", "potenciometro"]
    indice: int
    valor: bool | int


def describir(par: Parametro | None, p: int, crudo: int | None = None, error: str | None = None) -> dict:
    d = {"p": p, "codigo": f"P{p:04d}", "crudo": crudo, "error": error}
    if par is None:  # fuera del catálogo: solo el número crudo
        return d | {"nombre": "", "unidad": "", "escribir": False, "valor": crudo, "texto": None}
    valor = None if crudo is None else par.a_valor(crudo)
    return d | {"nombre": par.nombre, "unidad": par.unidad, "dec": par.dec, "escribir": par.escribir,
                "min": par.min, "max": par.max, "opciones": par.opciones, "valor": valor,
                "texto": par.opciones.get(int(valor)) if valor is not None and par.opciones else None}


def crear_app(settings: Settings | None = None) -> FastAPI:
    s = settings or Settings()
    variador = (VariadorModbus(s.puerto_serie, s.baudios, s.paridad, s.bits_parada, s.direccion, s.timeout_s,
                                s.pausa_s)
                if s.fuente == "modbus" else VariadorSimulado())
    grabador = Grabador(s.carpeta_grabaciones, s.max_grabacion_s, s.formato_csv)
    campos = [{"p": par.codigo, "nombre": par.campo, "titulo": par.nombre, "unidad": par.unidad, "dec": par.dec}
              for par in GRAFICADOS]
    columnas = [f"{par.codigo}_{par.campo}_{par.unidad}".rstrip("_").replace("%", "pct") for par in GRAFICADOS]
    vivo = {"enlace": "desconectado", "error": None, "estado_variador": None, "salidas": None, "ultima": None}
    historial: deque[dict] = deque()
    clientes: set[asyncio.Queue] = set()
    # Llaves y potenciómetro mandan el variador por Modbus (palabra de control P0682 y referencia P0683). Arranca
    # todo abierto y en 0: el motor parado.
    tablero = {"llaves": [False] * N_LLAVES, "potenciometro": 0, "simulado": s.fuente == "simulador"}
    # Dos webcams USB: una mira el motor y otra el tablero. Cada una se prende solo mientras alguien la mira.
    camaras = {nombre: CamaraUSB(indice, s.camara_ancho, s.camara_alto, s.camara_fps)
               for nombre, indice in (("motor", s.camara_motor_usb), ("tablero", s.camara_tablero_usb))
               if indice is not None}

    def difundir(msg: dict) -> None:
        for cola in clientes:
            try:
                cola.put_nowait(msg)
            except asyncio.QueueFull:
                pass  # mejor perder muestras en un cliente lento que trabar a todos

    def estado() -> dict:
        recibiendo = vivo["ultima"] is not None and time.monotonic() - vivo["ultima"] < s.sin_datos_tras_s
        return {"tipo": "estado", "fuente": s.fuente, "enlace": vivo["enlace"], "error": vivo["error"],
                "error_mando": vivo.get("error_mando"),
                "recibiendo_datos": recibiendo, "estado_variador": vivo["estado_variador"], "salidas": vivo["salidas"],
                "grabacion": grabador.estado(), "clientes": len(clientes)}

    def al_leer(ts: float, valores: list[float | None], estado_variador: str | None, salidas: int | None) -> None:
        vivo.update(enlace="conectado", error=None, estado_variador=estado_variador, salidas=salidas,
                    ultima=time.monotonic())
        muestra = {"tipo": "muestra", "ts": ts, "v": valores}
        historial.append(muestra)
        while historial and ts - historial[0]["ts"] > s.historial_s:
            historial.popleft()
        grabador.escribir(ts, valores)
        difundir(muestra)

    def al_perder(error: str) -> None:
        if vivo["enlace"] != "desconectado":
            log.warning("Sin comunicación con el variador: %s", error)
        vivo.update(enlace="desconectado", error=error)

    def leer_o_nada(p: int) -> int | None:
        try:
            return variador.leer(p)
        except SinComunicacion:
            raise
        except ErrorVariador:
            return None  # ese parámetro no existe en este equipo

    def mandar_tablero() -> None:
        """Escribe la palabra de control y la referencia según el tablero. Se repite en cada ciclo de lectura: si el
        servidor o la PC se caen, el variador deja de recibirlas y para por su watchdog serie (P0313/P0314)."""
        try:
            variador.escribir(P_REF_SERIE, referencia_serie(tablero["potenciometro"]))
            variador.escribir(P_CONTROL, palabra_control(tablero["llaves"]))
            vivo["error_mando"] = None
        except SinComunicacion:
            raise
        except ErrorVariador as e:
            if vivo.get("error_mando") is None:
                log.warning("El variador no acepta el mando del tablero (P0682/P0683): %s", e)
            vivo["error_mando"] = str(e)

    def parar(motivo: str) -> None:
        if tablero["llaves"][0] or tablero["potenciometro"]:
            log.warning("Motor parado: %s", motivo)
        tablero["llaves"][0] = False
        tablero["potenciometro"] = 0

    def sondear(loop: asyncio.AbstractEventLoop, detener: threading.Event) -> None:
        """Hilo: manda el tablero y lee las variables de funcionamiento cada periodo_lectura_s."""
        espera = 1.0
        while not detener.is_set():
            inicio = time.monotonic()
            try:
                mandar_tablero()
                valores = []
                for par in GRAFICADOS:
                    try:
                        valores.append(par.a_valor(variador.leer(par.p)))
                    except SinComunicacion:
                        raise
                    except ErrorVariador:
                        valores.append(None)  # ese parámetro no existe en este equipo: columna vacía
                estado_v = leer_o_nada(6)
                estado_v = None if estado_v is None else POR_NUMERO[6].opciones.get(estado_v, "?")
                salidas = leer_o_nada(13)  # testigos del tablero
            except SinComunicacion as e:
                loop.call_soon_threadsafe(al_perder, str(e))
                detener.wait(espera)
                espera = min(espera * 2, 10.0)
                continue
            espera = 1.0
            loop.call_soon_threadsafe(al_leer, time.time(), valores, estado_v, salidas)
            detener.wait(max(0.0, s.periodo_lectura_s - (time.monotonic() - inicio)))

    async def bucle_estado() -> None:
        ultimo_cliente = time.monotonic()
        while True:
            await asyncio.sleep(1.0)
            # Nadie mirando la página (cerró la pestaña, se cortó internet): el motor no queda girando solo.
            if clientes:
                ultimo_cliente = time.monotonic()
            elif time.monotonic() - ultimo_cliente > s.parar_sin_clientes_s:
                parar(f"nadie conectado hace más de {s.parar_sin_clientes_s:g} s")
            difundir(estado())

    @asynccontextmanager
    async def ciclo_de_vida(app: FastAPI):
        detener = threading.Event()
        hilo = threading.Thread(target=sondear, args=(asyncio.get_running_loop(), detener), name="sondeo", daemon=True)
        hilo.start()
        tarea = asyncio.create_task(bucle_estado())
        log.info("Variador: %s", s.fuente if s.fuente == "simulador" else f"Modbus RTU en {s.puerto_serie}")
        try:
            yield
        finally:
            detener.set()
            tarea.cancel()
            hilo.join(timeout=5)
            try:
                variador.escribir(P_CONTROL, 0)  # apagado del servidor: parar el motor
            except ErrorVariador:
                pass
            grabador.detener("apagado del servidor")
            for camara in camaras.values():
                await asyncio.to_thread(camara.cerrar)

    app = FastAPI(
        lifespan=ciclo_de_vida,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        telemetry={"logs": False, "tracing": False, "metrics": False},
    )
    app.state.variador = variador

    @app.middleware("http")
    async def cabeceras(request: Request, call_next):
        resp = await call_next(request)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'")
        resp.headers.setdefault("Cache-Control", "no-cache")
        return resp

    def mismo_origen(origen: str | None, host: str | None) -> bool:
        # Evita que otra página abierta en el navegador del alumno escriba parámetros por él (CSRF).
        return origen is None or urlparse(origen).netloc == host

    def validar_origen(request: Request) -> None:
        if not mismo_origen(request.headers.get("origin"), request.headers.get("host")):
            raise HTTPException(403, "origen no permitido")

    # --- Información general ---

    @app.get("/api/info")
    def info():
        return {"fuente": s.fuente, "direccion": s.direccion, "camaras": sorted(camaras), "campos": campos}

    # --- Parámetros del variador ---

    @app.get("/api/parametros")
    def leer_todos():
        resultado = []
        primer_error_serie = None
        hubo_respuesta = False
        fallos_seguidos = 0
        for indice, par in enumerate(CATALOGO):
            try:
                crudo = variador.leer(par.p)
            except SinComunicacion as e:
                if primer_error_serie is None:
                    primer_error_serie = e
                resultado.append(describir(par, par.p, error=str(e)))
                fallos_seguidos += 1
                if fallos_seguidos >= 3:
                    resultado.extend(
                        describir(pendiente, pendiente.p, error="Lectura interrumpida por fallos consecutivos de comunicación")
                        for pendiente in CATALOGO[indice + 1:]
                    )
                    break
            except ErrorVariador as e:
                fallos_seguidos = 0
                hubo_respuesta = True
                resultado.append(describir(par, par.p, error=str(e)))
            else:
                fallos_seguidos = 0
                hubo_respuesta = True
                resultado.append(describir(par, par.p, crudo))
        if not hubo_respuesta and primer_error_serie is not None:
            raise HTTPException(503, str(primer_error_serie)) from primer_error_serie
        return resultado

    @app.get("/api/parametros/{p}")
    def leer_uno(p: int):
        if not 0 <= p <= MAX_PARAMETRO:
            raise HTTPException(422, f"el número de parámetro va de 0 a {MAX_PARAMETRO}")
        try:
            return describir(POR_NUMERO.get(p), p, variador.leer(p))
        except SinComunicacion as e:
            raise HTTPException(503, str(e)) from e
        except ErrorVariador as e:
            raise HTTPException(409, f"P{p:04d}: {e}") from e

    @app.post("/api/parametros/restablecer")
    def restablecer(request: Request):
        """Escribe el valor de base de cada parámetro que lo tiene. Sigue aunque alguno falle (lo informa)."""
        validar_origen(request)
        resultado = []
        for par in RESTABLECIBLES:
            try:
                variador.escribir(par.p, par.a_crudo(par.defecto))
                resultado.append(describir(par, par.p, variador.leer(par.p)))
            except SinComunicacion as e:
                raise HTTPException(503, str(e)) from e
            except ErrorVariador as e:
                resultado.append(describir(par, par.p, error=str(e)))
        log.info("Parámetros restablecidos a los valores de base (desde %s)",
                 request.client.host if request.client else "?")
        return resultado

    @app.post("/api/parametros/{p}")
    def escribir(p: int, cambio: Escritura, request: Request):
        validar_origen(request)
        par = POR_NUMERO.get(p)
        if par is None or not par.escribir:
            raise HTTPException(403, f"P{p:04d} no se puede modificar desde la página")
        if not par.min <= cambio.valor <= par.max:
            raise HTTPException(422, f"{par.codigo} tiene que estar entre {par.min:g} y {par.max:g} {par.unidad}".rstrip())
        try:
            variador.escribir(p, par.a_crudo(cambio.valor))
            leido = variador.leer(p)
        except SinComunicacion as e:
            raise HTTPException(503, str(e)) from e
        except ErrorVariador as e:
            raise HTTPException(409, f"{par.codigo}: {e}") from e
        log.info("Escrito %s = %s %s (desde %s)", par.codigo, cambio.valor, par.unidad,
                 request.client.host if request.client else "?")
        return describir(par, p, leido)

    # --- Grabaciones CSV ---

    @app.post("/api/grabacion/iniciar")
    def iniciar_grabacion(request: Request):
        validar_origen(request)
        try:
            nombre = grabador.iniciar(columnas)
        except ErrorGrabacion as e:
            raise HTTPException(409, str(e)) from e
        difundir(estado())
        return {"nombre": nombre}

    @app.post("/api/grabacion/detener")
    def detener_grabacion(request: Request):
        validar_origen(request)
        nombre = grabador.detener()
        difundir(estado())
        return {"nombre": nombre}

    @app.get("/api/grabaciones")
    def listar_grabaciones():
        return grabador.listar()

    @app.get("/api/grabaciones/{nombre}")
    def descargar(nombre: str):
        try:
            ruta = grabador.ruta_segura(nombre)
        except ErrorGrabacion as e:
            raise HTTPException(404, "no encontrada") from e
        return FileResponse(ruta, media_type="text/csv", filename=nombre)

    # --- Tablero digital: lo manda al variador el hilo de sondeo (mandar_tablero) ---

    @app.get("/api/tablero")
    def ver_tablero():
        return tablero

    @app.post("/api/tablero")
    def cambiar_tablero(cambio: CambioTablero, request: Request):
        validar_origen(request)
        if cambio.elemento == "potenciometro":
            tablero["potenciometro"] = max(0, min(100, int(cambio.valor)))
        else:
            lista = tablero[cambio.elemento]
            if not 0 <= cambio.indice < len(lista):
                raise HTTPException(422, "índice fuera de rango")
            lista[cambio.indice] = bool(cambio.valor)
        log.info("Tablero: %s %s = %s (desde %s)", cambio.elemento, cambio.indice, cambio.valor,
                 request.client.host if request.client else "?")
        return tablero

    # --- Cámara ---

    @app.get("/camara/{nombre}")
    async def ver_camara(nombre: str):
        if nombre not in camaras:
            raise HTTPException(404, f"cámara '{nombre}' no configurada (BANCO_CAMARA_{nombre.upper()}_USB)")
        return StreamingResponse(camaras[nombre].transmitir(), media_type=TIPO_MJPEG)

    # --- Variables en vivo ---

    @app.websocket("/ws")
    async def ws(websocket: WebSocket):
        if not mismo_origen(websocket.headers.get("origin"), websocket.headers.get("host")):
            await websocket.close(code=1008)
            return
        if len(clientes) >= s.max_clientes:
            await websocket.close(code=1013)
            return
        await websocket.accept()
        cola: asyncio.Queue = asyncio.Queue(maxsize=TAM_COLA_CLIENTE)
        for msg in (estado(), {"tipo": "encabezado", "campos": campos},
                    {"tipo": "historial", "muestras": list(historial)[-TAM_COLA_CLIENTE + 10:]}):
            cola.put_nowait(msg)
        clientes.add(cola)

        async def enviar():
            while True:
                await websocket.send_json(await cola.get())

        async def recibir():
            while True:  # no se esperan mensajes: solo detecta la desconexión
                await websocket.receive_text()

        tareas = [asyncio.create_task(enviar()), asyncio.create_task(recibir())]
        try:
            terminadas, _ = await asyncio.wait(tareas, return_when=asyncio.FIRST_COMPLETED)
            for t in terminadas:
                e = t.exception()
                if e and not isinstance(e, WebSocketDisconnect):
                    log.debug("WebSocket cerrado: %r", e)
        finally:
            for t in tareas:
                t.cancel()
            clientes.discard(cola)

    app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
    return app
