# Mando de las entradas DI por Arduino Mega 2560

## Preparación

1. Abrí firmware/BancoCFW500/BancoCFW500.ino en Arduino IDE. Seleccioná **Arduino Mega or Mega 2560**, elegí su puerto USB y cargá el programa. Si necesitás cambiar el código para tu placa, editá una copia del programa fuera de la carpeta que actualiza ACTUALIZAR.cmd.
2. Con el variador desconectado de los contactos, verificá cómo se activa la placa de relés. El firmware supone **entradas activas en bajo**. Si la placa es activa en alto, cambiá ACTIVO_EN_BAJO a false. Verificá también que todos los relés queden desactivados al encender o reiniciar el Mega. Durante el reset sus pines están en alta impedancia. Si la placa no mantiene sus entradas inactivas en esa condición, requiere polarización externa o una habilitación de la etapa de relés que permanezca desactivada durante el reset.
3. El programa asigna **D22–D25 a IN1–IN4**. D26–D29 están reservados para IN5–IN8 y se mantienen desactivados. Usá una alimentación apropiada para la placa, según su modelo, y verificá la compatibilidad de sus entradas con lógica de 5 V. Los contactos del lado del CFW500 se conectan según el esquema de su módulo de bornes y el tipo NPN/PNP seleccionado en P0271. Usá contactos normalmente abiertos para que quitar alimentación deje las órdenes inactivas. La parada de emergencia física debe ser independiente de la app y del Arduino.
4. Cerrá el Monitor Serie del IDE. En el archivo .env de la mini PC configurá un COM diferente para cada dispositivo y reiniciá la app.

```dotenv
BANCO_FUENTE=modbus
BANCO_MANDO_HABILITADO=true
BANCO_PUERTO_SERIE=COM7
BANCO_PUERTO_ARDUINO=COM9
```

Cambiá COM9 por el asignado al Mega. El enlace USB con el Mega usa 115200 baudios. COM7 sigue leyendo el CFW500 por Modbus. Con BANCO_PUERTO_ARDUINO vacío se usa el modo de mando Modbus directo.

## Práctica de ejemplo

En Local, seleccioná **P0224 = 1** (Marcha/Parada por DIx), **P0221 = 8** (referencia Multispeed nativa) y **P0223 = 4** (sentido por DIx). En Remoto, los equivalentes son **P0227 = 1, P0222 = 8 y P0226 = 4**.

| Maneta | Contacto | Parámetro | Función |
|---|---|---|---|
| DI1 | Relé 1 | P0263 = 1 | Marcha/Parada |
| DI2 | Relé 2 | P0264 = 13 | Selección Multispeed |
| DI3 | Relé 3 | P0265 = 8 | Sentido |
| DI4 | Relé 4 | P0266 = 13 | Selección Multispeed |

Configurá las referencias alcanzables P0124, P0125, P0128 y P0129 dentro de P0133/P0134. En este modo el potenciómetro serie queda deshabilitado. Para cambiar el sentido desde DI3, poné DI1 en Parada y esperá que P0005 llegue a cero.

Al abrir Telemetría, la app comprueba el firmware y lee el estado de las entradas. Luego de cada orden, distingue el acuse del Arduino de la verificación del borne en P0012. Al perder comunicación, el Mega libera los cuatro contactos en un plazo de hasta 1,5 segundos desde el último mensaje válido. El siguiente arranque exige una nueva orden de DI1. Antes de probar con el motor, verificá con el banco supervisado que cada contacto cambia el bit correcto, que desconectar USB libera Marcha y que la parada física actúa en forma independiente.
