from decimal import Decimal
import time

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import crear_app
from app.parametros import CATALOGO, POR_CLAVE
from app.variador import ErrorVariador, SinComunicacion, VariadorModbus, con_crc, crc16


class CFW500Falso:
    """Puerto serie de mentira que contesta Modbus RTU como el variador (funciones 03 y 06)."""

    def __init__(self, regs: dict[int, int], mudo: bool = False, *, modo_escritura="normal") -> None:
        self.regs, self.mudo, self.resp, self.tramas = dict(regs), mudo, b"", []
        self.modo_escritura = modo_escritura

    def reset_input_buffer(self):
        self.resp = b""

    def write(self, trama: bytes):
        assert crc16(trama) == 0, "la trama tiene que salir con CRC válido"
        self.tramas.append(trama)
        dire, fn = trama[0], trama[1]
        reg = int.from_bytes(trama[2:4], "big")
        if self.mudo or dire != 1:
            return
        if fn == 6:
            if self.modo_escritura == "rechazada":
                self.resp = con_crc(bytes([dire, 0x86, 3]))
                return
            if self.modo_escritura != "sin_efecto":
                self.regs[reg] = int.from_bytes(trama[4:6], "big")
            if self.modo_escritura != "sin_acuse":
                self.resp = trama
            if self.modo_escritura == "sin_lectura_posterior":
                self.mudo = True
            return
        assert fn == 3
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
    assert v.leer(9) == 0xFFF6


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


@pytest.fixture
def puerto(monkeypatch):
    falso = CFW500Falso({100: 50, 101: 50, 104: 0, 122: 0, 133: 30, 134: 500,
                         202: 0, 412: 0, 680: 0, 1003: 0, 1010: 382, 1011: 0})
    monkeypatch.setattr("app.main.VariadorModbus", lambda *args: VariadorModbus(*args, abrir_puerto=lambda *a, **k: falso))
    return falso


@pytest.fixture
def cliente(puerto):
    s = Settings(_env_file=None, fuente="modbus", puerto_serie="COM7", pausa_s=0)
    with TestClient(crear_app(s)) as c:
        yield c


def test_aplica_y_verifica_con_una_lectura_del_equipo(cliente, puerto):
    assert cliente.get("/").status_code == 200
    info = cliente.get("/api/info").json()
    assert info["fuente"] == "modbus"
    assert len(info["parametros"]) == 532
    par = next(p for p in info["parametros"] if p["codigo"] == "P0100")
    assert (par["rango"], par["limites"], par["unidad"], par["dec"]) == ("0.1 to 999.0 s", [2, 30], "s", 1)
    assert puerto.tramas == []  # abrir la página no inicia un sondeo
    r = cliente.post("/api/parametros/100", json={"valor": "4.5"})
    assert r.status_code == 200
    assert r.json() == {"codigo": "P0100", "estado": "confirmado", "anterior": 5,
                        "solicitado": 4.5, "leido": 4.5, "unidad": "s", "fuente": "modbus"}
    assert [t[:6].hex() for t in puerto.tramas] == ["010300640001", "01060064002d", "010300640001"]
    puerto.tramas.clear()
    r = cliente.post("/api/parametros/100", json={"valor": "4.5"})
    assert r.json()["estado"] == "sin_cambio"
    assert [t[1] for t in puerto.tramas] == [3]


@pytest.mark.parametrize(("modo", "codigo"), [
    ("sin_efecto", 200), ("sin_acuse", 200), ("rechazada", 409), ("sin_lectura_posterior", 503),
])
def test_resultado_sigue_la_lectura_posterior(cliente, puerto, modo, codigo):
    puerto.modo_escritura = modo
    r = cliente.post("/api/parametros/101", json={"valor": "7"})
    assert r.status_code == codigo
    assert [t[1] for t in puerto.tramas].count(6) == 1
    if modo == "sin_efecto":
        assert (r.json()["estado"], r.json()["leido"]) == ("no_coincide", 5)
    elif modo == "sin_acuse":
        assert (r.json()["estado"], r.json()["leido"]) == ("confirmado", 7)
    elif modo == "rechazada":
        assert "rechazó la escritura" in r.json()["detail"]
    else:
        assert "pudo haber cambiado" in r.json()["detail"]


def test_valida_parametro_rango_y_origen_antes_de_escribir(cliente, puerto):
    for p, valor in ((682, "1"), (100, "1.9"), (100, "30.1"), (100, "4.55"),
                     (133, "100"), (134, "900"), (221, "10"), (312, "7")):
        r = cliente.post(f"/api/parametros/{p}", json={"valor": valor})
        assert r.status_code == 422
    assert cliente.post("/api/parametros/100", json={"valor": 6},
                        headers={"Origin": "https://otro.example"}).status_code == 403
    assert puerto.tramas == []


def test_si_falla_la_lectura_previa_no_escribe(cliente, puerto):
    puerto.mudo = True
    r = cliente.post("/api/parametros/100", json={"valor": 6})
    assert r.status_code == 503
    assert "No se envió la escritura" in r.json()["detail"]
    assert all(t[1] == 3 for t in puerto.tramas)


def test_catalogo_completo_y_perfiles():
    assert len(CATALOGO) == len(POR_CLAVE) == 532
    assert len({par.p for par in CATALOGO}) == 482
    assert all(par.rango and 9 <= par.pagina_pdf <= 31 for par in CATALOGO)
    assert POR_CLAVE[133, "general"].unidad == "Hz"
    assert POR_CLAVE[1010, "rapp"].bloqueo
    assert POR_CLAVE[1010, "softplc"].limites == (-32768, 32767)
    for par in CATALOGO:
        if par.bloqueo:
            continue
        valores = tuple(map(int, par.opciones_validas)) if par.opciones else par.limites
        assert all(0 <= par.a_crudo(Decimal(n)) <= 65535 for n in valores)


def test_referencia_hz_via_modbus_y_limites_cruzados(cliente, puerto):
    r = cliente.post("/api/parametros/133", json={"valor": "12.3"})
    assert (r.json()["estado"], r.json()["unidad"], r.json()["leido"]) == ("confirmado", "Hz", 12.3)
    assert puerto.regs[133] == 123
    puerto.regs[134] = 200
    puerto.tramas.clear()
    assert cliente.post("/api/parametros/133", json={"valor": "20.0"}).status_code == 422
    assert all(t[1] == 3 for t in puerto.tramas)


def test_control_modo_motor_parado_y_escala(cliente, puerto):
    puerto.regs[680] = 1 << 8
    assert cliente.post("/api/parametros/104", json={"valor": "1"}).status_code == 409
    assert cliente.post("/api/parametros/412", json={"valor": "1.234"}).status_code == 409
    assert all(t[1] == 3 for t in puerto.tramas)
    puerto.regs[680] = 0
    puerto.regs[202] = 3
    assert cliente.post("/api/parametros/104", json={"valor": "1"}).json()["leido"] == 1
    assert cliente.post("/api/parametros/412", json={"valor": "1.234"}).json()["leido"] == 1.234
    assert puerto.regs[412] == 1234
    assert cliente.post("/api/parametros/122", json={"valor": "-12.3"}).json()["leido"] == -12.3
    assert puerto.regs[122] == 65536 - 123


def test_lectura_y_escritura_respetan_perfil_activo(cliente, puerto):
    assert cliente.get("/api/parametros/1010?perfil=rapp").status_code == 409
    assert cliente.post("/api/parametros/1011", json={"valor": "3", "perfil": "rapp"}).status_code == 409
    assert all(t[1] == 3 for t in puerto.tramas)
    puerto.regs[1003] = 1
    assert cliente.get("/api/parametros/1010?perfil=rapp").json()["valor"] == 3.82
    assert cliente.post("/api/parametros/1011", json={"valor": "-31", "perfil": "rapp"}).json()["leido"] == -31
    assert cliente.post("/api/parametros/1010", json={"valor": "3", "perfil": "rapp"}).status_code == 422


def test_pantalla_y_escritura_en_simulador():
    with TestClient(crear_app(Settings(_env_file=None, fuente="simulador"))) as c:
        r = c.get("/")
        assert r.status_code == 200
        assert "Aplicar y verificar" in r.text and "logo-utn-frra.png" in r.text
        assert '<select id="parametro"' in r.text
        assert "Variables del variador en vivo" not in r.text
        r = c.post("/api/parametros/100", json={"valor": "7"})
        assert (r.json()["estado"], r.json()["fuente"], r.json()["leido"]) == ("confirmado", "simulador", 7)


def test_env_example_se_carga():
    s = Settings(_env_file=".env.example")
    assert (s.bits_parada, s.paridad, s.puerto, s.puerto_serie) == (1, "E", 8200, "COM7")
