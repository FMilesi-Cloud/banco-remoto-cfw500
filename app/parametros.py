"""Registros de solo lectura que se muestran en el monitor del CFW500."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Parametro:
    p: int
    nombre: str
    unidad: str = ""
    dec: int = 0
    con_signo: bool = False
    campo: str = ""

    @property
    def codigo(self) -> str:
        return f"P{self.p:04d}"

    def a_valor(self, crudo: int) -> float:
        if self.con_signo and crudo >= 0x8000:
            crudo -= 0x10000
        return crudo / 10 ** self.dec if self.dec else crudo

    def a_crudo(self, valor: float) -> int:
        return round(valor * 10 ** self.dec) & 0xFFFF


ESTADOS = {0: "Listo", 1: "En marcha", 2: "Subtensión", 3: "Falla", 4: "Autoajuste", 5: "Configuración",
           6: "Frenado CC", 7: "STO"}

GRAFICADOS = [
    Parametro(1, "Referencia de velocidad", "rpm", campo="referencia"),
    Parametro(2, "Velocidad del motor", "rpm", campo="velocidad"),
    Parametro(3, "Corriente del motor", "A", dec=1, campo="corriente"),
    Parametro(5, "Frecuencia del motor", "Hz", dec=1, campo="frecuencia"),
    Parametro(7, "Tensión de salida", "V", campo="tension"),
    Parametro(9, "Torque del motor", "%", dec=1, con_signo=True, campo="torque"),
]

POR_NUMERO = {par.p: par for par in GRAFICADOS}
