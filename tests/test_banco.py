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
        cantidad = int.from_bytes(trama[4:6], "big")
        registros = range(reg, reg + cantidad)
        if any(numero not in self.regs for numero in registros):
            self.resp = con_crc(bytes([dire, fn | 0x80, 2]))
        else:
            datos = b"".join(self.regs[numero].to_bytes(2, "big") for numero in registros)
            self.resp = con_crc(bytes([dire, 3, len(datos)]) + datos)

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


@pytest.mark.parametrize("modo", ["completo", "sin_p8", "sin_p4_ni_p8", "individual"])
def test_monitor_modbus_solo_envia_lecturas(monkeypatch, modo):
    registros = {1: 1500, 2: 1450, 3: 25, 5: 500, 6: 1, 7: 380, 9: 0xFFF6}
    if modo in ("completo", "sin_p8"):
        registros[4] = 0
    if modo == "completo":
        registros[8] = 0

    class Puerto(CFW500Falso):
        def write(self, trama):
            super().write(trama)
            if modo == "individual" and int.from_bytes(trama[4:6], "big") > 1:
                self.resp = con_crc(bytes([1, 0x83, 2]))

    falso = Puerto(registros)

    def abrir_puerto(puerto, *args, **kwargs):
        assert puerto == "COM7"
        return falso

    monkeypatch.setattr("app.main.VariadorModbus", lambda *args: VariadorModbus(*args, abrir_puerto=abrir_puerto))
    s = Settings(_env_file=None, fuente="modbus", puerto_serie="COM7", periodo_lectura_s=0.25)
    with TestClient(crear_app(s)) as c, c.websocket_connect("/ws") as ws:
        muestras = []
        lecturas = {}
        for _ in range(30):
            msg = ws.receive_json()
            if msg["tipo"] == "lectura":
                lecturas.update(msg["valores"])
            if msg["tipo"] == "muestra" and None not in msg["v"]:
                assert msg["v"] == [1500, 1450, 2.5, 50.0, 380, -1.0]
                muestras.append(msg["ts"])
                if len(muestras) == (12 if modo == "completo" else 2):
                    break
        else:
            pytest.fail("faltaron muestras del variador")
    assert all(trama[1] == 3 for trama in falso.tramas)
    assert falso.tramas[0][:6] == bytes.fromhex("010300010009")
    if modo == "completo":
        assert all(trama[:6] == falso.tramas[0][:6] for trama in falso.tramas)
        assert (len(muestras) - 1) / (muestras[-1] - muestras[0]) >= 10
    else:
        assert lecturas == {"P0001": 1500, "P0002": 1450, "P0003": 2.5, "P0005": 50.0, "P0007": 380, "P0009": -1.0}
        tramas = {(int.from_bytes(t[2:4], "big"), int.from_bytes(t[4:6], "big")) for t in falso.tramas}
        esperado = {
            "sin_p8": {(1, 7), (9, 1)},
            "sin_p4_ni_p8": {(1, 3), (5, 3), (9, 1)},
            "individual": {(p, 1) for p in (1, 2, 3, 5, 6, 7, 9)},
        }
        assert esperado[modo] <= tramas


def test_monitor_recupera_bloque_rapido_tras_tres_perdidas(monkeypatch):
    class PuertoIntermitente(CFW500Falso):
        def write(self, trama):
            super().write(trama)
            if 2 <= len(self.tramas) <= 4:
                self.resp = b""

    falso = PuertoIntermitente(dict.fromkeys(range(1, 10), 1))
    monkeypatch.setattr("app.main.VariadorModbus", lambda *args: VariadorModbus(*args, abrir_puerto=lambda *a, **k: falso))
    s = Settings(_env_file=None, fuente="modbus", periodo_lectura_s=0.05)
    with TestClient(crear_app(s)) as c, c.websocket_connect("/ws") as ws:
        muestras = []
        for _ in range(15):
            msg = ws.receive_json()
            if msg["tipo"] == "historial":
                muestras.extend(muestra["v"] for muestra in msg["muestras"])
            elif msg["tipo"] == "muestra":
                muestras.append(msg["v"])
            if len(muestras) >= 5:
                break
    assert [None not in muestra for muestra in muestras[:5]] == [True, False, False, False, True]
    assert all(t[:6] == bytes.fromhex("010300010009") for t in falso.tramas)


def test_monitor_reabre_el_puerto_tras_una_perdida_total(monkeypatch):
    desconectado = CFW500Falso({}, mudo=True)
    recuperado = CFW500Falso(dict.fromkeys(range(1, 10), 1))
    puertos = iter([desconectado, recuperado])

    def abrir_puerto(*args, **kwargs):
        return next(puertos)

    monkeypatch.setattr("app.main.VariadorModbus", lambda *args: VariadorModbus(*args, abrir_puerto=abrir_puerto))
    s = Settings(_env_file=None, fuente="modbus", periodo_lectura_s=0.05, sin_datos_tras_s=0.075)
    with TestClient(crear_app(s)) as c, c.websocket_connect("/ws") as ws:
        velocidad_recibida = False
        for _ in range(20):
            mensaje = ws.receive_json()
            if mensaje["tipo"] == "lectura" and mensaje["valores"] == {"P0002": 1}:
                velocidad_recibida = True
            if mensaje["tipo"] == "muestra" and None not in mensaje["v"]:
                break
        else:
            pytest.fail("no se recuperaron las muestras completas")
    assert velocidad_recibida
    assert recuperado.tramas[0][:6] == bytes.fromhex("010300020001")
    assert any(int.from_bytes(trama[4:6], "big") > 1 for trama in recuperado.tramas[1:])


def test_modbus_distingue_error_al_abrir_y_respuesta_incompleta():
    def ocupado(*args, **kwargs):
        raise OSError("acceso denegado")

    v = VariadorModbus("COM7", 19200, "E", 1, 1, 0.1, abrir_puerto=ocupado)
    with pytest.raises(SinComunicacion, match="No se pudo abrir COM7"):
        v.leer(2)

    class PuertoTruncado(CFW500Falso):
        def write(self, trama):
            super().write(trama)
            self.resp = self.resp[:4]

    with pytest.raises(SinComunicacion, match="4 de 7 bytes recibidos"):
        modbus(PuertoTruncado({2: 1})).leer(2, intentos=1)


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
