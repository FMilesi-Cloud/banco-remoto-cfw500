"""Monitor de variables en vivo del CFW500 mediante WebSocket."""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from .config import Settings
from .parametros import ESTADOS, GRAFICADOS
from .variador import ErrorVariador, VariadorModbus, VariadorSimulado

log = logging.getLogger(__name__)
STATIC = Path(__file__).parent / "static"
TAM_COLA_CLIENTE = 500


def crear_app(settings: Settings | None = None) -> FastAPI:
    s = settings or Settings()
    variador = (VariadorModbus(s.puerto_serie, s.baudios, s.paridad, s.bits_parada, s.direccion, s.timeout_s,
                                s.pausa_s)
                if s.fuente == "modbus" else VariadorSimulado())
    campos = [{"p": par.codigo, "nombre": par.campo, "titulo": par.nombre, "unidad": par.unidad, "dec": par.dec}
              for par in GRAFICADOS]
    vivo = {"enlace": "desconectado", "error": None, "estado_variador": None, "ultima": None}
    historial: deque[dict] = deque()
    clientes: set[asyncio.Queue] = set()

    def difundir(msg: dict) -> None:
        for cola in clientes:
            try:
                cola.put_nowait(msg)
            except asyncio.QueueFull:
                pass  # mejor perder muestras en un cliente lento que trabar a todos

    def estado() -> dict:
        recibiendo = vivo["ultima"] is not None and time.monotonic() - vivo["ultima"] < s.sin_datos_tras_s
        return {"tipo": "estado", "fuente": s.fuente, "enlace": vivo["enlace"],
                "error": vivo["error"], "recibiendo_datos": recibiendo,
                "estado_variador": vivo["estado_variador"]}

    def al_leer(ts: float, valores: list[float | None], estado_variador: str | None) -> None:
        vivo.update(enlace="conectado", error=None, estado_variador=estado_variador, ultima=time.monotonic())
        muestra = {"tipo": "muestra", "ts": ts, "v": valores}
        historial.append(muestra)
        while historial and ts - historial[0]["ts"] > s.historial_s:
            historial.popleft()
        difundir(muestra)

    def al_perder(error: str | None) -> None:
        if vivo["enlace"] != "desconectado":
            log.warning("Sin comunicación con el variador: %s", error)
        vivo.update(enlace="desconectado", error=error, ultima=None)

    def sondear(loop: asyncio.AbstractEventLoop, detener: threading.Event) -> None:
        espera = 1.0
        try:
            while not detener.is_set():
                inicio = time.monotonic()
                valores = []
                ultimo_error = None
                for par in GRAFICADOS:
                    if detener.is_set():
                        return
                    try:
                        valores.append(par.a_valor(variador.leer(par.p)))
                    except ErrorVariador as e:
                        ultimo_error = str(e)
                        valores.append(None)
                if detener.is_set():
                    return
                if all(valor is None for valor in valores):
                    loop.call_soon_threadsafe(al_perder, ultimo_error)
                    detener.wait(espera)
                    espera = min(espera * 2, 10.0)
                    continue
                try:
                    estado_v = ESTADOS.get(variador.leer(6), "?")
                except ErrorVariador:
                    estado_v = None
                if detener.is_set():
                    return
                espera = 1.0
                loop.call_soon_threadsafe(al_leer, time.time(), valores, estado_v)
                detener.wait(max(0.0, s.periodo_lectura_s - (time.monotonic() - inicio)))
        finally:
            variador.cerrar()

    async def bucle_estado() -> None:
        while True:
            await asyncio.sleep(1.0)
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
            await asyncio.to_thread(hilo.join, 5)

    app = FastAPI(
        lifespan=ciclo_de_vida,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        telemetry={"logs": False, "tracing": False, "metrics": False},
    )

    @app.middleware("http")
    async def cabeceras(request: Request, call_next):
        resp = await call_next(request)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'")
        resp.headers.setdefault("Cache-Control", "no-cache")
        return resp

    @app.websocket("/ws")
    async def ws(websocket: WebSocket):
        origen = websocket.headers.get("origin")
        if origen is not None and urlparse(origen).netloc != websocket.headers.get("host"):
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
