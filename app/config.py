"""Configuración. Se lee de variables de entorno o de banco/.env, todas con el prefijo BANCO_."""

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="BANCO_", extra="ignore")

    # "modbus" = el CFW500 real por el conversor USB-RS485; "simulador" = un CFW500 de mentira para probar sin hardware.
    fuente: Literal["modbus", "simulador"] = "simulador"

    # Modbus RTU: tienen que coincidir con P0308 (dirección), P0310 (velocidad), P0311 (bits) y P0312=2 (Modbus RTU).
    puerto_serie: str = "COM7"
    baudios: int = Field(19200, gt=0)
    paridad: Literal["N", "E", "O"] = "E"
    bits_parada: int = Field(1, ge=1, le=2)
    direccion: int = Field(1, ge=1, le=247)
    timeout_s: float = Field(0.3, gt=0, le=5)
    # Pausa mínima entre un pedido y el siguiente. Si el variador "no responde" de a ratos, subirla (probar_enlace.py).
    pausa_s: float = Field(0.02, ge=0, le=1)
    # Cada cuánto se leen las variables de funcionamiento. Cada una es un pedido Modbus.
    periodo_lectura_s: float = Field(0.08, ge=0.05, le=10)

    # 127.0.0.1 = solo esta PC. Para la red del laboratorio o la IP pública: 0.0.0.0 (y abrir el puerto en el firewall).
    host: str = "127.0.0.1"
    puerto: int = Field(8200, ge=1, le=65535)

    historial_s: int = Field(30, ge=0, le=600)  # historial que recibe quien recién abre la página
    max_clientes: int = Field(20, ge=1, le=200)
    sin_datos_tras_s: float = Field(2.0, gt=0)
