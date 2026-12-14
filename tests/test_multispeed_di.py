from app.variador import VariadorSimulado, ErrorVariador
import pytest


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
    v.escribir(265, 0)
    assert not v.multispeed()["habilitado"]
    v.seleccionar_di(2, True)
    assert v.leer(12) & 2
    assert not v.multispeed()["habilitado"]
    assert v.estado_di()["entradas"][0]["valor"] is True
    v.escribir(265, 13)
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
