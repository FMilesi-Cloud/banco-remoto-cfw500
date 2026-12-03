"""Grabación de sesiones a CSV."""

from __future__ import annotations

import csv
import logging
import re
import time
from datetime import datetime
from pathlib import Path
from typing import IO, Any

log = logging.getLogger(__name__)

_NOMBRE_RE = re.compile(r"^sesion_\d{8}_\d{6}(_\d{1,3})?\.csv$")


class ErrorGrabacion(Exception):
    pass


class Grabador:
    def __init__(self, carpeta: Path, max_s: int, formato: str) -> None:
        self.carpeta = carpeta
        self.max_s = max_s
        self.excel_ar = formato == "excel_ar"
        self._archivo: IO[str] | None = None
        self._writer: Any = None
        self.nombre: str | None = None
        self._inicio_mono = 0.0
        self.filas = 0
        self.ultimo_motivo_fin: str | None = None

    @property
    def activa(self) -> bool:
        return self._archivo is not None

    def estado(self) -> dict:
        return {
            "activa": self.activa,
            "nombre": self.nombre,
            "segundos": round(time.monotonic() - self._inicio_mono, 1) if self.activa else 0,
            "filas": self.filas,
            "ultimo_motivo_fin": self.ultimo_motivo_fin,
        }

    def iniciar(self, columnas: list[str]) -> str:
        if self.activa:
            raise ErrorGrabacion("ya hay una grabación en curso")
        self.carpeta.mkdir(parents=True, exist_ok=True)
        base = datetime.now().strftime("sesion_%Y%m%d_%H%M%S")
        nombre, i = f"{base}.csv", 1
        while (self.carpeta / nombre).exists():
            nombre, i = f"{base}_{i}.csv", i + 1
        # utf-8-sig agrega el BOM para que Excel detecte bien la codificación.
        self._archivo = open(self.carpeta / nombre, "w", newline="", encoding="utf-8-sig")
        self._writer = csv.writer(self._archivo, delimiter=";" if self.excel_ar else ",")
        self._writer.writerow(["fecha_hora", *columnas])
        self.nombre, self.filas, self._inicio_mono = nombre, 0, time.monotonic()
        self.ultimo_motivo_fin = None
        log.info("Grabación iniciada: %s", nombre)
        return nombre

    def escribir(self, ts: float, valores: list[float | None]) -> None:
        if not self.activa:
            return
        if time.monotonic() - self._inicio_mono > self.max_s:
            self.detener("se alcanzó la duración máxima")
            return
        fecha = datetime.fromtimestamp(ts).isoformat(timespec="milliseconds")
        self._writer.writerow([fecha, *("" if v is None else self._num(v) for v in valores)])
        self.filas += 1
        if self.filas % 20 == 0:
            self._archivo.flush()

    def detener(self, motivo: str = "detenida por el usuario") -> str | None:
        if not self.activa:
            return None
        assert self._archivo is not None
        self._archivo.close()
        nombre = self.nombre
        self._archivo = self._writer = None
        self.ultimo_motivo_fin = motivo
        log.info("Grabación %s finalizada (%s, %d filas)", nombre, motivo, self.filas)
        return nombre

    def _num(self, v: float) -> str:
        s = repr(round(v, 6))
        return s.replace(".", ",") if self.excel_ar else s

    def listar(self) -> list[dict]:
        if not self.carpeta.exists():
            return []
        archivos = [p for p in self.carpeta.iterdir() if p.is_file() and _NOMBRE_RE.match(p.name)]
        archivos.sort(key=lambda p: p.name, reverse=True)
        return [{"nombre": p.name, "bytes": p.stat().st_size,
                 "en_curso": p.name == self.nombre and self.activa} for p in archivos]

    def ruta_segura(self, nombre: str) -> Path:
        """Valida el nombre pedido para evitar path traversal (ej: '../../windows/...')."""
        if not _NOMBRE_RE.match(nombre):
            raise ErrorGrabacion("nombre inválido")
        ruta = (self.carpeta / nombre).resolve()
        if ruta.parent != self.carpeta.resolve() or not ruta.is_file():
            raise ErrorGrabacion("no existe")
        return ruta
