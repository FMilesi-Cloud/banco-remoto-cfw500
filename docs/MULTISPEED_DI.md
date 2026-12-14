# Práctica Multispeed — cuatro entradas virtuales

En **Telemetría**, DI1 conserva la marcha y la parada. DI2, DI3 y DI4 muestran el estado de cada contacto virtual.
Usar BANCO_FUENTE=simulador en .env y reiniciar.

## Parametrización de ejemplo (LOC)

En Modificar parámetros, configurar y verificar individualmente:

- P0220 = 0 (si se desea trabajar en LOC).
- P0221 = 8 (Multispeed), P0224 = 1 (DIx).
- P0263 = 1 (Marcha/Parada).
- P0264, P0265 y P0266 = 13 (Multispeed).
- P0124–P0131: 5, 10, 15, 20, 25, 30, 40, 50 Hz, respectivamente.
- P0133/P0134: límites compatibles con las referencias y el banco.
- No asignar otras entradas a Multispeed o 2ª rampa Multispeed.

En REM, usar P0220=1, P0222=8 y P0227=1 en vez de los equivalentes LOC.
La validación usa la fuente activa. Los límites de la práctica son 0 a 50 Hz,
sin inversión de giro; se exigen las ocho referencias dentro de los límites.
Las manetas DI2–DI4 son contactos virtuales genéricos, independientes de la función.
En simulador cambian su estado incluso sin Multispeed configurado; P0012 refleja
sus estados. Si la parametrización es válida, la combinación DI2 DI3 DI4 selecciona
P0124 + código binario. DI1 conserva el mando de Telemetría.
Para combinar Multispeed con inversión, asigná **8 (sentido de giro)** a una sola entrada entre DI2–DI4 y poné **P0223 = 4** (LOC) o **P0226 = 4** (REM). La maneta de giro en O selecciona el sentido horario y en I el antihorario. Las entradas que sigan en 13 conservan sus pesos de 4, 2 y 1, según sean DI2, DI3 o DI4. El valor de una entrada que no está asignada a Multispeed no se suma.

Las demás asignaciones cambian el estado del contacto simulado. La interfaz indica si su efecto todavía no está implementado.
Si se seleccionó Multispeed con parámetros incompatibles, se bloquea el arranque.
Seleccionar 101 y dar marcha: 30 Hz de referencia y salida simulada.
Cambiar a 111 durante la marcha: 50 Hz. DI1 a O: parada.
El simulador reproduce selección y mando, no las rampas físicas.

## Hardware real

El mando serie DI1 original sigue disponible en las condiciones del backend
existente. DI2–DI4 están bloqueadas en modo Modbus real.
P0012 es de solo lectura: las manetas virtuales no pueden actuar sobre
las DI físicas mediante ese registro. P0683 sirve para referencia serie,
no reemplaza las entradas cuando P0221/P0222=8.

Para ejecutar esta práctica sobre el motor real, conectar y verificar una interfaz
de actuación de entradas (p. ej. relés del Arduino), su estado seguro y la lectura
de P0012; y verificar la parada física y el watchdog.
No configurar el variador físico en modo DI sin verificar previamente el cableado.
