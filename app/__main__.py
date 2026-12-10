"""Punto de entrada: python -m app (desde la carpeta banco)."""

import logging

import uvicorn

from .config import Settings
from .main import crear_app


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    s = Settings()
    uvicorn.run(crear_app(s), host=s.host, port=s.puerto, log_level="info", timeout_graceful_shutdown=5)


if __name__ == "__main__":
    main()
