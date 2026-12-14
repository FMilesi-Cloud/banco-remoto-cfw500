# Multivelocidad por software — etapa 1

Pestaña **Multivelocidad**, disponible en la aplicación existente. Ocho referencias editables
de 5 a 50 Hz (una cifra decimal), etiquetadas como equivalentes virtuales P0124–P0131.
Tres interruptores de maneta virtuales DI2 (peso 4), DI3 (peso 2) y DI4 (peso 1)
seleccionan la fila binaria de la tabla. 000 selecciona P0124 y no significa parada.
Mover un interruptor no escribe al variador hasta confirmar explícitamente.
Las DI no son bornes físicos y los parámetros P0124–P0131 reales no se escriben;
P0222 permanece en 9 (Serial/USB). La tabla representa la lógica Multispeed nativa.
**Aplicar y verificar referencia** envía P0683 y confirma por lectura. P0005 indica
la frecuencia de salida, no la referencia seleccionada. Las referencias preestablecidas
se conservan en memoria del navegador hasta recargar la página.

## Simulador

Cerrar la aplicación existente y arrancar con `BANCO_FUENTE=simulador` en .env.
Abrir http://localhost:8200 y seleccionar Multivelocidad.
Probar DI2=1, DI3=0, DI4=0 (100): selecciona 25 Hz y al aplicar P0683 debe mostrar 4096.
Con 111 selecciona 50 Hz; al aplicar debe mostrar 8192. Probar también las otras seis combinaciones.
La frecuencia de salida permanece en cero: no se simula el giro en esta etapa.

## Prueba física supervisada (sin marcha)

Cerrar otros programas que utilicen el puerto serie, incluido el script de marcha.
Configurar .env con el COM correcto del FT232RNL y las opciones del variador:

    BANCO_FUENTE=modbus
    BANCO_HOST=127.0.0.1
    BANCO_MULTISPEED_PRUEBA_REAL=true

Mantener el motor detenido, deshabilitado, con protecciones físicas operativas
y el operador junto al banco. No accionar marcha local ni otro controlador durante
la prueba. La app comprueba P0403=50 Hz, P0222=9, los límites P0133/P0134, P0680
y los bits de marcha/habilitación/JOG de P0682 antes de escribir. No cambia
la configuración ni escribe la palabra de control. No reenviar a ciegas un cambio
si la confirmación falla: leer el estado primero.

La habilitación es exclusivamente para pruebas locales. Al finalizar, quitar
BANCO_MULTISPEED_PRUEBA_REAL=true o dejarlo en false y reiniciar el servidor.
La referencia queda escrita en P0683, por lo que se debe verificar antes de una
marcha posterior. No hay marcha, parada ni cambios con motor girando en esta versión.

## Próxima etapa

Control de marcha/parada y cambio de referencias durante el giro, con supervisión,
watchdog y parada ante pérdida de sesión, además de la validación del banco.
