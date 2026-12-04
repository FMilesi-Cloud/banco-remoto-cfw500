"""Configuración. Se lee de variables de entorno o de banco/.env, todas con el prefijo BANCO_."""

from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="BANCO_", extra="ignore")

    # "modbus" = el CFW500 real por el conversor USB-RS485; "simulador" = un CFW500 de mentira para probar sin hardware.
    fuente: Literal["modbus", "simulador"] = "simulador"

    # Modbus RTU: tienen que coincidir con P0308 (dirección), P0310 (velocidad), P0311 (bits) y P0312=2 (Modbus RTU).
    puerto_serie: str = "COM7"
    baudios: int = 19200
    paridad: Literal["N", "E", "O"] = "E"
    bits_parada: int = Field(1, ge=1, le=2)
    direccion: int = Field(1, ge=1, le=247)
    timeout_s: float = Field(0.3, gt=0, le=5)
    # Pausa mínima entre un pedido y el siguiente. Si el variador "no responde" de a ratos, subirla (probar_enlace.py).
    pausa_s: float = Field(0.02, ge=0, le=1)
    # Cada cuánto se leen las variables de funcionamiento (P0001..P0009). Cada una es un pedido Modbus.
    periodo_lectura_s: float = Field(0.25, ge=0.05, le=10)

    # 127.0.0.1 = solo esta PC. Para la red del laboratorio o la IP pública: 0.0.0.0 (y abrir el puerto en el firewall).
    host: str = "127.0.0.1"
    puerto: int = Field(8200, ge=1, le=65535)

    carpeta_grabaciones: Path = Path("grabaciones")
    max_grabacion_s: int = Field(2 * 60 * 60, ge=10)  # corta sola para no llenar el disco
    formato_csv: Literal["excel_ar", "internacional"] = "excel_ar"  # excel_ar: ';' y coma decimal

    historial_s: int = Field(30, ge=0, le=600)  # historial que recibe quien recién abre la página
    max_clientes: int = Field(20, ge=1, le=200)
    sin_datos_tras_s: float = Field(2.0, gt=0)
    # Si nadie tiene la página abierta durante este tiempo, el tablero vuelve a "para" y el motor frena por rampa.
    parar_sin_clientes_s: float = Field(5.0, ge=1, le=300)

    # Webcams USB enchufadas en esta PC: índice de cada una (0 = la primera). Vacío = sin esa cámara. Ojo: el índice
    # puede cambiar si se enchufan en otro puerto o hay otra cámara (en la notebook de desarrollo la C922 era la 1).
    camara_motor_usb: int | None = None
    camara_tablero_usb: int | None = None
    camara_ancho: int = 864
    camara_alto: int = 480
    camara_fps: int = Field(10, ge=1, le=30)

    @field_validator("camara_motor_usb", "camara_tablero_usb", mode="before")
    @classmethod
    def _vacio_es_none(cls, v):
        return None if v is None or str(v).strip() == "" else v
