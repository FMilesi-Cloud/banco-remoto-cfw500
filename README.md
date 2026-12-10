# Banco remoto · Variador WEG CFW500

**UTN · Facultad Regional Rafaela — Laboratorio remoto**

Aplicación para editar y verificar un parámetro del variador WEG CFW500 por vez. Seleccioná el parámetro del desplegable e ingresá el nuevo valor, y pulsá **Aplicar y verificar**. La app lee el valor previo, escribe si hace falta y confirma el cambio leyendo de nuevo el registro.

El desplegable contiene el catálogo del manual WEG V3.8X, con los perfiles SoftPLC y RApp. Cada entrada indica el rango documentado y si puede escribirse. Usá **Leer valor** para consultar una entrada sin modificarla.

## Ejecutar en la PC del banco

1. Instalá Python y ejecutá `INICIAR.cmd` desde la carpeta del proyecto.
2. Para conectar el variador real, configurá `BANCO_FUENTE=modbus` y `BANCO_PUERTO_SERIE=COM7` en `.env`. Usá los valores de comunicación del equipo para el resto de las opciones.
3. Reiniciá la aplicación y abrí <http://localhost:8200>.

El simulador permite probar el formulario sin hardware. Para actualizar una instalación existente, ejecutá `ACTUALIZAR.cmd`. La configuración serie del banco se conserva.

- [Instalación y diagnóstico del enlace](docs/INSTALACION.md)
- [Parámetros habilitados](docs/SEGURIDAD.md)
- [Cambios por versión](CHANGELOG.md)

## Pruebas

```powershell
.venv\Scripts\python.exe -m pytest -q -W error
```
