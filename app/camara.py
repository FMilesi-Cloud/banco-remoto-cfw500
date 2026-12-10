"""Captura USB compartida y transmisión MJPEG de la mini PC."""

from __future__ import annotations

import asyncio
import logging
import os
import threading
import time
from functools import cache

log = logging.getLogger(__name__)
TIPO_MJPEG = "multipart/x-mixed-replace; boundary=cuadro"
CADUCIDAD_S = 2.0


@cache
def imagen_sin_senal() -> bytes:
    import cv2
    import numpy as np

    _, jpg = cv2.imencode(".jpg", np.zeros((16, 16, 3), dtype=np.uint8))
    return jpg.tobytes()


class CamaraUSB:
    """Cada dispositivo tiene un capturador, compartido por quienes miran."""

    def __init__(self, indice: int, ancho: int, alto: int, fps: int) -> None:
        self.indice, self.ancho, self.alto, self.fps = indice, ancho, alto, fps
        self._cerrada = threading.Event()
        self._lock = threading.Lock()
        self._visores = 0
        self._cuadro: tuple[float, bytes, int, int] | None = None
        self._hilo = threading.Thread(target=self._capturar, name=f"camara-usb-{indice}", daemon=True)
        self._hilo.start()

    def _abrir(self):
        import cv2

        # DirectShow permite pedir MJPEG al conversor USB en Windows.
        cap = cv2.VideoCapture(self.indice, cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.ancho)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.alto)
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        return cap

    def _codificar(self, imagen) -> bytes:
        import cv2

        ok, jpg = cv2.imencode(".jpg", imagen, [cv2.IMWRITE_JPEG_QUALITY, 70])
        return jpg.tobytes() if ok else b""

    def _capturar(self) -> None:
        cap = None
        try:
            while not self._cerrada.is_set():
                with self._lock:
                    visores = self._visores
                    if not visores:
                        self._cuadro = None
                if not visores:
                    if cap is not None:
                        cap.release()
                        cap = None
                    self._cerrada.wait(0.1)
                    continue

                inicio = time.monotonic()
                try:
                    if cap is None:
                        cap = self._abrir()
                        if not cap.isOpened():
                            raise OSError("no se pudo abrir")
                    ok, imagen = cap.read()
                    if not ok:
                        raise OSError("no entregó un cuadro")
                    jpg = self._codificar(imagen)
                    if jpg:
                        alto, ancho = imagen.shape[:2]
                        with self._lock:
                            self._cuadro = (time.monotonic(), jpg, ancho, alto)
                except Exception as e:
                    log.warning("Cámara USB %d: %s. Se reintentará.", self.indice, e)
                    if cap is not None:
                        cap.release()
                        cap = None
                    with self._lock:
                        self._cuadro = None
                    self._cerrada.wait(1.0)
                    continue
                self._cerrada.wait(max(0.0, 1 / self.fps - (time.monotonic() - inicio)))
        finally:
            if cap is not None:
                cap.release()

    def _cuadro_reciente(self) -> tuple[float, bytes, int, int] | None:
        with self._lock:
            cuadro = self._cuadro
        return cuadro if cuadro and time.monotonic() - cuadro[0] < CADUCIDAD_S else None

    def resolucion(self) -> tuple[int, int] | None:
        cuadro = self._cuadro_reciente()
        return (cuadro[2], cuadro[3]) if cuadro else None

    async def transmitir(self):
        with self._lock:
            self._visores += 1
        ultimo = None
        ultima_espera = float("-inf")
        try:
            while not self._cerrada.is_set():
                cuadro = self._cuadro_reciente()
                if cuadro and cuadro is not ultimo:
                    ultimo = cuadro
                    jpg = cuadro[1]
                elif not cuadro and time.monotonic() - ultima_espera >= 1:
                    ultima_espera = time.monotonic()
                    jpg = imagen_sin_senal()  # mantiene el stream abierto mientras se recupera la cámara
                else:
                    await asyncio.sleep(0.04)
                    continue
                yield (
                    b"--cuadro\r\nContent-Type: image/jpeg\r\nContent-Length: "
                    + str(len(jpg)).encode("ascii") + b"\r\n\r\n" + jpg + b"\r\n"
                )
        finally:
            with self._lock:
                self._visores -= 1

    def cerrar(self) -> None:
        self._cerrada.set()
        self._hilo.join(timeout=3)
