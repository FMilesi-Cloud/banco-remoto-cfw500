import time

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import crear_app
from app.parametros import POR_NUMERO
from app.variador import ErrorVariador, SinComunicacion, VariadorModbus, con_crc, crc16


class CFW500Falso:
    """Puerto serie de mentira que contesta Modbus RTU como el variador (función 03)."""

    def __init__(self, regs: dict[int, int], mudo: bool = False) -> None:
        self.regs, self.mudo, self.resp, self.tramas = dict(regs), mudo, b"", []

    def reset_input_buffer(self):
        self.resp = b""

    def write(self, trama: bytes):
        assert crc16(trama) == 0, "la trama tiene que salir con CRC válido"
        self.tramas.append(trama)
        dire, fn = trama[0], trama[1]
        assert fn == 3, "el monitor solo debe enviar lecturas Modbus"
        reg = int.from_bytes(trama[2:4], "big")
        if self.mudo or dire != 1:
            return
        if reg not in self.regs:
            self.resp = con_crc(bytes([dire, fn | 0x80, 2]))
        else:
            self.resp = con_crc(bytes([dire, 3, 2]) + self.regs[reg].to_bytes(2, "big"))

    def read(self, n: int) -> bytes:
        r, self.resp = self.resp[:n], self.resp[n:]
        return r

    def close(self):
        pass


def modbus(falso: CFW500Falso) -> VariadorModbus:
    return VariadorModbus("COM9", 19200, "E", 1, 1, 0.1, abrir_puerto=lambda *a, **k: falso)


def test_crc_modbus():
    # Ejemplo clásico: leer 10 registros desde el 0 en el esclavo 1 -> CRC C5 CD.
    assert con_crc(bytes.fromhex("01030000000A")) == bytes.fromhex("01030000000AC5CD")


def test_modbus_lee():
    falso = CFW500Falso({2: 1450, 9: 0xFFF6})
    v = modbus(falso)
    assert v.leer(2) == 1450
    assert falso.tramas[-1][:6] == bytes.fromhex("010300020001")
    assert POR_NUMERO[9].a_valor(v.leer(9)) == -1.0  # torque con signo, 1 decimal


def test_modbus_respeta_el_silencio_entre_tramas():
    silencio = 3.5 * 11 / 19200

    class PuertoConSilencio(CFW500Falso):
        fin_respuesta = None

        def write(self, trama):
            if self.fin_respuesta is not None:
                assert time.monotonic() - self.fin_respuesta >= silencio
            super().write(trama)

        def read(self, n):
            datos = super().read(n)
            if not self.resp:
                self.fin_respuesta = time.monotonic()
            return datos

    v = modbus(PuertoConSilencio({1: 12, 2: 34}))
    assert v.leer(1) == 12
    assert v.leer(2) == 34
    # BANCO_PAUSA_S alarga el silencio por encima del mínimo del protocolo.
    silencio = 0.05
    v = VariadorModbus("COM9", 19200, "E", 1, 1, 0.1, 0.05, abrir_puerto=lambda *a, **k: PuertoConSilencio({1: 12}))
    assert v.leer(1) == 12 and v.leer(1) == 12


def test_modbus_errores():
    with pytest.raises(ErrorVariador, match="no existe") as e:
        modbus(CFW500Falso({})).leer(777)
    assert not isinstance(e.value, SinComunicacion)
    # La excepción (5 bytes) no espera el timeout de una respuesta normal (7 bytes).
    class Contador(CFW500Falso):
        pedidos = []
        def read(self, n):
            self.pedidos.append(n)
            return super().read(n)
    c = Contador({})
    with pytest.raises(ErrorVariador):
        modbus(c).leer(30)
    assert c.pedidos == [5]
    mudo = CFW500Falso({2: 0}, mudo=True)
    with pytest.raises(SinComunicacion, match="no responde en COM9 a 19200 8E1, ID 1"):
        modbus(mudo).leer(2)
    assert len(mudo.tramas) == 3  # reintentó antes de rendirse


def test_modbus_reintenta_si_se_pierde_una_respuesta():
    """Enlace flojo: un pedido sin respuesta no corta la lectura (como pymodbus en los scripts)."""
    class Flojo(CFW500Falso):
        perdidas = 2
        def write(self, trama):
            super().write(trama)
            if self.perdidas:
                self.perdidas -= 1
                self.resp = b""
    assert modbus(Flojo({23: 7})).leer(23) == 7


@pytest.fixture
def cliente():
    s = Settings(_env_file=None, fuente="simulador", periodo_lectura_s=0.05)
    with TestClient(crear_app(s)) as c:
        yield c


def test_monitor_modbus_solo_envia_lecturas(monkeypatch):
    falso = CFW500Falso({1: 1500, 2: 1450, 3: 25, 5: 500, 6: 1, 7: 380, 9: 0xFFF6})

    def abrir_puerto(puerto, *args, **kwargs):
        assert puerto == "COM7"
        return falso

    monkeypatch.setattr("app.main.VariadorModbus", lambda *args: VariadorModbus(*args, abrir_puerto=abrir_puerto))
    s = Settings(_env_file=None, fuente="modbus", puerto_serie="COM7", periodo_lectura_s=0.05)
    with TestClient(crear_app(s)) as c, c.websocket_connect("/ws") as ws:
        while (msg := ws.receive_json())["tipo"] != "muestra":
            continue
        assert msg["v"] == [1500, 1450, 2.5, 50.0, 380, -1.0]
    assert {int.from_bytes(trama[2:4], "big") for trama in falso.tramas} == {1, 2, 3, 5, 6, 7, 9}
    assert all(trama[1] == 3 for trama in falso.tramas)


def test_websocket_manda_variables(cliente):
    with cliente.websocket_connect("/ws") as ws:
        primeros = [ws.receive_json() for _ in range(3)]
        assert [m["tipo"] for m in primeros] == ["estado", "encabezado", "historial"]
        for _ in range(20):
            m = ws.receive_json()
            if m["tipo"] == "muestra":
                assert len(m["v"]) == 6  # referencia, velocidad, corriente, frecuencia, tensión, torque
                assert None not in m["v"]
                break
        else:
            pytest.fail("no llegaron muestras")


def test_pagina_de_solo_lectura(cliente):
    r = cliente.get("/")
    assert r.status_code == 200
    assert "Variables del variador en vivo" in r.text
    assert "logo-utn-frra.png" in r.text
    for ruta in ("/api/parametros", "/api/tablero", "/api/grabaciones", "/camara/motor", "/tablero.js"):
        assert cliente.get(ruta).status_code == 404
    for ruta in ("/api/parametros/100", "/api/parametros/restablecer", "/api/tablero", "/api/grabacion/iniciar"):
        assert cliente.post(ruta).status_code in (404, 405)


def test_env_example_se_carga():
    s = Settings(_env_file=".env.example")
    assert (s.bits_parada, s.paridad, s.puerto, s.puerto_serie) == (1, "E", 8200, "COM7")
