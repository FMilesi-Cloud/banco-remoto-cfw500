"""Lectura de diagnóstico Modbus RTU del CFW500 usando solo PySerial.

Cerrar el backend web antes de ejecutar. Solo lee P0005.
Comparar con el motor detenido y en marcha mediante mandos locales,
bajo supervisión y con las protecciones operativas.
"""

import serial
import time


def crc16(datos):
    crc = 0xFFFF

    for byte in datos:
        crc ^= byte

        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1

    return crc.to_bytes(2, "little")


ser = serial.Serial(
    port="COM4",
    baudrate=19200,
    bytesize=8,
    parity="E",
    stopbits=1,
    timeout=0.1
)

# Solicitud de lectura del P0005
trama = bytes([1, 3, 0, 5, 0, 1])
trama += crc16(trama)

time.sleep(1)

correctas = 0
fallidas = 0

try:
    while True:

        print("\nTX:", trama.hex(" ").upper())

        ser.write(trama)
        ser.flush()

        respuesta = bytearray()
        inicio = time.monotonic()

        # Recibir todos los bytes durante 200 ms
        while time.monotonic() - inicio < 0.2:

            if ser.in_waiting:
                respuesta.extend(
                    ser.read(ser.in_waiting)
                )

            time.sleep(0.001)

        print("RX:", respuesta.hex(" ").upper())

        if (
            len(respuesta) == 7
            and respuesta[:3] == bytes([1, 3, 2])
            and crc16(respuesta[:-2]) == respuesta[-2:]
        ):

            valor = int.from_bytes(
                respuesta[3:5], "big"
            )

            correctas += 1
            print("Frecuencia:", valor / 10, "Hz")

        else:
            fallidas += 1
            print("Respuesta incorrecta")

        print(
            "Correctas:", correctas,
            "| Fallidas:", fallidas
        )

        time.sleep(0.3)

except KeyboardInterrupt:
    print("Fin de la prueba")

finally:
    ser.close()
