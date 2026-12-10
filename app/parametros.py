"""Catálogo de la referencia rápida WEG 10006739425 / 08 (V3.8X)."""

from dataclasses import dataclass, field
from decimal import Decimal
import json
from pathlib import Path
import re


MODOS_CONTROL = {"V/f": {0}, "VVW": {5}, "VVW PM": {8}, "Vector": {3, 4}, "Sless": {3}, "Enc": {4}}


@dataclass(frozen=True)
class Parametro:
    p: int
    nombre: str
    rango: str
    propiedades: str
    pagina: str
    pagina_pdf: int
    perfil: str = "general"
    minimo: str | None = None
    maximo: str | None = None
    dec: int = 0
    unidad: str = ""
    hex: bool = False
    opciones: dict[str, str] = field(default_factory=dict)
    reservados: list[int] = field(default_factory=list)
    limites_banco: list[str] = field(default_factory=list)
    bloqueo: str | None = None

    @property
    def codigo(self) -> str:
        return f"P{self.p:04d}"

    @property
    def requiere_parada(self) -> bool:
        return bool(re.search(r"\bcfg\b", self.propiedades, re.IGNORECASE))

    @property
    def modos(self) -> set[int]:
        propiedades = self.propiedades.replace("CFG and Encode", "cfg, Enc")
        return set().union(*(MODOS_CONTROL.get(m.strip(), set()) for m in propiedades.split(",")))

    @property
    def opciones_validas(self) -> dict[str, str]:
        return {k: v for k, v in self.opciones.items() if int(k) not in self.reservados}

    @property
    def limites(self) -> tuple[Decimal, Decimal] | None:
        if self.limites_banco:
            minimo, maximo = self.limites_banco
        elif self.minimo is not None and self.maximo is not None:
            minimo, maximo = self.minimo, self.maximo
        else:
            return None
        return Decimal(minimo), Decimal(maximo)

    def a_valor(self, crudo: int) -> float:
        if self.minimo is not None and Decimal(self.minimo) < 0 and crudo >= 32768:
            crudo -= 65536
        return crudo / 10 ** self.dec

    def a_crudo(self, valor: Decimal) -> int:
        if self.bloqueo:
            raise ValueError(self.bloqueo)
        if self.opciones:
            if valor != valor.to_integral_value() or str(int(valor)) not in self.opciones_validas:
                raise ValueError(f"{self.codigo} requiere una opción habilitada del manual.")
            return int(valor)

        if self.limites is None:
            raise ValueError(f"{self.codigo} carece de un rango de escritura verificable.")
        minimo, maximo = self.limites
        if not minimo <= valor <= maximo:
            raise ValueError(f"{self.codigo} admite de {minimo:g} a {maximo:g} {self.unidad}.".replace(" .", "."))
        escala = 10 ** self.dec
        crudo = int(valor * escala)
        if valor != Decimal(crudo) / escala:
            precision = f"un máximo de {self.dec} decimales" if self.dec else "un número entero"
            raise ValueError(f"{self.codigo} requiere {precision}.")
        return crudo & 0xFFFF

    def informacion(self) -> dict:
        return {
            "p": self.p, "codigo": self.codigo, "nombre": self.nombre, "perfil": self.perfil,
            "rango": self.rango, "propiedades": self.propiedades, "pagina": self.pagina,
            "pagina_pdf": self.pagina_pdf, "unidad": self.unidad, "dec": self.dec, "hex": self.hex,
            "limites": [float(n) for n in self.limites] if self.limites else None,
            "limites_banco": bool(self.limites_banco), "opciones": self.opciones_validas,
            "bloqueo": self.bloqueo, "requiere_parada": self.requiere_parada,
        }


with Path(__file__).with_name("catalogo_cfw382.json").open(encoding="utf-8") as archivo:
    CATALOGO = tuple(Parametro(**fila) for fila in json.load(archivo))

POR_CLAVE = {(par.p, par.perfil): par for par in CATALOGO}
