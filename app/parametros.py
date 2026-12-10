"""Parámetros habilitados para el banco CFW500.

El manual WEG 10002296099 / 07 V2.2X documenta P0100/P0101 de 0,1 a 999,0 s.
El banco conserva su intervalo operativo de 2,0 a 30,0 s.
P0133/P0134 quedan fuera hasta verificar su unidad y escala en el firmware 3.82.
"""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Parametro:
    p: int
    nombre: str
    unidad: str
    dec: int
    minimo: int
    maximo: int
    defecto: int

    @property
    def codigo(self) -> str:
        return f"P{self.p:04d}"

    def a_valor(self, crudo: int) -> float:
        return crudo / 10 ** self.dec

    def a_crudo(self, valor: Decimal) -> int:
        if not self.minimo <= valor <= self.maximo:
            raise ValueError(f"{self.codigo} admite de {self.minimo} a {self.maximo} {self.unidad}.")
        escala = 10 ** self.dec
        crudo = int(valor * escala)
        if valor != Decimal(crudo) / escala:
            precision = "un decimal como máximo" if self.dec else "un número entero"
            raise ValueError(f"{self.codigo} requiere {precision}.")
        return crudo


EDITABLES = {
    par.p: par for par in (
        Parametro(100, "Rampa de aceleración", "s", 1, 2, 30, 5),
        Parametro(101, "Rampa de desaceleración", "s", 1, 2, 30, 5),
    )
}
