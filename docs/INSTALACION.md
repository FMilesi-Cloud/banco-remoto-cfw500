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
