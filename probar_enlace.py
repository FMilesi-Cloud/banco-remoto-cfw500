"""Prueba el enlace con el variador: cuántos pedidos se pierden según la pausa entre pedidos (BANCO_PAUSA_S).

Cerrar INICIAR.cmd antes (el puerto lo usa un programa a la vez) y correr en esta carpeta:
    .venv\\Scripts\\python probar_enlace.py
Usa el puerto y la configuración de .env, sin reintentos. Poner en BANCO_PAUSA_S la pausa más chica que da 0 fallas.
"""

import time

import app.variador as v
from app.config import Settings

v.INTENTOS = 1  # contar cada pedido perdido
s = Settings()
print("Probando", v.VariadorModbus(s.puerto_serie, s.baudios, s.paridad, s.bits_parada, s.direccion,
                                    s.timeout_s).descripcion)
for pausa in (0, 0.02, 0.05, 0.1):
    var = v.VariadorModbus(s.puerto_serie, s.baudios, s.paridad, s.bits_parada, s.direccion, s.timeout_s, pausa)
    fallas = {}
    for _ in range(50):
        for p in (23, 2, 3, 6):
            try:
                var.leer(p)
            except v.SinComunicacion as e:
                clave = f"P{p:04d}: {str(e)[:40]}"
                fallas[clave] = fallas.get(clave, 0) + 1
    var.cerrar_sin_lock()
    time.sleep(0.5)
    print(f"pausa {pausa * 1000:.0f} ms: {sum(fallas.values())} fallas de 200", fallas or "")
