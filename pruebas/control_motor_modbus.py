"""Prueba independiente de marcha del WEG CFW500 por Modbus RTU.
Ejecutar con el banco supervisado, comunicación estable y parada física disponible.
No ejecutar mientras el backend web tenga abierto el puerto COM.
"""

import time
from pymodbus.client import ModbusSerialClient

PUERTO = "COM4"
ID = 1
F_NOMINAL = 50.0  # Verificar P0403 en la HMI antes de ejecutar.
TIEMPO_MARCHA = 5  # segundos desde el comando de marcha

client = ModbusSerialClient(
    port=PUERTO, baudrate=19200, bytesize=8,
    parity="E", stopbits=1, timeout=0.5, retries=0
)


def leer(parametro):
    r = client.read_holding_registers(
        address=parametro, count=1, device_id=ID
    )
    if r.isError():
        raise RuntimeError(f"Error leyendo P{parametro:04d}: {r}")
    return r.registers[0]


def escribir(parametro, valor):
    r = client.write_register(
        address=parametro, value=valor, device_id=ID
    )
    if r.isError():
        raise RuntimeError(f"Error escribiendo P{parametro:04d}: {r}")


def main():
    try:
        frecuencia = float(input("Referencia de frecuencia [Hz]: ").replace(",", "."))
    except ValueError:
        print("Ingrese un número válido.")
        return

    if not 0 < frecuencia <= F_NOMINAL:
        print(f"La referencia debe estar entre 0 (excluido) y {F_NOMINAL} Hz.")
        return

    referencia = round(frecuencia * 8192 / F_NOMINAL)

    print(f"Referencia: {frecuencia:g} Hz (P0683 = {referencia})")
    print("Verifique P0403, límites de velocidad, sentido de giro,")
    print("watchdog probado, protecciones y parada de emergencia física.")
    if input("Escriba MARCHA para iniciar una prueba de 5 s: ").strip().upper() != "MARCHA":
        return

    if not client.connect():
        print("No se pudo abrir el puerto COM.")
        return

    mando_enviado = False
    try:
        # Verificar fuentes de mando y watchdog; no cambiar configuración.
        for p, esperado in ((220, 5), (222, 9), (226, 5), (227, 2), (313, 1)):
            if leer(p) != esperado:
                raise RuntimeError(f"Verifique P{p:04d} = {esperado} en la HMI.")
        if leer(314) == 0:
            raise RuntimeError("Watchdog serial P0314 desactivado.")

        # No arrancar si hay marcha activa, STO, falla o modo configuración.
        estado = leer(680)
        if estado & ((1 << 0) | (1 << 1) | (1 << 6) | (1 << 8) |
                     (1 << 13) | (1 << 15)):
            raise RuntimeError("El estado del variador no permite esta prueba.")

        mando_enviado = True
        escribir(682, 16)  # Remoto, deshabilitado
        if not leer(680) & (1 << 12):
            raise RuntimeError("No se confirmó el modo remoto.")

        escribir(683, referencia)
        if leer(683) != referencia:
            raise RuntimeError("No se confirmó la referencia.")

        escribir(682, 23)  # Marcha, habilitación, horario, remoto
        print("Marcha solicitada. Ctrl+C para detener.")

        inicio = time.monotonic()
        while time.monotonic() - inicio < TIEMPO_MARCHA:
            estado = leer(680)
            if estado & ((1 << 0) | (1 << 15)) or not estado & (1 << 12):
                raise RuntimeError("Cambio de estado inesperado.")
            print(f"Frecuencia de salida: {leer(5) / 10:.1f} Hz")
            time.sleep(0.2)

    except KeyboardInterrupt:
        print("\nPrueba interrumpida.")
    except Exception as e:
        print("Error:", e)
    finally:
        try:
            if mando_enviado:
                escribir(682, 22)  # Parada por rampa
                print("Parada solicitada.")
                limite = time.monotonic() + 30
                while leer(680) & (1 << 8):
                    if time.monotonic() >= limite:
                        raise RuntimeError("No se confirmó la parada en 30 s.")
                    time.sleep(0.2)
                escribir(682, 16)  # Deshabilitar una vez detenido
                print("Parada indicada por el variador; deshabilitación solicitada.")
        except (Exception, KeyboardInterrupt) as e:
            print("ATENCIÓN: parada/deshabilitación no confirmada.", e)
            print("Utilice la parada física. No rearranque automáticamente.")
        finally:
            client.close()


if __name__ == "__main__":
    main()
