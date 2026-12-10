"""Diagnóstico pasivo RS485: muestra bytes recibidos sin transmitir datos.

Cerrar el backend web y cualquier otro programa que use el puerto COM.
Realizar primero con el motor detenido. No utiliza PyModbus ni envía comandos.
"""

import serial
import time

ser = serial.Serial(
    port="COM4",
    baudrate=19200,
    bytesize=8,
    parity="E",
    stopbits=1,
    timeout=0.1
)

ser.reset_input_buffer()

print("Escuchando puerto RS485...")
print("No se transmiten datos.")

try:
    while True:
        if ser.in_waiting > 0:
            datos = ser.read(ser.in_waiting)
            print(
                time.strftime("%H:%M:%S"),
                datos.hex(" ").upper()
            )

        time.sleep(0.01)

except KeyboardInterrupt:
    print("Fin de la prueba")

finally:
    ser.close()
