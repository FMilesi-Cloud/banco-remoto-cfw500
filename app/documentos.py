"""Biblioteca del banco. Los PDF del banco se transmiten únicamente como páginas renderizadas."""

from pathlib import Path
from contextlib import closing
from threading import Lock
from typing import Literal

import pypdfium2 as pdfium
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response

Seccion = Literal["guias", "manual", "banco"]
MANUAL = Path(__file__).with_name("recursos") / "cfw500_programming_manual.pdf"
BLOQUEO_PDFIUM = Lock()  # PDFium no admite llamadas concurrentes, incluso para documentos distintos.


def rutas_documentos(carpeta: Path) -> APIRouter:
    router = APIRouter(prefix="/api/documentos")

    def buscar(seccion: Seccion, nombre: str) -> Path:
        if seccion == "manual" and nombre == MANUAL.name and MANUAL.is_file():
            return MANUAL
        if seccion != "manual" and Path(nombre).suffix.lower() == ".pdf" and "/" not in nombre and "\\" not in nombre:
            directorio = (carpeta / seccion).resolve()
            ruta = (directorio / nombre).resolve()
            if ruta.parent == directorio and ruta.is_file():
                return ruta
        raise HTTPException(404, "No se encontró el documento.")

    @router.get("/{seccion}")
    def listar(seccion: Seccion):
        if seccion == "manual":
            return [{"nombre": MANUAL.name, "titulo": "Manual de programación WEG CFW500 V3.8X"}] if MANUAL.is_file() else []
        directorio = (carpeta / seccion).resolve()
        if not directorio.is_dir():
            return []
        return [{"nombre": p.name, "titulo": p.stem.replace("_", " ")}
                for p in sorted(directorio.iterdir(), key=lambda p: p.name.casefold())
                if p.suffix.lower() == ".pdf" and p.is_file() and p.resolve().parent == directorio]

    @router.get("/{seccion}/{nombre}/descargar")
    def descargar(seccion: Seccion, nombre: str):
        if seccion == "banco":
            raise HTTPException(404, "No se encontró la descarga.")
        ruta = buscar(seccion, nombre)
        return FileResponse(ruta, media_type="application/pdf", filename=ruta.name)

    @router.get("/{seccion}/{nombre}")
    def informacion(seccion: Seccion, nombre: str):
        ruta = buscar(seccion, nombre)
        try:
            with BLOQUEO_PDFIUM, pdfium.PdfDocument(ruta) as documento:
                return {"paginas": len(documento)}
        except (OSError, pdfium.PdfiumError) as e:
            raise HTTPException(422, "No se pudo abrir el PDF.") from e

    @router.get("/{seccion}/{nombre}/pagina/{numero}")
    def pagina(seccion: Seccion, nombre: str, numero: int):
        import cv2

        ruta = buscar(seccion, nombre)
        try:
            with BLOQUEO_PDFIUM, pdfium.PdfDocument(ruta) as documento:
                if not 1 <= numero <= len(documento):
                    raise HTTPException(404, "La página no existe.")
                with closing(documento[numero - 1]) as hoja:
                    escala = min(3.0, 1600 / max(hoja.get_size()))
                    with closing(hoja.render(scale=escala)) as imagen:
                        ok, png = cv2.imencode(".png", imagen.to_numpy())
            if not ok:
                raise HTTPException(422, "No se pudo preparar la página.")
        except (OSError, pdfium.PdfiumError, cv2.error) as e:
            raise HTTPException(422, "No se pudo preparar la página.") from e
        return Response(png.tobytes(), media_type="image/png")

    return router
