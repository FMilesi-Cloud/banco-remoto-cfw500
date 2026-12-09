"""Parámetros editables y límites establecidos para el banco CFW500."""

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
        Parametro(133, "Velocidad mínima", "rpm", 0, 0, 600, 90),
        Parametro(134, "Velocidad máxima", "rpm", 0, 600, 1500, 1500),
    )
}
