# Banco remoto · Variador WEG CFW500

**UTN · Facultad Regional Rafaela — Laboratorio remoto**

Monitor web de solo lectura del variador WEG CFW500. Muestra en vivo la referencia de velocidad, la velocidad del motor, la corriente, la frecuencia, la tensión de salida y el torque. El encabezado muestra el estado del enlace y del variador.

## Ejecutar en la PC del banco

1. Instalá Python y ejecutá `INICIAR.cmd` desde la carpeta del proyecto.
2. Para conectar el variador real, configurá `BANCO_FUENTE=modbus` y `BANCO_PUERTO_SERIE=COM7` en `.env`. Usá los valores de comunicación del equipo para el resto de las opciones.
3. Reiniciá la aplicación y abrí <http://localhost:8200>.

En una instalación nueva, el simulador permite probar el monitor sin hardware. Para actualizar una instalación existente, ejecutá `ACTUALIZAR.cmd`. La configuración serie del banco se conserva.

- [Instalación y diagnóstico del enlace](docs/INSTALACION.md)
- [Alcance del monitor](docs/SEGURIDAD.md)
- [Cambios por versión](CHANGELOG.md)

## Pruebas

```powershell
.venv\Scripts\python.exe -m pytest -q -W error
```
