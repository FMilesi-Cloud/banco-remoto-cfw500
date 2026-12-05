import time

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import crear_app
from app.parametros import POR_NUMERO
from app.variador import ErrorVariador, SinComunicacion, VariadorModbus, con_crc, crc16


class CFW500Falso:
    """Puerto serie de mentira que contesta Modbus RTU como el variador (funciones 03 y 06)."""

    def __init__(self, regs: dict[int, int], mudo: bool = False) -> None:
        self.regs, self.mudo, self.resp, self.tramas = dict(regs), mudo, b"", []

    def reset_input_buffer(self):
        self.resp = b""

    def write(self, trama: bytes):
        assert crc16(trama) == 0, "la trama tiene que salir con CRC válido"
        self.tramas.append(trama)
        dire, fn = trama[0], trama[1]
        reg, val = int.from_bytes(trama[2:4], "big"), int.from_bytes(trama[4:6], "big")
        if self.mudo or dire != 1:
            return
        if reg not in self.regs:
            self.resp = con_crc(bytes([dire, fn | 0x80, 2]))
        elif fn == 3:
            self.resp = con_crc(bytes([dire, 3, 2]) + self.regs[reg].to_bytes(2, "big"))
        elif fn == 6:
            self.regs[reg] = val
            self.resp = con_crc(trama[:6])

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


def test_modbus_lee_y_escribe():
    falso = CFW500Falso({2: 1450, 100: 50, 9: 0xFFF6})
    v = modbus(falso)
    assert v.leer(2) == 1450
    assert falso.tramas[-1][:6] == bytes.fromhex("010300020001")
    v.escribir(100, 25)
    assert falso.regs[100] == 25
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


def test_botones_mandan_lo_mismo_que_los_scripts_del_laboratorio(tmp_path, monkeypatch):
    """"Aplicar" y "Leer otro" por la API, con fuente=modbus, salen con las mismas tramas que prueba 2.py
    (write_register(100, 45, device_id=1)) y prueba1.py (read_holding_registers(23, count=1, device_id=1))."""
    falso = CFW500Falso({23: 7, 100: 50})
    monkeypatch.setattr("app.main.VariadorModbus", lambda *a, **k: modbus(falso))
    s = Settings(_env_file=None, fuente="modbus", carpeta_grabaciones=tmp_path)
    with TestClient(crear_app(s)) as c:
        r = c.post("/api/parametros/100", json={"valor": 4.5})
        assert r.status_code == 200 and r.json()["valor"] == 4.5
        assert con_crc(bytes.fromhex("01060064002D")) in falso.tramas
        assert c.get("/api/parametros/23").json()["crudo"] == 7
        assert con_crc(bytes.fromhex("010300170001")) in falso.tramas


def test_leer_catalogo_con_respuestas_parciales(tmp_path, monkeypatch):
    class RegistroMudo(CFW500Falso):
        def write(self, trama):
            super().write(trama)
            if trama[1] == 3 and int.from_bytes(trama[2:4], "big") == 48:
                self.resp = b""

    falso = RegistroMudo({48: 0, 6: 1, 100: 50})
    monkeypatch.setattr("app.main.VariadorModbus", lambda *args: VariadorModbus(*args, abrir_puerto=lambda *a, **k: falso))
    s = Settings(_env_file=None, fuente="modbus", puerto_serie="COM7", carpeta_grabaciones=tmp_path)
    with TestClient(crear_app(s)) as c:
        assert c.get("/api/parametros/6").json()["valor"] == 1
        respuesta = c.get("/api/parametros")
        assert respuesta.status_code == 200
        parametros = {par["p"]: par for par in respuesta.json()}
        assert parametros[48]["valor"] is None
        assert "no responde en COM7" in parametros[48]["error"]
        assert parametros[49]["error"] == "el parámetro no existe"
        assert parametros[6]["valor"] == 1
        assert parametros[100]["valor"] == 5

        falso.mudo = True
        inicio = len(falso.tramas)
        respuesta = c.get("/api/parametros")
        assert respuesta.status_code == 503
        assert "no responde en COM7" in respuesta.json()["detail"]
        assert not any(trama[1:4] == bytes([3, 0, 100]) for trama in falso.tramas[inicio:])  # cortó a los 3 errores


def test_tablero_manda_el_variador_por_modbus(tmp_path, monkeypatch):
    falso = CFW500Falso({682: 0, 683: 0})
    monkeypatch.setattr("app.main.VariadorModbus", lambda *a, **k: modbus(falso))
    s = Settings(_env_file=None, fuente="modbus", carpeta_grabaciones=tmp_path, periodo_lectura_s=0.05,
                 parar_sin_clientes_s=1)
    with TestClient(crear_app(s)) as c:
        time.sleep(0.2)
        assert falso.regs[682] == 0b10100  # arranca parado: REM + horario, sin habilitar
        assert c.get("/api/tablero").json()["simulado"] is False
        c.post("/api/tablero", json={"elemento": "llaves", "indice": 0, "valor": True})
        c.post("/api/tablero", json={"elemento": "llaves", "indice": 1, "valor": True})
        c.post("/api/tablero", json={"elemento": "potenciometro", "indice": 0, "valor": 50})
        time.sleep(0.2)
        assert falso.regs[682] == 0b10011  # gira, antihorario
        assert falso.regs[683] == 4096     # 50 % de 8192 (velocidad nominal)
        time.sleep(2.5)  # nadie con la página abierta: para solo
        assert falso.regs[682] & 0b11 == 0 and falso.regs[683] == 0
        c.post("/api/tablero", json={"elemento": "llaves", "indice": 0, "valor": True})
    assert falso.regs[682] == 0  # al apagar el servidor


@pytest.fixture
def cliente(tmp_path):
    s = Settings(_env_file=None, fuente="simulador", carpeta_grabaciones=tmp_path, periodo_lectura_s=0.05)
    with TestClient(crear_app(s)) as c:
        yield c


def test_parametros(cliente):
    todos = cliente.get("/api/parametros").json()
    # Lista corta: estado, datos del motor y lo que se puede cambiar (las variables en vivo ya se ven arriba).
    assert [p["p"] for p in todos] == [6, 48, 49, 400, 401, 402, 403, 0, 100, 101, 133, 134]
    assert next(p for p in todos if p["p"] == 6)["texto"] == "Listo"

    r = cliente.post("/api/parametros/100", json={"valor": 2.5})
    assert r.status_code == 200 and r.json()["valor"] == 2.5
    assert cliente.get("/api/parametros/100").json()["crudo"] == 25

    assert cliente.post("/api/parametros/2", json={"valor": 10}).status_code == 403  # lectura
    assert cliente.post("/api/parametros/1999", json={"valor": 1}).status_code == 403  # fuera de la lista
    assert cliente.post("/api/parametros/100", json={"valor": 5000}).status_code == 422  # fuera de rango
    assert cliente.post("/api/parametros/100", json={"valor": 1}).status_code == 422  # rampa demasiado corta
    assert cliente.post("/api/parametros/134", json={"valor": 1800}).status_code == 422  # sobrevelocidad
    assert cliente.post("/api/parametros/133", json={"valor": 1000}).status_code == 422  # mínima > máxima posible
    assert cliente.post("/api/parametros/134", json={"valor": 100}).status_code == 422
    # Datos del motor, tipo de control, origen de comandos y entradas digitales: no se escriben desde la página.
    for p in (202, 400, 401, 402, 403, 404, 121, 220, 222, 227, 263):
        assert cliente.post(f"/api/parametros/{p}", json={"valor": 1}).status_code == 403
    assert cliente.get("/api/parametros/401").json()["valor"] == 1.6
    assert cliente.get("/api/parametros/1999").status_code == 409  # el variador dice que no existe
    otro = {"Origin": "https://otro-sitio.com"}
    assert cliente.post("/api/parametros/100", json={"valor": 3}, headers=otro).status_code == 403

    # Restablecer: vuelven los valores de base y no toca los que no tienen base (P0000).
    cliente.post("/api/parametros/134", json={"valor": 1000})
    cliente.post("/api/parametros/0", json={"valor": 5})
    assert cliente.post("/api/parametros/restablecer", headers=otro).status_code == 403
    r = cliente.post("/api/parametros/restablecer")
    assert r.status_code == 200
    assert {p["codigo"]: p["valor"] for p in r.json()} == {"P0100": 5, "P0101": 5, "P0133": 90, "P0134": 1500}
    assert cliente.get("/api/parametros/0").json()["valor"] == 5


def test_tablero_mueve_el_simulador_y_se_graba_el_csv(cliente):
    assert cliente.post("/api/parametros/100", json={"valor": 2}).status_code == 200
    assert cliente.post("/api/grabacion/iniciar").status_code == 200
    cliente.post("/api/tablero", json={"elemento": "potenciometro", "indice": 0, "valor": 100})
    time.sleep(0.3)
    assert POR_NUMERO[2].a_valor(cliente.app.state.variador.leer(2)) == 0  # llave 1 abierta: no gira
    cliente.post("/api/tablero", json={"elemento": "llaves", "indice": 0, "valor": True})
    time.sleep(2.3)
    rpm = POR_NUMERO[2].a_valor(cliente.app.state.variador.leer(2))
    assert rpm > 1400
    nombre = cliente.post("/api/grabacion/detener").json()["nombre"]
    lista = cliente.get("/api/grabaciones").json()
    assert lista[0]["nombre"] == nombre
    csv = cliente.get(f"/api/grabaciones/{nombre}").content.decode("utf-8-sig").splitlines()
    assert csv[0].startswith("fecha_hora;P0001_referencia_rpm;P0002_velocidad_rpm")
    assert len(csv) > 3
    assert cliente.get("/api/grabaciones/..%2F..%2Fsecreto.csv").status_code == 404
    # Los testigos son luces: no se pueden "apretar".
    assert cliente.post("/api/tablero", json={"elemento": "botones", "indice": 0, "valor": True}).status_code == 422


def test_websocket_manda_variables(cliente):
    with cliente.websocket_connect("/ws") as ws:
        primeros = [ws.receive_json() for _ in range(3)]
        assert [m["tipo"] for m in primeros] == ["estado", "encabezado", "historial"]
        assert "salidas" in primeros[0]  # P0013: los testigos del tablero
        for _ in range(20):
            m = ws.receive_json()
            if m["tipo"] == "muestra":
                assert len(m["v"]) == 6  # referencia, velocidad, corriente, frecuencia, tensión, torque
                assert None not in m["v"]
                break
        else:
            pytest.fail("no llegaron muestras")


def test_sin_camara(cliente):
    assert cliente.get("/api/info").json()["camaras"] == []
    assert cliente.get("/camara/motor").status_code == 404
    assert cliente.get("/camara/tablero").status_code == 404
    r = cliente.get("/")
    assert r.status_code == 200 and "Aplicar parámetros" in r.text


def test_env_example_se_carga():
    # El .env de la PC se lee como texto: "BANCO_BITS_PARADA=1" no arrancaba (pasó con INICIAR.cmd).
    s = Settings(_env_file=".env.example")
    assert (s.bits_parada, s.paridad, s.puerto, s.camara_motor_usb) == (1, "E", 8200, None)
