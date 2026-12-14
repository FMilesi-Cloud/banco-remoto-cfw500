import pytest
from fastapi import HTTPException

from app.telemetria import EntradaDigital, Orden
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


def test_di_virtual_respeta_mando_fisico_deshabilitado():
    servicio, puerto = preparar_modbus(habilitada=False)
    with pytest.raises(HTTPException) as exc:
        servicio.seleccionar_di(EntradaDigital(entrada=2, valor=True))
    assert exc.value.status_code == 403
    assert not puerto.tramas

def preparar_di_serie():
    servicio, puerto = preparar_modbus()
    puerto.regs.update({5: 0, 133: 30, 134: 500, 221: 9, 223: 5,
                        264: 0, 265: 0, 266: 0, 403: 50, 683: 0,
                        124: 50, 125: 100, 128: 250, 129: 300})
    return servicio, puerto


def test_multispeed_serie_respeta_pesos_limites_y_registro():
    servicio, puerto = preparar_di_serie()
    servicio.ordenar(Orden(marcha=True))
    puerto.tramas.clear()
    resultado = servicio.seleccionar_di(EntradaDigital(entrada=2, valor=True))
    assert resultado["multispeed"]["parametro"] == 128
    assert puerto.regs[683] == 4096
    assert [int.from_bytes(t[2:4], "big") for t in puerto.tramas if t[1] == 6] == [683]

    puerto.regs[129] = 501
    with pytest.raises(HTTPException, match="entre"):
        servicio.seleccionar_di(EntradaDigital(entrada=4, valor=True))
    assert puerto.regs[683] == 4096
    assert not servicio.estado_di()["entradas"][2]["valor"]


def test_sentido_serie_preserva_bits_y_requiere_parada():
    servicio, puerto = preparar_di_serie()
    puerto.regs[682] = 0x24
    orden = EntradaDigital(entrada=3, valor=True)
    servicio.seleccionar_di(orden)
    assert puerto.regs[682] == 0x20
    servicio.ordenar(Orden(marcha=True))
    assert puerto.regs[682] == 0x23
    with pytest.raises(HTTPException, match="Parada"):
        servicio.seleccionar_di(EntradaDigital(entrada=3, valor=False))
    servicio.ordenar(Orden(marcha=False))
    puerto.regs[5] = 5
    with pytest.raises(HTTPException, match="P0005"):
        servicio.seleccionar_di(EntradaDigital(entrada=3, valor=False))
    assert puerto.regs[682] == 0x22


def test_sentido_no_confirmado_impide_la_siguiente_marcha():
    servicio, puerto = preparar_di_serie()
    puerto.modo_escritura = "sin_efecto"
    with pytest.raises(HTTPException, match="no coincide"):
        servicio.seleccionar_di(EntradaDigital(entrada=3, valor=True))
    with pytest.raises(HTTPException, match="Confirmá el sentido"):
        servicio.ordenar(Orden(marcha=True))
    assert puerto.regs[682] == 4

def test_conf_multispeed_informa_p0047_y_bloquea_marcha():
    servicio, puerto = preparar_di_serie()
    puerto.regs.update({6: 5, 47: 17, 680: 64})
    with pytest.raises(HTTPException, match="P0047 = 17"):
        servicio.ordenar(Orden(marcha=True))
    assert all(t[1] == 3 for t in puerto.tramas)


def test_estado_de_arranque_muestra_registros_sin_escribir():
    servicio, puerto = preparar_di_serie()
    puerto.regs.update({6: 0, 680: 2})
    with pytest.raises(HTTPException, match="P0006 = 0.*P0680 = 0x0002"):
        servicio.ordenar(Orden(marcha=True))
    assert all(t[1] == 3 for t in puerto.tramas)
