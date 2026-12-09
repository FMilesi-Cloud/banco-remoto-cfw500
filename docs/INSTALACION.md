# Instalación del monitor CFW500

En Windows, instalá Python y ejecutá `INICIAR.cmd`. Al iniciar por primera vez, el script instala las dependencias y copia `.env.example` a `.env`. Abrí <http://localhost:8200>. El modo inicial usa datos simulados.

## Comunicación con el variador

Conectá el conversor USB–RS485 y confirmá su puerto en el Administrador de dispositivos de Windows. Cerrá las demás aplicaciones que usen ese puerto. Para el banco con COM7, editá `.env`:

```dotenv
BANCO_FUENTE=modbus
BANCO_PUERTO_SERIE=COM7
BANCO_BAUDIOS=19200
BANCO_PARIDAD=E
BANCO_BITS_PARADA=1
BANCO_DIRECCION=1
```

El puerto, la velocidad, la paridad, los bits de parada y la dirección tienen que coincidir con la instalación del banco y el equipo debe usar Modbus RTU. Reiniciá el servidor. La lectura empieza automáticamente y el navegador recibe las muestras por WebSocket.

Si el indicador del encabezado muestra una pérdida de comunicación, pasá el mouse para ver el error. Para diagnosticar el enlace, cerrá la app y ejecutá `.venv\Scripts\python.exe probar_enlace.py` desde la carpeta del proyecto. El script compara la cantidad de fallos para diferentes pausas entre pedidos. La pausa del monitor se configura con `BANCO_PAUSA_S`.

## Frecuencia de lectura

El monitor intenta completar una muestra de las seis variables cada 80 ms y muestra la tasa efectiva en el
encabezado. Si el equipo requiere varios pedidos o hay pérdidas de comunicación, esa tasa puede bajar. Un valor
identificado como «Última lectura» se mantiene visible hasta que llega una lectura nueva de esa variable.

## Actualizar

Ejecutá `ACTUALIZAR.cmd` para instalar la última versión publicada. El actualizador conserva `.env` y las grabaciones de versiones anteriores.
