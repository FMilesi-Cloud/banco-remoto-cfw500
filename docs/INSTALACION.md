# Instalación de la app del CFW500

En Windows, instalá Python y ejecutá `INICIAR.cmd`. Al iniciar por primera vez, el script instala las dependencias y copia `.env.example` a `.env`. Abrí <http://localhost:8200>. El modo inicial permite probar la edición con registros simulados.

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

El puerto, la velocidad, la paridad, los bits de parada y la dirección tienen que coincidir con la instalación del banco y el equipo debe usar Modbus RTU. Reiniciá el servidor. La app usa el puerto serie cuando pulsás **Leer valor** o **Aplicar y verificar**.

## Verificar un cambio

Seleccioná un parámetro del desplegable. La app muestra el rango y la precisión permitidos y habilita **Aplicar y verificar** cuando el valor es válido.

- **Cambiado y confirmado** indica que la lectura posterior coincidió con el valor pedido.
- **Ya tenía** indica que la lectura previa encontró el valor pedido.
- Si la lectura posterior falla, la pantalla indica que el valor pudo haber cambiado y que la verificación quedó pendiente.

Para diagnosticar el enlace, cerrá la app y ejecutá `.venv\Scripts\python.exe probar_enlace.py` desde la carpeta del proyecto. El script compara la cantidad de fallos para diferentes pausas entre pedidos. La pausa se configura con `BANCO_PAUSA_S`.

## Cámaras USB

Conectá las dos webcams a la mini PC. La app usa los índices 0 y 1 por defecto. Si aparecen invertidas o Windows
asigna otros índices, ajustalos en el mismo `.env` y reiniciá la app:

```dotenv
BANCO_CAMARA_MOTOR_USB=0
BANCO_CAMARA_TABLERO_USB=1
```

Un campo vacío desactiva esa cámara. Si una ventana muestra «Sin señal», comprobá el índice y que otra aplicación
no esté usando esa webcam. En Windows, habilitá el acceso de las aplicaciones de escritorio a las cámaras.

Las dos ventanas aparecen a la derecha de los parámetros en una pantalla ancha y respetan la proporción real de cada cámara. **Maximizar** amplía la ventana
elegida. Para volver, usá **Restaurar** o la tecla Escape.

## Telemetría y maneta de marcha

La pestaña muestra las dos cámaras y consulta los parámetros de lectura mientras está abierta. En el simulador se puede probar la maneta sin configuración adicional.

En el banco físico, la maneta usa la palabra serie P0682. Desde el variador, seleccioná **Serie/USB** como fuente de marcha y parada mediante P0224 en modo local o P0227 en modo remoto (valor 2). Configurá P0313 en 1 para parada por rampa y P0314 entre 1,0 y 3,0 s para activar el watchdog serie. Conservá la fuente de referencia que corresponda a la práctica. Luego agregá `BANCO_MANDO_HABILITADO=true` al `.env` de la mini PC y reiniciá la app. Habilitá el mando físico solo en una red con acceso restringido al laboratorio.

La pantalla confirma la orden mediante lectura de P0682 y muestra el estado de movimiento que informa P0680. La orden sigue activa al cambiar de pestaña o cerrar el navegador. Para detener el banco desde la app, volvé a Telemetría y pasá la maneta a Parada. El servidor mantiene el enlace serie durante la marcha. El watchdog del variador sigue actuando si pierde ese enlace, y el servidor envía una orden de parada al cerrarse. Si el variador pierde la orden o informa una falla, la pantalla lo indica y la app no reenvía la marcha automáticamente. La parada de emergencia física debe quedar accesible.

### Potenciómetro virtual

Con el variador parado, seleccioná **Serie/USB** para la referencia de velocidad mediante **P0221 = 9** en local o **P0222 = 9** en remoto. El mando físico debe estar habilitado y P0403 debe contener la frecuencia nominal del motor.

En Telemetría, deslizá el potenciómetro para elegir la referencia y presioná **Aplicar referencia**. La app confirma la escritura volviendo a leer P0683. Podés ajustar el valor antes de dar marcha o durante una práctica. P0001 muestra la referencia que utiliza el variador y P0005 muestra la frecuencia de salida.

## Biblioteca de documentos

El manual WEG del CFW500 V3.8X viene incluido y se puede leer y descargar desde su pestaña.

Para publicar guías, creá `materiales/guias` en la carpeta de la app y copiá los PDF allí. Para publicar documentos
sobre la construcción del banco, usá `materiales/banco`. Si necesitás otra carpeta base, ajustá
`BANCO_CARPETA_DOCUMENTOS` en `.env`. Recargá la página después de copiar los archivos. Las carpetas locales
se conservan al actualizar la aplicación.

Las guías tienen la opción **Descargar PDF**. La sección del banco muestra el documento por páginas sin servir
el PDF original. Las páginas visibles pueden capturarse o guardarse como imágenes desde el navegador.

## Actualizar

Ejecutá `ACTUALIZAR.cmd` para instalar la última versión publicada. El actualizador conserva `.env` y las grabaciones de versiones anteriores.
