"""Diagnóstico de lectura Modbus RTU sin inter_byte_timeout.
Cerrar el backend web y probar con el motor detenido.
"""

from pymodbus.client import ModbusSerialClient
import time
import logging

logging.basicConfig(level=logging.DEBUG)

client = ModbusSerialClient(
    port="COM4",
    baudrate=19200,
    bytesize=8,
    parity="E",
    stopbits=1,
    timeout=2,
    retries=0
)

if client.connect():

    # Modificar temporizacion interna de PySerial
    client.socket.inter_byte_timeout = None

    print("Configuracion del puerto:")
    print(client.socket.get_settings())

    time.sleep(1)

    correctas = 0
    fallidas = 0

    try:
        while True:

            try:
                r = client.read_holding_registers(
                    address=5,
                    count=1,
                    device_id=1
                )

                if not r.isError():
                    correctas += 1

                    print(
                        "Frecuencia:",
                        r.registers[0] / 10,
                        "Hz"
                    )

                else:
                    fallidas += 1
                    print("Error:", r)

            except Exception as e:
                fallidas += 1
                print("Error:", e)

            print(
                "Correctas:", correctas,
                "| Fallidas:", fallidas
            )

            time.sleep(1)

    except KeyboardInterrupt:
        print("Fin de la prueba")

    finally:
        client.close()

else:
    print("Error al abrir el puerto")
