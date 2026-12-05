"""Parámetros del CFW500 que muestra la página y cuáles se pueden escribir.

Por Modbus cada parámetro es un registro con su mismo número (P0100 = registro 100) y viaja como entero:
`dec` dice cuántos decimales tiene (P0003 = 25 -> 2,5 A). Los números, decimales y rangos salen del manual de
programación del CFW500: **verificarlos contra el manual del equipo del laboratorio antes de usarlo con alumnos.**

La lista es corta a propósito: lo representativo de la práctica. Cualquier otro parámetro se lee de a uno con
"Leer otro parámetro" (leer no cambia nada).

Seguridad: la página solo puede escribir los parámetros con `escribir=True` y dentro de [min, max] (el servidor
rechaza el resto aunque alguien arme el pedido a mano). Criterio: **solo lo que no puede romper el motor, el
variador ni la instalación, con rangos que tampoco.** El variador igual valida los suyos (excepción Modbus 3).

No se pueden escribir, a propósito:
- Datos del motor (P0400-P0404) y tipo de control (P0202): la protección por sobrecarga del motor se calcula con
  ellos; mal cargados (por ejemplo, otra potencia o corriente nominal), el motor se recalienta sin que el variador
  lo detecte.
- Origen de comandos y referencia (P0220-P0227) y funciones de las entradas digitales (P0263-P0266): sacan el mando
  de la página. El motor podría arrancar desde una llave física o la HMI y dejarían de andar las paradas
  automáticas (página cerrada, programa apagado, watchdog serie).
- Corriente máxima (P0135), protecciones (P0156-P0159), tensión de red (P0296), frecuencia de conmutación (P0297),
  carga de valores de fábrica (P0204), contraseña (P0200), comunicación serie (P0308-P0316), etc.
Los límites de velocidad suponen el motor del banco: 4 polos, 50 Hz, 1450 rpm (no se pasa de la sincrónica, 1500
rpm: sin sobrevelocidad). Con otro motor, ajustar VEL_MAX.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Parametro:
    p: int
    nombre: str
    unidad: str = ""
    dec: int = 0
    con_signo: bool = False
    escribir: bool = False
    min: float = 0
    max: float = 0
    grafico: bool = False  # variable de funcionamiento: se lee todo el tiempo, se grafica y se graba en el CSV
    lista: bool = True     # sale en "Leer del variador" (False: lo usa el servidor, pero no se muestra)
    campo: str = ""        # nombre corto para el gráfico y la columna del CSV
    opciones: dict[int, str] = field(default_factory=dict)  # textos de los valores (enumerados)
    # Valor de base: lo que escribe "Restablecer valores de base" (solo en los escribibles) y el valor inicial del
    # simulador. None = no se restablece. **Ajustarlos a como tiene que quedar el banco del laboratorio.**
    defecto: float | None = None

    @property
    def codigo(self) -> str:
        return f"P{self.p:04d}"

    def a_valor(self, crudo: int) -> float:
        if self.con_signo and crudo >= 0x8000:
            crudo -= 0x10000
        return crudo / 10 ** self.dec if self.dec else crudo

    @property
    def restablecible(self) -> bool:
        return self.escribir and self.defecto is not None

    def a_crudo(self, valor: float) -> int:
        return round(valor * 10 ** self.dec) & 0xFFFF


VEL_MAX = 1500  # rpm: velocidad sincrónica del motor del banco (4 polos, 50 Hz)
VEL_MIN_TOPE = 600  # rpm: tope de la velocidad mínima y piso de la máxima (así P0133 < P0134 siempre)

ESTADOS = {0: "Listo", 1: "En marcha", 2: "Subtensión", 3: "Falla", 4: "Autoajuste", 5: "Configuración",
           6: "Frenado CC", 7: "STO"}

CATALOGO: list[Parametro] = [
    # --- Variables de funcionamiento (solo lectura): se leen todo el tiempo, se grafican y van al CSV ---
    # Lo que muestra la práctica: la referencia y cómo la sigue el motor (rampas), y la relación V/f.
    Parametro(1, "Referencia de velocidad", "rpm", grafico=True, campo="referencia"),
    Parametro(2, "Velocidad del motor", "rpm", grafico=True, campo="velocidad"),
    Parametro(3, "Corriente del motor", "A", dec=1, grafico=True, campo="corriente"),
    Parametro(5, "Frecuencia del motor", "Hz", dec=1, grafico=True, campo="frecuencia"),
    Parametro(7, "Tensión de salida", "V", grafico=True, campo="tension"),
    Parametro(9, "Torque del motor", "%", dec=1, con_signo=True, grafico=True, campo="torque"),
    # --- Estado (solo lectura) ---
    Parametro(6, "Estado del variador", opciones=ESTADOS),
    Parametro(48, "Alarma actual"),
    Parametro(49, "Falla actual"),
    Parametro(13, "Estado de las salidas digitales (DO1 = bit 0)", lista=False),  # testigos del tablero
    # --- Datos del motor (solo lectura: ver arriba) ---
    Parametro(400, "Tensión nominal del motor", "V", defecto=380),
    Parametro(401, "Corriente nominal del motor", "A", dec=1, defecto=1.6),
    Parametro(402, "Velocidad nominal del motor", "rpm", defecto=1450),
    Parametro(403, "Frecuencia nominal del motor", "Hz", defecto=50),
    # --- Lo que el alumno puede cambiar ---
    # Solo desbloquea cambios; igual la página escribe nada más que los de esta lista.
    Parametro(0, "Acceso a parámetros (contraseña)", escribir=True, max=9999),
    # Rampas de 2 a 30 s: más cortas dan picos de corriente y, al frenar, sobretensión en el bus (no hay resistencia
    # de frenado: falla F0022) y golpes en el acople. Más de 30 s no enseña nada nuevo y hace esperar.
    Parametro(100, "Tiempo de aceleración", "s", dec=1, escribir=True, min=2, max=30, defecto=5),
    Parametro(101, "Tiempo de desaceleración", "s", dec=1, escribir=True, min=2, max=30, defecto=5),
    # Rangos que no se cruzan (mínima siempre por debajo de la máxima) y sin pasar de la sincrónica.
    Parametro(133, "Velocidad mínima", "rpm", escribir=True, max=VEL_MIN_TOPE, defecto=90),
    Parametro(134, "Velocidad máxima", "rpm", escribir=True, min=VEL_MIN_TOPE, max=VEL_MAX, defecto=1500),
]

POR_NUMERO = {par.p: par for par in CATALOGO}
GRAFICADOS = [par for par in CATALOGO if par.grafico]
LISTA = [par for par in CATALOGO if par.lista and not par.grafico]  # "Leer del variador" (los graficados ya se ven)
RESTABLECIBLES = [par for par in CATALOGO if par.restablecible]
MAX_PARAMETRO = 1999  # "leer otro parámetro" acepta cualquier número hasta acá (leer no cambia nada)

# --- Mando por Modbus desde el tablero digital (solo los escribe el servidor, nunca /api/parametros) ---
# Para que el variador les haga caso: P0220-P0227 con la opción "Serie/USB" (ver números en el manual).
# Bits y escala del manual de comunicación serie del CFW500: **verificarlos contra el del equipo.**
P_CONTROL = 682     # palabra de control
P_REF_SERIE = 683   # referencia de velocidad por serie
REF_100 = 8192      # P0683 = 8192 -> velocidad nominal (P0403); 100 % del potenciómetro, sin sobrevelocidad
BIT_HABILITA_RAMPA, BIT_HABILITA_GENERAL, BIT_HORARIO, BIT_REMOTO, BIT_RESET = 1, 2, 4, 16, 128


def palabra_control(llaves: list[bool]) -> int:
    """Llave 1 = gira/para, llave 2 = sentido (cerrada = antihorario), llave 3 sin función, llave 4 = reset de falla.

    Siempre pide REM: si P0220 no está en "Serie/USB", el bit se ignora.
    """
    palabra = BIT_REMOTO
    if llaves[0]:
        palabra |= BIT_HABILITA_RAMPA | BIT_HABILITA_GENERAL
    if not llaves[1]:
        palabra |= BIT_HORARIO
    if llaves[3]:
        palabra |= BIT_RESET
    return palabra


def referencia_serie(potenciometro: int) -> int:
    return round(max(0, min(100, potenciometro)) / 100 * REF_100)
