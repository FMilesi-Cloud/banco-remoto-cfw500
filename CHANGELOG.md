# Cambios

Lo que cambia en cada versión que instala `ACTUALIZAR.cmd`. Cómo se agrega: [`AGENTS.md`](AGENTS.md).

## [Sin publicar]

## [v1.1.25] - 2026-12-22

- El potenciómetro espera hasta dos segundos para confirmar la respuesta de AI1 ante saltos de referencia. Durante la espera siguen disponibles Parada y la vigilancia del Mega.

## [v1.1.24] - 2026-12-22

- La aplicación espera hasta 600 ms para comprobar que AI1 se estabilice. Si P0018 sigue fuera de tolerancia, el aviso muestra el porcentaje medido y el esperado.

## [v1.1.23] - 2026-12-22

- El potenciómetro de Telemetría usa Serie/USB o AI1 según la fuente activa del variador. Con AI1, el Mega controla un MCP4725 y la app verifica la entrada en P0018.
- El potenciómetro por Serie/USB está disponible con el Mega conectado para accionar los relés.

## [v1.1.22] - 2026-12-14

- Telemetría puede accionar DI1–DI4 mediante un Arduino Mega 2560 y una placa de relés. Se configura el COM USB con BANCO_PUERTO_ARDUINO y se verifica cada orden en P0012 por Modbus.
- Se incluye el programa del Mega y una guía de instalación. El Mega desactiva los relés si deja de recibir comunicación de la app.

## [v1.1.21] - 2026-12-14

- Las manetas virtuales por Modbus tienen asignaciones propias. DI2 y DI4 seleccionan Multispeed y DI3 selecciona sentido por defecto. Si se asignó Multispeed (13) a los bornes siguiendo la guía anterior, restaurá esas entradas físicas para evitar CONF.
- Si el variador bloquea el arranque, Telemetría muestra el estado de P0006 y P0680 o el código de incompatibilidad P0047.

## [v1.1.20] - 2026-12-14

- DI2–DI4 pueden manejar Multispeed por software y seleccionar el sentido por Serie/USB, con confirmación de los registros del variador.
- La selección de sentido en el banco real se hace con el motor parado. DI1 conserva la orden de marcha para el nuevo sentido.

## [v1.1.19] - 2026-12-14

- Telemetría muestra cuatro manetas DI1–DI4. DI1 conserva Marcha/Parada. En simulador, DI2–DI4 pueden seleccionar Multispeed o sentido de giro según P0264–P0266 y la fuente configurada.
- Las entradas DI2–DI4 del banco real requieren una interfaz de actuación. La app indica cuándo solo están disponibles en simulación.

## [v1.1.18] - 2026-12-14

- Telemetría consulta cada 100 ms cuando el enlace lo permite y muestra la frecuencia real de muestras completas junto a las gráficas.
- Las señales de las gráficas se leen en bloques. La temperatura P0030 se consulta por separado una vez por segundo como máximo.

## [v1.1.17] - 2026-12-11

- Telemetría incluye un potenciómetro virtual para elegir la referencia en Hz, aplicarla por Serie/USB y confirmarla leyendo P0683. Usa los límites del banco y del variador.

## [v1.1.16] - 2026-12-11

- La telemetría apunta a una consulta cada 125 ms, hasta 8 muestras por segundo si el enlace con el variador responde a tiempo.
- Se mantienen dos gráficas. Tensión frente a frecuencia y respuesta de arranque y parada, que reúne corriente, factor de potencia y las demás señales sobre el mismo eje de tiempo.

## [v1.1.15] - 2026-12-11

- Las gráficas individuales de corriente (P0003) y factor de potencia (P0011) muestran el tiempo transcurrido en segundos. Conservan su tamaño, la consulta de valores con el cursor y el máximo de 120 segundos por arranque.

## [v1.1.14] - 2026-12-11

- Cada confirmación de Marcha inicia un registro nuevo. Después de pasar la maneta a Parada, el registro termina un segundo después de que P0002 llegue a cero, con un máximo de 120 segundos por arranque.
- Las gráficas muestran curvas continuas donde hay datos válidos, valores de ambos ejes al pasar el cursor y divisiones de tiempo más finas para la respuesta dinámica.

## [v1.1.13] - 2026-12-11

- Telemetría muestra los valores a la izquierda y las dos cámaras a la derecha.
- Debajo se ven cuatro gráficas en vivo con hasta 120 segundos de lecturas: tensión frente a frecuencia, corriente y factor de potencia frente al par motor, y respuesta dinámica con marcas de marcha y parada.

## [v1.1.12] - 2026-12-11

- La marcha queda activa hasta pasar la maneta a Parada, aunque cambies de pestaña o cierres el navegador. Se mantienen la parada al cerrar el servidor y la protección del watchdog serie.
- La pantalla distingue entre la posición de la maneta y el movimiento informado por el variador. También muestra los problemas de comunicación, las fallas y la pérdida de la orden de marcha.
- En Telemetría, las cámaras pasan al lado izquierdo y las diez lecturas se organizan en dos filas de cinco.

## [v1.1.11] - 2026-12-11

- Las dos cámaras ajustan su altura al espacio de la pantalla y conservan la proporción original de cada video. Se pueden maximizar desde «Modificar parámetros» y «Telemetría».
- «Telemetría» muestra en vivo P0001, P0002, P0003, P0004, P0005, P0007, P0009, P0010, P0011 y P0030.
- La maneta de «Telemetría» confirma por lectura las órdenes de marcha y parada sin cambiar la referencia ni los ajustes de operación del variador. Para habilitarla en el banco físico, agregá `BANCO_MANDO_HABILITADO=true` al `.env` y comprobá la selección de marcha por Serie/USB y el watchdog descritos en `docs/INSTALACION.md`.

## [v1.1.10] - 2026-12-10

- Las dos ventanas de cámara se ajustan al tamaño y a la proporción real de cada video, sin bandas laterales en la vista normal.
- Se agregan cinco pestañas. El manual WEG V3.8X está incluido para lectura y descarga. Las guías se habilitan cuando se colocan los PDF en `materiales/guias`, y la documentación del banco se consulta por páginas desde `materiales/banco`, sin descarga del PDF original.
- «Modificar parámetros» conserva su formulario y la verificación de escrituras. «Telemetría» queda preparada para una próxima versión. Se conservan los ajustes de COM7 y de las cámaras.

## [v1.1.9] - 2026-12-10

- Los parámetros quedan a la izquierda y las dos cámaras USB en vivo, a la derecha. Cada cámara se puede maximizar y restaurar de forma independiente.
- Se usan los índices USB 0 y 1 si `.env` no los define. Si una instalación tiene los campos vacíos o usa otros índices, puede configurarlos en `BANCO_CAMARA_MOTOR_USB` y `BANCO_CAMARA_TABLERO_USB`. Se conserva la configuración de COM7.

## [v1.1.8] - 2026-12-10

- El desplegable incorpora los 482 números de parámetro del manual WEG V3.8X, incluidas las 50 definiciones alternativas del perfil RApp. Cada ficha muestra el rango documentado y permite consultar el valor.
- La app valida rangos, opciones reservadas y condiciones de edición. Habilita 411 entradas, conserva los comandos y registros especiales en consulta, y confirma cada escritura por lectura.
- P0133 y P0134 vuelven a estar habilitados en Hz, con los límites del motor del banco. Se conserva la configuración de COM7.

## [v1.1.7] - 2026-12-10

- Se elige el parámetro en un desplegable. El formulario muestra el rango y la precisión permitidos y bloquea la escritura si el valor es inválido. Sigue confirmando cada cambio por lectura del variador.
- Las rampas P0100 y P0101 conservan el intervalo de 2 a 30 s del banco. Se suspenden las escrituras de P0133 y P0134 hasta verificar su escala Modbus en el firmware 3.82. Se conserva la configuración de COM7.

## [v1.1.6] - 2026-12-09

- Se conserva el encabezado de la UTN y se reemplaza la telemetría en vivo por una pantalla para cambiar un parámetro por vez. Los parámetros habilitados son P0100, P0101, P0133 y P0134.
- «Aplicar y verificar» muestra si el cambio quedó confirmado por una lectura del variador, si el valor ya estaba aplicado o si la verificación falló. La configuración de COM7 se conserva.

## [v1.1.5] - 2026-12-09

- Ante una pérdida total de datos el monitor reabre el puerto serie y prueba una lectura de velocidad antes de retomar la telemetría.
- Cuando aparece «Sin comunicación con el variador», la pantalla indica si el puerto no se pudo abrir, si el equipo no contestó o si la respuesta llegó incompleta o inválida. Se conserva la configuración de COM7.

## [v1.1.4] - 2026-12-09

- Si se pierden respuestas de forma intermitente, el monitor mantiene el modo de lectura rápido que ya funcionó. Si tuvo que pasar a un modo más lento por falta de respuesta, vuelve a comprobar periódicamente si puede usar el rápido.
- Cuando el variador necesita varios pedidos, cada tarjeta se actualiza al recibir su valor. El encabezado indica el modo de lectura junto a la tasa de muestras completas. No hace falta modificar `.env`.

## [v1.1.3] - 2026-12-09

- El monitor consulta las seis variables en un solo pedido Modbus cada 80 ms como objetivo y muestra la tasa medida de muestras completas. Si el equipo requiere varios pedidos por muestra, la tasa puede ser menor.
- Si una lectura falla, la tarjeta conserva el último valor válido y lo identifica como «Última lectura». El gráfico mantiene los huecos cuando faltan muestras. La configuración existente de COM7 se conserva.

## [v1.1.2] - 2026-12-09

- La página conserva el encabezado de la UTN y las variables en vivo con sus gráficos. Se retiran el tablero digital, las cámaras, la pantalla de parámetros y la grabación CSV.
- El banco consulta el variador por Modbus en modo de solo lectura. La instalación que ya usa COM7 conserva la configuración de `.env`.

## [v1.1.1] - 2026-12-04

- Menos parámetros: en vivo quedan referencia, velocidad, corriente, frecuencia, tensión de salida y torque (salen
  bus CC, potencia, cos φ, temperatura de los IGBT y sobrecarga, también del CSV). «Leer del variador» muestra solo
  estado, alarma, falla, datos del motor y lo que se puede cambiar. Cualquier otro se lee con «Leer otro parámetro».
- Se pueden cambiar solo las rampas (2 a 30 s) y las velocidades mínima (0 a 600 rpm) y máxima (600 a 1500 rpm),
  además de la contraseña P0000. Ya no se pueden escribir P0121, el origen de comandos (P0220-P0227) ni las funciones
  de las entradas digitales (P0263-P0266): sacaban el mando de la página y anulaban las paradas automáticas.

## [v1.1.0] - 2026-12-04

- Modbus: pausa ajustable entre pedidos (`BANCO_PAUSA_S`, 20 ms por defecto), porque el CFW500 deja de contestar
  pedidos que llegan pegados. `probar_enlace.py` ayuda a elegir el valor para el `.env`.
- Modbus: se respeta el intervalo mínimo entre tramas RTU (~2 ms a 19200 baud), también en los reintentos y en la
  lectura de parámetros (PR #3).
- Abrir la página ya no bloquea el botón «Leer del variador»: la lectura empieza al tocarlo, se corta después de tres
  errores seguidos y deja lo que leyó. El indicador rojo se refiere a la telemetría en vivo (PR #4).
- `ACTUALIZAR.cmd` instala la última **release publicada** (antes, el último tag) y ya no dice que el repositorio es
  privado.

Sin probar todavía con el CFW500 físico en COM7.

## [v1.0.4] - 2026-12-04

- «Leer del variador» muestra los valores recibidos aunque algún registro no responda, con el error en su fila (PR #2).

## [v1.0.3] - 2026-12-04

- Se apaga la telemetría integrada de FastAPI, que chocaba con OpenTelemetry y podía trabar la lectura de
  parámetros (PR #1).

## [v1.0.2] - 2026-12-04

- `ACTUALIZAR.cmd` vuelve al repositorio FMilesi-Cloud/banco-remoto-cfw500 (las PCs que apuntaban a
  LaboratorioRemotoBanco pasan solas).

## [v1.0.1] - 2026-12-04

- Modbus: cada pedido sin respuesta o con respuesta corrupta se reintenta hasta 3 veces y queda anotado en la ventana
  de `INICIAR.cmd`. Sugerido en el `.env`: `BANCO_TIMEOUT_S=1`.

## [v1.0.0] - 2026-12-04

- Primera versión publicada.
