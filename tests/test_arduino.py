from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Event
from time import monotonic

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.arduino import ArduinoReles, MandoArduino
from app.config import Settings
from app.telemetria import AjusteReferencia, EntradaDigital, Orden
from app.variador import SinComunicacion
from tests.test_telemetria import preparar_modbus


class MegaFalso:
    def __init__(self, puerto):
        self.puerto = puerto
        self.respuesta = b"READY BANCO-MEGA-1\n"
        self.ordenes = []
        self.mascara = 0
        self.cerrado = False
        self.seguir_reles = True
        self.perder_respuesta = False
        self.seguir_dac = True

    def write(self, dato):
        orden = dato.decode().split()
        self.ordenes.append(orden)
        if orden[0] == "DAC":
            codigo = int(orden[1])
            if self.seguir_dac:
                self.puerto.regs[18] = round(codigo * 1000 / 4096)
            self.respuesta = f"DAC {codigo}\n".encode()
            return
        if orden[0] == "OFF":
            self.mascara = 0
        elif orden[0] == "SET":
            _, entrada, valor, anterior = orden
            assert int(anterior) == self.mascara
            bit = 1 << (int(entrada) - 1)
            self.mascara = self.mascara | bit if valor == "1" else self.mascara & ~bit
        if self.seguir_reles:
            self.puerto.regs[12] = self.mascara
        self.respuesta = b"" if self.perder_respuesta else f"STATE {self.mascara}\n".encode()

    def readline(self, largo):
        respuesta, self.respuesta = self.respuesta, b""
        return respuesta

    def close(self):
        self.cerrado = True


def banco_arduino():
    servicio, puerto = preparar_modbus()
    puerto.regs.update({12: 0, 5: 0, 221: 8, 223: 4, 224: 1, 263: 1, 264: 13, 265: 8, 266: 13})
    mega = MegaFalso(puerto)
    servicio.arduino = MandoArduino(ArduinoReles("COM9", abrir=lambda *args, **kwargs: mega), servicio._leer_una_vez)
    return servicio, puerto, mega


def test_arduino_verifica_las_cuatro_manetas_en_p0012():
    servicio, puerto, mega = banco_arduino()
    assert servicio.consultar_di()["entradas_digitales"]["habilitadas"]
    for entrada in (2, 3, 4):
        servicio.seleccionar_di(EntradaDigital(entrada=entrada, valor=True))
    assert puerto.regs[12] == 14
    assert servicio.ordenar(Orden(marcha=True)) == {"marcha": True}
    assert puerto.regs[12] == 15
    with pytest.raises(HTTPException, match="P0005"):
        servicio.seleccionar_di(EntradaDigital(entrada=3, valor=False))
    servicio.vigilar()
    assert mega.ordenes[-1] == ["PING"]
    assert servicio.ordenar(Orden(marcha=False)) == {"marcha": False}
    assert puerto.regs[12] == 14
    assert all(trama[1] == 3 for trama in puerto.tramas)
    servicio.vigilar(cerrar=True)
    assert puerto.regs[12] == 0
    assert mega.cerrado


def test_fallo_de_confirmacion_no_deja_orden_de_marcha():
    servicio, puerto, mega = banco_arduino()
    servicio.consultar_di()
    mega.seguir_reles = False
    with pytest.raises(SinComunicacion, match="P0012"):
        servicio.ordenar(Orden(marcha=True))
    assert mega.ordenes[-1] == ["OFF"]
    assert puerto.regs[12] == 0
    assert not servicio.con_mando
    assert mega.cerrado


def test_perdida_del_arduino_bloquea_rearranque_y_corta_latido():
    servicio, _, mega = banco_arduino()
    servicio.consultar_di()
    servicio.ordenar(Orden(marcha=True))
    mega.perder_respuesta = True
    servicio.vigilar()
    assert mega.cerrado
    assert servicio.pendiente
    assert not servicio.muestra()["marcha"]
    assert servicio.muestra()["error_mando"]
    with pytest.raises(HTTPException, match="parada"):
        servicio.ordenar(Orden(marcha=True))


def test_puertos_del_arduino_y_del_variador_deben_ser_distintos():
    with pytest.raises(ValidationError, match="COM distintos"):
        Settings(puerto_serie="COM7", puerto_arduino="com7")

def preparar_dac():
    servicio, puerto, mega = banco_arduino()
    servicio.dac_fondo_escala_mv = 5000
    puerto.regs.update({18: 0, 133: 30, 134: 500, 221: 1, 231: 0, 232: 2000,
                        233: 0, 234: 0, 235: 0, 403: 50, 683: 0})
    servicio.consultar_di()
    return servicio, puerto, mega


def test_potenciometro_ai1_y_serie_con_el_mismo_arduino():
    servicio, puerto, mega = preparar_dac()
    ajuste = AjusteReferencia(hz=Decimal("25.0"))
    resultado = servicio.referencia(ajuste)
    assert resultado["fuente"] == "AI1"
    assert resultado["hz"] == 25
    assert mega.ordenes[-1] == ["DAC", "2048"]
    assert puerto.regs[683] == 0
    puerto.regs[221] = 9
    ordenes = list(mega.ordenes)
    assert servicio.referencia(ajuste)["fuente"] == "P0683"
    assert puerto.regs[683] == 4096
    assert mega.ordenes == ordenes


def test_dac_sin_confirmacion_de_ai1_desactiva_el_mando():
    servicio, _, mega = preparar_dac()
    mega.seguir_dac = False
    with pytest.raises(SinComunicacion, match=r"P0018 midió 0.0 %.*50.0 %"):
        servicio.referencia(AjusteReferencia(hz=Decimal(25)))
    assert mega.ordenes[-1] == ["OFF"]
    assert mega.cerrado


def test_ai1_acepta_referencia_si_p0018_se_estabiliza_con_retraso():
    servicio, puerto, mega = preparar_dac()
    lecturas = iter([0, 120, 400, 470, 500])
    leer = servicio._leer_una_vez

    def leer_con_retraso(registro):
        if registro == 18:
            return next(lecturas)
        return leer(registro)

    servicio._leer_una_vez = leer_con_retraso
    assert servicio.referencia(AjusteReferencia(hz=Decimal(25)))["hz"] == 25
    assert mega.ordenes[-1] == ["DAC", "2048"]
    assert puerto.regs[12] == 0

def test_ai1_espera_mas_de_600_ms_para_un_salto_de_referencia():
    servicio, puerto, mega = preparar_dac()
    inicio = monotonic()
    leer = servicio._leer_una_vez

    def leer_con_retraso(registro):
        if registro == 18 and monotonic() - inicio < 0.75:
            return 350
        return leer(registro)

    servicio._leer_una_vez = leer_con_retraso
    assert servicio.referencia(AjusteReferencia(hz=Decimal(25)))["hz"] == 25
    assert ["OFF"] not in mega.ordenes[1:]


def test_parada_interrumpe_verificacion_ai1_sin_esperar_los_dos_segundos():
    servicio, puerto, mega = preparar_dac()
    servicio.ordenar(Orden(marcha=True))
    mega.seguir_dac = False
    leyendo = Event()
    leer = servicio._leer_una_vez

    def leer_con_aviso(registro):
        if registro == 18:
            leyendo.set()
        return leer(registro)

    servicio._leer_una_vez = leer_con_aviso
    with ThreadPoolExecutor() as ejecutor:
        ajuste = ejecutor.submit(servicio.referencia, AjusteReferencia(hz=Decimal(25)))
        assert leyendo.wait(1)
        servicio.vigilar()
        assert mega.ordenes[-1] == ["PING"]
        assert servicio.ordenar(Orden(marcha=False)) == {"marcha": False}
        assert puerto.regs[12] == 0
        with pytest.raises(HTTPException, match="interrumpida"):
            ajuste.result(timeout=1)
        assert ["OFF"] not in mega.ordenes[1:]
