# Multivelocidad por software — etapa 1

Pestaña **Multivelocidad**, disponible en la aplicación existente. Ocho referencias editables
de 5 a 50 Hz (una cifra decimal). Seleccionar una tarjeta no escribe al variador.
**Aplicar y verificar referencia** envía P0683 y confirma por lectura. P0005 indica
la frecuencia de salida, no la referencia seleccionada. Las referencias preestablecidas
se conservan en memoria del navegador hasta recargar la página.

## Simulador

Cerrar la aplicación existente y arrancar con `BANCO_FUENTE=simulador` en .env.
Abrir http://localhost:8200 y seleccionar Multivelocidad.
Probar 25 Hz: P0683 debe mostrar 4096. A 50 Hz debe mostrar 8192.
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
