import asyncio
from threading import Event
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.camara import CamaraUSB
from app.config import Settings
from app.main import crear_app


def test_rutas_de_dos_camaras(monkeypatch):
    class CamaraFalsa:
        cerradas = set()

        def __init__(self, indice, ancho, alto, fps):
            self.indice = indice

        def resolucion(self):
            return (640, 480) if self.indice == 4 else None

        async def transmitir(self):
            yield f"camara-{self.indice}".encode()

        def cerrar(self):
            self.cerradas.add(self.indice)

    monkeypatch.setattr("app.main.CamaraUSB", CamaraFalsa)
    s = Settings(_env_file=None, camara_motor_usb=4, camara_tablero_usb=7)
    with TestClient(crear_app(s)) as cliente:
        assert cliente.get("/api/camaras").json() == {
            "motor": {"configurada": True, "con_senal": True, "resolucion": [640, 480]},
            "tablero": {"configurada": True, "con_senal": False, "resolucion": None},
        }
        for ruta, indice in (("motor", 4), ("tablero", 7)):
            video = cliente.get(f"/camara/{ruta}")
            assert video.headers["content-type"] == "multipart/x-mixed-replace; boundary=cuadro"
            assert video.headers["cache-control"] == "no-store"
            assert video.content == f"camara-{indice}".encode()
        assert cliente.get("/camara/otra").status_code == 404
    assert CamaraFalsa.cerradas == {4, 7}


def test_una_captura_compartida_y_liberada_al_salir(monkeypatch):
    aperturas = []
    liberada = Event()

    class Captura:
        def isOpened(self):
            return True

        def read(self):
            return True, SimpleNamespace(shape=(480, 640, 3), jpeg=b"jpeg-de-prueba")

        def release(self):
            liberada.set()

    def abrir(camara):
        aperturas.append(camara.indice)
        return Captura()

    monkeypatch.setattr(CamaraUSB, "_abrir", abrir)
    monkeypatch.setattr(CamaraUSB, "_codificar", lambda self, imagen: imagen.jpeg)
    monkeypatch.setattr("app.camara.imagen_sin_senal", lambda: b"sin-video")

    async def mirar(stream):
        async for parte in stream:
            if parte.endswith(b"jpeg-de-prueba\r\n"):
                return parte

    async def dos_visores():
        camara = CamaraUSB(4, 640, 480, 20)
        a, b = camara.transmitir(), camara.transmitir()
        try:
            partes = await asyncio.wait_for(asyncio.gather(mirar(a), mirar(b)), timeout=3)
            assert all(parte.startswith(b"--cuadro\r\nContent-Type: image/jpeg\r\n") for parte in partes)
            assert camara.resolucion() == (640, 480)
            await a.aclose()
            await b.aclose()
            assert await asyncio.to_thread(liberada.wait, 2)
            assert camara.resolucion() is None
        finally:
            await a.aclose()
            await b.aclose()
            camara.cerrar()

    asyncio.run(dos_visores())
    assert aperturas == [4]


def test_camaras_se_pueden_desactivar(monkeypatch):
    monkeypatch.setenv("BANCO_CAMARA_MOTOR_USB", "")
    monkeypatch.setenv("BANCO_CAMARA_TABLERO_USB", "")
    with TestClient(crear_app(Settings(_env_file=None))) as cliente:
        assert cliente.get("/api/camaras").json() == {
            "motor": {"configurada": False, "con_senal": False, "resolucion": None},
            "tablero": {"configurada": False, "con_senal": False, "resolucion": None},
        }
        assert cliente.get("/camara/motor").status_code == 404
        assert cliente.get("/camara/tablero").status_code == 404
