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
from .variador import ErrorVariador, PuertoNoDisponible, RangoNoDisponible, VariadorModbus, VariadorSimulado

log = logging.getLogger(__name__)
STATIC = Path(__file__).parent / "static"
TAM_COLA_CLIENTE = 500
PERIODO_MAXIMO_S = 0.08
VENTANA_TASA_S = 2.0
REPROBAR_RANGO_S = 5.0
PAUSA_RECONEXION_S = 1.0
REGISTRO_RECONEXION = 2
# P0004 y P0008 no se muestran. Si el equipo rechaza alguno, consultar rangos que los omiten.
RANGOS_TELEMETRIA = (
    ((1, 9),),
    ((1, 7), (9, 1)),
    ((1, 3), (5, 3), (9, 1)),
)


def crear_app(settings: Settings | None = None) -> FastAPI:
    s = settings or Settings()
    variador = (VariadorModbus(s.puerto_serie, s.baudios, s.paridad, s.bits_parada, s.direccion, s.timeout_s,
                                s.pausa_s)
                if s.fuente == "modbus" else VariadorSimulado())
    registros_grafico = {par.p: par for par in GRAFICADOS}
    registros_vivos = [*registros_grafico, 6]
    campos = [{"p": par.codigo, "nombre": par.campo, "titulo": par.nombre, "unidad": par.unidad, "dec": par.dec}
              for par in GRAFICADOS]
    vivo = {"error": None, "estado_variador": None, "ultima": None, "modo_lectura": None}
    historial: deque[dict] = deque()
    muestras_completas: deque[float] = deque()
    clientes: set[asyncio.Queue] = set()

    def difundir(msg: dict) -> None:
        for cola in clientes:
            try:
                cola.put_nowait(msg)
            except asyncio.QueueFull:
                pass  # mejor perder muestras en un cliente lento que trabar a todos

    def estado() -> dict:
        ahora = time.monotonic()
        while muestras_completas and ahora - muestras_completas[0] >= VENTANA_TASA_S:
            muestras_completas.popleft()
        recibiendo = vivo["ultima"] is not None and ahora - vivo["ultima"] < s.sin_datos_tras_s
        return {"tipo": "estado", "fuente": s.fuente, "enlace": "conectado" if recibiendo else "desconectado",
                "error": vivo["error"], "recibiendo_datos": recibiendo,
                "estado_variador": vivo["estado_variador"], "modo_lectura": vivo["modo_lectura"], "hz": len(muestras_completas) / VENTANA_TASA_S}

    def al_leer(ts: float, valores: list[float | None], estado_variador: str | None,
                error: str | None, modo_lectura: str, parciales: bool) -> None:
        ahora = time.monotonic()
        vivo["modo_lectura"] = modo_lectura
        if None not in valores:
            muestras_completas.append(ahora)
        if any(valor is not None for valor in valores):
            vivo.update(error=error, estado_variador=estado_variador)
            if not parciales:
                vivo["ultima"] = ahora
        else:
            if vivo["error"] != error:
                log.warning("Sin comunicación con el variador: %s", error)
            vivo["error"] = error
        muestra = {"tipo": "muestra", "ts": ts, "v": valores}
        if parciales:
            muestra["valores_emitidos"] = True
        historial.append(muestra)
        while historial and ts - historial[0]["ts"] > s.historial_s:
            historial.popleft()
        difundir(muestra)

    def al_recibir_parcial(valores: dict[str, float]) -> None:
        vivo["ultima"] = time.monotonic()
        difundir({"tipo": "lectura", "ts": time.time(), "valores": valores})

    def emitir_parcial(loop: asyncio.AbstractEventLoop, crudos: dict[int, int]) -> None:
        valores = {par.codigo: par.a_valor(crudos[p]) for p, par in registros_grafico.items() if p in crudos}
        if valores:
            loop.call_soon_threadsafe(al_recibir_parcial, valores)

    def leer_individual(registro: int) -> int:
        if s.fuente == "modbus":
            return variador.leer(registro, intentos=1)
        return variador.leer(registro)

    def sondear(loop: asyncio.AbstractEventLoop, detener: threading.Event) -> None:
        periodo = min(s.periodo_lectura_s, PERIODO_MAXIMO_S)
        individual = len(RANGOS_TELEMETRIA)
        modo = 0 if s.fuente == "modbus" else individual
        minimo = modo
        validado = None
        fallos_bloque = 0
        proxima_prueba = time.monotonic() + REPROBAR_RANGO_S
        ultimo_dato = time.monotonic()
        reconectar = False
        try:
            while not detener.is_set():
                inicio = time.monotonic()
                if reconectar:
                    variador.cerrar()
                    try:
                        velocidad = leer_individual(REGISTRO_RECONEXION)
                    except ErrorVariador as e:
                        if detener.is_set():
                            return
                        loop.call_soon_threadsafe(al_leer, time.time(), [None] * len(GRAFICADOS), None,
                                                 str(e), "Reconectando", False)
                        detener.wait(PAUSA_RECONEXION_S)
                        continue
                    if detener.is_set():
                        return
                    emitir_parcial(loop, {REGISTRO_RECONEXION: velocidad})
                    ultimo_dato = time.monotonic()
                    modo = validado if validado is not None else max(minimo, modo)
                    fallos_bloque = 0
                    reconectar = False
                    continue

                prueba = modo > minimo and inicio >= proxima_prueba
                elegido = minimo if prueba else modo
                if prueba:
                    proxima_prueba = inicio + REPROBAR_RANGO_S
                error = None
                crudos = {}
                parciales = s.fuente == "modbus" and elegido != 0
                puerto_no_disponible = False
                if elegido < individual:
                    modo_lectura = f"{len(RANGOS_TELEMETRIA[elegido])} bloque(s)"
                    for primero, cantidad in RANGOS_TELEMETRIA[elegido]:
                        if detener.is_set():
                            return
                        try:
                            datos = variador.leer_bloque(primero, cantidad, intentos=1)
                        except PuertoNoDisponible as e:
                            error = str(e)
                            puerto_no_disponible = True
                            break
                        except RangoNoDisponible as e:
                            error = str(e)
                            if elegido == minimo:
                                minimo += 1
                            if not prueba:
                                modo += 1
                                fallos_bloque = 0
                            break
                        except ErrorVariador as e:
                            error = str(e)
                        else:
                            bloque = dict(enumerate(datos, start=primero))
                            crudos.update(bloque)
                            if parciales:
                                emitir_parcial(loop, bloque)
                else:
                    modo_lectura = "Individual" if parciales else "Simulador"
                    for registro in registros_vivos:
                        if detener.is_set():
                            return
                        try:
                            crudos[registro] = leer_individual(registro)
                        except PuertoNoDisponible as e:
                            error = str(e)
                            puerto_no_disponible = True
                            break
                        except ErrorVariador as e:
                            error = str(e)
                        else:
                            if parciales:
                                emitir_parcial(loop, {registro: crudos[registro]})

                completo = registros_grafico.keys() <= crudos.keys()
                if completo:
                    modo = validado = elegido
                    fallos_bloque = 0
                elif not prueba and modo == elegido and elegido < individual and validado != elegido:
                    fallos_bloque += 1
                    if fallos_bloque == 3:
                        # Probar un rango más corto solo si este aún no demostró que puede leer todas las variables.
                        modo += 1
                        fallos_bloque = 0

                if detener.is_set():
                    return
                valores = [par.a_valor(crudos[par.p]) if par.p in crudos else None for par in GRAFICADOS]
                estado_v = ESTADOS.get(crudos[6], "?") if 6 in crudos else None
                if any(valor is not None for valor in valores):
                    ultimo_dato = time.monotonic()
                elif s.fuente == "modbus" and (puerto_no_disponible or time.monotonic() - ultimo_dato >= s.sin_datos_tras_s):
                    reconectar = True
                if not prueba or completo or reconectar:
                    modo_visible = "Reconectando" if reconectar else modo_lectura
                    loop.call_soon_threadsafe(al_leer, time.time(), valores, estado_v, error, modo_visible, parciales)
                detener.wait(max(0.0, periodo - (time.monotonic() - inicio)))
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
