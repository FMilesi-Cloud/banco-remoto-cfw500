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

## Banco real por Serie/USB

Con el mando serie de la mini PC habilitado y el motor parado, seleccioná **P0221 = 9 y P0224 = 2** en Local, o **P0222 = 9 y P0227 = 2** en Remoto. Mantené la configuración del watchdog de la práctica. P0403 debe contener la frecuencia nominal del motor.

- **Multispeed por software.** Asigná **13** a las manetas que deban seleccionar velocidad en BANCO_FUNCIONES_DI_VIRTUALES de la mini PC. DI2 pesa 4, DI3 pesa 2 y DI4 pesa 1. La app suma esos pesos para seleccionar P0124–P0131 y convierte esa referencia en una escritura verificada de P0683. Podés cambiar la combinación durante la marcha ordenada desde la app. La opción 8 de P0221/P0222 corresponde al Multispeed nativo por bornes.
- **Sentido de giro.** Asigná **8** a una sola entre DI2–DI4 en esa opción y seleccioná **5** en P0223 (Local) o P0226 (Remoto). Poné DI1 en Parada y esperá que P0005 llegue a cero antes de mover esa maneta. O selecciona horario e I antihorario. La siguiente marcha se pide con DI1.
- **Ejemplo combinado.** La configuración predeterminada BANCO_FUNCIONES_DI_VIRTUALES=[13,8,13] permite elegir P0124, P0125, P0128 o P0129 mediante DI2 y DI4, y seleccionar el sentido mediante DI3.

P0264–P0266 configuran las entradas físicas. Si les asignaste 13 siguiendo la guía de la v1.1.20, volvé a sus valores anteriores o poné 0 para los bornes que no uses. Mantené la fuente en Serie/USB. El manual del CFW500 documenta que mezclar Multispeed nativo con una fuente incompatible produce CONF con P0047 = 17. Las asignaciones virtuales se cargan desde la configuración de la mini PC al reiniciar. El valor predeterminado ya sirve para el ejemplo combinado.

 El cambio viaja por Modbus y se confirma leyendo P0682 o P0683. P0012 sigue mostrando el estado eléctrico de los bornes. Las demás funciones de las entradas todavía no se traducen a comandos serie.
