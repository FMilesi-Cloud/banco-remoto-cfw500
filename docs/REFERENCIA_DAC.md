# Potenciómetro por Serie/USB y por MCP4725

El CFW500 selecciona la fuente de referencia en P0221 cuando está en Local y en P0222 cuando está en Remoto. Con el motor parado, elegí la fuente activa desde **Modificar parámetros** y volvé a **Telemetría**.

| Opción activa | Recorrido de la referencia | Verificación |
|---|---|---|
| P0221/P0222 = 9 | App → Modbus → P0683 | Lectura de P0683 |
| P0221/P0222 = 1 | App → Mega → MCP4725 → AI1 | Lectura de P0018 |

## MCP4725 en el Mega 2560

Cargá la versión actualizada de firmware/BancoCFW500/BancoCFW500.ino. El DAC utiliza I²C en la dirección 0x60. Si tu módulo trae otra dirección, modificá DIRECCION_DAC en una copia del programa antes de cargarlo.

| MCP4725 | Conexión |
|---|---|
| SDA | D20/SDA del Mega |
| SCL | D21/SCL del Mega |
| VCC | Alimentación regulada de 5 V compatible con el módulo |
| GND | GND del Mega y referencia de la señal analógica del CFW500 |
| OUT | AI1 del CFW500 |

El esquema supone una referencia común en el lado de señal. Identificá AI1 y su GND con la documentación del módulo del CFW500 antes de unirlos. La tensión de referencia de 10 V disponible en el variador se reserva para el circuito de potenciómetro externo indicado en su manual. El MCP4725 usa 5 V. Si el banco requiere aislamiento galvánico entre la PC y el variador, usá una etapa de salida analógica aislada y recalibrá el recorrido.

Medí VCC del MCP4725 respecto de su GND y agregá a .env el valor en milivoltios. Para una alimentación de 5,000 V, usá BANCO_DAC_FONDO_ESCALA_MV=5000. El COM del Mega se configura con BANCO_PUERTO_ARDUINO.

## Ajuste de AI1

- Configurá la entrada física en **tensión**, según el DIP del módulo de bornes.
- Usá **P0231 = 0** para referencia de velocidad, **P0233 = 0** para entrada directa, **P0234 = 0** para offset cero y **P0235 = 0** para la verificación de esta práctica.
- Usá **P0232 = 2,000** como punto de partida con un DAC de 5 V. Con ese ajuste, 5 V en AI1 representan aproximadamente el 100 % de P0134. Ajustá la ganancia con el motor parado si medís una alimentación distinta. La escala calculada parte de P0134 y la app aplica también P0133 y el límite del banco.
- Probá con DI1 en Parada. Con P0134 en 50 Hz, al aplicar 25 Hz deberías medir unos 2,5 V en AI1 y leer aproximadamente 50 % en P0018. La app acepta una diferencia de hasta dos puntos porcentuales. El intervalo del potenciómetro se calcula usando los extremos configurados y la resolución del DAC.

Las manetas de marcha y sentido siguen usando las entradas físicas. Las manetas de velocidad preseleccionada se usan con **Multispeed nativo (8)**. Si el variador entra en CONF al cambiar la fuente, consultá P0047. El código 17 indica incompatibilidad entre la selección Multispeed y las funciones de entradas físicas. Para mantener ambas prácticas, la configuración Local/Remoto puede reservar uno de los modos para Multispeed y usar el otro para los dos tipos de potenciómetro. Si solo usás un modo, restaurá las funciones físicas compatibles al pasar de una práctica a otra.
