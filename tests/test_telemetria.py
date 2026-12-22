from decimal import Decimal
from threading import Lock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import crear_app
from app.telemetria import AjusteReferencia, Orden, REGISTROS, Telemetria
from app.variador import SinComunicacion
from tests.test_banco import CFW500Falso, modbus

def preparar_modbus(habilitada=True, **opciones):
    registros = dict.fromkeys(range(1, 12), 0)
    registros.update({1: 321, 2: 312, 5: 505, 30: 45, 209: 13, 210: 1,
                      224: 2, 313: 1, 314: 15, 680: 0, 682: 4})
    puerto = CFW500Falso(registros, **opciones)
    return Telemetria(modbus(puerto), Lock(), "modbus", habilitada), puerto


def test_telemetria_lecturas_e_intervalo_modbus():
    servicio, puerto = preparar_modbus()
    muestra = servicio.muestra()
    assert [dato["codigo"] for dato in muestra["lecturas"]] == [f"P{r:04d}" for r in REGISTROS]
    valores = {dato["codigo"]: dato["valor"] for dato in muestra["lecturas"]}
    assert valores["P0001"] == 32.1
    assert valores["P0005"] == 50.5
    assert valores["P0030"] == 45
    assert len(puerto.tramas) == 4
    assert all(trama[1] == 3 for trama in puerto.tramas)


def test_marcha_modbus_se_mantiene_sin_navegador_hasta_orden_de_parada():
    servicio, puerto = preparar_modbus()
    original = dict(puerto.regs)
    orden = Orden(marcha=True)
    assert servicio.ordenar(orden) == {"marcha": True}
    assert puerto.regs == {**original, 682: 7}
    puerto.regs[680] = (1 << 1) | (1 << 8)
    for _ in range(3):
        servicio.vigilar()
    assert servicio.con_mando
    assert puerto.regs[682] == 7
    assert servicio.muestra()["girando"]
    servicio.ordenar(Orden(marcha=False))
    original[680] = puerto.regs[680]
    assert not servicio.con_mando
    assert puerto.regs == {**original, 682: 6}
    assert [int.from_bytes(t[2:4], "big") for t in puerto.tramas if t[1] == 6] == [682, 682]


def test_marcha_modbus_bloqueada_sin_habilitacion_o_watchdog():
    servicio, puerto = preparar_modbus(habilitada=False)
    orden = Orden(marcha=True)
    with pytest.raises(HTTPException, match="deshabilitado"):
        servicio.ordenar(orden)
    servicio.habilitada = True
    puerto.regs[314] = 0
    with pytest.raises(HTTPException, match="watchdog"):
        servicio.ordenar(orden)
    assert all(trama[1] == 3 for trama in puerto.tramas)


def test_marcha_modbus_no_confirmada_regresa_a_parada():
    servicio, puerto = preparar_modbus(modo_escritura="sin_efecto")
    with pytest.raises(SinComunicacion, match="no confirmó"):
        servicio.ordenar(Orden(marcha=True))
    assert not servicio.con_mando
    assert puerto.regs[682] == 4


def test_marcha_y_lecturas_simuladas_desde_la_api():
    app = crear_app(Settings(fuente="simulador", camara_motor_usb=None, camara_tablero_usb=None))
    with TestClient(app) as cliente:
        def orden(marcha):
            return cliente.post("/api/telemetria/mando", json={"marcha": marcha})

        assert orden(True).json() == {"marcha": True}
        muestra = cliente.get("/api/telemetria").json()
        assert muestra["marcha"]
        assert all(dato["valor"] is not None for dato in muestra["lecturas"])
        assert orden(False).json() == {"marcha": False}


def test_avisa_si_el_variador_se_detiene_y_no_vuelve_a_ordenar_marcha():
    servicio, puerto = preparar_modbus()
    servicio.ordenar(Orden(marcha=True))
    puerto.regs[680] = 0
    puerto.regs[682] = 6
    servicio.vigilar()
    muestra = servicio.muestra()
    assert muestra["marcha"]
    assert not muestra["girando"]
    assert "dejó de recibir" in muestra["error_mando"]
    assert puerto.regs[682] == 6
    assert sum(trama[1] == 6 for trama in puerto.tramas) == 1
    servicio.ordenar(Orden(marcha=False))
    assert not servicio.muestra()["marcha"]


def test_un_fallo_de_lectura_no_envia_parada_y_el_cierre_del_servidor_si():
    servicio, puerto = preparar_modbus()
    servicio.ordenar(Orden(marcha=True))
    puerto.mudo = True
    servicio.vigilar()
    muestra = servicio.muestra()
    assert muestra["marcha"] and muestra["girando"] is None
    assert muestra["error_mando"]
    assert puerto.regs[682] == 7
    puerto.mudo = False
    servicio.vigilar(cerrar=True)
    assert puerto.regs[682] == 6


def test_potenciometro_convierte_limita_y_confirma_por_modbus():
    servicio, puerto = preparar_modbus()
    puerto.regs.update({133: 30, 134: 600, 221: 9, 403: 60, 683: 0})
    with pytest.raises(HTTPException, match="entre 3 y 50"):
        servicio.referencia(AjusteReferencia(hz=Decimal("51")))
    assert all(trama[1] == 3 for trama in puerto.tramas)
    assert servicio.referencia(AjusteReferencia(hz=Decimal("30"))) == {
        "hz": 30.0, "minimo": 3.0, "maximo": 50.0, "fuente": "P0683",
    }
    assert puerto.regs[683] == 4096
    assert int.from_bytes(puerto.tramas[-1][2:4], "big") == 683
    assert puerto.tramas[-1][1] == 3

    puerto.regs[680] = 1 << 12
    puerto.regs[222] = 0
    with pytest.raises(HTTPException, match="P0222"):
        servicio.referencia(AjusteReferencia(hz=Decimal("35")))
    puerto.regs[222] = 9
    puerto.modo_escritura = "sin_efecto"
    with pytest.raises(HTTPException, match="no coincide"):
        servicio.referencia(AjusteReferencia(hz=Decimal("35")))


def test_potenciometro_cambia_referencia_en_marcha_simulada():
    app = crear_app(Settings(fuente="simulador", camara_motor_usb=None, camara_tablero_usb=None))
    with TestClient(app) as cliente:
        ruta = "/api/telemetria/referencia"
        assert cliente.get(ruta).json()["hz"] == 30
        assert cliente.put(ruta, json={"hz": 23.1}).json()["hz"] == 23.1
        assert cliente.post("/api/telemetria/mando", json={"marcha": True}).status_code == 200
        assert cliente.put(ruta, json={"hz": 35.2}).json()["hz"] == 35.2
        lecturas = {dato["codigo"]: dato["valor"] for dato in cliente.get("/api/telemetria").json()["lecturas"]}
        assert lecturas["P0001"] == 35.2
        assert cliente.put(ruta, json={"hz": 2.9}).status_code == 422
        assert cliente.get(ruta).json()["hz"] == 35.2


def test_muestreo_usa_bloques_compatibles_y_no_consulta_temperatura_en_cada_muestra():
    servicio, puerto = preparar_modbus()
    del puerto.regs[8]
    servicio.muestra()
    puerto.tramas.clear()

    datos = {dato["codigo"]: dato["valor"] for dato in servicio.muestra()["lecturas"]}
    assert datos["P0007"] == 0
    assert datos["P0011"] == 0
    assert datos["P0030"] == 45
    assert [(int.from_bytes(t[2:4], "big"), int.from_bytes(t[4:6], "big")) for t in puerto.tramas] == [
        (1, 5), (7, 1), (9, 3),
    ]


def test_timeout_de_bloque_no_encadena_consultas_individuales():
    servicio, puerto = preparar_modbus()
    servicio.muestra()
    puerto.tramas.clear()
    puerto.mudo = True

    muestra = servicio.muestra()
    assert muestra["error"]
    assert len(puerto.tramas) == 1
    assert all(dato["valor"] is None for dato in muestra["lecturas"])
