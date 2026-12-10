"""Prueba de lectura directa de P0005 por Modbus RTU con PySerial.
Cerrar el backend web antes de ejecutar. No envía comandos de marcha.
"""

import serial
import time

ser = serial.Serial(
    port="COM4",
    baudrate=19200,
    bytesize=8,
    parity="E",
    stopbits=1,
    timeout=2,
    xonxoff=False,
    rtscts=False,
    dsrdtr=False
)

# Trama Modbus RTU para leer P0005
trama = bytes.fromhex("01 03 00 05 00 01 94 0B")

time.sleep(1)

try:
    while True:

        ser.reset_input_buffer()

        print("\nTX:", trama.hex(" ").upper())

        enviados = ser.write(trama)

        print("Bytes enviados:", enviados)

        respuesta = ser.read(7)

        print("RX:", respuesta.hex(" ").upper())
        print("Bytes recibidos:", len(respuesta))

        time.sleep(1)

except KeyboardInterrupt:
    print("Fin de la prueba")

finally:
    ser.close()
