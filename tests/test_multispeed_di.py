import pytest
from fastapi import HTTPException

from app.telemetria import EntradaDigital
from app.variador import ErrorVariador, VariadorSimulado
from tests.test_telemetria import preparar_modbus


def preparar():
    v = VariadorSimulado()
    for p, valor in {220: 0, 221: 8, 224: 1, 263: 1, 264: 13, 265: 13,
                     266: 13, 133: 0, 134: 500}.items():
        v.escribir(p, valor)
    for p in range(267, 271):
        v.escribir(p, 0)
    for p, valor in enumerate((50, 100, 150, 200, 250, 300, 400, 500), 124):
        v.escribir(p, valor)
    return v


def test_contactos_independientes_de_multispeed():
    v = preparar()
    v.escribir(221, 9)
    assert not v.multispeed()["habilitado"]
    v.seleccionar_di(2, True)
    assert v.leer(12) & 2
    assert not v.multispeed()["habilitado"]
    assert v.estado_di()["entradas"][0]["valor"] is True
    v.escribir(221, 8)
    assert v.multispeed()["habilitado"]
    assert v.multispeed()["parametro"] == 128
    v.escribir(221, 9)
    assert v.leer(12) & 2
    v.escribir(264, 14)
    assert not v.estado_di()["entradas"][0]["simulada"]
    with pytest.raises(ErrorVariador):
        v.seleccionar_di(5, True)


def test_ocho_combinaciones_y_marcha():
    v = preparar()
    assert v.multispeed()["habilitado"]
    v.escribir(682, 3)
    for codigo, hz in enumerate((5, 10, 15, 20, 25, 30, 40, 50)):
        for di in (2, 3, 4):
            v.seleccionar_di(di, bool(codigo & (1 << (4-di))))
        assert v.multispeed()["parametro"] == 124 + codigo
        assert v.leer(5) == hz * 10
    v.escribir(682, 2)
    assert v.leer(5) == 0


def test_limites_y_fuente():
    v = preparar()
    v.escribir(131, 501)
    assert not v.multispeed()["habilitado"]
    v.escribir(131, 500)
    v.escribir(221, 9)
    assert not v.multispeed()["habilitado"]


def test_sentido_y_multispeed_conviven_en_distintas_manetas():
    v = preparar()
    v.escribir(265, 8)
    v.escribir(223, 4)
    v.escribir(682, 3)
    v.seleccionar_di(2, True)
    assert v.leer(5) == 250
    assert v.sentido_di() == "horario"
    assert v.leer(680) & (1 << 10)
    v.seleccionar_di(3, True)
    assert v.sentido_di() == "antihorario"
    assert not v.leer(680) & (1 << 10)
    assert v.leer(5) == 250
    assert v.leer(12) == 0b0111
    v.seleccionar_di(4, True)
    assert v.leer(5) == 300


def test_di_virtual_no_escribe_sobre_modbus_real():
    servicio, puerto = preparar_modbus()
    with pytest.raises(HTTPException) as exc:
        servicio.seleccionar_di(EntradaDigital(entrada=2, valor=True))
    assert exc.value.status_code == 403
    assert not puerto.tramas
