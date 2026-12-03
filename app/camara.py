"""Webcam USB (ej. Logitech C922) enchufada en esta PC, servida como MJPEG.

Una sola captura compartida por todos los que miran (las webcams solo las puede abrir un programa a la vez),
y la cámara se prende solo mientras alguien mira: sin espectadores se suelta y se apaga la luz.
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
import time

log = logging.getLogger(__name__)
LIMITE = b"cuadro"
TIPO = f"multipart/x-mixed-replace; boundary={LIMITE.decode()}"


class CamaraUSB:
    def __init__(self, indice: int, ancho: int, alto: int, fps: int, calidad: int = 70) -> None:
        self.indice, self.ancho, self.alto, self.fps, self.calidad = indice, ancho, alto, fps, calidad
        self.cuadro: bytes | None = None
        self.numero = 0  # sube con cada cuadro nuevo
        self.espectadores = 0
        self.sin_imagen_s = 10.0  # si la cámara no manda nada en este tiempo, se corta el stream
        self._activa = True
        self._hilo = threading.Thread(target=self._bucle, name="camara-usb", daemon=True)
        self._hilo.start()

    def abrir(self):
        import cv2  # solo hace falta si hay webcam configurada

        # DirectShow en Windows: deja pedirle MJPEG a la C922 (sin eso manda YUY2 y 1080p va a 5 fps).
        # El orden importa (probado con la C922): primero la resolución y después MJPEG. Pedirle FPS después lo
        # vuelve a YUY2; el ritmo lo maneja _bucle.
        cap = cv2.VideoCapture(self.indice, cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.ancho)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.alto)
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        return cap

    def codificar(self, imagen) -> bytes:
        import cv2

        ok, jpg = cv2.imencode(".jpg", imagen, [cv2.IMWRITE_JPEG_QUALITY, self.calidad])
        return jpg.tobytes() if ok else b""

    def _bucle(self) -> None:
        cap = None
        while self._activa:
            if self.espectadores == 0:
                if cap is not None:
                    cap.release()
                    cap = None
                    log.info("Cámara USB apagada (nadie mirando)")
                time.sleep(0.3)
                continue
            if cap is None:
                cap = self.abrir()
                if not cap.isOpened():
                    log.error("No se pudo abrir la webcam %d (¿enchufada? ¿la usa otro programa?)", self.indice)
                    cap = None
                    time.sleep(3)
                    continue
                log.info("Cámara USB %d encendida", self.indice)
            inicio = time.monotonic()
            ok, imagen = cap.read()
            if not ok:
                log.warning("La webcam dejó de mandar imagen; se reintenta")
                cap.release()
                cap = None
                time.sleep(2)
                continue
            self.cuadro = self.codificar(imagen)
            self.numero += 1
            time.sleep(max(0.0, 1 / self.fps - (time.monotonic() - inicio)))
        if cap is not None:
            cap.release()

    def cerrar(self) -> None:
        self._activa = False
        self._hilo.join(timeout=5)

    async def transmitir(self):
        """MJPEG para un espectador."""
        self.espectadores += 1
        try:
            visto, ultimo = self.numero, time.monotonic()
            while time.monotonic() - ultimo < self.sin_imagen_s:
                if self.numero != visto and self.cuadro:
                    visto, ultimo, jpg = self.numero, time.monotonic(), self.cuadro
                    yield (b"--" + LIMITE + b"\r\nContent-Type: image/jpeg\r\nContent-Length: "
                           + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n")
                else:
                    await asyncio.sleep(0.02)
        finally:
            self.espectadores -= 1
