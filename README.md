# Banco remoto · Variador WEG CFW500

**UTN · Facultad Regional Rafaela — Laboratorio remoto**

Página web para hacer la práctica de programación de variadores con el banco del laboratorio desde cualquier
navegador (PC o celular), sin instalar nada y sin acceso a la computadora del laboratorio. Un solo programa sirve
todo:

- **Variables del variador en vivo:** las que mide el propio CFW500 (P0001 referencia, P0002 velocidad, P0003
  corriente, P0004 bus CC, P0005 frecuencia, P0007 tensión de salida, P0009 torque) y la telemetría que calcula
  (P0010 potencia, P0011 cos φ, P0030 temperatura de los IGBT, P0037 sobrecarga del motor), con gráficos y CSV.
- **Parámetros del variador:** leerlos y escribir los de configuración, con un botón "Aplicar parámetros". Solo se
  pueden escribir los que no pueden dañar el variador ni el motor (ver [`docs/SEGURIDAD.md`](docs/SEGURIDAD.md)).
- **Grabación CSV** con descarga directa desde la página (abre bien en Excel en castellano).
- **Dos cámaras** (motor y tablero) y el **tablero digital**: las llaves y el potenciómetro mandan el variador
  por Modbus (gira/para, sentido, reset de falla y referencia de velocidad, P0682/P0683); los testigos muestran las
  salidas digitales.

No tiene login ni turnos: el acceso y los turnos los maneja la plataforma de CONFEDI/UBA.

```mermaid
flowchart LR
  TUR["Turnos<br/>plataforma CONFEDI / UBA"] -. "le da el link al alumno" .-> NAV
  NAV["Navegador del alumno"] -- "HTTP + WebSocket" --> BANCO["Este programa<br/>FastAPI :8200"]
  BANCO -- "Modbus RTU" --> CONV["Conversor USB-RS485"] --> VAR["CFW500"] --> MOTOR(("Motor"))
  CAM["2 webcams USB"] --> BANCO
  BANCO -- "CSV" --> NAV
```

Diagrama completo: [`docs/arquitectura.html`](docs/arquitectura.html).

## Probarlo en cualquier PC (sin hardware)

Con Python 3.11 o más nuevo instalado: doble clic en **`INICIAR.cmd`** y abrir http://localhost:8200.

La primera vez crea el entorno de Python, instala lo necesario y copia `.env.example` como `.env`. Por defecto usa un
**CFW500 simulado**: la llave 1 y el potenciómetro del tablero digital mueven el motor simulado y los parámetros de rampas y
velocidades cambian su comportamiento, así que se puede probar todo sin el banco.

A mano:

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
.venv\Scripts\python.exe -m app
```

## Documentación

| Documento | Para qué |
|---|---|
| [`docs/INSTALACION.md`](docs/INSTALACION.md) | Ponerlo en la PC del laboratorio: CFW500 por Modbus, cámaras, IP pública. |
| [`docs/SEGURIDAD.md`](docs/SEGURIDAD.md) | Qué parámetros se pueden escribir y por qué; riesgos de publicarlo sin login. |
| [`docs/arquitectura.html`](docs/arquitectura.html) | Diagrama de las piezas (abrir en el navegador). |
| `ACTUALIZAR.cmd` | Actualizar la PC a la última versión del repositorio (no toca `.env` ni las grabaciones). |
| [`.env.example`](.env.example) | Todas las opciones de configuración, comentadas. |

## Estructura

```
app/
  main.py         servidor: página, /ws (variables en vivo), /api (parámetros, grabaciones, tablero), /camara/...
  variador.py     Modbus RTU (funciones 03 y 06) y el CFW500 simulado
  parametros.py   lista de parámetros: cuáles se leen, cuáles se escriben y en qué rango
  grabador.py     grabación CSV
  camara.py       webcams USB (MJPEG)
  config.py       opciones (variables BANCO_* o .env)
  static/         la página (HTML, CSS, JS, uPlot para los gráficos, logo UTN FRRA)
tests/            tests (incluye un CFW500 falso por puerto serie)
INICIAR.cmd       arranca todo (la primera vez instala)
ACTUALIZAR.cmd    baja la última versión del repositorio
```

## Tests

```powershell
.venv\Scripts\python.exe -m pytest -q
```

Prueban el Modbus RTU contra un CFW500 falso (CRC, lectura, escritura, excepciones, sin respuesta), los parámetros
(rangos seguros, solo lectura, origen), la grabación y descarga del CSV, el WebSocket, el tablero y la página.

## Estado

- Probado con el CFW500 **simulado**. **Falta probarlo con el variador real** y revisar la lista de parámetros contra
  el manual del equipo del laboratorio.
- Falta dejarlo como servicio que arranque con Windows en la PC del laboratorio.
- Antes de publicarlo con IP pública hay que decidir cómo se limita el acceso (ver [`docs/SEGURIDAD.md`](docs/SEGURIDAD.md)).

Este repositorio se publica desde la carpeta `banco/` del proyecto
[experiencia-remota-laboratorio](https://github.com/FMilesi-Cloud/experiencia-remota-laboratorio), donde está la
bitácora completa de decisiones (`CONTEXTO.md`).
