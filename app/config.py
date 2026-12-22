"""Configuración. Se lee de variables de entorno o de banco/.env, todas con el prefijo BANCO_."""

from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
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

    # 127.0.0.1 = solo esta PC. Para la red del laboratorio o la IP pública: 0.0.0.0 (y abrir el puerto en el firewall).
    host: str = "127.0.0.1"
    puerto: int = Field(8200, ge=1, le=65535)

    # Índices de las dos webcams de la mini PC. Un valor vacío desactiva esa ventana.
    camara_motor_usb: int | None = Field(0, ge=0)
    camara_tablero_usb: int | None = Field(1, ge=0)
    camara_ancho: int = Field(864, gt=0)
    camara_alto: int = Field(480, gt=0)
    camara_fps: int = Field(10, ge=1, le=30)

    # Habilitar en la mini PC después de comprobar el mando serie y el watchdog del banco físico.
    mando_habilitado: bool = False

    # Funciones de DI2, DI3 y DI4 virtuales en modo Modbus.
    funciones_di_virtuales: tuple[Literal[0, 8, 13], Literal[0, 8, 13], Literal[0, 8, 13]] = (13, 8, 13)

    puerto_arduino: str = ""
    # Tensión de fondo de escala nominal medida en la alimentación del MCP4725.
    dac_fondo_escala_mv: int | None = Field(None, ge=2500, le=5500)

    @model_validator(mode="after")
    def separar_puertos(self):
        arduino = self.puerto_arduino.strip().casefold()
        if arduino and arduino == self.puerto_serie.strip().casefold():
            raise ValueError("El Arduino y Modbus necesitan puertos COM distintos.")
        return self

    carpeta_documentos: Path = Path("materiales")

    @field_validator("camara_motor_usb", "camara_tablero_usb", mode="before")
    @classmethod
    def _indice_opcional(cls, valor):
        return None if isinstance(valor, str) and not valor.strip() else valor
